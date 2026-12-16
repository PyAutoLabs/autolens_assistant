#!/bin/bash
#SBATCH -J subhalo_mb_cpu_submit
#SBATCH --partition=ral
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=1gb
#SBATCH --time=00:10:00
#SBATCH -o output/submit.%j.out
#SBATCH -e error/submit.%j.err
#
# submit_subhalo_multiband.sh (CPU)
#
# The CPU counterpart of hpc/batch_gpu/submit_subhalo_multiband.sh, for the
# parametric-only pipelines (PIPELINE=parametric, the default, or
# PIPELINE=no_lens_light; see subhalo_multiband_batch.sh in this folder). For one
# dataset it:
#
#   1. Lists every arm = (dataset type) x (band set) into an arm-list file. By
#      default the dataset types are every subdirectory of
#      dataset/imaging/<dataset_name>/ that holds a wavebands/ folder (e.g.
#      no_subhalo, subhalo_m9.0, ...), and the band sets are each band on its own
#      plus all bands jointly (e.g. base_1, base_2, base_1,base_2).
#   2. Submits hpc/batch_cpu/subhalo_multiband_batch.sh as a SLURM array on the CPU
#      partition (ral), one task per arm.
#   3. Queues one MODE=compare task with --dependency=afterany on the array, which
#      prints the table of every arm that completed.
#
# Usage (from hpc/batch_cpu/, so the #SBATCH -o/-e paths above resolve):
#   sbatch submit_subhalo_multiband.sh <dataset_name> [dataset_type ...]
#   bash   submit_subhalo_multiband.sh <dataset_name> [dataset_type ...]
#
# Examples:
#   PIPELINE=no_lens_light bash submit_subhalo_multiband.sh base_base
#   sbatch --export=ALL,PIPELINE=parametric submit_subhalo_multiband.sh jwst_pl_smooth_base_two_band
#
# From your local machine, through hpc/sync (which places sbatch options before
# the script name, so the dataset is passed as an environment variable instead):
#   hpc/sync push-submit cpu submit_subhalo_multiband.sh --export=ALL,DATASET=base_base,PIPELINE=no_lens_light
#   hpc/sync push-submit cpu submit_subhalo_multiband.sh --export=ALL,DATASET=jwst_pl_smooth_base_two_band,PIPELINE=parametric
#
# Optional environment overrides (pass with `sbatch --export=ALL,NAME=...` or
# set them before `bash`):
#   DATASET         dataset name, used when no positional argument is given
#   PIPELINE        parametric (default: subhalo_multiband_mock_data_parametric.py,
#                   source_lp[1] + mass_parametric[1] + truth-centred
#                   subhalo[2]_[parametric], writing to <bands>_os4) or
#                   no_lens_light (subhalo_multiband_mock_parametric_no_lens_light.py,
#                   mass_parametric[1] + subhalo[2]_[parametric] on
#                   data_subtracted.fits, writing to no_lens_light/<dataset_type>/<bands>)
#   DATASET_TYPES   space-separated dataset types, used when none are given as
#                   arguments (default: every subdirectory with a wavebands/ folder)
#   BAND_SETS       space-separated band sets, the first band of each set being its
#                   astrometric reference, e.g. "base_1 base_2 base_1,base_2"
#   EXTRA_ARGS      options passed to every arm, e.g. "--fixed_alignment",
#                   "--centre_sigma=0.5" or "--sub_size=8"
#   CPUS_PER_TASK   CPUs per arm (default 4); JAX spreads each likelihood batch
#                   over them
#   MAX_CONCURRENT  maximum arms running at once (default 12)
#   PROJECT_DIR     project root on the cluster
#
set -euo pipefail

if [ $# -ge 1 ]; then
    DATASET="${1%/}"
    shift
elif [ -n "${DATASET:-}" ]; then
    DATASET="${DATASET%/}"
    # Dataset types from the environment, when submitted through hpc/sync.
    if [ -n "${DATASET_TYPES:-}" ]; then
        read -r -a _types <<< "$DATASET_TYPES"
        set -- "${_types[@]}"
    fi
else
    echo "Usage: $0 <dataset_name> [dataset_type ...]   (or set DATASET / DATASET_TYPES)"
    echo "  e.g. PIPELINE=no_lens_light $0 base_base"
    exit 1
fi

if [ $# -gt 0 ]; then
    set -- "${@%/}"
fi

PROJECT_DIR="${PROJECT_DIR:-/mnt/ral/c4072114/PyAuto/autolens_assistant}"
PIPELINE="${PIPELINE:-parametric}"
if [ "$PIPELINE" != "parametric" ] && [ "$PIPELINE" != "no_lens_light" ]; then
    echo "PIPELINE must be parametric or no_lens_light on CPU, not '$PIPELINE'" \
        "(mock, real and mass_bias have pixelized stages: use hpc/batch_gpu/submit_subhalo_multiband.sh)"
    exit 1
fi
DATASET_ROOT="$PROJECT_DIR/dataset/imaging/$DATASET"
LIST_DIR="$PROJECT_DIR/hpc/batch_cpu/output/arm_lists"
ARRAY_SCRIPT="$PROJECT_DIR/hpc/batch_cpu/subhalo_multiband_batch.sh"
LOG_DIR="$PROJECT_DIR/hpc/batch_cpu"
MAX_CONCURRENT="${MAX_CONCURRENT:-12}"
CPUS_PER_TASK="${CPUS_PER_TASK:-4}"

if [ ! -d "$DATASET_ROOT" ]; then
    echo "Dataset directory not found: $DATASET_ROOT"
    exit 1
fi

# Check the venv the tasks will use before submitting anything, rather than
# failing every array task on import. PyAuto requires Python >= 3.12, and the
# venv's interpreter must live on the shared disk: a venv built from the login
# node's /usr/bin/python3.12 links to a file the compute nodes do not have.
VENV="${VENV:-/mnt/ral/c4072114/venvs/PyAuto_JAX}"
SHARED_DISK="${SHARED_DISK:-/mnt/ral/}"
venv_python="$(readlink -f "$VENV/bin/python" 2>/dev/null || true)"
if [[ "$venv_python" != "$SHARED_DISK"* ]] || \
    ! "$VENV/bin/python" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' 2>/dev/null; then
    venv_version="$( { "$VENV/bin/python" --version; } 2>/dev/null )" || venv_version="cannot run on this node"
    echo "The venv $VENV is not usable on the compute nodes:"
    echo "  its python resolves to ${venv_python:-<a missing file>} (${venv_version})."
    echo "PyAuto needs Python >= 3.12 from an interpreter under $SHARED_DISK. Rebuild it once on the login node with:"
    echo "  bash $PROJECT_DIR/hpc/setup_venv_ral.sh"
    exit 1
fi
export VENV

mkdir -p "$LIST_DIR" "$LOG_DIR/output" "$LOG_DIR/error"

# -------------------------------
# Dataset types
# -------------------------------
if [ $# -gt 0 ]; then
    DATASET_TYPES=("$@")
else
    DATASET_TYPES=()
    for d in "$DATASET_ROOT"/*/; do
        [ -d "$d/wavebands" ] && DATASET_TYPES+=("$(basename "$d")")
    done
fi

if [ ${#DATASET_TYPES[@]} -eq 0 ]; then
    echo "No dataset types (subdirectories with a wavebands/ folder) in $DATASET_ROOT"
    exit 1
fi

# -------------------------------
# Band sets: each band alone, plus all bands jointly (bands sorted by name, so
# the first is the reference band of the joint fit). Override with BAND_SETS.
# -------------------------------
if [ -n "${BAND_SETS:-}" ]; then
    read -r -a BAND_SET_LIST <<< "$BAND_SETS"
else
    BANDS=()
    for d in "$DATASET_ROOT/${DATASET_TYPES[0]}/wavebands"/*/; do
        [ -d "$d" ] && BANDS+=("$(basename "$d")")
    done
    BAND_SET_LIST=("${BANDS[@]}")
    if [ ${#BANDS[@]} -gt 1 ]; then
        BAND_SET_LIST+=("$(IFS=,; echo "${BANDS[*]}")")
    fi
fi

# -------------------------------
# Arm list. An arm is kept only if every band of its set has the files the
# pipeline loads (data_subtracted.fits instead of data.fits for no_lens_light)
# and its tracer.json (lens and source truth); the reference (first) band also
# needs positions.json and a subhalo_centre in its info.json.
# -------------------------------
if [ "$PIPELINE" = "no_lens_light" ]; then
    DATA_FILE=data_subtracted.fits
else
    DATA_FILE=data.fits
fi

TAG="${PIPELINE}_$DATASET$(printf "_%s" "${DATASET_TYPES[@]}")"
LIST_FILE="$LIST_DIR/${TAG}_arms.txt"
: > "$LIST_FILE"

for dataset_type in "${DATASET_TYPES[@]}"; do
    for band_set in "${BAND_SET_LIST[@]}"; do
        ok=1
        IFS=, read -r -a set_bands <<< "$band_set"
        for band in "${set_bands[@]}"; do
            band_dir="$DATASET_ROOT/$dataset_type/wavebands/$band"
            for f in "$DATA_FILE" noise_map.fits psf.fits info.json tracer.json; do
                [ -f "$band_dir/$f" ] || ok=0
            done
        done
        reference_dir="$DATASET_ROOT/$dataset_type/wavebands/${set_bands[0]}"
        [ -f "$reference_dir/positions.json" ] || ok=0
        if [ $ok -eq 1 ] && ! grep -q '"subhalo_centre"' "$reference_dir/info.json"; then
            ok=0
        fi

        if [ $ok -eq 1 ]; then
            echo "$dataset_type $band_set" >> "$LIST_FILE"
        else
            echo "Skipping $dataset_type $band_set: missing $DATA_FILE/noise_map/psf/info.json/tracer.json," \
                "${set_bands[0]}/positions.json or subhalo_centre in ${set_bands[0]}/info.json"
        fi
    done
done

N=$(wc -l < "$LIST_FILE")

if [ "$N" -eq 0 ]; then
    echo "No runnable arms for $DATASET"
    exit 1
fi

echo "Pipeline: $PIPELINE (CPU, $CPUS_PER_TASK CPUs per arm)"
echo "Arms for $DATASET (see $LIST_FILE):"
cat "$LIST_FILE"
echo "Extra arguments: ${EXTRA_ARGS:-<none>}"
echo "=========================================="
echo "Submitting array 0-$((N - 1))%${MAX_CONCURRENT}"

# EXTRA_ARGS reaches the tasks through --export=ALL rather than as a NAME=value
# entry, because sbatch splits --export values on commas.
export EXTRA_ARGS="${EXTRA_ARGS:-}"

ARRAY_JOB_ID=$(sbatch --parsable \
    --array=0-$((N - 1))%${MAX_CONCURRENT} \
    --cpus-per-task="$CPUS_PER_TASK" \
    --output="$LOG_DIR/output/output.%A_%a.out" \
    --error="$LOG_DIR/error/error.%A_%a.err" \
    --export=ALL,PROJECT_DIR="$PROJECT_DIR",DATASET="$DATASET",ARM_LIST="$LIST_FILE",PIPELINE="$PIPELINE",MODE=arm \
    "$ARRAY_SCRIPT")

ARRAY_JOB_ID="${ARRAY_JOB_ID%%;*}"
echo "Array job: $ARRAY_JOB_ID"

# The compare task runs after every arm has ended (afterany: also when some
# failed), and only reads the detection summaries, so it needs little time,
# memory or CPU.
COMPARE_JOB_ID=$(sbatch --parsable \
    --dependency=afterany:"$ARRAY_JOB_ID" \
    -J subhalo_mb_cpu_compare \
    --cpus-per-task=1 \
    --time=00:15:00 \
    --mem=4gb \
    --output="$LOG_DIR/output/compare.%j.out" \
    --error="$LOG_DIR/error/compare.%j.err" \
    --export=ALL,PROJECT_DIR="$PROJECT_DIR",DATASET="$DATASET",PIPELINE="$PIPELINE",MODE=compare \
    "$ARRAY_SCRIPT")

echo "Compare job: ${COMPARE_JOB_ID%%;*} (runs after array $ARRAY_JOB_ID; table in $LOG_DIR/output/compare.${COMPARE_JOB_ID%%;*}.out)"
