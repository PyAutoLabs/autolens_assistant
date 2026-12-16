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

1. `source_lp[1]`: the SLaM scripts' first search (lens MGE light + `Isothermal` + shear, a per-band
   MGE source).
2. `mass_parametric[1]`: the mass-bias script's side branch. The shared lens mass becomes an
   elliptical `PowerLaw` (ePL) and each band's source a free linear `Sersic`. It is the **no-subhalo
   baseline**.
3. `subhalo_parametric` (search `subhalo[2]_[parametric]`): `mass_parametric[1]`'s model plus the truth-centred NFW subhalo of the
   mock script's `subhalo[2]`. The Sersic sources stay free.

It writes `detection_truth_centred_parametric/detection_summary.json`. It holds the evidence and
likelihood increases as before, plus, for both searches, the median, 1 and 3 sigma intervals, truth and
offset of every important parameter: the lens mass (slope, Einstein radius, ellipticity, centre), the
shear, the subhalo (log10 M_200, centre) and each band's source (effective radius, Sersic index, centre).

__Contents__

**Shared Stages:** What is imported from `subhalo_multiband_stages.py`, and why.
**Over-Sampling:** 4 x 4 light-profile over-sampling on the arcs by default, and why it matters here.
**Evidence Bookkeeping:** Why `mass_parametric[1]` is a fair no-subhalo baseline.
**Run:** `source_lp[1]` -> `mass_parametric[1]` -> `subhalo[2]_[parametric]`.
**Compare:** Tabulates the detection summaries of every completed run.
**Command Line:** Entry point.

__Shared Stages__

`source_lp`, `mass_parametric`, `subhalo_parametric`, `bands_from`, the over-sampling helpers, the
truth and interval helpers and the detection summary (`parametric_detection_summary_from`) come from
`subhalo_multiband_stages.py`, shared with the SLaM and mass-bias scripts. Importing rather than copying
keeps the stages identical; the subhalo stage, its models and its summary are documented there. Every search name, model and output folder therefore matches. Where the mass-bias script has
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
from pathlib import Path
from typing import Sequence

import autofit as af
import autolens as al

from subhalo_multiband_stages import (
    DEFAULT_SUB_SIZE,
    SUBHALO_CENTRE_SIGMA,
    _dataset_model_list_from,
    bands_from,
    bands_with_over_sampling,
    compare_parametric,
    mass_parametric,
    output_path_from,
    parametric_detection_summary_from,
    source_lp,
    subhalo_parametric,
    truth_all_from,
    unique_tag_from,
)


DETECTION_FOLDER = "detection_truth_centred_parametric"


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

    result_subhalo = subhalo_parametric(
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

    return parametric_detection_summary_from(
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

Prints the table of every `detection_truth_centred_parametric/detection_summary.json` under
`output/subhalo_multiband/<dataset_name>/` (`compare_parametric`, documented in
`subhalo_multiband_stages.py`): per (dataset type, band set, over-sampling), the evidence and likelihood
increases and the subhalo search's slope, log10 M_200 and centre with their 3 sigma intervals.
"""

def compare(dataset_name: str = "jwst_pl_smooth_base_two_band"):
    compare_parametric(dataset_name=dataset_name, detection_folder=DETECTION_FOLDER)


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
