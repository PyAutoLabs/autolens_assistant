"""
SLaM + Subhalo Detection: Multi-Band (Simultaneous) Imaging
===========================================================

Fits a galaxy-scale strong lens observed in one or more imaging wavebands *simultaneously* with a
Source, Light and Mass (SLaM) pipeline, then runs the SUBHALO PIPELINE of Nightingale et al. 2024
(arXiv:2209.10566) — a grid search of non-linear searches over the subhalo's image-plane position and
a refined subhalo fit — and reports the Bayesian evidence gained by adding a dark matter subhalo,
relative to the smooth `mass_total[1]` fit, which serves as the no-subhalo baseline.

It is built to answer one question on the simulated JWST two-band lens
(`scripts/simulators/jwst_pl_sersic_two_band.py`): *does fitting F150W and F444W jointly give a larger
subhalo log-evidence increase than either band alone?* The same script runs every arm of that
experiment; only `--bands` and `--dataset_type` change.

The stage structure follows the multi-galaxy-lens SLaM pipeline of `autolens_assistant_mgl`
(`scripts/mgl/mgl_slam_pipeline.py`: Delaunay mesh with zeroed edge points, `AdaptSplit`
regularization, S/N-adaptive pixelization over-sampling) reduced to a single lens galaxy. As in the
workspace SLaM scripts, the image mesh is `HilbertSNR`, built with `AdaptImages.from_result`, so the
mesh and the regularization adapt to the source's absolute S/N. The multi-dataset machinery follows
`autolens_workspace:scripts/multi_dataset/features/slam/simultaneous.py`.

`subhalo_multiband_mock_data_slam.py` is its mock-data variant: the same SLaM stages (sharing their
output, so either script resumes the other's), but no grid search. It centres the subhalo prior on
the simulation's true subhalo instead.

__Contents__

**The Experiment:** The six runs that measure whether multi-band data raises the detection evidence.
**Literature:** The papers this pipeline builds on and how they shaped it.
**Evidence Bookkeeping:** Which evidences are compared, and why the comparison is fair.
**Shared Stages:** The SLaM and subhalo stages, imported from `subhalo_multiband_stages.py`.
**Detection Summary:** Evidence and likelihood increases, written to JSON and plotted.
**Run:** Executes every stage in order for one dataset type and one band set.
**Compare:** Tabulates the detection summaries of every completed run.
**Command Line:** Entry point.

__The Experiment__

The dataset folder holds two matched simulations that share each band's noise realisation:
`subhalo_m10` (an `NFWMCRLudlowSph` subhalo with M_200 = 1e10 Msun at (y, x) = (-0.10", -1.90"), on
the fold arc) and `no_subhalo` (the same subhalo with a negligible mass of 1e-8 Msun). Run:

    python scripts/subhalo_multiband/subhalo_multiband_real_data_slam.py --dataset_type=subhalo_m10 --bands=F150W
    python scripts/subhalo_multiband/subhalo_multiband_real_data_slam.py --dataset_type=subhalo_m10 --bands=F444W
    python scripts/subhalo_multiband/subhalo_multiband_real_data_slam.py --dataset_type=subhalo_m10 --bands=F150W,F444W
    (and the same three with --dataset_type=no_subhalo)

then `--compare` to tabulate them. The detection statistic is `Delta ln Z = ln Z(subhalo) -
ln Z(no subhalo)` *within* each run. Absolute evidences of different band sets are never compared:
they are evidences of different data. The `no_subhalo` runs are the false-positive control: a
`Delta ln Z` there measures how much evidence source / lens-light / mass-model mismatch alone produces,
and sets the threshold a `subhalo_m10` detection has to clear.

A useful expectation: if the bands constrained the subhalo independently, the joint `Delta ln Z` would
be about the sum of the single-band values plus the subhalo's Occam penalty, because the joint fit pays
for the subhalo's three parameters once rather than once per band. A joint gain well below that sum
means the bands carry redundant information about the perturbation. A gain above it means the extra
band breaks a source–subhalo degeneracy that a single band cannot.

__Literature__

- *Nightingale et al. 2024, MNRAS 527, 10480 (arXiv:2209.10566).* The SLaM + SUBHALO PIPELINE used
  here, applied to HST imaging of 54 lenses: `NFWMCRLudlowSph` subhaloes at the lens redshift, a 5 x 5
  grid of searches over a 6" x 6" region, a log-uniform M_200 prior on [1e6, 1e11] Msun, and evidence
  thresholds for candidates. It also shows that detections depend on the smooth-mass parametrization
  (four power-law false positives vanished with a stellar + dark decomposition), which is why the
  `no_subhalo` control is part of the experiment.
- *Qu et al. 2026 (arXiv:2601.15585).* Multi-band (g, r, i, z) lens modelling with one mass model
  shared by all bands and independent light per band, giving tighter mass constraints than single-band
  fits. That is the sharing scheme used here.
- *Young, Keeton & Baker 2022, ApJ 929, 23 (doi:10.3847/1538-4357/ac59af).* Couples the source
  regularization across spectral channels instead of treating each channel independently. PyAutoLens
  regularizes each band's pixelized source independently, so this pipeline does not use that
  cross-band source prior. It is the natural extension if independent per-band sources leave too much
  freedom to absorb the subhalo signal.

__Evidence Bookkeeping__

For `Delta ln Z` to measure the subhalo and nothing else, the no-subhalo baseline and the two
SUBHALO PIPELINE searches fit the same masked, over-sampled datasets, adapt images, fixed lens light,
fixed source pixelizations, regularization and position penalty — they share `mass_total[1]`'s
analysis objects — with the same priors on every non-subhalo parameter:
`result.model` returns a search's own priors (`PyAutoFit:autofit/non_linear/result.py`), so the
subhalo stages inherit exactly the lens mass, shear and alignment priors of `mass_total[1]`. Only the
subhalo differs, so `mass_total[1]` itself is the no-subhalo baseline and is not refitted. Neither it nor
the subhalo searches is capped with `n_like_max`, because a search stopped before convergence returns
a biased evidence.

Two increases are reported. Both depend on the subhalo-centre prior, because the centre's Occam
factor enters `Delta ln Z` directly: for a centre localized to a width sigma_L much smaller than the
prior, it is about ln(sigma_L^2 x prior density at the subhalo x 2 pi), so a prior that is denser at
the subhalo gives a larger `Delta ln Z` from the same data.

- `delta_log_evidence_grid`: the best grid cell versus `mass_total[1]`. Its centre prior is uniform
  over one cell and is not centred using the data. It is not, however, the most conservative number.
  With the default 2 x 2 grid a 3" x 3" cell has a density of 1/9 arcsec^-2, against 1/36 arcsec^-2
  for a uniform prior over the whole 6" x 6" region, so the cell is worth about ln 4 = 1.4 more. Taking
  the best of N cells is also a look-elsewhere selection. The evidence of a uniform prior over the
  whole region is the mean over cells, ln Z_region = ln[(1/N) sum_cells Z_cell], which is about
  ln Z_best - ln N when one cell dominates. Subtract ln N (1.4 for 2 x 2) for the position-blind
  number.
- `delta_log_evidence_refine`: `subhalo[2]` versus `mass_total[1]`. Its centre prior is a Gaussian
  of width half a cell (1.5" for 2 x 2) placed on the best cell's maximum-likelihood centre. Its
  density at the subhalo, 1/(2 pi 1.5^2) = 1/14 arcsec^-2, is below a cell's, so it is typically
  about 0.5 below the grid value. But its prior is centred using the same data it is then fitted to,
  which favours the subhalo model. It is the number usually quoted, and should be read alongside
  the grid value and the grid value minus ln N.

Evidence thresholds calibrated on one prior setup (e.g. the 5 x 5 grid of Nightingale et al. 2024)
carry over to another only after accounting for these prior-density differences.

__Shared Stages__

`source_lp`, `source_pix_1`, `source_pix_2`, `light_lp`, `mass_total`, `subhalo_grid_search`,
`subhalo_refine`, `bands_from`, the factor-graph grid-search classes and the helpers live in
`subhalo_multiband_stages.py`, shared with the mock-data, mass-bias and parametric scripts; its
docstring also explains which components are shared between bands, how the bands are aligned, and the
`__GPU Memory__` trade-off of the sparse operator. The subhalo grid spans (-3", 3") in y and x as in
Nightingale et al. 2024, with 2 x 2 cells by default rather than their 5 x 5, to cut the cost.
"""

from autolens import jax_wrapper  # Sets JAX environment before other imports

import argparse
import json
from pathlib import Path
from typing import Sequence

import numpy as np

import autofit as af
import autolens as al
import autolens.plot as aplt
from autonerves import conf

from subhalo_multiband_stages import (
    Band,
    FactorGraphSubhaloGridSearchResult,
    _dataset_model_list_from,
    _factor_child,
    bands_from,
    best_cell_from,
    light_lp,
    mass_total,
    output_path_from,
    source_lp,
    source_pix_1,
    source_pix_2,
    subhalo_grid_search,
    subhalo_refine,
)


"""
__Detection Summary__

The evidences are read from each search's top-level `CombinedResult`, i.e. the joint evidence over all
bands. The no-subhalo evidence is that of `mass_total[1]`. The grid's evidence-increase map is computed
relative to it
(`SubhaloGridSearchResult.figure_of_merit_array`) and plotted with `aplt.plot_array`; per band, the
no-subhalo and refined fits are compared with `aplt.subplot_detection_fits`, and the evidence and
subhalo-mass maps are overlaid on the band's data with `aplt.subplot_detection_imaging`
(`PyAutoLens:autolens/lens/plot/subhalo_plots.py`).

The log likelihood increase must be positive (the subhalo model nests the smooth one); a negative
value means one of the searches did not converge.

The summary is written as `detection_summary.json` next to the searches' output, where `--compare`
finds it. The true subhalo, from the dataset's `info.json`, is recorded for reference.
"""

def detection_summary_from(
    bands: Sequence[Band],
    dataset_type: str,
    result_no_subhalo,
    grid_search_result,
    result_refine,
    truth: dict,
    output_path: Path,
) -> dict:
    log_evidence_no_subhalo = float(result_no_subhalo.samples.log_evidence)
    log_evidence_refine = float(result_refine.samples.log_evidence)

    grid = FactorGraphSubhaloGridSearchResult(result=grid_search_result)
    best_cell = best_cell_from(grid_search_result)

    log_evidence_array = grid.figure_of_merit_array(
        use_log_evidences=True, relative_to_value=log_evidence_no_subhalo
    )

    subhalo_refine = _factor_child(result_refine.instance, 0).galaxies.subhalo.mass

    summary = dict(
        dataset_type=dataset_type,
        bands=[band.name for band in bands],
        log_evidence_no_subhalo=log_evidence_no_subhalo,
        log_evidence_refine=log_evidence_refine,
        delta_log_evidence_grid=best_cell["log_evidence"] - log_evidence_no_subhalo,
        delta_log_evidence_refine=log_evidence_refine - log_evidence_no_subhalo,
        delta_log_likelihood_refine=float(
            result_refine.samples.max_log_likelihood_sample.log_likelihood
            - result_no_subhalo.samples.max_log_likelihood_sample.log_likelihood
        ),
        grid_delta_log_evidence=np.asarray(log_evidence_array.native).tolist(),
        best_cell=best_cell,
        subhalo_refine_max_likelihood=dict(
            centre=[float(c) for c in subhalo_refine.centre],
            mass_at_200=float(subhalo_refine.mass_at_200),
        ),
        truth=truth,
    )

    output_path.mkdir(parents=True, exist_ok=True)

    with open(output_path / "detection_summary.json", "w") as f:
        json.dump(summary, f, indent=4)

    aplt.plot_array(
        array=log_evidence_array,
        title=f"Delta ln Z ({'+'.join(summary['bands'])}, {dataset_type})",
        output_path=output_path,
        output_filename="delta_log_evidence_grid",
        output_format="png",
    )

    for i, band in enumerate(bands):
        fit_no_subhalo = result_no_subhalo[i].max_log_likelihood_fit
        fit_with_subhalo = result_refine[i].max_log_likelihood_fit

        band_path = output_path / band.name

        aplt.subplot_detection_fits(
            fit_imaging_no_subhalo=fit_no_subhalo,
            fit_imaging_with_subhalo=fit_with_subhalo,
            output_path=band_path,
            output_format="png",
        )

        aplt.subplot_detection_imaging(
            result=grid,
            fit_imaging_with_subhalo=fit_with_subhalo,
            relative_to_value=log_evidence_no_subhalo,
            remove_zeros=True,
            output_path=band_path,
            output_format="png",
        )

    print(json.dumps({k: v for k, v in summary.items() if k != "grid_delta_log_evidence"}, indent=4))
    print(f"Detection summary and plots: {output_path.resolve()}")

    return summary


"""
__Run__

Executes every stage for one dataset type and one band set. `path_prefix` is
`subhalo_multiband/<dataset_name>/<dataset_type>` and `unique_tag` the band set (e.g. `F150W_F444W`),
so each arm of the experiment writes to its own folder of `output/` and resumes independently.

The multiple-image positions are read from the reference band's `positions.json`; they must be in the
reference band's frame, because the position penalty is attached to that band only. The two-band
simulator solves them from the *true* tracer, so for `subhalo_m10` they already include the subhalo's
small image-position shift. The penalty threshold is
set from the smooth model's own spread (x 2, at least 0.2"), so it removes unphysical mass models but
is inactive for every model compared in the SUBHALO PIPELINE.
"""

def run(
    dataset_name: str = "jwst_pl_sersic_two_band",
    dataset_type: str = "subhalo_m10",
    band_names: Sequence[str] = ("F150W", "F444W"),
    free_alignment: bool = True,
    max_offset: float = 0.5,
    max_rotation: float = 10.0,
    grid_dimension_arcsec: float = 3.0,
    number_of_steps: int = 2,
    n_batch: int = 20,
    use_sparse_operator: bool = False,
) -> dict:
    dataset_path = Path("dataset") / "imaging" / dataset_name / dataset_type

    bands, info_list = bands_from(
        dataset_path=dataset_path,
        band_names=band_names,
        use_sparse_operator=use_sparse_operator,
    )

    reference_info = info_list[0]
    mask_radius = reference_info["mask_radius"]
    redshift_lens = reference_info["redshift_lens"]
    redshift_source = reference_info["redshift_source"]

    positions = al.Grid2DIrregular(
        al.from_json(file_path=dataset_path / "wavebands" / band_names[0] / "positions.json")
    )

    settings_search = af.SettingsSearch(
        path_prefix=Path("subhalo_multiband") / dataset_name / dataset_type,
        unique_tag="_".join(band_names),
        info=None,
        session=None,
    )

    source_lp_result = source_lp(
        settings_search=settings_search,
        bands=bands,
        dataset_model_list=_dataset_model_list_from(
            n_bands=len(bands),
            free_alignment=free_alignment,
            max_offset=max_offset,
            max_rotation=max_rotation,
        ),
        positions=positions,
        mask_radius=mask_radius,
        redshift_lens=redshift_lens,
        redshift_source=redshift_source,
        n_batch=n_batch,
    )

    source_pix_result_1, _, _ = source_pix_1(
        settings_search=settings_search,
        bands=bands,
        source_lp_result=source_lp_result,
        positions=positions,
        n_batch=n_batch,
    )

    source_pix_result_2, dataset_list, adapt_images_list = source_pix_2(
        settings_search=settings_search,
        bands=bands,
        source_lp_result=source_lp_result,
        source_pix_result_1=source_pix_result_1,
        n_batch=n_batch,
    )

    light_result = light_lp(
        settings_search=settings_search,
        bands=bands,
        dataset_list=dataset_list,
        adapt_images_list=adapt_images_list,
        source_lp_result=source_lp_result,
        source_pix_result_1=source_pix_result_1,
        source_pix_result_2=source_pix_result_2,
        mask_radius=mask_radius,
        n_batch=n_batch,
    )

    mass_result, analysis_list = mass_total(
        settings_search=settings_search,
        bands=bands,
        dataset_list=dataset_list,
        adapt_images_list=adapt_images_list,
        source_lp_result=source_lp_result,
        source_pix_result_1=source_pix_result_1,
        source_pix_result_2=source_pix_result_2,
        light_result=light_result,
        positions=positions,
        n_batch=n_batch,
    )

    grid_search_result = subhalo_grid_search(
        settings_search=settings_search,
        analysis_list=analysis_list,
        mass_result=mass_result,
        n_bands=len(bands),
        redshift_lens=redshift_lens,
        redshift_source=redshift_source,
        grid_dimension_arcsec=grid_dimension_arcsec,
        number_of_steps=number_of_steps,
        n_batch=n_batch,
    )

    result_refine = subhalo_refine(
        settings_search=settings_search,
        analysis_list=analysis_list,
        mass_result=mass_result,
        grid_search_result=grid_search_result,
        n_bands=len(bands),
        redshift_lens=redshift_lens,
        redshift_source=redshift_source,
        grid_dimension_arcsec=grid_dimension_arcsec,
        number_of_steps=number_of_steps,
        n_batch=n_batch,
    )

    return detection_summary_from(
        bands=bands,
        dataset_type=dataset_type,
        result_no_subhalo=mass_result,
        grid_search_result=grid_search_result,
        result_refine=result_refine,
        truth=dict(
            centre=reference_info.get("subhalo_centre"),
            mass_at_200=reference_info.get("subhalo_mass_at_200"),
        ),
        output_path=output_path_from(settings_search) / "detection",
    )


"""
__Compare__

Reads every `detection_summary.json` under `output/subhalo_multiband/<dataset_name>/` and prints one
row per (dataset type, band set): the grid and refined evidence increases, the likelihood increase and
the recovered subhalo. Reading the `subhalo_m10` rows against the `no_subhalo` rows of the same band
set separates the subhalo's evidence from model-mismatch evidence.
"""

def compare(dataset_name: str = "jwst_pl_sersic_two_band"):
    root = Path(conf.instance.output_path) / "subhalo_multiband" / dataset_name

    rows = []
    for path in sorted(root.glob("*/*/detection/detection_summary.json")):
        with open(path) as f:
            rows.append(json.load(f))

    if not rows:
        print(f"No detection summaries under {root.resolve()}")
        return

    header = (
        f"{'dataset_type':<13} {'bands':<13} {'dlnZ_grid':>10} {'dlnZ_refine':>11} "
        f"{'dlnL':>10} {'M200_fit':>9} {'centre_fit':>16}"
    )
    print(header)
    print("-" * len(header))

    for row in sorted(rows, key=lambda r: (r["dataset_type"], len(r["bands"]), r["bands"])):
        fit = row["subhalo_refine_max_likelihood"]
        centre = f"({fit['centre'][0]:.2f}, {fit['centre'][1]:.2f})"
        print(
            f"{row['dataset_type']:<13} {'+'.join(row['bands']):<13} "
            f"{row['delta_log_evidence_grid']:>10.2f} {row['delta_log_evidence_refine']:>11.2f} "
            f"{row['delta_log_likelihood_refine']:>10.2f} {fit['mass_at_200']:>9.2e} {centre:>16}"
        )


"""
__Command Line__

    --dataset_type   subhalo_m10 (default) or no_subhalo
    --bands          comma-separated band list; the first is the astrometric reference
    --fixed_alignment fix every band's offset and rotation to the reference frame instead of fitting them
    --max_offset     half-width of the uniform grid-offset prior, arcsec (default 0.5)
    --max_rotation   half-width of the uniform grid-rotation prior, degrees (default 10.0)
    --sparse_operator  use the sparse (w-tilde) inversion, far less GPU memory (default: dense mapping matrix)
    --n_batch        points per compiled likelihood batch (default 10; lower it to save GPU memory)
    --grid_steps     subhalo grid cells per dimension (default 2)
    --grid_dimension half-width of the subhalo grid in arcsec (default 3.0)
    --compare        print the table of completed runs and exit
"""

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Multi-band SLaM + subhalo detection")
    parser.add_argument("--dataset", default="jwst_pl_sersic_two_band")
    parser.add_argument("--dataset_type", default="subhalo_m10")
    parser.add_argument("--bands", default="F150W,F444W")
    parser.add_argument("--fixed_alignment", action="store_true")
    parser.add_argument("--max_offset", type=float, default=0.5)
    parser.add_argument("--max_rotation", type=float, default=10.0)
    parser.add_argument("--sparse_operator", action="store_true")
    parser.add_argument("--grid_steps", type=int, default=2)
    parser.add_argument("--grid_dimension", type=float, default=3.0)
    parser.add_argument("--n_batch", type=int, default=10)
    parser.add_argument("--compare", action="store_true")
    args = parser.parse_args()

    if args.compare:
        compare(dataset_name=args.dataset)
    else:
        run(
            dataset_name=args.dataset,
            dataset_type=args.dataset_type,
            band_names=[band.strip() for band in args.bands.split(",")],
            free_alignment=not args.fixed_alignment,
            max_offset=args.max_offset,
            max_rotation=args.max_rotation,
            use_sparse_operator=args.sparse_operator,
            grid_dimension_arcsec=args.grid_dimension,
            number_of_steps=args.grid_steps,
            n_batch=args.n_batch,
        )
