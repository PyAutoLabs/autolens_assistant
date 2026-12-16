"""
Parametric Subhalo Detection Without Lens Light: Multi-Band (Simultaneous) Imaging, Mock Data
=============================================================================================

The parametric subhalo pipeline (`subhalo_multiband_mock_data_parametric.py`) on lens-light-subtracted
data. Each band's `data_subtracted.fits` is the noisy observation minus the true PSF-convolved lens light
(written by `scripts/simulators/base_base.py`), so the model needs no lens light at all. That removes
both the lens-light model and the `source_lp[1]` search that fitted it, and with them every way a
lens-light error could leak into the mass, the source or the subhalo.

Two searches:

1. `mass_parametric_no_lens_light` (search `mass_parametric[1]`): the shared ePL mass and shear and a
   free linear `Sersic` source per band, with broad priors, as the first search. It is the **no-subhalo
   baseline**.
2. `subhalo_parametric` (search `subhalo[2]_[parametric]`): the same model plus the truth-centred NFW
   subhalo. The Sersic sources stay free.

It writes `detection_truth_centred_parametric_no_lens_light/detection_summary.json`, with the evidence and
likelihood increases and, for both searches, the median, 1 and 3 sigma intervals, truth and offset of
the lens mass (slope, Einstein radius, ellipticity, centre), shear, subhalo (log10 M_200, centre) and each
band's source (effective radius, Sersic index, centre).

__Contents__

**Shared Stages:** What is imported from `subhalo_multiband_stages.py`.
**Data And Noise:** `data_subtracted.fits` and the noise map it keeps.
**Priors:** Broad priors, because there is no earlier search to chain from.
**Over-Sampling:** 4 x 4 light-profile over-sampling everywhere by default.
**Output Folder:** `<dataset>/no_lens_light/<dataset_type>/<bands>/`, and why the dataset type stays.
**Evidence Bookkeeping:** Why `mass_parametric[1]` is a fair no-subhalo baseline here.
**Run:** `mass_parametric[1]` -> `subhalo[2]_[parametric]`.
**Compare:** Tabulates the detection summaries of every completed run.
**Command Line:** Entry point.

__Shared Stages__

Both stages, `bands_from`, the over-sampling helpers, the truth and interval helpers and the detection
summary come from `subhalo_multiband_stages.py`, the module every multi-band script shares. The stages'
models, priors and budgets are documented there (__MASS PARAMETRIC PIPELINE (NO LENS LIGHT)__ and
__SUBHALO PIPELINE 2 (PARAMETRIC)__); this script only wires them together.

__Data And Noise__

`bands_from(..., data_file="data_subtracted.fits")` loads each band's lens-subtracted data with the
dataset's `noise_map.fits`, `psf.fits` and `info.json`. The noise map is the observation's, simulated
with the lens light present, so it still carries the lens light's Poisson noise, as a lens-subtracted
real image would. Subtracting the *true* lens light is the ideal case: a real subtraction leaves
residuals that this pipeline does not model.

__Priors__

There is no `source_lp[1]`, so no posterior to chain from: the priors are broad (the user's choice,
2026-12-16). Einstein radius uniform on 0 to the mask radius; ePL centre, ellipticity, slope (uniform
1.5-3.0) and shear at PyAutoLens' defaults; each source centre a Gaussian (sigma 0.3") on its band's
mask centre and r_e uniform 0.01"-1.0". The recovered slope therefore says how well the data alone
constrain it, without help from an earlier fit. Broad priors cost the sampler more likelihood
evaluations than chained ones.

__Over-Sampling__

As in the parametric script, `--sub_size` (default 4) sets the light-profile sub-size beyond 0.3"
(`bands_with_over_sampling`); the core stays at least 4 x 4. At 4 x 4 the true model's sampling error is
below sum (D/sigma)^2 = 1 for the n = 1 base source (`scripts/scratch/parametric/over_sampling.py`).

__Output Folder__

The output folder is `output/subhalo_multiband/<dataset>/no_lens_light/<dataset_type>/<bands>/` (the
user's layout, 2026-12-16), e.g. `base_base/no_lens_light/subhalo_m10.0/base_1_base_2/`. The
`no_lens_light` level keeps this pipeline's searches and summaries apart from the other scripts', which
write to `<dataset>/<dataset_type>/...`.

The dataset type stays in the path on purpose. A search's identifier is built from its name, model and
`unique_tag`, not from the dataset (`PyAutoFit:autofit/non_linear/paths/abstract.py`), and the models of
`no_subhalo` and every `subhalo_m*` are identical (the centre prior is the same true centre). Without the
dataset type they would share a folder and silently resume each other's fits.

For the same reason a `--sub_size` other than the default 4 adds `_os<sub_size>` to the band folder
(e.g. `base_1_base_2_os8`); at the default the folder is the band set alone.

__Evidence Bookkeeping__

`mass_parametric[1]` and `subhalo[2]_[parametric]` fit the same masked, over-sampled datasets with the
same position penalty: the subhalo search reuses the analysis objects `mass_parametric_no_lens_light`
built. Every non-subhalo parameter has the same prior in both, because `result.model` returns a search's
own priors (`PyAutoFit:autofit/non_linear/result.py`). That covers the ePL mass, shear, band alignment
and each band's Sersic source. The models differ only by the subhalo, so `mass_parametric[1]` is the
no-subhalo baseline. The sources stay free in the subhalo search, for the reason given in the
parametric script's __Evidence Bookkeeping__. The centre prior is a Gaussian of width `--centre_sigma`
(default 1.5") on the true centre, as in the other mock pipelines.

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
    mass_parametric_no_lens_light,
    output_path_from,
    parametric_detection_summary_from,
    subhalo_parametric,
    truth_all_from,
)


DATA_FILE = "data_subtracted.fits"
DETECTION_FOLDER = "detection_truth_centred_parametric_no_lens_light"
PIPELINE = "parametric_no_lens_light"
OUTPUT_SUBFOLDER = "no_lens_light"


def band_folder_from(band_names: Sequence[str], sub_size: int) -> str:
    """
    The band set (e.g. `base_1_base_2`), plus `_os<sub_size>` only when `sub_size` is not the default.
    """
    folder = "_".join(band_names)
    if sub_size != DEFAULT_SUB_SIZE:
        folder = f"{folder}_os{sub_size}"
    return folder


"""
__Run__

`mass_parametric[1]` -> `subhalo[2]_[parametric]`, for one dataset type and one band set. `path_prefix`
is `subhalo_multiband/<dataset_name>/no_lens_light/<dataset_type>` and `unique_tag` the band set
(`band_folder_from`; see __Output Folder__).

The multiple-image positions are read from the reference band's `positions.json` and feed the position
penalty of both searches (threshold 0.3"), attached to the reference band only (`_positions_list`).
"""


def run(
    dataset_name: str = "base_base",
    dataset_type: str = "subhalo_m10.0",
    band_names: Sequence[str] = ("base_1", "base_2"),
    free_alignment: bool = True,
    max_offset: float = 0.5,
    max_rotation: float = 10.0,
    centre_sigma: float = SUBHALO_CENTRE_SIGMA,
    n_batch: int = 10,
    use_sparse_operator: bool = False,
    sub_size: int = DEFAULT_SUB_SIZE,
) -> dict:
    dataset_path = Path("dataset") / "imaging" / dataset_name / dataset_type

    for name in band_names:
        if not (dataset_path / "wavebands" / name / DATA_FILE).exists():
            raise FileNotFoundError(
                f"{dataset_path / 'wavebands' / name / DATA_FILE} does not exist: this pipeline fits "
                "lens-light-subtracted data, written by simulators such as scripts/simulators/base_base.py."
            )

    bands, info_list = bands_from(
        dataset_path=dataset_path,
        band_names=band_names,
        use_sparse_operator=use_sparse_operator,
        data_file=DATA_FILE,
    )

    bands = bands_with_over_sampling(bands=bands, sub_size=sub_size)

    reference_info = info_list[0]
    mask_radius = reference_info["mask_radius"]
    redshift_lens = reference_info["redshift_lens"]
    redshift_source = reference_info["redshift_source"]

    if reference_info.get("subhalo_centre") is None:
        raise ValueError(
            f"{dataset_path / 'wavebands' / band_names[0] / 'info.json'} has no subhalo_centre: the "
            "parametric mock pipelines centre the subhalo prior on the simulated subhalo."
        )

    subhalo_centre = tuple(float(c) for c in reference_info["subhalo_centre"])

    positions = al.Grid2DIrregular(
        al.from_json(file_path=dataset_path / "wavebands" / band_names[0] / "positions.json")
    )

    truth = truth_all_from(dataset_path=dataset_path, bands=bands, reference_info=reference_info)

    settings_search = af.SettingsSearch(
        path_prefix=Path("subhalo_multiband") / dataset_name / OUTPUT_SUBFOLDER / dataset_type,
        unique_tag=band_folder_from(band_names=band_names, sub_size=sub_size),
        info=None,
        session=None,
    )

    mass_parametric_result, analysis_list = mass_parametric_no_lens_light(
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
        pipeline=PIPELINE,
    )


"""
__Compare__

Prints the table of every `detection_truth_centred_parametric_no_lens_light/detection_summary.json` under
`output/subhalo_multiband/<dataset_name>/no_lens_light/` (`compare_parametric`, documented in
`subhalo_multiband_stages.py`): per (dataset type, band set, over-sampling), the evidence and likelihood
increases and the subhalo search's slope, log10 M_200 and centre with their 3 sigma intervals.
"""


def compare(dataset_name: str = "base_base"):
    compare_parametric(
        dataset_name=dataset_name, detection_folder=DETECTION_FOLDER, subfolder=OUTPUT_SUBFOLDER
    )


"""
__Command Line__

    --dataset        dataset name (default base_base)
    --dataset_type   e.g. subhalo_m10.0 (default) or no_subhalo
    --bands          comma-separated band list; the first is the astrometric reference (default base_1,base_2)
    --fixed_alignment fix every band's offset and rotation to the reference frame instead of fitting them
    --max_offset     half-width of the uniform grid-offset prior, arcsec (default 0.5)
    --max_rotation   half-width of the uniform grid-rotation prior, degrees (default 10.0)
    --sparse_operator  accepted for symmetry with the other scripts (default off); no stage here has a
                     pixelization, so it changes nothing
    --n_batch        points per compiled likelihood batch (default 10)
    --centre_sigma   width of the Gaussian subhalo-centre prior about the true centre, arcsec (default 1.5)
    --sub_size       light-profile over-sampling beyond 0.3" (default 4; another value adds _os<sub_size>
                     to the band folder)
    --compare        print the table of completed runs and exit
"""

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Multi-band parametric truth-centred subhalo fit on lens-light-subtracted mock data"
    )
    parser.add_argument("--dataset", default="base_base")
    parser.add_argument("--dataset_type", default="subhalo_m10.0")
    parser.add_argument("--bands", default="base_1,base_2")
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
