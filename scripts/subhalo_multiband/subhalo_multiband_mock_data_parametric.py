"""
Parametric Subhalo Detection: Multi-Band (Simultaneous) Imaging, Mock Data
==========================================================================

The parametric-source counterpart of `subhalo_multiband_mock_data_slam.py`. It measures the same thing:
the Bayesian evidence a dark matter subhalo at its simulated position gains over a smooth lens model.
It fits every band's source with a parametric `Sersic` instead of a Delaunay pixelization, so the
pixelized-source machinery cannot leak small errors into the result. Those errors include mesh
discretization, regularization, adapt images, S/N-dependent over-sampling and the source being fixed
between stages. The phenomenological mocks were simulated with Sersic sources, so the parametric source
is the true model family:

- base, offset and their variants: `Sersic` n = 1 in both bands, an exact match;
- compact: F150W is a `SersicCore` n = 4 with a 0.01" core. The core is ~1/6 of a pixel, well below the
  PSF (0.145" FWHM), so a `Sersic` matches it to within the noise.

Three searches:

1. `source_lp[1]`: unchanged, imported from the mock script (lens MGE light + `Isothermal` + shear, a
   per-band MGE source).
2. `mass_parametric[1]`: unchanged, imported from the mass-bias script. The shared lens mass becomes an
   elliptical `PowerLaw` (ePL) and each band's source a free linear `Sersic`. It is the **no-subhalo
   baseline**.
3. `subhalo[2]_[parametric]`: `mass_parametric[1]`'s model plus the truth-centred NFW subhalo of the
   mock script's `subhalo[2]`. The Sersic sources stay free.

It writes `detection_truth_centred_parametric/detection_summary.json`. It holds the evidence and
likelihood increases as before, plus, for both searches, the median, 1 and 3 sigma intervals, truth and
offset of every important parameter: the lens mass (slope, Einstein radius, ellipticity, centre), the
shear, the subhalo (log10 M_200, centre) and each band's source (effective radius, Sersic index, centre).

__Contents__

**Shared Stages:** What is imported from the mock and mass-bias scripts, and why.
**Over-Sampling:** 4 x 4 light-profile over-sampling on the arcs by default, and why it matters here.
**Evidence Bookkeeping:** Why `mass_parametric[1]` is a fair no-subhalo baseline.
**SUBHALO PIPELINE 2:** The truth-centred subhalo added to `mass_parametric[1]`, Sersic sources free.
**Truth:** The simulation's true lens, subhalo and sources, from `tracer.json` and `info.json`.
**Parameter Intervals:** Median, 1 and 3 sigma intervals, truth and offset, per parameter and search.
**Detection Summary:** Evidence and likelihood increases plus the intervals, written to JSON and plotted.
**Run:** `source_lp[1]` -> `mass_parametric[1]` -> `subhalo[2]_[parametric]`.
**Compare:** Tabulates the detection summaries of every completed run.
**Command Line:** Entry point.

__Shared Stages__

`source_lp`, `bands_from`, the factor-graph helpers and `_subhalo_model_from` come from
`subhalo_multiband_mock_data_slam.py`. `mass_parametric`, the over-sampling helpers and the lens-mass
truth come from `subhalo_multiband_mass_bias_slam.py`. Importing rather than copying keeps the stages
identical. Every search name, model and output folder therefore matches. Where the mass-bias script has
already fitted `source_lp[1]` and `mass_parametric[1]` on a dataset (same `--sub_size`), this script
resumes them and runs only the subhalo search.

The output path is `output/subhalo_multiband/<dataset>/<dataset_type>/<bands>[_os<sub_size>]/`, the mock
script's layout.

__Over-Sampling__

The mock script over-samples light profiles 4 x 4 within 0.3" of the lens centre and 2 x 2 beyond, so the
arcs at ~1.9" are evaluated at sub-size 2. The simulator used 8 x 8 there. A parametric source is
evaluated on exactly that grid, so the sampling error goes straight into the residuals. For the *true*
model of the `no_subhalo` F150W data, the convolved image at fit sampling differs from the simulator's by
sum (D / sigma)^2 (`scripts/scratch/parametric/over_sampling.py`):

| sub-size core / arcs | base source (n = 1) | compact source (n = 4) | lens light |
|----------------------|---------------------|------------------------|------------|
| 4 / 2 (mock script)  | 10.1                | 153                    | 0.04       |
| 4 / 4 (default here) | 0.35                | 0.73                   | 0.04       |
| 8 / 8                | 0.00                | 0.00                   | 0.00       |

At 2 x 2 the compact source's sampling error alone exceeds its noise-free subhalo signal at 10^8.5-10^9
Msun (33-312). At 4 x 4 it is below 1 in both cases. `--sub_size` (default 4) sets the sub-size beyond
0.3" (`bands_with_over_sampling`, from the mass-bias script). A value other than 2 adds `_os<sub_size>`
to the output folder, because the dataset is not part of a search's identifier. `--sub_size=2` writes to
(and resumes) the mock script's `source_lp[1]`.

__Evidence Bookkeeping__

`mass_parametric[1]` and `subhalo[2]_[parametric]` fit the same masked, over-sampled datasets with the
same position penalty: the subhalo search reuses the analysis objects `mass_parametric` built. The lens
light is fixed to each band's `source_lp[1]` MGE in both (its Gaussian amplitudes are linear and
re-solved). Every other parameter has the same prior in both, because `result.model` returns a search's
own priors (`mapper_via_defaults_from`, `PyAutoFit:autofit/non_linear/result.py`). That covers the ePL
mass, shear, band alignment and each band's Sersic source. The models therefore differ only by the
subhalo, and `mass_parametric[1]` itself is the no-subhalo baseline.

Unlike the pixelized pipeline, the source cannot be held fixed in the subhalo search. A pixelized source
with a fixed mesh and regularization is still re-solved linearly at every step. A parametric source
fixed to the no-subhalo best fit could not adjust to the subhalo at all, and that would bias
`Delta ln Z`. The Sersic parameters are therefore free in both searches.

The centre prior is the mock script's: a Gaussian of width `--centre_sigma` (default 1.5") on the true
centre. Its Occam factor and what it means for the comparisons is explained in the mock script's
__Evidence Bookkeeping__.

The simulated data are exempt from the real-data inspection gate.
"""

from autolens import jax_wrapper  # Sets JAX environment before other imports

import argparse
import json
import math
from pathlib import Path
from typing import Sequence, Tuple

import autofit as af
import autolens as al
import autolens.plot as aplt
from autonerves import conf

from subhalo_multiband_mock_data_slam import (
    N_LIVE_SUBHALO,
    SUBHALO_CENTRE_SIGMA,
    Band,
    _dataset_model_list_from,
    _factor_child,
    _fit_factor_graph,
    _subhalo_model_from,
    bands_from,
    output_path_from,
    source_lp,
)
from subhalo_multiband_mass_bias_slam import (
    DEFAULT_SUB_SIZE,
    MASS_PARAMETERS,
    bands_with_over_sampling,
    mass_parametric,
    truth_from,
    unique_tag_from,
)


DETECTION_FOLDER = "detection_truth_centred_parametric"


"""
__SUBHALO PIPELINE 2__

The subhalo with its centre free under a Gaussian prior on the simulation's true centre (`info.json`
`subhalo_centre`, in the reference band's frame) of width `centre_sigma`, and the full log-uniform M_200
prior on [1e6, 1e11] Msun (`_subhalo_model_from`). It is the mock script's subhalo, added to
`mass_parametric[1]`'s model:

- the shared ePL mass and shear: the reference band's `mass_parametric[1]` model, built once and placed
  in every band, so they stay shared;
- each band's lens light: fixed to its `source_lp[1]` MGE, as in `mass_parametric[1]`;
- each band's Sersic source and alignment: that band's `mass_parametric[1]` model, so they keep their
  priors and stay free.

Its budget is `mass_parametric[1]`'s (1000 live points + 50 per extra band). Nautilus' evidence error
then matches in the two searches. There is no `n_like_max`, because a search stopped before convergence
returns a biased evidence. Its name differs from the mock script's `subhalo[2]_[single_plane_refine]`,
so the two never share a folder, even at `--sub_size=2`.

The `no_subhalo` simulation records the same centre (its subhalo merely has a negligible mass), so its
control fit tests the same position.
"""


def _parametric_subhalo_models_from(mass_parametric_result, n_bands: int, subhalo) -> list:
    reference = mass_parametric_result[0]

    mass = reference.model.galaxies.lens.mass
    shear = reference.model.galaxies.lens.shear

    model_list = []

    for i in range(n_bands):
        child = mass_parametric_result[i]

        model_list.append(
            af.Collection(
                galaxies=af.Collection(
                    lens=af.Model(
                        al.Galaxy,
                        redshift=child.instance.galaxies.lens.redshift,
                        bulge=child.instance.galaxies.lens.bulge,
                        disk=None,
                        mass=mass,
                        shear=shear,
                    ),
                    source=child.model.galaxies.source,
                    subhalo=subhalo,
                ),
                dataset_model=child.model.dataset_model,
            )
        )

    return model_list


def subhalo_truth_centred(
    settings_search: af.SettingsSearch,
    analysis_list: Sequence[al.AnalysisImaging],
    mass_parametric_result,
    n_bands: int,
    redshift_lens: float,
    redshift_source: float,
    centre: Tuple[float, float],
    centre_sigma: float = SUBHALO_CENTRE_SIGMA,
    n_batch: int = 10,
):
    subhalo = _subhalo_model_from(redshift_lens=redshift_lens, redshift_source=redshift_source)

    subhalo.mass.centre_0 = af.GaussianPrior(mean=centre[0], sigma=centre_sigma)
    subhalo.mass.centre_1 = af.GaussianPrior(mean=centre[1], sigma=centre_sigma)

    return _fit_factor_graph(
        name="subhalo[2]_[parametric]",
        model_list=_parametric_subhalo_models_from(mass_parametric_result, n_bands, subhalo=subhalo),
        analysis_list=analysis_list,
        settings_search=settings_search,
        n_live=N_LIVE_SUBHALO + 50 * (n_bands - 1),
        n_batch=n_batch,
    )


"""
__Truth__

The true values, keyed like the parameters in __Parameter Intervals__:

- `lens.<name>`: the lens mass and shear, from the reference band's `tracer.json` (`truth_from`, the
  mass-bias script's `MASS_PARAMETERS`);
- `subhalo.log10_mass_at_200`, `subhalo.centre_0/1`: from the reference band's `info.json`. In a
  `no_subhalo` mock the recorded mass is a 1e-8 Msun placeholder, below the 1e6 Msun prior, so its
  `in_3_sigma` is always false and means nothing;
- `source_<band>.<name>`: each band's source light profile, from that band's `tracer.json` (the source
  is the tracer's second galaxy, its light profile the `bulge`).
"""

SOURCE_PARAMETERS = {
    "effective_radius": lambda bulge: bulge.effective_radius,
    "sersic_index": lambda bulge: bulge.sersic_index,
    "centre_0": lambda bulge: bulge.centre[0],
    "centre_1": lambda bulge: bulge.centre[1],
}


def truth_all_from(dataset_path: Path, bands: Sequence[Band], reference_info: dict) -> dict:
    truth = {
        f"lens.{name}": value
        for name, value in truth_from(dataset_path / "wavebands" / bands[0].name).items()
    }

    truth["subhalo.log10_mass_at_200"] = math.log10(reference_info["subhalo_mass_at_200"])
    truth["subhalo.centre_0"] = float(reference_info["subhalo_centre"][0])
    truth["subhalo.centre_1"] = float(reference_info["subhalo_centre"][1])

    for band in bands:
        tracer = al.from_json(file_path=dataset_path / "wavebands" / band.name / "tracer.json")
        bulge = tracer.galaxies[1].bulge
        for name, getter in SOURCE_PARAMETERS.items():
            truth[f"source_{band.name}.{name}"] = float(getter(bulge))

    return truth


"""
__Parameter Intervals__

`parameter_getters_from` maps each parameter key to a function that reads it from a model instance of
the joint fit. The lens mass, shear and subhalo are shared, so they are read from the reference band's
view; each source from its own band's view.

`parameter_intervals_from` evaluates them on the posterior median and the 1 and 3 sigma bounds
(`samples.values_at_lower_sigma` / `values_at_upper_sigma`, per-parameter marginal quantiles), as the
mass-bias script does. For each parameter it gives the median, `sigma_1` and `sigma_3` intervals, the
truth, `offset_sigma = (median - truth) / sigma` with sigma the 1 sigma half-width on the side facing
the truth, and `in_3_sigma`. The subhalo mass is reported as log10 M_200. A monotonic function maps
quantiles to quantiles, so the log of each bound is the bound of the log.
"""


def parameter_getters_from(bands: Sequence[Band], with_subhalo: bool) -> dict:
    getters = {}

    for name, getter in MASS_PARAMETERS.items():
        getters[f"lens.{name}"] = lambda instance, getter=getter: getter(
            _factor_child(instance, 0).galaxies.lens.mass,
            _factor_child(instance, 0).galaxies.lens.shear,
        )

    if with_subhalo:
        getters["subhalo.log10_mass_at_200"] = lambda instance: math.log10(
            _factor_child(instance, 0).galaxies.subhalo.mass.mass_at_200
        )
        getters["subhalo.centre_0"] = lambda instance: _factor_child(
            instance, 0
        ).galaxies.subhalo.mass.centre[0]
        getters["subhalo.centre_1"] = lambda instance: _factor_child(
            instance, 0
        ).galaxies.subhalo.mass.centre[1]

    for i, band in enumerate(bands):
        for name, getter in SOURCE_PARAMETERS.items():
            getters[f"source_{band.name}.{name}"] = lambda instance, i=i, getter=getter: getter(
                _factor_child(instance, i).galaxies.source.bulge
            )

    return getters


def parameter_intervals_from(result, getters: dict, truth: dict) -> dict:
    samples = result.samples

    median = samples.median_pdf()
    bounds = {
        sigma: (
            samples.values_at_lower_sigma(sigma=sigma),
            samples.values_at_upper_sigma(sigma=sigma),
        )
        for sigma in (1.0, 3.0)
    }

    intervals = {}

    for key, getter in getters.items():
        value = float(getter(median))
        lower_1, upper_1 = (float(getter(instance)) for instance in bounds[1.0])
        lower_3, upper_3 = (float(getter(instance)) for instance in bounds[3.0])
        true = truth.get(key)

        row = dict(median=value, sigma_1=[lower_1, upper_1], sigma_3=[lower_3, upper_3], truth=true)

        if true is not None:
            sigma_towards_truth = (upper_1 - value) if true > value else (value - lower_1)
            row["offset_sigma"] = (
                (value - true) / sigma_towards_truth if sigma_towards_truth > 0 else float("nan")
            )
            row["in_3_sigma"] = bool(lower_3 <= true <= upper_3)

        intervals[key] = row

    return intervals


def _print_intervals(search_name: str, intervals: dict):
    print(f"\n{search_name}")
    print(
        f"  {'parameter':<28} {'truth':>9} {'median':>9} {'3 sigma interval':>23} {'offset':>8} {'in 3 sig':>9}"
    )
    for key, row in intervals.items():
        interval = f"({row['sigma_3'][0]:.4f}, {row['sigma_3'][1]:.4f})"
        truth = f"{row['truth']:.4f}" if row["truth"] is not None else "-"
        offset = f"{row['offset_sigma']:+.2f}" if "offset_sigma" in row else "-"
        in_3_sigma = str(row["in_3_sigma"]) if "in_3_sigma" in row else "-"
        print(
            f"  {key:<28} {truth:>9} {row['median']:>9.4f} {interval:>23} {offset:>8} {in_3_sigma:>9}"
        )


"""
__Detection Summary__

The evidences are the joint ones over all bands, read from each search's top-level `CombinedResult`. The
no-subhalo evidence is `mass_parametric[1]`'s. The summary keeps every field of the mock script's
(`delta_log_evidence`, `delta_log_likelihood`, the centre prior, the maximum-likelihood subhalo and its
truth). It adds `parameters`, the intervals of every parameter for both searches (__Parameter
Intervals__), and the over-sampling used. Per band, the two fits are compared with
`aplt.subplot_detection_fits` (`PyAutoLens:autolens/lens/plot/subhalo_plots.py`).

The log likelihood increase must be positive (the subhalo model nests the smooth one). A negative value
means one of the searches did not converge.

It is written to `detection_truth_centred_parametric/detection_summary.json` next to the searches'
output. The folder name differs from the mock script's `detection_truth_centred`, so the two never
overwrite each other and each script's `--compare` reads only its own summaries.
"""


def detection_summary_from(
    dataset_name: str,
    dataset_type: str,
    bands: Sequence[Band],
    sub_size: int,
    result_no_subhalo,
    result_subhalo,
    centre_prior: dict,
    truth: dict,
    reference_info: dict,
    output_path: Path,
) -> dict:
    log_evidence_no_subhalo = float(result_no_subhalo.samples.log_evidence)
    log_evidence_subhalo = float(result_subhalo.samples.log_evidence)

    subhalo_fit = _factor_child(result_subhalo.instance, 0).galaxies.subhalo.mass

    summary = dict(
        dataset_name=dataset_name,
        dataset_type=dataset_type,
        bands=[band.name for band in bands],
        pipeline="parametric",
        light_profile_sub_size=sub_size,
        log_evidence_no_subhalo=log_evidence_no_subhalo,
        log_evidence_subhalo=log_evidence_subhalo,
        delta_log_evidence=log_evidence_subhalo - log_evidence_no_subhalo,
        delta_log_likelihood=float(
            result_subhalo.samples.max_log_likelihood_sample.log_likelihood
            - result_no_subhalo.samples.max_log_likelihood_sample.log_likelihood
        ),
        centre_prior=centre_prior,
        subhalo_max_likelihood=dict(
            centre=[float(c) for c in subhalo_fit.centre],
            mass_at_200=float(subhalo_fit.mass_at_200),
        ),
        truth=dict(
            centre=reference_info.get("subhalo_centre"),
            mass_at_200=reference_info.get("subhalo_mass_at_200"),
        ),
        parameters={
            "mass_parametric[1]": parameter_intervals_from(
                result_no_subhalo, parameter_getters_from(bands, with_subhalo=False), truth
            ),
            "subhalo[2]_[parametric]": parameter_intervals_from(
                result_subhalo, parameter_getters_from(bands, with_subhalo=True), truth
            ),
        },
    )

    output_path.mkdir(parents=True, exist_ok=True)

    with open(output_path / "detection_summary.json", "w") as f:
        json.dump(summary, f, indent=4)

    for i, band in enumerate(bands):
        aplt.subplot_detection_fits(
            fit_imaging_no_subhalo=result_no_subhalo[i].max_log_likelihood_fit,
            fit_imaging_with_subhalo=result_subhalo[i].max_log_likelihood_fit,
            output_path=output_path / band.name,
            output_format="png",
        )

    print(
        f"\n{dataset_name} / {dataset_type} / {'+'.join(summary['bands'])} "
        f"(light-profile sub-size beyond 0.3\": {sub_size})"
    )
    print(
        f"Delta ln Z = {summary['delta_log_evidence']:.2f}, "
        f"Delta ln L = {summary['delta_log_likelihood']:.2f}"
    )
    for search_name, intervals in summary["parameters"].items():
        _print_intervals(search_name, intervals)
    print(f"\nDetection summary and plots: {output_path.resolve()}")

    return summary


"""
__Run__

`source_lp[1]` -> `mass_parametric[1]` -> `subhalo[2]_[parametric]`, for one dataset type and one band
set. `path_prefix` is the mock script's, `subhalo_multiband/<dataset_name>/<dataset_type>`. `unique_tag`
is the band set, plus `_os<sub_size>` when `--sub_size` is not 2 (see __Over-Sampling__).

The multiple-image positions are read from the reference band's `positions.json` and feed the position
penalty of all three searches, which is attached to the reference band only (`_positions_list`). Where a
massive subhalo sits on an image, the simulator's positions include the images it splits off. The
penalty threshold is set from `source_lp[1]`'s spread (x 2, at least 0.2"), so it is inactive for every
model compared here.
"""


def run(
    dataset_name: str = "jwst_pl_smooth_base_two_band",
    dataset_type: str = "subhalo_m10.0",
    band_names: Sequence[str] = ("F150W", "F444W"),
    free_alignment: bool = True,
    max_offset: float = 0.5,
    max_rotation: float = 10.0,
    centre_sigma: float = SUBHALO_CENTRE_SIGMA,
    n_batch: int = 10,
    use_sparse_operator: bool = False,
    sub_size: int = DEFAULT_SUB_SIZE,
) -> dict:
    dataset_path = Path("dataset") / "imaging" / dataset_name / dataset_type

    bands, info_list = bands_from(
        dataset_path=dataset_path,
        band_names=band_names,
        use_sparse_operator=use_sparse_operator,
    )

    bands = bands_with_over_sampling(bands=bands, sub_size=sub_size)

    reference_info = info_list[0]
    mask_radius = reference_info["mask_radius"]
    redshift_lens = reference_info["redshift_lens"]
    redshift_source = reference_info["redshift_source"]

    if reference_info.get("subhalo_centre") is None:
        raise ValueError(
            f"{dataset_path / 'wavebands' / band_names[0] / 'info.json'} has no subhalo_centre: the "
            "parametric mock pipeline centres the subhalo prior on the simulated subhalo."
        )

    subhalo_centre = tuple(float(c) for c in reference_info["subhalo_centre"])

    positions = al.Grid2DIrregular(
        al.from_json(file_path=dataset_path / "wavebands" / band_names[0] / "positions.json")
    )

    truth = truth_all_from(dataset_path=dataset_path, bands=bands, reference_info=reference_info)

    settings_search = af.SettingsSearch(
        path_prefix=Path("subhalo_multiband") / dataset_name / dataset_type,
        unique_tag=unique_tag_from(band_names=band_names, sub_size=sub_size),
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

    mass_parametric_result, analysis_list = mass_parametric(
        settings_search=settings_search,
        bands=bands,
        source_lp_result=source_lp_result,
        positions=positions,
        n_batch=n_batch,
    )

    result_subhalo = subhalo_truth_centred(
        settings_search=settings_search,
        analysis_list=analysis_list,
        mass_parametric_result=mass_parametric_result,
        n_bands=len(bands),
        redshift_lens=redshift_lens,
        redshift_source=redshift_source,
        centre=subhalo_centre,
        centre_sigma=centre_sigma,
        n_batch=n_batch,
    )

    return detection_summary_from(
        dataset_name=dataset_name,
        dataset_type=dataset_type,
        bands=bands,
        sub_size=sub_size,
        result_no_subhalo=mass_parametric_result,
        result_subhalo=result_subhalo,
        centre_prior=dict(mean=list(subhalo_centre), sigma=centre_sigma),
        truth=truth,
        reference_info=reference_info,
        output_path=output_path_from(settings_search) / DETECTION_FOLDER,
    )


"""
__Compare__

Reads every `detection_truth_centred_parametric/detection_summary.json` under
`output/subhalo_multiband/<dataset_name>/` and prints one row per (dataset type, band set, over-sampling):
the evidence and likelihood increases, then the subhalo search's slope, log10 M_200 and subhalo centre,
each as median [3 sigma interval]. A `*` marks a truth outside its 3 sigma interval. The `no_subhalo`
mass column carries no star, since its truth is a placeholder below the prior.
"""


def _interval_cell(row: dict, precision: int, star: bool = True) -> str:
    cell = f"{row['median']:.{precision}f} [{row['sigma_3'][0]:.{precision}f}, {row['sigma_3'][1]:.{precision}f}]"
    if star and row.get("in_3_sigma") is False:
        cell += "*"
    return cell


def compare(dataset_name: str = "jwst_pl_smooth_base_two_band"):
    root = Path(conf.instance.output_path) / "subhalo_multiband" / dataset_name

    rows = []
    for path in sorted(root.glob(f"*/*/{DETECTION_FOLDER}/detection_summary.json")):
        with open(path) as f:
            rows.append(json.load(f))

    if not rows:
        print(f"No parametric detection summaries under {root.resolve()}")
        return

    header = (
        f"{'dataset_type':<14} {'bands':<12} {'os':>2} {'dlnZ':>8} {'dlnL':>8} "
        f"{'slope [3 sigma]':<27} {'log10 M200 [3 sigma]':<23} {'centre_0 [3 sigma]':<25} {'centre_1 [3 sigma]':<25}"
    )
    print(header)
    print("-" * len(header))

    for row in sorted(
        rows,
        key=lambda r: (r["dataset_type"], len(r["bands"]), r["bands"], r["light_profile_sub_size"]),
    ):
        parameters = row["parameters"]["subhalo[2]_[parametric]"]
        is_control = row["dataset_type"] == "no_subhalo"
        print(
            f"{row['dataset_type']:<14} {'+'.join(row['bands']):<12} {row['light_profile_sub_size']:>2} "
            f"{row['delta_log_evidence']:>8.2f} {row['delta_log_likelihood']:>8.2f} "
            f"{_interval_cell(parameters['lens.slope'], 3):<27} "
            f"{_interval_cell(parameters['subhalo.log10_mass_at_200'], 2, star=not is_control):<23} "
            f"{_interval_cell(parameters['subhalo.centre_0'], 2):<25} "
            f"{_interval_cell(parameters['subhalo.centre_1'], 2):<25}"
        )


"""
__Command Line__

    --dataset        dataset name (default jwst_pl_smooth_base_two_band)
    --dataset_type   e.g. subhalo_m10.0 (default) or no_subhalo
    --bands          comma-separated band list; the first is the astrometric reference
    --fixed_alignment fix every band's offset and rotation to the reference frame instead of fitting them
    --max_offset     half-width of the uniform grid-offset prior, arcsec (default 0.5)
    --max_rotation   half-width of the uniform grid-rotation prior, degrees (default 10.0)
    --sparse_operator  accepted for symmetry with the mock script (default off); no stage here has a
                     pixelization, so it changes nothing
    --n_batch        points per compiled likelihood batch (default 10)
    --centre_sigma   width of the Gaussian subhalo-centre prior about the true centre, arcsec (default 1.5)
    --sub_size       light-profile over-sampling beyond 0.3" (default 4; 2 is the mock script's and
                     resumes its source_lp[1], any other value writes to <bands>_os<sub_size>)
    --compare        print the table of completed runs and exit
"""

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Multi-band parametric (Sersic source, ePL mass) truth-centred subhalo fit (mock data)"
    )
    parser.add_argument("--dataset", default="jwst_pl_smooth_base_two_band")
    parser.add_argument("--dataset_type", default="subhalo_m10.0")
    parser.add_argument("--bands", default="F150W,F444W")
    parser.add_argument("--fixed_alignment", action="store_true")
    parser.add_argument("--max_offset", type=float, default=0.5)
    parser.add_argument("--max_rotation", type=float, default=10.0)
    parser.add_argument("--sparse_operator", action="store_true")
    parser.add_argument("--centre_sigma", type=float, default=SUBHALO_CENTRE_SIGMA)
    parser.add_argument("--n_batch", type=int, default=10)
    parser.add_argument("--sub_size", type=int, default=DEFAULT_SUB_SIZE)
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
            centre_sigma=args.centre_sigma,
            n_batch=args.n_batch,
            use_sparse_operator=args.sparse_operator,
            sub_size=args.sub_size,
        )
