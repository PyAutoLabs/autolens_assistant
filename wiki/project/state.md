---
title: Project state
type: state
last_touched: 2026-12-16
---

# Project state

## Science goal

Test whether simultaneous multi-band (JWST F150W + F444W) lens modelling raises the Bayesian evidence
for a dark matter subhalo on the lensed arc, compared with single-band fits (cf. Nightingale et al.
2024, arXiv:2209.10566, single-band HST).

## Data on hand

- `dataset/imaging/jwst_pl_sersic_two_band/{subhalo_m10,no_subhalo}/wavebands/{F150W,F444W}/` —
  simulated by `scripts/simulators/jwst_pl_sersic_two_band.py` (0.03"/0.06" pixels, empirical COSMOS-Web
  PSFs, 3.5" mask, matched noise between the two dataset types). Truth: PowerLaw + shear +
  `NFWMCRLudlowSph` M_200 = 1e10 Msun at (-0.10", -1.90").
- `dataset/imaging/jwst_pl_steep_smooth_two_band/{no_subhalo,subhalo_m8.5..m11.0}/wavebands/{F150W,F444W}/`
  — phenomenological series case 1 (`scripts/simulators/jwst_pl_steep_smooth_two_band.py`, 2026-11-18):
  same pixel scale (0.06"), Gaussian PSF, noise, lens light and source flux in both bands; only the
  source profile differs: F150W steep (cored Sersic n=4, r_e 0.10" -> thin arc), F444W smooth (n=1,
  r_e 0.30" -> thick arc). Same mass/redshifts/subhalo position as the sibling. Not committed
  (deterministic, ~10 min to regenerate). The user wants interpretable, not realistic, sources.
  Exposure time cut 1500 s -> 55 s (2026-11-24) for brightest-pixel S/N ~ 50 (user's target): peak
  arc S/N F150W 48, F444W 16; lens 37. Any fits/HPC output on the 1500 s mocks (S/N ~ 260) are stale.
- `dataset/imaging/jwst_pl_smooth_caustic_offset_two_band/{no_subhalo,subhalo_m8.5..m11.0}/wavebands/{F150W,F444W}/`
  — phenomenological series case 2 (`scripts/simulators/jwst_pl_smooth_caustic_offset_two_band.py`,
  2026-11-30): both bands the same compact smooth `Sersic` (n=1, r_e 0.04", q 0.68, 50 deg, total flux
  180 e-/s); only the centre differs. F150W inside the tangential caustic (0.024", 0.018", 0.03" from
  the lens centre; 88% of its flux inside; 4 images), F444W outside (0.136", 0.102", 0.17"; 8% inside;
  2 images at every mass). Both 0.07" either side of case 1's centre, which lies on the caustic. Same
  mass, lens light, PSF and 55 s noise as case 1. Peak arc S/N 51 (in) / 49 (out); S/N>3 pixels 1,091
  vs 607. Positions are per band. Noise-free subhalo signal, inside ~1.5x outside at every mass
  (10^10: 12,106 vs 8,040; 10^8.5: 75 vs 48).
  History (same day): r_e 0.30" with 0.03" offsets made both bands look alike, with equal signal.
  r_e 0.02" gave a ~2x ratio but is a third of a pixel, so the user rejected it as unrealistic. At
  "just" inside/outside offsets a bigger source gives no signal difference: sources equidistant from the
  caustic have about the same light where the subhalo maps back. Hence the 0.07" offsets (user's choice).
  Scans: `scripts/scratch/caustic_offset/scan*.py`.
- `dataset/imaging/jwst_pl_smooth_base_two_band/{no_subhalo,subhalo_m8.5..m11.0}/wavebands/{F150W,F444W}/`
  — phenomenological **base case** (`scripts/simulators/jwst_pl_smooth_base_two_band.py`, 2026-12-02):
  both bands identical (only noise seeds 1/2 differ). Source: standard `Sersic` n=1, r_e 0.10", q 0.68,
  50 deg, 646 e-/s, centre (0.08", 0.06") = case 1's, inside the tangential caustic (76% of flux inside,
  4 images) but not central. The planned follow-ups each change one band: an **offset** case and a
  **compact** case. Same pixels, PSF, 55 s noise, lens light and subhalo position (-0.10", -1.90") as
  cases 1/2, but mass axis ratio 0.70 (was 0.95, angle 76.8 kept) so the caustic is 0.179"-0.410"
  (2.3x). Peak arc S/N 50; arc S/N 31 at the subhalo. Signal F150W = F444W: 10^10 2,897; 10^8.5 17.
  Not committed (deterministic). Journal: `2026-12-02-base-two-band-simulator.md`.
- `dataset/imaging/jwst_pl_base_compact_two_band/{no_subhalo,subhalo_m8.5..m11.0}/wavebands/{F150W,F444W}/`
  — **compact** case on the base (`scripts/simulators/jwst_pl_base_compact_two_band.py`, 2026-12-07):
  F150W source steeper and more compact, `SersicCore` n=4, r_e 0.04", core 0.01", 262 e-/s (rescaled
  to peak S/N 50, the user's choice). F444W = base case exactly (byte-identical data). S/N>3 pixels 808 vs
  1,670. The compact source makes four knots. The subhalo, unmoved, sits on the left knot's flank (arc S/N 12.5 vs
  30.7). Signal F150W/F444W: 10^8.5 33.5/16.6 (2.0x), 10^10 5,235/2,904 (1.8x), 10^11 1.6x. Not
  committed. Journal: `2026-12-07-base-compact-two-band-simulator.md`.
- `dataset/imaging/jwst_pl_base_offset_two_band/{no_subhalo,subhalo_m8.5..m11.0}/wavebands/{F150W,F444W}/`
  — **offset** case on the base (`scripts/simulators/jwst_pl_base_offset_two_band.py`, 2026-12-07):
  F444W source mirrored radially across the fold, out of the caustic as far as the base source is inside it
  (0.082" along the 53-deg line; (0.212", 0.159"), 22% of flux inside, 2 images). Same profile and 646 e-/s
  (peak S/N already ~50). F150W = base case exactly (byte-identical). S/N>3 pixels 1,659 vs 1,237. The
  subhalo, unmoved, sits on the double's faint lower tail (arc S/N 7.7 vs 30.7). Signal F444W/F150W:
  10^8.5 7.8/16.6 (0.47), 10^10 1,786/2,897 (0.62), 10^11 0.68. Not committed. Journal:
  `2026-12-07-base-offset-two-band-simulator.md`.
- `dataset/imaging/jwst_pl_base_compact_west_two_band/{no_subhalo,subhalo_m8.5..m11.0}/wavebands/{F150W,F444W}/`
  — the **compact** case with the subhalo moved
  (`scripts/simulators/jwst_pl_base_compact_west_two_band.py`, 2026-12-14). It sits exactly on the west
  image of the shared source centre, (0.484", -1.807"), the west knot's peak (the user found the flank
  position not ideal). Arc S/N there: 50.1 / 47.3 (was 12.5 / 30.7). `no_subhalo` byte-identical to the
  compact case. Signal F150W/F444W: 10^8.5 72.5/26.9 (2.70), 10^10 5,624/3,514 (1.60), 10^11 1.45. At
  10^10.5 and 10^11 the subhalo splits the image: `positions.json` has 5 and 6 images (elsewhere 4).
  Not committed. Journal: `2026-12-14-base-compact-west-two-band-simulator.md`.
- `dataset/imaging/jwst_pl_base_offset_south_two_band/{no_subhalo,subhalo_m8.5..m11.0}/wavebands/{F150W,F444W}/`
  — the **offset** case with the subhalo moved
  (`scripts/simulators/jwst_pl_base_offset_south_two_band.py`, 2026-12-14). It sits at the midpoint of
  the two bands' southern images (user's choice), (-1.603", -0.356"); F150W image (-1.691", -0.267"),
  F444W (-1.514", -0.444"). Arc S/N there: 42.7 / 34.6. `no_subhalo` byte-identical to the offset case.
  Signal F150W/F444W: 10^8.5 13.5/7.3 (0.55), 10^10 2,410/1,081 (0.45), 10^11 0.44. The F444W share
  stays ~0.5 even exactly on F444W's own bright image. Not committed. Journal:
  `2026-12-14-base-offset-south-two-band-simulator.md`.
- `dataset/imaging/jwst_pl_smooth_base_two_band_no_noise/no_subhalo/wavebands/{F150W,F444W}/` — the base
  case's `no_subhalo` **without noise** (`scripts/simulators/jwst_pl_smooth_base_two_band_no_noise.py`,
  2026-12-08): the data are the noise-free convolved image, and the noise map, PSF and positions are
  byte-identical to the base case's (`add_poisson_noise_to_data=False`, same seeds). It is the noise test
  of the mass-slope bias. Not committed. Journal: `2026-12-08-mass-slope-bias-diagnostic.md`.
- `dataset/imaging/base_{compact,peaked}/<4 types>/wavebands/{base,compact|peaked}/` — **one-band-changed
  variants of base_base** (`scripts/simulators/base_compact.py`, `base_peaked.py`, 2026-12-16; generated
  from base_base.py by `scripts/scratch/base_variants/build.py`). `base` band = base_base's base_1 exactly
  (seed 1, same numbers). Second band (seed 2): compact = source r_e 0.05" (n 1); peaked = source n 2
  (r_e 0.10"). Names mine (user asked me to choose; "cuspy" avoided, it means the DM profile here).
  **Each band's source flux is set separately to peak arc S/N 50** (my choice: same depth, morphology only;
  equal total flux would give compact 82.7 / peaked 61.2 peak S/N): compact 8.0 e-/s, peaked 14.2 e-/s.
  Subhalo at base_base's position (1.157", 0.787"). Signal sum (D/sigma)^2 base vs second band:
  compact 10^9 133/169, 10^9.5 703/844, 10^10 3,519/4,028; peaked 133/123, 703/625, 3,519/3,028
  (peaked has higher max |D|/sigma but less total). Pipelines need `--dataset=base_compact
  --bands=base,compact` (band names are not base_1/base_2).
- `dataset/imaging/base_offset/<4 types>/wavebands/{base,offset}/` — `scripts/simulators/base_offset.py`
  (2026-12-16, same builder). Second band's source (n 1, r_e 0.10") centred **outside the caustic** at
  (-0.150", 0.260"): same -30 deg line as base, 0.300" vs caustic 0.191", 90% of flux outside, 2 images
  (position mine, from `scripts/scratch/base_variants/offset_scan.py`). Offset flux 21.5 e-/s (peak S/N 50).
  Offset band's expected S/N at the subhalo only 5.0 (base 50), yet signal sum (D/sigma)^2 base/offset
  10^9 133/75, 10^9.5 703/438, 10^10 3,519/2,378. positions.json solved per band (4 vs 2 images); the
  pipelines use the reference band's only.
- `dataset/imaging/base_base/{no_subhalo,subhalo_m9.0,subhalo_m9.5,subhalo_m10.0}/wavebands/{base_1,base_2}/`
  — **two-band HST-like base case** (`scripts/simulators/base_base.py`, 2026-12-16). Both bands identical,
  noise seeds 1/2 only (user asked for two bands after a first single-band version, now deleted).
  User's parameters: z 0.5/1.0, 0.05" pixels, Gaussian PSF FWHM 0.10", ePL theta_E 1.5" slope 2.08 q 0.80
  (angle 45, chosen), shear 0.05 (angle 120 chosen: caustic 0.169"-0.377"), source n=1 r_e 0.10" q 0.70
  (30 deg) at (-0.048", 0.083"), halfway to the caustic, 75% of its flux inside, 4 images. Lens light n=4,
  aligned, R_e 2.0" (theta_E/R_e 0.75, between SLACS ~0.5 and BELLS), 600 e-/s (F814W AB ~19). Noise:
  2100 s (one HST orbit, SLACS), sky 0.10 e-/s/pix (ACS IHB F814W average). The user approved all these
  choices. Source 20.6 e-/s (AB ~22.7) is set in-script for an expected peak arc S/N of 50 (realised
  50.4 / 50.6); lens peak S/N 62. Each band folder has `data.fits` (with lens light) and
  `data_subtracted.fits` (minus the true convolved lens light), from the same noisy observation, so they
  share one `noise_map.fits`. Subhalo on the brightest image, (1.157", 0.787"), arc S/N 50. Signal
  sum (D/sigma)^2 base_1/base_2: 10^9 133/133, 10^9.5 703/704, 10^10 3,519/3,517. The pipelines take
  `--bands=base_1,base_2` but read `data.fits` only (no option for `data_subtracted.fits` yet). Not
  committed (deterministic, ~10 min). Journal: `2026-12-16-base-base-simulator.md`.

## Where we are now

- **Shared stages module + no-lens-light pipeline (2026-12-16).** Every stage, helper and summary of the
  multi-band scripts now lives in `scripts/subhalo_multiband/subhalo_multiband_stages.py`; the real,
  mock, mass-bias and parametric scripts keep only their narrative, run, own summary and CLI, and import
  from it (moved verbatim, checked by ast; `scripts/scratch/refactor/build.py`). Changes: `pixelization_sub_size`
  is an argument of `source_pix_1/2` (mass-bias passes `--pix_sub_size`, no more module-constant
  override); `bands_from(data_file=...)`; the parametric subhalo stage is `subhalo_parametric` (search
  name still `subhalo[2]_[parametric]`). Test-mode reruns resumed all 12 old search identifiers (no new
  folders), so existing output still resumes. New `subhalo_multiband_mock_parametric_no_lens_light.py`:
  fits `data_subtracted.fits` (base_base), no lens light, broad priors (user's choice), directly
  `mass_parametric[1]` (no-subhalo baseline) -> `subhalo[2]_[parametric]`; output
  `output/subhalo_multiband/<dataset>/no_lens_light/<dataset_type>/<bands>/` (user's layout; dataset type
  kept because identifiers ignore the dataset; `_os<N>` only for a non-default `--sub_size`), summary
  `detection_truth_centred_parametric_no_lens_light`. Smoke-tested
  only (14 / 17 free params single band, 23 / 26 joint). **CPU batch (2026-12-16):**
  `hpc/batch_cpu/{subhalo_multiband_batch.sh,submit_subhalo_multiband.sh}` run PIPELINE=parametric (default) or
  no_lens_light on `--partition=ral` (never gpu), 4 CPUs/arm (CPUS_PER_TASK), 32 GB, 100 h, JAX_PLATFORMS=cpu;
  mock/real/mass_bias stay on the GPU scripts. Dry-run locally with stub sbatch (12 base_base arms) and one
  test-mode task; not yet run on the cluster (check the ral partition's wall-time limit). Journal:
  `2026-12-16-shared-stages-no-lens-light.md`.

- **Parametric subhalo pipeline (2026-12-15).** `scripts/subhalo_multiband/subhalo_multiband_mock_data_parametric.py`
  (`PIPELINE=parametric`): `source_lp[1]` -> `mass_parametric[1]` (ePL + free Sersic source per band, the
  no-subhalo baseline) -> `subhalo[2]_[parametric]` (+ truth-centred NFW, Sersic still free). Stages
  imported from the mock / mass-bias scripts. 4x4 over-sampling by default (`<bands>_os4`): at the mock's
  2x2 the true compact source misses the simulator's sampling by chi2 153 (base 10). Summary
  `detection_truth_centred_parametric/detection_summary.json` with 1/3 sigma intervals of lens, subhalo
  and sources; `--compare` shows slope / log10 M200 / centre [3 sigma]. Smoke-tested only. Journal:
  `2026-12-15-parametric-subhalo-pipeline.md`.

- **Mass-slope bias (2026-12-08).** The no_subhalo `mass_total[1]` slopes miss the truth 2.073: the base
  case joint fit gives 2.022 (2.015, 2.032), F444W 2.023, F150W 2.056; caustic-offset joint 1.838.
  Diagnostic pipeline `scripts/subhalo_multiband/subhalo_multiband_mass_bias_slam.py` (`PIPELINE=mass_bias`)
  imports the mock script's stages, runs them to `mass_total[1]` (no subhalo), and adds
  `mass_parametric[1]` (PowerLaw + parametric source refit right after `source_lp[1]`, a side branch). It writes
  `mass_bias/mass_bias_summary.json` (offsets from tracer.json truth) and has a `--compare` table. On
  already-fitted datasets it resumes and runs only `mass_parametric[1]`. That depends on the mock script's
  n_live values (committed 186adfa; n_live is in the Nautilus identifier). Smoke-tested only.
  **Over-sampling (2026-12-10):** light profiles are now 4x4 beyond 0.3" by default (`--sub_size`,
  mock = 2x2 on the arcs vs the simulator's 8x8). Pixelized stages keep `_adapt_from`'s 4 (S/N>3) / 2.
  The dataset is not in the search identifier, so `--sub_size` != 2 writes to `<bands>_os<N>`;
  `--sub_size=2` reproduces and resumes the mock fits (needed for the cheap noisy-base run).
  **Pixelization over-sampling (2026-12-10):** `--pix_sub_size` (default 8) sets the Delaunay stages'
  sub-size above source S/N 3 (mock 4; below S/N 3 stays 2), via the mock module's new
  `PIXELIZATION_SUB_SIZE` constant (refactor; mock behaviour unchanged). Non-default values add
  `_pix<N>` to the pixelized stages' folder only; source_lp/mass_parametric stay under the lp tag, so
  `_os4` and `_os4_pix8` runs share them. Defaults: `<bands>_os4` + `<bands>_os4_pix8`. Mock-identical:
  `--sub_size=2 --pix_sub_size=4`.
  **Sersic source (2026-12-11):** `mass_parametric[1]` now fits a free `al.lp_linear.Sersic` source per
  band (the simulated profile) instead of the MGE: centre Gaussian (sigma 0.1") on the `source_lp[1]` MGE
  centre, r_e U(0.01", 1.0"), n and ell_comps default. New model -> new identifier, so it does not resume
  the MGE-source fit; the rerun overwrites `mass_bias_summary.json`, but the MGE fit's own folder stays.

- Pipeline split (2026-11-11) into `scripts/subhalo_multiband/subhalo_multiband_real_data_slam.py`
  (SLaM, then the `subhalo[1]` 2 x 2 grid search and the `subhalo[2]` refine) and
  `subhalo_multiband_mock_data_slam.py` (same SLaM stages, then only `subhalo[2]`, its centre prior a
  Gaussian of width `--centre_sigma` 1.5" on `info.json` `subhalo_centre`). Both use
  `mass_total[1]` as the no-subhalo baseline. HPC: `PIPELINE=mock` (default) or `real`. Both are
  factor graphs per band set. Shared across bands: mass, shear, subhalo. Per band: full lens-light MGE
  (centre + ellipticity), source, and alignment (offset y/x + rotation, `--max_offset` 0.5",
  `--max_rotation` 10 deg, `--fixed_alignment`). Meant for any simulated multi-band dataset in the
  `wavebands/` layout, not only the JWST two-band one. Smoke-tested in `PYAUTO_TEST_MODE=2`; no real
  fits run yet.
- Image mesh switched to `HilbertSNR` (2026-11-27) in both pipelines, via
  `AdaptImages.from_result(result, image_mesh={"source": HilbertSNR(pixels, edge_pixels=30)}, mask)`,
  the new library default (PyAutoArray#718, PyAutoGalaxy#763; workspace SLaM scripts switched too).
  It weights mesh points by absolute S/N rather than relative to the peak, so there is no S/N cap or
  weight_power/weight_floor, and `AdaptSplit` adapts to the matching soft S/N map. Over-sampling
  (sub-size 4 above S/N 3) now thresholds `al.galaxy_snr_maps_from`. History: the old `Hilbert`
  set-up first capped only the `source_pix[2]` mesh, then (2026-11-25) both the mesh and `AdaptSplit`
  in both pixelized stages. Runs from different set-ups are not directly comparable.

## In flight

- Nothing running. Next to submit: `PIPELINE=mass_bias` on `jwst_pl_smooth_base_two_band_no_noise` (3 arms) and on
  `jwst_pl_smooth_base_two_band` with `DATASET_TYPES=no_subhalo` (adds mass_parametric to existing fits
  only with `EXTRA_ARGS="--sub_size=2 --pix_sub_size=4"`; the defaults refit the chain at 4x4 / 8x8).
  `hpc/sync.conf` is set (euclid_jump, /mnt/ral/c4072114/PyAuto/autolens_assistant).
  Submit from local: `hpc/sync push-submit gpu submit_subhalo_multiband.sh --export=ALL,DATASET=jwst_pl_sersic_two_band`
  (6 arms + dependent `--compare` job), then `hpc/sync pull` / `hpc/sync logs`.

## Open, carried forward

- Run the six arms ({subhalo_m10, no_subhalo} x {F150W, F444W, F150W+F444W}) on GPU, then `--compare`.
- Run the steep/smooth mass sweep (7 dataset types x 3 band sets) with `DATASET=jwst_pl_steep_smooth_two_band`.

## Traps — don't repeat

- GPU OOM (array 414500, joint arms, source_pix[1]): the dense mapping matrix (F150W ~270k sub-pixels x
  1,530 source pixels, 3.1 GiB/eval) x n_batch=20 = ~82 GiB. Fixed by `Imaging.apply_sparse_operator()`
  in `bands_from` (same log L to 6 decimals; full pipeline then ran in 6.9 GB). Since 2026-12-15 it is
  **opt-in** (`--sparse_operator`, user's choice) in all four pipelines; the default is dense again. At
  `--n_batch=10` dense joint pixelized stages need ~41 GiB (more with mass_bias's 8x8): on OOM pass
  `--sparse_operator` (via `EXTRA_ARGS` on HPC) or lower `--n_batch`.

- RAL venv history: the Python 3.9 venv broke only on PyAutoArray `delaunay_nn.py:52`
  (`int | None`, ab5cc66d, the sole 3.10+ construct in the 5 repos — checked with an AST scan and
  vermin). The first 3.12 rebuild used the login node's /usr/bin/python3.12, which GPU nodes lack
  (`No module named 'jax'`). A venv's interpreter must live under /mnt/ral: `hpc/setup_venv_ral.sh`
  now installs a uv standalone Python there. Backups: PyAuto_JAX_py39_backup, PyAuto_JAX_py312_backup.
- `PYAUTO_SMALL_DATASETS=1` gives NaN likelihoods for single-band F444W (16x16 at 0.6"/px cannot
  resolve the MGE's 0.006" Gaussians); smoke-test single-band arms at full resolution.
- `PYAUTO_FAST_PLOTS=1` silently skips saving figures.
- This laptop (7 GB WSL) cannot run the pixelized stages on full-resolution F150W (~43k pixels): OOM.
  Smoke tests used a 2.4" mask copy (since deleted) and resumes; real runs belong on the GPU nodes.
- Light-profile over-sampling 2x2 on the arcs (the mock pipeline's `bands_from`) is too coarse for a
  parametric source: chi2 153 for the compact F150W source, 10 for the base one, against the simulator's
  8x8. Use 4x4 (chi2 < 1) for parametric fits.
- `hpc/sync push` copies `scripts/` including `scripts/scratch/`: keep scratch small (test-mode output
  there was 280 MB before cleanup).
- The venv `activate` files (local and RAL) end the PYTHONPATH block with `:\`, which glues the next
  `export LD_LIBRARY_PATH=...` line onto it (PYTHONPATH gains a junk `export` entry). Works by accident.
- RAL worker nodes have tiny OS disks (/home and /tmp): caches/TMPDIR go to /mnt/ral/c4072114/.cache
  (done in `hpc/batch_gpu/subhalo_multiband_batch.sh`, and in the mgl repo's `mgl_batch.sh` / `submit_mgl`, commit 2792b1e).
- The env (rebuilt 2026-11-25): `source activate.sh`; `.venv` is a symlink to `~/venvs/PyAutoJAX312`
  (uv-managed Python 3.12.16 in `~/.local/share/uv/python`, JAX 0.12.1 CPU; WSL sees no GPU). The five
  checkouts (`../PyAutoNerves`, `../PyAutoFit`, `../PyAutoArray`, `../PyAutoGalaxy`, `../PyAutoLens`)
  are registered by `site-packages/pyauto_checkouts.pth`; do NOT export `PYTHONPATH`. Third-party deps
  = the five pyproject.toml `dependencies` + `optional` + `test` extras + `mcp`. The old
  `~/venvs/PyAutoJAX` (Python 3.11, JAX 0.4.38, too old for the checkouts' jax>=0.12) is kept as a
  fallback. Its `bin/activate` used to point `PYTHONPATH` at a dead `Documents/` path, so Python
  silently loaded stale pip copies (2026.4).
- Code gate false positive: `al.Grid2D.uniform(..., over_sample_size=1)` in the steep/smooth simulator
  is flagged with `PointSolver.for_grid`'s argument list; the real signature has `over_sample_size`.
- `al.convert.ell_comps_from` converts an array `angle` to radians **in place**
  (`PyAutoGalaxy:autogalaxy/convert.py:74`); `al.convert.axis_ratio_and_angle_from` returns arrays, so
  reusing its angle across calls silently rotates the profile. Pass a float. (Cost a wrong caustic scan.)
- For an elliptical lens the arc is not on the tangential critical curve: at q 0.7 the critical curve is
  at 1.62" along -x but the arc ridge is at 1.90". Place subhaloes on the arc's S/N ridge, not the curve.
- **FITS orientation (found 2026-12-16).** The editable PyAutoArray checkout (WIP north-up, 2e000492,
  2026-12-13) refuses FITS files without a WCS or its new `PYROWS = 'NATIVE'` card: every dataset written
  before that (all `jwst_*` sets, incl. compact_west) raises `OrientationException` on load; base_base
  (written 2026-12-16) loads. Fix options: re-simulate, or `fits: {default_orientation: native}` in
  config/general.yaml (old row order). Only the smoke dir `scripts/scratch/parametric_smoke/config` has it
  so far. Check the HPC install before submitting.
- `al.lp.Sersic` `effective_radius` is circularised (eccentric radius sqrt(q x^2 + y^2/q)): the total
  flux is the circular formula, with no factor of q. Including q mis-sets the flux by 1/q (2026-12-16).
- `aplt.plot_array(..., lines=critical_curve)` drew base_base's curve ~0.35" off towards the lower left,
  while the curve's numbers are centred to 0.001". Check overlays numerically before reading them.
- `af.SearchGridSearch` on a `FactorGraphModel` needs the per-cell graph rebuild in the script
  (`FactorGraphSearchGridSearch`); the workspace `simultaneous.py` grid search fits only one band.

## Journal index

- `2026-11-06-multiband-subhalo-pipeline.md` — pipeline written, sharing verified, upstream grid-search issues found.
- `2026-11-18-steep-smooth-two-band-simulator.md` — phenomenological steep (thin arc) vs smooth (thick arc) simulator + subhalo mass sweep.
- `2026-12-02-base-two-band-simulator.md` — base case: identical bands, source inside a 2.3x larger caustic (mass q 0.70).
- `2026-12-07-base-compact-two-band-simulator.md` — compact case: F150W n=4 r_e 0.04" source, ~2x the subhalo signal of the base band.
- `2026-12-07-base-offset-two-band-simulator.md` — offset case: F444W source mirrored out of the caustic, ~0.5x the subhalo signal at low mass.
- `2026-12-08-mass-slope-bias-diagnostic.md` — slope-bias table, noise-free base mock, mass_parametric pipeline.
- `2026-12-14-base-offset-south-two-band-simulator.md` — offset case with the subhalo at the midpoint of both bands' southern images.
- `2026-12-14-base-compact-west-two-band-simulator.md` — compact case with the subhalo on the west image (knot peak); image splitting at >= 10^10.5.
- `2026-12-15-parametric-subhalo-pipeline.md` — parametric (ePL + Sersic) truth-centred subhalo pipeline; 2x2 over-sampling error.
- `2026-12-16-base-base-simulator.md` — two-band (base_1/base_2, seeds only) HST-like base case, with and without lens light; noise and lens-light choices from SLACS/BELLS/ACS IHB.
- `2026-12-16-shared-stages-no-lens-light.md` — stages module refactor (identifiers unchanged) and the no-lens-light parametric pipeline; FITS orientation trap.
- `2026-12-16-base-variants.md` — base_offset (band-2 source outside the caustic), base_compact (band-2 source r_e 0.05") and base_peaked (band-2 n 2) simulators; per-band peak-S/N-50 flux; subhalo signal per band.
