"""
SLaM Mass-Slope Bias Diagnostic: Multi-Band Imaging, Mock Data, No Subhalo
==========================================================================

The `mass_total[1]` fits of the `no_subhalo` mocks sometimes recover a power-law slope that misses the
truth (2.073) by more than 3 sigma. This pipeline tests where that bias comes from. It runs the SLaM
stages of `subhalo_multiband_mock_data_slam.py` up to and including `mass_total[1]` (no subhalo
stage), plus one extra search, `mass_parametric[1]`, then compares every fitted mass parameter with the
simulation's truth.

The candidate causes and how this pipeline separates them:

- **Noise.** Run it on `jwst_pl_smooth_base_two_band_no_noise` (the base case's `no_subhalo` without
  noise, but with the same noise map). With noise-free data the posterior should be centred on the
  truth. A slope that is still biased rules noise out.
- **The Delaunay source.** `mass_parametric[1]` refits the mass as a `PowerLaw` straight after
  `source_lp[1]`, with a parametric `Sersic` source (the simulated source's own profile) instead of a
  pixelization. If its slope is unbiased and
  has honest errors where `mass_total[1]`'s is not, the pixelized source is to blame (biased, or with
  over-tight errors).
- **Over-sampling.** The mock script evaluates light profiles at 2 x 2 on the arcs and the pixelized
  source at 4 x 4 there, against the simulator's 8 x 8. This script uses 4 x 4 for light profiles
  (`--sub_size`) and 8 x 8 for the pixelized source on the arcs (`--pix_sub_size`) by default, see
  __Over-Sampling__. Comparing runs with different values tests it.
- **The PSF or pixel sampling.** If both searches are still biased on noise-free data with fine
  over-sampling, the PSF or pixel sampling is the remaining suspect.

__Contents__

**Shared Stages:** The SLaM stages are imported from the mock-data script, so they are identical.
**Over-Sampling:** 4 x 4 light profiles and 8 x 8 pixelized source on the arcs by default (mock: 2 x 2, 4 x 4).
**MASS PARAMETRIC PIPELINE:** `PowerLaw` + shear with a linear `Sersic` source per band.
**Truth:** The simulation's true lens mass and shear, read from `tracer.json`.
**Mass Bias Summary:** Median, 1 and 3 sigma intervals and the offset from the truth, per search.
**Run:** `source_lp[1]` -> `mass_parametric[1]`, then the normal chain to `mass_total[1]`.
**Compare:** Tabulates the summaries of every completed run of a dataset.
**Command Line:** Entry point.

__Shared Stages__

`source_lp`, `source_pix_1`, `source_pix_2`, `light_lp`, `mass_total` and `bands_from` are imported
from `subhalo_multiband_mock_data_slam.py`, not copied. The two scripts therefore cannot drift apart.
The output path is the same, `output/subhalo_multiband/<dataset>/<dataset_type>/<bands>/`, and so are
every search name and model, so this script resumes the mock script's completed stages and vice versa.
On a dataset already fitted with the mock pipeline (e.g. the noisy `jwst_pl_smooth_base_two_band`),
and with `--sub_size=2 --pix_sub_size=4` (see __Over-Sampling__), only `mass_parametric[1]` actually runs. That gives the
Delaunay test on the noisy data for the price of one search.

`mass_parametric[1]` is a side branch: no later stage uses its result. The chain to `mass_total[1]` is
exactly the normal pipeline, so its slope can be compared directly with the existing fits.

__Over-Sampling__

The mock script's `bands_from` over-samples the light profiles 4 x 4 within 0.3" of the lens centre and
2 x 2 beyond, so the arcs at ~1.9" are evaluated at sub-size 2. The simulator used 8 x 8 there. On
noise-free data a model evaluated more coarsely than the data were simulated cannot reach chi^2 = 0,
which could bias the slope by itself.

This script therefore re-applies the light-profile over-sampling with sub-size `--sub_size` beyond 0.3"
(default 4, so 4 x 4 everywhere; the core stays at least 4 x 4). It applies to the lens light in every
stage, to the MGE source in `source_lp[1]` and to the Sersic source in `mass_parametric[1]`.

The pixelized source stages use the mock script's adaptive map (`_adapt_from`): sub-size
`PIXELIZATION_SUB_SIZE` where the source S/N is above 3, i.e. on the arcs, and 2 x 2 elsewhere. The mock
script sets it to 4. This script sets it to `--pix_sub_size` (default 8, the simulator's sampling of the
arcs) by overriding the mock module's constant before the stages run. Pixels below S/N 3 carry little
source light and stay at 2 x 2.

*Output folders.* A search's identifier is built from the search, the model and `unique_tag` only, not
the dataset (`PyAutoFit:autofit/non_linear/paths/abstract.py`). A run with different over-sampling in the
same folder would therefore silently resume the old fits. Each setting that differs from the mock script
adds to `unique_tag`: `_os<sub_size>` when `--sub_size` is not 2, then `_pix<pix_sub_size>` when
`--pix_sub_size` is not 4 (defaults: `F150W_F444W_os4_pix8`). `source_lp[1]` and `mass_parametric[1]`
have no pixelization, so they are written under the light-profile tag alone (`F150W_F444W_os4`). Runs
that differ only in `--pix_sub_size` therefore share and resume those two searches. `--sub_size=2
--pix_sub_size=4` reproduces the mock script exactly and writes to (and resumes) its folders.

The simulated data are exempt from the real-data inspection gate.
"""

from autolens import jax_wrapper  # Sets JAX environment before other imports

import argparse
import json
from pathlib import Path
from typing import Sequence

import autofit as af
import autolens as al
from autonerves import conf

import subhalo_multiband_mock_data_slam as mock_pipeline
from subhalo_multiband_mock_data_slam import (
    Band,
    _dataset_model_list_from,
    _factor_child,
    _fit_factor_graph,
    _positions_list,
    bands_from,
    light_lp,
    mass_total,
    output_path_from,
    source_lp,
    source_pix_1,
    source_pix_2,
)


"""
__Over-Sampling Helper__

`bands_with_over_sampling` replaces each band's light-profile over-sampling with radial bins of
`[max(4, sub_size), sub_size, sub_size]` at 0.3" and 0.6" about the mask centre (the mock script's bins,
with sub-size `sub_size` beyond 0.3"). The `Band` keeps the new map as `over_sample_size`, because the
pixelized stages pass it on as `over_sample_size_lp` (`_adapt_from`). The sparse operator, which
`bands_from` sets only with `--sparse_operator` (off by default), survives `apply_over_sampling`, as the
mock script's __GPU Memory__ section notes. With 8 x 8 pixelized-source over-sampling the dense default
needs several times the mock script's GPU memory; pass `--sparse_operator` if a pixelized stage runs out.
"""

MOCK_SUB_SIZE = 2
DEFAULT_SUB_SIZE = 4

MOCK_PIX_SUB_SIZE = mock_pipeline.PIXELIZATION_SUB_SIZE
DEFAULT_PIX_SUB_SIZE = 8


def bands_with_over_sampling(bands: Sequence[Band], sub_size: int) -> list:
    if sub_size == MOCK_SUB_SIZE:
        return list(bands)

    updated = []

    for band in bands:
        over_sample_size = al.util.over_sample.over_sample_size_via_radial_bins_from(
            grid=band.dataset.grid,
            sub_size_list=[max(4, sub_size), sub_size, sub_size],
            radial_list=[0.3, 0.6],
            centre_list=[band.mask_centre],
        )

        updated.append(
            band._replace(
                dataset=band.dataset.apply_over_sampling(over_sample_size_lp=over_sample_size),
                over_sample_size=over_sample_size,
            )
        )

    return updated


def unique_tag_from(band_names: Sequence[str], sub_size: int, pix_sub_size: int = MOCK_PIX_SUB_SIZE) -> str:
    """
    The mock script's tag (the band set), plus `_os<sub_size>` and `_pix<pix_sub_size>` for each
    over-sampling that differs from it. Called without `pix_sub_size` it gives the light-profile tag
    used by the searches without a pixelization.
    """
    tag = "_".join(band_names)
    if sub_size != MOCK_SUB_SIZE:
        tag = f"{tag}_os{sub_size}"
    if pix_sub_size != MOCK_PIX_SUB_SIZE:
        tag = f"{tag}_pix{pix_sub_size}"
    return tag


"""
__MASS PARAMETRIC PIPELINE__

Straight after `source_lp[1]`, the shared lens mass becomes an elliptical `PowerLaw`, initialised from
the `source_lp[1]` `Isothermal` (`al.util.chaining.mass_from`, centre freed, as in `mass_total`). The
shared shear and each band's alignment carry their `source_lp[1]` posteriors. Each band's lens light is
fixed to its `source_lp[1]` MGE (as `mass_total[1]` fixes it to `light[1]`; the Gaussian amplitudes are
linear and are re-solved at every step).

Each band's source is a free `al.lp_linear.Sersic`, the profile the mocks were simulated with (n = 1,
r_e 0.10"), so on noise-free data the model can match the source exactly and any slope bias left is not
a source-model mismatch. `source_lp[1]` fitted an MGE, so there are no Sersic posteriors to pass on; the
priors are set here instead. The centre is a Gaussian (sigma 0.1") on that band's `source_lp[1]` MGE
source centre; the effective radius is uniform in 0.01"-1.0" (the default, 0-30", is far wider than any
source in these mocks); `ell_comps` and `sersic_index` (uniform 0.8-5) keep their defaults. The intensity
is linear and solved at every step, as the MGE amplitudes were. A parametric source must be free for the
slope to be constrained honestly.

The search's identifier includes the model, so this Sersic search writes to a new folder and does not
resume an earlier MGE-source `mass_parametric[1]`.

The search has the same budget as `mass_total[1]` and no `n_like_max`, because the whole point is to
compare posterior widths: a search stopped early would give the wrong ones. The position penalty is the
one `mass_total[1]` uses (threshold from `source_lp[1]`, x 2, between 0.2" and 0.8").

The analyses are returned with the result, as `mass_total` returns its own: the parametric subhalo
pipeline (`subhalo_multiband_mock_data_parametric.py`) refits its subhalo stage on exactly these objects.
"""


def mass_parametric(
    settings_search: af.SettingsSearch,
    bands: Sequence[Band],
    source_lp_result,
    positions: al.Grid2DIrregular,
    n_batch: int = 10,
):
    reference = source_lp_result[0]

    mass = al.util.chaining.mass_from(
        mass=af.Model(al.mp.PowerLaw),
        mass_result=reference.model.galaxies.lens.mass,
        unfix_mass_centre=True,
    )
    shear = reference.model.galaxies.lens.shear

    positions_likelihood = reference.positions_likelihood_from(
        factor=2.0, positions=positions, minimum_threshold=0.2, maximum_threshold=0.8
    )

    model_list, analysis_list = [], []

    for i, band in enumerate(bands):
        child = source_lp_result[i]

        mge_centre = child.instance.galaxies.source.bulge.profile_list[0].centre

        source_bulge = af.Model(al.lp_linear.Sersic)
        source_bulge.centre.centre_0 = af.GaussianPrior(mean=mge_centre[0], sigma=0.1)
        source_bulge.centre.centre_1 = af.GaussianPrior(mean=mge_centre[1], sigma=0.1)
        source_bulge.effective_radius = af.UniformPrior(lower_limit=0.01, upper_limit=1.0)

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
                    source=af.Model(
                        al.Galaxy,
                        redshift=child.instance.galaxies.source.redshift,
                        bulge=source_bulge,
                    ),
                ),
                dataset_model=child.model.dataset_model,
            )
        )

        analysis_list.append(
            al.AnalysisImaging(
                dataset=band.dataset,
                positions_likelihood_list=_positions_list(i, positions_likelihood),
            )
        )

    result = _fit_factor_graph(
        name="mass_parametric[1]",
        model_list=model_list,
        analysis_list=analysis_list,
        settings_search=settings_search,
        n_live=1000 + 50 * (len(bands) - 1),
        n_batch=n_batch,
    )

    return result, analysis_list


"""
__Truth__

The true lens mass and shear, from the reference band's `tracer.json` (the lens is the tracer's first
galaxy). Reading the tracer rather than hard-coding values keeps the summary right for any mock.
"""

MASS_PARAMETERS = {
    "einstein_radius": lambda mass, shear: mass.einstein_radius,
    "slope": lambda mass, shear: mass.slope,
    "ell_comps_0": lambda mass, shear: mass.ell_comps[0],
    "ell_comps_1": lambda mass, shear: mass.ell_comps[1],
    "centre_0": lambda mass, shear: mass.centre[0],
    "centre_1": lambda mass, shear: mass.centre[1],
    "gamma_1": lambda mass, shear: shear.gamma_1,
    "gamma_2": lambda mass, shear: shear.gamma_2,
}


def truth_from(band_path: Path) -> dict:
    tracer = al.from_json(file_path=band_path / "tracer.json")
    lens = tracer.galaxies[0]
    return {
        name: float(getter(lens.mass, lens.shear)) for name, getter in MASS_PARAMETERS.items()
    }


"""
__Mass Bias Summary__

For each search, each mass parameter's posterior median, its 1 and 3 sigma intervals, the truth, and the
offset `(median - truth) / sigma`, with sigma the 1 sigma half-width on the side facing the truth. `in_3_sigma` says
whether the truth lies inside the 3 sigma interval. The values come from the joint samples and are read
from the reference band's view of the model (the mass and shear are shared, so every band sees the same).

The summary is written to `mass_bias/mass_bias_summary.json` next to the searches' output.
"""


def _lens_of(instance):
    lens = _factor_child(instance, 0).galaxies.lens
    return lens.mass, lens.shear


def search_summary_from(result, truth: dict) -> dict:
    samples = result.samples

    median_mass, median_shear = _lens_of(samples.median_pdf())
    bounds = {
        sigma: (
            _lens_of(samples.values_at_lower_sigma(sigma=sigma)),
            _lens_of(samples.values_at_upper_sigma(sigma=sigma)),
        )
        for sigma in (1.0, 3.0)
    }

    summary = {}

    for name, getter in MASS_PARAMETERS.items():
        median = float(getter(median_mass, median_shear))
        lower_1, upper_1 = (float(getter(*lens)) for lens in bounds[1.0])
        lower_3, upper_3 = (float(getter(*lens)) for lens in bounds[3.0])
        true = truth[name]

        sigma_towards_truth = (upper_1 - median) if true > median else (median - lower_1)
        offset = (median - true) / sigma_towards_truth if sigma_towards_truth > 0 else float("nan")

        summary[name] = dict(
            median=median,
            sigma_1=[lower_1, upper_1],
            sigma_3=[lower_3, upper_3],
            truth=true,
            offset_sigma=offset,
            in_3_sigma=bool(lower_3 <= true <= upper_3),
        )

    summary["log_evidence"] = float(samples.log_evidence)
    summary["max_log_likelihood"] = float(samples.max_log_likelihood_sample.log_likelihood)

    return summary


def _print_summary(search_name: str, summary: dict):
    print(f"\n{search_name}  (ln Z = {summary['log_evidence']:.2f}, max ln L = {summary['max_log_likelihood']:.2f})")
    print(f"  {'parameter':<16} {'truth':>9} {'median':>9} {'1 sigma':>21} {'offset':>8} {'in 3 sig':>9}")
    for name in MASS_PARAMETERS:
        row = summary[name]
        interval = f"({row['sigma_1'][0]:.4f}, {row['sigma_1'][1]:.4f})"
        print(
            f"  {name:<16} {row['truth']:>9.4f} {row['median']:>9.4f} {interval:>21} "
            f"{row['offset_sigma']:>+8.2f} {str(row['in_3_sigma']):>9}"
        )


"""
__Run__

`source_lp[1]`, then `mass_parametric[1]`, then the normal chain `source_pix[1]` -> `source_pix[2]` ->
`light[1]` -> `mass_total[1]`, with the mock script's own stage functions and arguments. There is no
subhalo stage. `path_prefix` is the mock script's. `unique_tag` is too at the mock script's
over-sampling, so completed stages are resumed; otherwise it carries `_os<sub_size>` / `_pix<pix_sub_size>`.
`source_lp[1]` and `mass_parametric[1]` use `settings_search_lp`, without the `_pix` part (see
__Over-Sampling__).
"""


def run(
    dataset_name: str = "jwst_pl_smooth_base_two_band_no_noise",
    dataset_type: str = "no_subhalo",
    band_names: Sequence[str] = ("F150W", "F444W"),
    free_alignment: bool = True,
    max_offset: float = 0.5,
    max_rotation: float = 10.0,
    n_batch: int = 10,
    use_sparse_operator: bool = False,
    sub_size: int = DEFAULT_SUB_SIZE,
    pix_sub_size: int = DEFAULT_PIX_SUB_SIZE,
) -> dict:
    mock_pipeline.PIXELIZATION_SUB_SIZE = pix_sub_size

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

    positions = al.Grid2DIrregular(
        al.from_json(file_path=dataset_path / "wavebands" / band_names[0] / "positions.json")
    )

    truth = truth_from(dataset_path / "wavebands" / band_names[0])

    settings_search_lp = af.SettingsSearch(
        path_prefix=Path("subhalo_multiband") / dataset_name / dataset_type,
        unique_tag=unique_tag_from(band_names=band_names, sub_size=sub_size),
        info=None,
        session=None,
    )

    settings_search = af.SettingsSearch(
        path_prefix=Path("subhalo_multiband") / dataset_name / dataset_type,
        unique_tag=unique_tag_from(band_names=band_names, sub_size=sub_size, pix_sub_size=pix_sub_size),
        info=None,
        session=None,
    )

    source_lp_result = source_lp(
        settings_search=settings_search_lp,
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

    mass_parametric_result, _ = mass_parametric(
        settings_search=settings_search_lp,
        bands=bands,
        source_lp_result=source_lp_result,
        positions=positions,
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

    mass_total_result, _ = mass_total(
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

    summary = dict(
        dataset_name=dataset_name,
        dataset_type=dataset_type,
        bands=list(band_names),
        noise_added=reference_info.get("noise_added", True),
        light_profile_sub_size=sub_size,
        pixelization_sub_size=pix_sub_size,
        searches={
            "mass_parametric[1]": search_summary_from(mass_parametric_result, truth),
            "mass_total[1]": search_summary_from(mass_total_result, truth),
        },
    )

    output_path = output_path_from(settings_search) / "mass_bias"
    output_path.mkdir(parents=True, exist_ok=True)

    with open(output_path / "mass_bias_summary.json", "w") as f:
        json.dump(summary, f, indent=4)

    print(
        f"\n{dataset_name} / {dataset_type} / {'+'.join(band_names)} "
        f"(noise added: {summary['noise_added']}, light-profile sub-size beyond 0.3\": {sub_size}, "
        f"pixelization sub-size above S/N 3: {pix_sub_size})"
    )
    for search_name, search_summary in summary["searches"].items():
        _print_summary(search_name, search_summary)
    print(f"\nMass bias summary: {(output_path / 'mass_bias_summary.json').resolve()}")

    return summary


"""
__Compare__

Reads every `mass_bias_summary.json` under `output/subhalo_multiband/<dataset_name>/` and prints one row
per (dataset type, band set, over-sampling `os` / `pix`, search) with the slope and Einstein radius, their offsets from the truth in
sigma, and whether the truth is inside 3 sigma.
"""


def compare(dataset_name: str = "jwst_pl_smooth_base_two_band_no_noise"):
    root = Path(conf.instance.output_path) / "subhalo_multiband" / dataset_name

    rows = []
    for path in sorted(root.glob("*/*/mass_bias/mass_bias_summary.json")):
        with open(path) as f:
            rows.append(json.load(f))

    if not rows:
        print(f"No mass bias summaries under {root.resolve()}")
        return

    header = (
        f"{'dataset_type':<13} {'bands':<13} {'os':>3} {'pix':>3} {'search':<19} {'slope':>8} {'off':>6} {'3sig':>5} "
        f"{'R_E':>8} {'off':>6} {'3sig':>5}"
    )
    print(header)
    print("-" * len(header))

    for row in sorted(
        rows,
        key=lambda r: (
            r["dataset_type"],
            len(r["bands"]),
            r["bands"],
            r.get("light_profile_sub_size", MOCK_SUB_SIZE),
            r.get("pixelization_sub_size", MOCK_PIX_SUB_SIZE),
        ),
    ):
        sub_size = row.get("light_profile_sub_size", MOCK_SUB_SIZE)
        pix_sub_size = row.get("pixelization_sub_size", MOCK_PIX_SUB_SIZE)
        for search_name, search in row["searches"].items():
            slope, einstein_radius = search["slope"], search["einstein_radius"]
            print(
                f"{row['dataset_type']:<13} {'+'.join(row['bands']):<13} {sub_size:>3} {pix_sub_size:>3} {search_name:<19} "
                f"{slope['median']:>8.4f} {slope['offset_sigma']:>+6.2f} {'yes' if slope['in_3_sigma'] else 'NO':>5} "
                f"{einstein_radius['median']:>8.4f} {einstein_radius['offset_sigma']:>+6.2f} "
                f"{'yes' if einstein_radius['in_3_sigma'] else 'NO':>5}"
            )


"""
__Command Line__

    --dataset        dataset name (default jwst_pl_smooth_base_two_band_no_noise)
    --dataset_type   default no_subhalo
    --bands          comma-separated band list; the first is the astrometric reference
    --fixed_alignment fix every band's offset and rotation to the reference frame instead of fitting them
    --max_offset     half-width of the uniform grid-offset prior, arcsec (default 0.5)
    --max_rotation   half-width of the uniform grid-rotation prior, degrees (default 10.0)
    --sparse_operator  use the sparse (w-tilde) inversion, far less GPU memory (default: dense mapping matrix)
    --n_batch        points per compiled likelihood batch (default 10)
    --sub_size       light-profile over-sampling beyond 0.3" (default 4; 2 reproduces and resumes the
                     mock script, any other value writes to <bands>_os<sub_size>)
    --pix_sub_size   pixelized-source over-sampling above source S/N 3 (default 8; 4 is the mock
                     script's, any other value adds _pix<pix_sub_size> to the pixelized stages' folder)
    --compare        print the table of completed runs and exit

`--centre_sigma`, which the HPC compare/EXTRA_ARGS paths may pass for the mock pipeline, is accepted and
ignored, since there is no subhalo stage.
"""

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Multi-band SLaM mass-slope bias diagnostic (mock data, no subhalo)")
    parser.add_argument("--dataset", default="jwst_pl_smooth_base_two_band_no_noise")
    parser.add_argument("--dataset_type", default="no_subhalo")
    parser.add_argument("--bands", default="F150W,F444W")
    parser.add_argument("--fixed_alignment", action="store_true")
    parser.add_argument("--max_offset", type=float, default=0.5)
    parser.add_argument("--max_rotation", type=float, default=10.0)
    parser.add_argument("--sparse_operator", action="store_true")
    parser.add_argument("--centre_sigma", type=float, default=None)
    parser.add_argument("--n_batch", type=int, default=10)
    parser.add_argument("--sub_size", type=int, default=DEFAULT_SUB_SIZE)
    parser.add_argument("--pix_sub_size", type=int, default=DEFAULT_PIX_SUB_SIZE)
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
            n_batch=args.n_batch,
            sub_size=args.sub_size,
            pix_sub_size=args.pix_sub_size,
        )
