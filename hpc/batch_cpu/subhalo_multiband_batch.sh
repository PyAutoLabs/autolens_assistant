#!/bin/bash -l

#SBATCH -J subhalo_mb_cpu
#SBATCH --partition=ral
# NEVER add gpu here: CPU arrays on the gpu partition fill both A100 nodes' CPUs and
# idle all 8 GPUs (wiki/core/operations/hpc_infrastructure.md, "Partition rule").
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32gb
#SBATCH --time=100:00:00
#SBATCH -o output/output.%A_%a.out
#SBATCH -e error/error.%A_%a.err
#SBATCH --mail-type=END,FAIL
#SBATCH --mail-user=c4072114@newcastle.ac.uk

# The CPU counterpart of hpc/batch_gpu/subhalo_multiband_batch.sh, for the
# pipelines that use parametric profiles only. With no pixelized source, every
# likelihood is a handful of light-profile and mass-profile evaluations, which JAX
# runs almost as fast on a few CPU cores as on a GPU, so these arms need not wait
# for, or occupy, a GPU. One arm (dataset type x band set) per SLURM array task.
# PIPELINE selects the script (default parametric):
#
#   PIPELINE=parametric  scripts/subhalo_multiband/subhalo_multiband_mock_data_parametric.py
#                  source_lp[1] (MGE lens light and source), mass_parametric[1]
#                  (PowerLaw + a free Sersic source per band; the no-subhalo
#                  baseline) and subhalo[2]_[parametric] (the truth-centred
#                  subhalo, Sersic sources still free), at 4x4 light-profile
#                  over-sampling (--sub_size). Writes
#                  output/subhalo_multiband/<dataset>/<dataset_type>/<bands>_os4/
#                  detection_truth_centred_parametric/detection_summary.json.
#   PIPELINE=no_lens_light  scripts/subhalo_multiband/subhalo_multiband_mock_parametric_no_lens_light.py
#                  mass_parametric[1] on the lens-light-subtracted data
#                  (data_subtracted.fits), no lens light, broad priors, then
#                  subhalo[2]_[parametric]. Writes
#                  output/subhalo_multiband/<dataset>/no_lens_light/<dataset_type>/<bands>/
#                  detection_truth_centred_parametric_no_lens_light/detection_summary.json.
#
# The pixelized pipelines (mock, real, mass_bias) stay on the GPU script: a
# Delaunay source on CPU is many times slower.
#
# The output folders and search identifiers do not depend on the device, so an arm
# started on one script resumes on the other (e.g. a GPU parametric run that hit
# its time limit can be finished here, and vice versa).
#
# Don't sbatch this file directly. hpc/batch_cpu/submit_subhalo_multiband.sh
# writes the arm list and submits this script with `--array` and
# `--export=...,DATASET=...,ARM_LIST=...`, then queues the MODE=compare task.
#
# Every search is resumable: if a task hits the time limit, resubmitting the same
# arm continues from the completed searches and the last sampler checkpoint.

PROJECT_DIR="${PROJECT_DIR:-/mnt/ral/c4072114/PyAuto/autolens_assistant}"
VENV="${VENV:-/mnt/ral/c4072114/venvs/PyAuto_JAX}"
CACHE_ROOT="${CACHE_ROOT:-/mnt/ral/c4072114/.cache}"
PIPELINE="${PIPELINE:-parametric}"

case "$PIPELINE" in
    parametric) SCRIPT="$PROJECT_DIR/scripts/subhalo_multiband/subhalo_multiband_mock_data_parametric.py" ;;
    no_lens_light) SCRIPT="$PROJECT_DIR/scripts/subhalo_multiband/subhalo_multiband_mock_parametric_no_lens_light.py" ;;
    *)
        echo "PIPELINE must be parametric or no_lens_light on CPU, not '$PIPELINE'" \
            "(mock, real and mass_bias have pixelized stages: use hpc/batch_gpu/)"
        exit 1
        ;;
esac

# The pipeline reads dataset/, config/ and writes output/ relative to the project root.
cd "$PROJECT_DIR"

# -------------------------------
# Environment
#
# The same venv as the GPU jobs. JAX_PLATFORMS=cpu keeps JAX off any GPU this CPU
# job was not allocated (and stops it probing for CUDA on the CPU nodes).
# -------------------------------
source "$VENV/bin/activate"
export JAX_ENABLE_X64=True
export JAX_PLATFORMS=cpu

# -------------------------------
# Threads
#
# These pipelines run one Nautilus process whose JAX likelihood evaluates a batch
# of n_batch points per call. XLA parallelises that over its own thread pool, sized
# to the CPUs the job may use (--cpus-per-task above; raise it with
# `sbatch --cpus-per-task=N` for faster arms). BLAS / OpenMP / Numba are pinned to
# one thread, as in hpc/batch_cpu/template, so nothing else oversubscribes the
# allocation.
# -------------------------------
BLAS_THREADS=${BLAS_THREADS:-1}
export OPENBLAS_NUM_THREADS=$BLAS_THREADS
export MKL_NUM_THREADS=$BLAS_THREADS
export OMP_NUM_THREADS=$BLAS_THREADS
export NUMBA_NUM_THREADS=$BLAS_THREADS

# -------------------------------
# Caches and temporary files on the shared disk, never on the node's OS disk.
#
# As in the GPU script: every tool that defaults to ~/.cache, ~/.config or /tmp is
# sent to $CACHE_ROOT on the shared disk. The JAX compile cache is shared between
# jobs; CPU and GPU compilations are cached under separate keys, so they do not
# clash. TMPDIR is private to this job and removed on exit.
# -------------------------------
export XDG_CACHE_HOME="$CACHE_ROOT"
export XDG_CONFIG_HOME="$CACHE_ROOT/config"
export PIP_CACHE_DIR="$CACHE_ROOT/pip"
export MPLCONFIGDIR="$CACHE_ROOT/matplotlib"
export NUMBA_CACHE_DIR="$CACHE_ROOT/numba"
export JAX_COMPILATION_CACHE_DIR="$CACHE_ROOT/pyauto_jax"
export ASTROPY_CACHE_DIR="$CACHE_ROOT/astropy"
export TMPDIR="$CACHE_ROOT/tmp/${SLURM_JOB_ID:-$$}"

mkdir -p "$XDG_CONFIG_HOME" "$PIP_CACHE_DIR" "$MPLCONFIGDIR" "$NUMBA_CACHE_DIR" \
    "$JAX_COMPILATION_CACHE_DIR" "$ASTROPY_CACHE_DIR" "$TMPDIR"
trap 'rm -rf "$TMPDIR"' EXIT

DATASET="${DATASET:-base_base}"

# -------------------------------
# Compare task: tabulate every completed arm and exit.
# -------------------------------
if [ "${MODE:-arm}" = "compare" ]; then
    echo "Comparing $PIPELINE-pipeline detection summaries for $DATASET"
    python3 "$SCRIPT" --dataset="$DATASET" --compare
    exit $?
fi

# -------------------------------
# Look up which arm this array task runs
# -------------------------------
if [ -z "${ARM_LIST:-}" ] || [ ! -f "$ARM_LIST" ]; then
    echo "ARM_LIST is not set or missing. Submit via hpc/batch_cpu/submit_subhalo_multiband.sh <dataset_name>."
    exit 1
fi

# SLURM_ARRAY_TASK_ID is 0-indexed, sed lines are 1-indexed. Each line is
# "<dataset_type> <bands>", e.g. "subhalo_m10.0 base_1,base_2".
entry=$(sed -n "$((SLURM_ARRAY_TASK_ID + 1))p" "$ARM_LIST")

if [ -z "$entry" ]; then
    echo "No arm found for array index $SLURM_ARRAY_TASK_ID in $ARM_LIST"
    exit 1
fi

read -r dataset_type bands <<< "$entry"

echo "=========================================="
echo "Array job index: $SLURM_ARRAY_TASK_ID"
echo "Pipeline: $PIPELINE ($SCRIPT)"
echo "Dataset: $DATASET"
echo "Dataset type: $dataset_type"
echo "Bands: $bands"
echo "Extra arguments: ${EXTRA_ARGS:-<none>}"
echo "CPUs: ${SLURM_CPUS_PER_TASK:-?} on $(hostname)"
echo "Cache root: $CACHE_ROOT"
date

# Name the task "<dataset_type>-<bands>" so squeue shows which arm is running.
scontrol update JobId="${SLURM_ARRAY_JOB_ID}_${SLURM_ARRAY_TASK_ID}" \
    JobName="${dataset_type}-${bands//,/+}" || true

# EXTRA_ARGS passes options such as --fixed_alignment, --centre_sigma=0.5 or
# --sub_size=8 through to the pipeline, identically for every arm. It is
# deliberately unquoted so that several options split into separate arguments.
# shellcheck disable=SC2086
python3 "$SCRIPT" \
    --dataset="$DATASET" \
    --dataset_type="$dataset_type" \
    --bands="$bands" \
    ${EXTRA_ARGS:-}

status=$?

echo "Finished arm: $dataset_type $bands (exit $status)"
date

exit $status
