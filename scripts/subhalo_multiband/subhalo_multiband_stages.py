"""
Multi-Band Subhalo Pipelines: Shared Stages
============================================

Every stage, helper and summary shared by the multi-band subhalo scripts in this folder, in one place.
The scripts import from here instead of from each other, so a stage is defined once and every pipeline
that runs it runs the same code (and writes to, and resumes, the same search folders):

- `subhalo_multiband_real_data_slam.py`: SLaM -> subhalo grid search -> refine;
- `subhalo_multiband_mock_data_slam.py`: SLaM -> truth-centred subhalo;
- `subhalo_multiband_mass_bias_slam.py`: SLaM to `mass_total[1]` plus `mass_parametric[1]`, no subhalo;
- `subhalo_multiband_mock_data_parametric.py`: `source_lp[1]` -> `mass_parametric[1]` -> `subhalo_parametric`;
- `subhalo_multiband_mock_parametric_no_lens_light.py`: `mass_parametric_no_lens_light` -> `subhalo_parametric`
  on lens-light-subtracted data.

This module is not run directly. It has no command line; the scripts above own the runs, the
experiment narrative and their detection summaries. Every function was moved here verbatim from those
scripts (2026-12-16), apart from three changes:

- `_adapt_from`, `source_pix_1` and `source_pix_2` take `pixelization_sub_size` as an argument
  (default 4) instead of the mass-bias script overriding a module constant;
- `bands_from` takes `data_file` (default `data.fits`), so lens-subtracted data can be loaded;
- the parametric script's `subhalo_truth_centred`, `detection_summary_from` and `compare` are renamed
  `subhalo_parametric`, `parametric_detection_summary_from` and `compare_parametric`, the last two with
  the pipeline label and summary folder as arguments.

Search names and models are unchanged, so search identifiers are too and existing output resumes.

__Contents__

**Shared And Per-Band Components:** Which parameters are common to every band and which are not.
**Band Alignment:** The free offset and rotation of every band relative to the reference band.
**Pipeline Constants:** Pixelization, over-sampling and subhalo prior settings.
**Helpers:** Factor-graph fitting, adapt images and band container.
**Grid-Search Helpers:** The factor-graph grid search and its result wrapper (real data).
**Dataset:** Loads, masks and over-samples each band.
**Over-Sampling:** Finer light-profile over-sampling and the output tags that keep it apart.
**SOURCE LP PIPELINE:** Lens MGE light + `Isothermal` + shear, with a per-band MGE source.
**SOURCE PIX PIPELINE 1:** Swaps each band's parametric source for a `HilbertSNR` / Delaunay pixelization.
**SOURCE PIX PIPELINE 2:** Refits only the pixelizations, on a mesh rebuilt from `source_pix[1]`.
**LIGHT LP PIPELINE:** Refits the shared lens light against the pixelized sources.
**MASS TOTAL PIPELINE:** Upgrades the lens mass to a `PowerLaw`; its evidence is the no-subhalo baseline.
**MASS PARAMETRIC PIPELINE:** `PowerLaw` + shear with a linear `Sersic` source per band, after `source_lp[1]`.
**MASS PARAMETRIC PIPELINE (NO LENS LIGHT):** The same as a first search on lens-subtracted data.
**SUBHALO PIPELINE:** The subhalo models shared by the pixelized subhalo stages.
**SUBHALO PIPELINE 1:** The subhalo grid search (real data).
**SUBHALO PIPELINE 2 (REFINE):** The subhalo refined on the best grid cell (real data).
**SUBHALO PIPELINE 2 (TRUTH CENTRED):** The subhalo with a Gaussian prior on the true centre (mock data).
**SUBHALO PIPELINE 2 (PARAMETRIC):** The truth-centred subhalo added to `mass_parametric[1]`.
**Truth:** The simulation's true lens, subhalo and sources.
**Parameter Intervals:** Median, 1 and 3 sigma intervals, truth and offset, per parameter and search.
**Parametric Detection Summary:** Evidence increase plus intervals for the parametric pipelines.

__Shared And Per-Band Components__

Each band is one `af.AnalysisFactor`; the factors are combined in an `af.FactorGraphModel` and fitted
by one non-linear search (`PyAutoFit:autofit/graphical/declarative/collection.py`). A prior object that
appears in several factors' models is *one* parameter of the joint fit. Every shared component below is
therefore built once, outside the per-band loop, and the same object is placed in every factor:

- **Shared:** lens mass (`Isothermal`, then `PowerLaw`) and external shear (lensing is achromatic),
  and the dark matter subhalo.
- **Per band:** the lens light (a full MGE per band: its centre, ellipticity and, being linear light
  profiles, its amplitudes are independent in every band, because the stellar light need not have the
  same centroid or shape at every wavelength), the source (an MGE in `source_lp`, then a Delaunay
  pixelization with its own image mesh and `AdaptSplit` regularization per band), the adapt images and
  over-sampling, and the band's alignment to the reference band.

__Band Alignment__

The first band in `--bands` is the astrometric reference. Every other band carries a free
`al.DatasetModel` (`PyAutoArray:autoarray/dataset/dataset_model.py`) with three parameters in every
stage: a grid offset (y, x) in arcsec and a grid rotation angle in degrees. The fit subtracts the
offset from the band's grids and rotates them counter-clockwise by the angle about the offset point
(`FitDataset.grids`, `PyAutoArray:autoarray/fit/fit_dataset.py`); each band's cached image-plane source
mesh is moved into the same frame (`AdaptImages.updated_via_instance_from`,
`PyAutoGalaxy:autogalaxy/analysis/adapt_images/adapt_images.py`), so the pixelized source stays aligned.
The priors are uniform over +-`--max_offset` arcsec (default 0.5") and +-`--max_rotation` degrees
(default 10 deg); `--fixed_alignment` fixes every band to the reference frame.

Because the lens light is free per band, a band's lens-light centre no longer pins its alignment. The
offset and rotation are constrained by the lensed arcs, which every band must reproduce through the one
shared mass model. Free alignment parameters are nuisance parameters common to the no-subhalo and
subhalo fits, so they cost both models the same Occam penalty.
"""

from autolens import jax_wrapper  # Sets JAX environment before other imports

import json
import math
from pathlib import Path
from typing import List, NamedTuple, Optional, Sequence, Tuple

import numpy as np

import autofit as af
import autolens as al
import autolens.plot as aplt
from autonerves import conf

"""
__Pipeline Constants__

The pixelization constants are those of the mgl pipeline (`mgl_slam_pipeline.py`).
`SUBHALO_CENTRE_SIGMA` is the default width (in arcsec) of the Gaussian subhalo-centre prior about the
true centre. It is 1.5", half the cell width of the real-data script's default 2 x 2 grid, so this
prior has the same width as that script's `subhalo[2]` prior; `--centre_sigma` overrides it.

`N_LIVE_SUBHALO` is shared by every grid cell and every subhalo search, so the subhalo evidences come
from identically configured samplers. Each extra band adds its own parameters to the joint fit: in
`source_lp[1]` a lens-light MGE (six) and a source MGE (four), in `light[1]` a lens-light MGE, in
the pixelized stages one `AdaptSplit` regularization (three), and in every stage its alignment (three).
The per-band `n_live` increments scale the budgets accordingly.

The over-sampling constants are those of the mass-bias diagnostic: `MOCK_SUB_SIZE` and
`MOCK_PIX_SUB_SIZE` are the SLaM scripts' light-profile (beyond 0.3") and pixelized-source (above S/N 3)
sub-sizes; `DEFAULT_SUB_SIZE` and `DEFAULT_PIX_SUB_SIZE` are the finer defaults of the mass-bias and
parametric scripts (see __Over-Sampling__).
"""

# Number of mesh points padded around the mask edge, and the matching count of Delaunay pixels
# zeroed so those edge points carry no source flux.
EDGE_PIXELS_TOTAL = 30

# Pixels of a band's source S/N map above this S/N are over-sampled at sub-size
# PIXELIZATION_SUB_SIZE rather than 2 for the pixelized source (the default of the
# `pixelization_sub_size` argument of source_pix_1 / source_pix_2).
SIGNAL_TO_NOISE_THRESHOLD = 3.0
PIXELIZATION_SUB_SIZE = 4

SOURCE_ADAPT_KEY = "('galaxies', 'source')"

SUBHALO_MASS_LOWER = 1.0e6
SUBHALO_MASS_UPPER = 1.0e11

N_LIVE_SUBHALO = 1000
SUBHALO_CENTRE_SIGMA = 1.5

MOCK_SUB_SIZE = 2
DEFAULT_SUB_SIZE = 4

MOCK_PIX_SUB_SIZE = PIXELIZATION_SUB_SIZE
DEFAULT_PIX_SUB_SIZE = 8

"""
__Helpers__

`Band` holds everything that differs between wavebands. `_fit_factor_graph` is the single place a
search is launched: it wraps each band's model and analysis in an `af.AnalysisFactor`, combines them
and fits the global prior model. With one band it is an ordinary single-dataset fit, so the
single-band and joint arms of the experiment run through identical code.

The result of a factor-graph fit is a `CombinedResult` (`PyAutoFit:autofit/non_linear/combined_result.py`).
Its own `samples` are the joint samples — `result.samples.log_evidence` is the *joint* evidence — and
`result[i]` is the child `Result` of band `i`, whose `model`/`instance` are that band's view of the
model (`PyAutoFit:autofit/graphical/declarative/collection.py`, `FactorGraphModel.make_result`).
"""

class Band(NamedTuple):
    """
    One waveband: its name, masked dataset, mask, pixel scale, light-profile over-sampling and mask
    centre. `mask_centre` is kept as plain Python floats from `info.json` because it sets prior means,
    which are hashed into each search's identifier.
    """

    name: str
    dataset: al.Imaging
    mask: al.Mask2D
    pixel_scale: float
    over_sample_size: al.Array2D
    mask_centre: Tuple[float, float]


def _fit_factor_graph(
    name: str,
    model_list: Sequence,
    analysis_list: Sequence,
    settings_search: af.SettingsSearch,
    n_live: int,
    n_batch: int,
    n_like_max: Optional[int] = None,
):
    """Fit one model per band jointly; shared prior objects become shared parameters."""
    factor_graph = af.FactorGraphModel(
        *[
            af.AnalysisFactor(prior_model=model, analysis=analysis)
            for model, analysis in zip(model_list, analysis_list)
        ]
    )

    search_kwargs = dict(n_live=n_live, n_batch=n_batch)
    if n_like_max is not None:
        search_kwargs["n_like_max"] = n_like_max

    search = af.Nautilus(name=name, **settings_search.search_dict, **search_kwargs)

    return search.fit(
        model=factor_graph.global_prior_model,
        analysis=factor_graph,
        **settings_search.fit_dict,
    )


def _dataset_model_list_from(
    n_bands: int,
    free_alignment: bool,
    max_offset: float = 0.5,
    max_rotation: float = 10.0,
) -> list:
    """
    The `source_lp` dataset models (see __Band Alignment__). The reference band is a fixed
    `al.DatasetModel()` instance: zero offset, zero rotation, no free parameters. Every other band is a
    model with a free (y, x) grid offset, uniform on +-`max_offset` arcsec, and a free grid rotation
    angle, uniform on +-`max_rotation` degrees. Later stages chain these through each band's result.

    `af.Model(al.DatasetModel)` makes nothing free by default, so only the three priors set here are
    fitted; the background sky level stays fixed at zero.
    """
    dataset_model_list = [al.DatasetModel()]

    for _ in range(1, n_bands):
        if not free_alignment:
            dataset_model_list.append(al.DatasetModel())
            continue

        dataset_model = af.Model(al.DatasetModel)
        dataset_model.grid_offset.grid_offset_0 = af.UniformPrior(
            lower_limit=-max_offset, upper_limit=max_offset
        )
        dataset_model.grid_offset.grid_offset_1 = af.UniformPrior(
            lower_limit=-max_offset, upper_limit=max_offset
        )
        dataset_model.grid_rotation_angle = af.UniformPrior(
            lower_limit=-max_rotation, upper_limit=max_rotation
        )
        dataset_model_list.append(dataset_model)

    return dataset_model_list


def _pixelized_source_from(redshift: float, pixel_scale: float) -> af.Model:
    """
    A Delaunay `Pixelization` source with `AdaptSplit` regularization, as in the mgl pipeline. The
    Hilbert pixel count follows the band's pixel scale (`al.model_util.hilbert_pixels_from_pixel_scale`,
    `PyAutoGalaxy:autogalaxy/analysis/model_util.py`): 1500 at 0.03" and 1250 at 0.06".
    """
    return af.Model(
        al.Galaxy,
        redshift=redshift,
        pixelization=af.Model(
            al.Pixelization,
            mesh=al.mesh.Delaunay(
                pixels=al.model_util.hilbert_pixels_from_pixel_scale(pixel_scale),
                zeroed_pixels=EDGE_PIXELS_TOTAL,
            ),
            regularization=af.Model(al.reg.AdaptSplit),
        ),
    )


def _adapt_from(
    band: Band,
    dataset: al.Imaging,
    adapt_result,
    pixelization_sub_size: int = PIXELIZATION_SUB_SIZE,
):
    """
    Build one band's `HilbertSNR` image mesh and `AdaptImages` from its child result, and return that
    band's dataset re-sampled with S/N-adaptive pixelization over-sampling (sub-size
    `pixelization_sub_size`, default `PIXELIZATION_SUB_SIZE` = 4, above `SIGNAL_TO_NOISE_THRESHOLD`, 2
    elsewhere). The mass-bias diagnostic passes 8.

    Adapted from `_adapt_from` in `mgl_slam_pipeline.py`, applied band by band: each band's source
    has its own morphology, so each gets its own mesh and adapt image.

    `al.AdaptImages.from_result` (`PyAutoGalaxy:autogalaxy/analysis/adapt_images/adapt_images.py`)
    builds, in one call, the band's source S/N map from the child result (the data minus the lens
    model, over the noise map, with no minimum-percent floor), the image-plane mesh drawn from that map
    by `al.image_mesh.HilbertSNR` (`PyAutoArray:autoarray/inversion/mesh/image_mesh/hilbert_snr.py`,
    edge points included), and the soft S/N map that `AdaptSplit` adapts to, as in the workspace SLaM
    scripts (`autolens_workspace:scripts/group/slam.py`). `HilbertSNR` shares its points out in
    absolute S/N: 25% evenly over the mask, 70% along a soft S/N curve that is zero below S/N 2 and
    flattens for bright pixels, 5% near the peak, and at most 8 in any image pixel. The mesh therefore
    does not depend on the single brightest pixel, needs no S/N cap, and adapts to the same signal as
    the regularization. The over-sampling map thresholds the same S/N map (`al.galaxy_snr_maps_from`).

    The workspace's `simultaneous.py` keeps a uniform pixelization sub-size because, under JAX, the
    adaptive map roughly triples each stage's compile time. That is a one-off cost per search (and per
    grid cell), small next to a full sampling run, so the mgl behaviour is kept here.
    """
    image_mesh = al.image_mesh.HilbertSNR(
        pixels=al.model_util.hilbert_pixels_from_pixel_scale(band.pixel_scale),
        edge_pixels=EDGE_PIXELS_TOTAL,
    )

    adapt_images = al.AdaptImages.from_result(
        result=adapt_result, image_mesh={"source": image_mesh}, mask=band.mask
    )

    source_snr_map = al.galaxy_snr_maps_from(result=adapt_result)[SOURCE_ADAPT_KEY]

    over_sample_size_pixelization = al.Array2D(
        values=np.where(source_snr_map > SIGNAL_TO_NOISE_THRESHOLD, pixelization_sub_size, 2),
        mask=band.mask,
    )

    dataset = dataset.apply_over_sampling(
        over_sample_size_lp=band.over_sample_size,
        over_sample_size_pixelization=over_sample_size_pixelization,
    )

    return dataset, adapt_images


def _positions_list(i: int, positions_likelihood) -> Optional[list]:
    """
    The position penalty is attached to the reference band's analysis only. It constrains the shared
    mass model, so one copy suffices; attaching it to every factor would multiply the penalty by the
    number of bands and make single- and multi-band runs penalize differently.
    """
    if i == 0 and positions_likelihood is not None:
        return [positions_likelihood]
    return None


def _factor_child(obj, i: int):
    """Band `i`'s entry of a factor-graph model or instance (a `Collection` keyed "0", "1", ...)."""
    return getattr(obj, str(i))


def _subhalo_model_from(redshift_lens: float, redshift_source: float) -> af.Model:
    """
    The dark matter subhalo: a spherical NFW at the lens redshift whose concentration follows the
    Ludlow et al. 2016 mass-concentration relation (`al.mp.NFWMCRLudlowSph`,
    `PyAutoGalaxy:autogalaxy/profiles/mass/dark/nfw_mcr.py`), so M_200 is its only mass parameter. Its
    redshifts are fixed explicitly — left alone they would be free parameters of the model.
    """
    subhalo = af.Model(al.Galaxy, redshift=redshift_lens, mass=af.Model(al.mp.NFWMCRLudlowSph))

    subhalo.mass.mass_at_200 = af.LogUniformPrior(
        lower_limit=SUBHALO_MASS_LOWER, upper_limit=SUBHALO_MASS_UPPER
    )
    subhalo.mass.redshift_object = redshift_lens
    subhalo.mass.redshift_source = redshift_source

    return subhalo


"""
__Grid-Search Helpers__

The real-data subhalo grid search runs a `FactorGraphModel` through `af.SearchGridSearch`. Two classes
make that work: `FactorGraphSearchGridSearch` rebuilds the factor graph for every cell, and
`FactorGraphSubhaloGridSearchResult` reads the subhalo through the factor-prefixed paths of a global
prior model. Their docstrings explain why each is needed.
"""

class FactorGraphSubhaloGridSearchResult(al.subhalo.SubhaloGridSearchResult):
    """
    `al.subhalo.SubhaloGridSearchResult` for a grid search whose model is a factor graph's global prior
    model (`PyAutoLens:autolens/lens/subhalo.py`).

    The library class reads the subhalo through the paths `galaxies.subhalo.mass...`, which exist for a
    single-dataset model. In a global prior model every path is prefixed by the factor index
    (`0.galaxies.subhalo...`). The subhalo is a shared prior, so factor 0's path describes it
    completely; only the paths change, the arithmetic is the library's.
    """

    prefix = "0."

    @property
    def y(self) -> List[float]:
        return self.physical_centres_lists_from(
            path=f"{self.prefix}galaxies.subhalo.mass.centre.centre_0"
        )

    @property
    def x(self) -> List[float]:
        return self.physical_centres_lists_from(
            path=f"{self.prefix}galaxies.subhalo.mass.centre.centre_1"
        )

    @property
    def subhalo_mass_array(self) -> al.Array2D:
        return self._array_2d_from(
            values=self.attribute_grid(f"{self.prefix}galaxies.subhalo.mass.mass_at_200")
        )

    @property
    def subhalo_centres_grid(self) -> al.Grid2D:
        return al.Grid2D.no_mask(
            values=np.asarray(
                self.attribute_grid(f"{self.prefix}galaxies.subhalo.mass.centre")
            ),
            pixel_scales=self.physical_step_sizes,
            shape_native=self.shape,
        )


class FactorGraphSearchGridSearch(af.SearchGridSearch):
    """
    `af.SearchGridSearch` for a `FactorGraphModel`.

    For every cell the grid search maps the global prior model onto new priors
    (`model.mapper_from_partial_prior_arguments`), replacing the grid priors with that cell's uniform
    priors, and fits the mapped model. The factor graph, however, still holds the *original* per-factor
    prior models, and builds each band's child result by sub-sampling the cell's samples with them
    (`FactorGraphModel.make_result`). The cell's subhalo-centre priors are not in those models, so
    that step fails (`KeyError: No path from () in sample`).

    This subclass rebuilds the factor graph for each cell from the cell's own per-factor models (the
    children "0", "1", ... of the mapped global model) and the band analyses. A prior shared between
    factors maps to one new prior, so shared parameters stay shared and the cell fits exactly the
    model the grid search intended.
    """

    def job_for_analysis_grid_priors_and_values(
        self, model, analysis, grid_priors, values, index, info=None
    ):
        job = super().job_for_analysis_grid_priors_and_values(
            model=model,
            analysis=analysis,
            grid_priors=grid_priors,
            values=values,
            index=index,
            info=info,
        )

        cell_factor_graph = af.FactorGraphModel(
            *[
                af.AnalysisFactor(
                    prior_model=_factor_child(job.model, i), analysis=factor.analysis
                )
                for i, factor in enumerate(job.analysis.model_factors)
            ]
        )

        job.model = cell_factor_graph.global_prior_model
        job.analysis = cell_factor_graph
        job.search_instance.paths.model = job.model

        return job


"""
__Dataset__

Each band is loaded from `dataset/imaging/<dataset_name>/<dataset_type>/wavebands/<band>/` (data from
`data_file`, default `data.fits`; `data_subtracted.fits` for the lens-light-subtracted mocks) — the
layout written by the simulator and described in `wiki/core/operations/dataset.md` — with its pixel
scale, mask radius and redshifts from `info.json`, and optionally a `mask_centre` (default (0", 0")),
which is given in that band's own pixel frame. Each band gets a circular mask of its `mask_radius`
about its `mask_centre`; give the bands the same radius so they cover the same sky.

`info.json` may also record the true subhalo of a simulation (`subhalo_centre`, `subhalo_mass_at_200`),
which is copied into the detection summary for reference; it is optional.

Light profiles are over-sampled in radial bins around the mask centre, which is taken to be the lens
centre: sub-size 4 within 0.3", 2 within 0.6" and 2 beyond, which keeps a compact source over-sampled
at the arcs during `source_lp[1]` (as in `autolens_workspace:scripts/imaging/features/advanced/subhalo/detect/start_here.py`).

__GPU Memory: The Sparse Operator__

A pixelized inversion built with the default mapping-matrix formalism holds a dense
(sub-pixels x source pixels) matrix for every likelihood evaluation, and Nautilus evaluates `n_batch`
points in one compiled call (`jax.vmap` over a chunk of `n_batch`, `PyAutoFit:autofit/non_linear/
fitness.py`). For F150W at 0.03" with the S/N-adaptive 4 / 2 over-sampling that is ~270,000
sub-pixels x 1,530 source pixels = 3.1 GiB, and with F444W ~4.1 GiB per joint evaluation, so
`n_batch=20` asks for ~82 GiB — more than an 80 GB A100 holds (the RAL jobs failed allocating 75 GiB
in `source_pix[1]`).

`--sparse_operator` gives each band's dataset the sparse (w-tilde) operator,
`Imaging.apply_sparse_operator()` (`PyAutoArray:autoarray/dataset/imaging/dataset.py`). It precomputes
the PSF-weighted noise products once, and the inversion then builds its curvature matrix from the
mapper's sparse triplets (about three entries per sub-pixel for a Delaunay mesh) in blocks of source
pixels (`InversionImagingSparse`, `PyAutoArray:autoarray/inversion/inversion/imaging/sparse.py`), so the
over-sampling no longer multiplies the memory. It is the same likelihood computed differently: for
F444W at the true mass with a linear lens-light MGE, the Delaunay / `AdaptSplit` source, 4 / 2
over-sampling and a band offset + rotation, both formalisms give log L = -3057.503746. Stages without
a pixelization (`source_lp[1]`) keep the mapping formalism automatically. The operator is applied
after masking (masking discards it) and survives the later `apply_over_sampling` calls.

The operator is **off by default** (the user's choice, 2026-12-15), so every stage uses the dense
mapping-matrix formalism unless `--sparse_operator` is given. At the default `--n_batch=10` the dense
joint pixelized stages need roughly 41 GiB (4.1 GiB per evaluation, estimated above), which fits an
80 GB A100. Finer pixelization over-sampling (the mass-bias script's 8 x 8 on the arcs) or a larger batch
multiplies that. If a pixelized stage runs out of GPU memory, pass `--sparse_operator` or lower `--n_batch`.

The simulated data are exempt from the real-data inspection gate. For real data, plot every band, check
for contaminants and set each band's mask from that inspection (`skills/al_prepare_imaging_data.md`).
"""

def bands_from(
    dataset_path: Path,
    band_names: Sequence[str],
    use_sparse_operator: bool = False,
    data_file: str = "data.fits",
):
    bands, info_list = [], []

    for name in band_names:
        band_path = dataset_path / "wavebands" / name

        with open(band_path / "info.json") as f:
            info = json.load(f)

        pixel_scale = info["pixel_scale"]
        mask_centre = tuple(float(c) for c in info.get("mask_centre", (0.0, 0.0)))

        dataset = al.Imaging.from_fits(
            data_path=band_path / data_file,
            psf_path=band_path / "psf.fits",
            noise_map_path=band_path / "noise_map.fits",
            pixel_scales=pixel_scale,
        )

        mask = al.Mask2D.circular(
            shape_native=dataset.shape_native,
            pixel_scales=dataset.pixel_scales,
            radius=info["mask_radius"],
            centre=mask_centre,
        )

        dataset = dataset.apply_mask(mask=mask)

        over_sample_size = al.util.over_sample.over_sample_size_via_radial_bins_from(
            grid=dataset.grid,
            sub_size_list=[4, 2, 2],
            radial_list=[0.3, 0.6],
            centre_list=[mask_centre],
        )

        dataset = dataset.apply_over_sampling(over_sample_size_lp=over_sample_size)

        if use_sparse_operator:
            dataset = dataset.apply_sparse_operator()

        bands.append(
            Band(
                name=name,
                dataset=dataset,
                mask=mask,
                pixel_scale=pixel_scale,
                over_sample_size=over_sample_size,
                mask_centre=mask_centre,
            )
        )
        info_list.append(info)

    return bands, info_list


def output_path_from(settings_search: af.SettingsSearch) -> Path:
    return Path(conf.instance.output_path) / settings_search.path_prefix / settings_search.unique_tag


"""
__Over-Sampling__

`bands_with_over_sampling` replaces each band's light-profile over-sampling with radial bins of
`[max(4, sub_size), sub_size, sub_size]` at 0.3" and 0.6" about the mask centre (the mock script's bins,
with sub-size `sub_size` beyond 0.3"). The `Band` keeps the new map as `over_sample_size`, because the
pixelized stages pass it on as `over_sample_size_lp` (`_adapt_from`). The sparse operator, which
`bands_from` sets only with `--sparse_operator` (off by default), survives `apply_over_sampling`, as the
mock script's __GPU Memory__ section notes. With 8 x 8 pixelized-source over-sampling the dense default
needs several times the mock script's GPU memory; pass `--sparse_operator` if a pixelized stage runs out.

*Why.* The SLaM scripts evaluate light profiles at 2 x 2 on the arcs, against the simulator's 8 x 8.
For the true model of the noise-free base mock that alone leaves sum (D/sigma)^2 = 10.1 (n = 1 source)
or 153 (compact n = 4 source); at 4 x 4 it is below 1 (`scripts/scratch/parametric/over_sampling.py`).

*Output folders.* A search's identifier is built from its name, model and `unique_tag` only, not from
the dataset (`PyAutoFit:autofit/non_linear/paths/abstract.py`), so a run with different over-sampling in
the same folder would silently resume the old fits. `unique_tag_from` therefore adds `_os<sub_size>`
when the light-profile sub-size is not `MOCK_SUB_SIZE`, and `_pix<pix_sub_size>` when the pixelized
sub-size is not `MOCK_PIX_SUB_SIZE`.
"""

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
__SOURCE LP PIPELINE__

The first search, as in `slam_start_here.py` but multi-band. The lens mass (`Isothermal`) and
`ExternalShear` are built once and shared by every band. Each band gets its own lens galaxy built
around them, carrying its own 30-Gaussian MGE lens-light bulge (`al.model_util.mge_model_from`; free
centre and ellipticity per band), and its own 30-Gaussian MGE source. In the mgl pipeline the lens
light is fitted first by its own LENS LIGHT PIPELINE; with a single, isolated lens galaxy that stage
is not needed and the lens light is fitted here jointly with mass and source, as in the standard SLaM.

The mass centre is a free parameter of its own, not tied to any band's lens-light centre.

The position penalty uses the multiple-image positions supplied with the data and a 0.3" source-plane
threshold, as in `mgl_slam_pipeline.py`.
"""

def source_lp(
    settings_search: af.SettingsSearch,
    bands: Sequence[Band],
    dataset_model_list: list,
    positions: al.Grid2DIrregular,
    mask_radius: float,
    redshift_lens: float,
    redshift_source: float,
    source_mge_radius: float = 1.0,
    n_batch: int = 20,
):
    mass = af.Model(al.mp.Isothermal)
    mass.einstein_radius = af.UniformPrior(lower_limit=0.0, upper_limit=mask_radius)

    shear = af.Model(al.mp.ExternalShear)

    positions_likelihood = al.PositionsLH(positions=positions, threshold=0.3)

    model_list, analysis_list = [], []

    for i, band in enumerate(bands):
        lens_bulge = al.model_util.mge_model_from(
            mask_radius=mask_radius,
            total_gaussians=30,
            gaussian_per_basis=2,
            centre_prior_is_uniform=True,
            centre=band.mask_centre,
            ell_comps_prior_is_uniform=True,
            ell_comps_uniform_width=0.5,
            sigma_min=band.pixel_scale / 10.0,
        )

        lens = af.Model(
            al.Galaxy,
            redshift=redshift_lens,
            bulge=lens_bulge,
            disk=None,
            mass=mass,
            shear=shear,
        )

        source_bulge = al.model_util.mge_model_from(
            mask_radius=source_mge_radius,
            total_gaussians=30,
            gaussian_per_basis=1,
            centre_prior_is_uniform=False,
            centre=band.mask_centre,
            centre_sigma=0.6,
            sigma_min=band.pixel_scale / 10.0,
        )

        model_list.append(
            af.Collection(
                galaxies=af.Collection(
                    lens=lens,
                    source=af.Model(al.Galaxy, redshift=redshift_source, bulge=source_bulge),
                ),
                dataset_model=dataset_model_list[i],
            )
        )

        analysis_list.append(
            al.AnalysisImaging(
                dataset=band.dataset,
                positions_likelihood_list=_positions_list(i, positions_likelihood),
            )
        )

    return _fit_factor_graph(
        name="source_lp[1]",
        model_list=model_list,
        analysis_list=analysis_list,
        settings_search=settings_search,
        n_live=400 + 80 * (len(bands) - 1),
        n_batch=n_batch,
        n_like_max=200000,
    )


"""
__SOURCE PIX PIPELINE 1__

Equivalent to `source_pix_1` in `mgl_slam_pipeline.py`. Each band's source becomes a `HilbertSNR` / Delaunay
pixelization built from that band's own `source_lp[1]` source image, and each band is re-sampled with
S/N-adaptive pixelization over-sampling. The shared mass is re-initialized once from the reference
band's child result (`al.util.chaining.mass_from`, `PyAutoGalaxy:autogalaxy/analysis/chaining_util.py`)
with its centre freed; the shared shear and each band's alignment (offset and rotation) carry their
posterior priors forward.
Lens light is fixed.

Every band's dataset and adapt images are returned, because every later stage reuses them.
"""

def source_pix_1(
    settings_search: af.SettingsSearch,
    bands: Sequence[Band],
    source_lp_result,
    positions: al.Grid2DIrregular,
    n_batch: int = 10,
    pixelization_sub_size: int = PIXELIZATION_SUB_SIZE,
):
    reference = source_lp_result[0]

    mass = al.util.chaining.mass_from(
        mass=af.Model(al.mp.Isothermal),
        mass_result=reference.model.galaxies.lens.mass,
        unfix_mass_centre=True,
    )
    shear = reference.model.galaxies.lens.shear

    positions_likelihood = reference.positions_likelihood_from(
        factor=2.0, positions=positions, minimum_threshold=0.2, maximum_threshold=0.8
    )

    model_list, analysis_list, dataset_list, adapt_images_list = [], [], [], []

    for i, band in enumerate(bands):
        child = source_lp_result[i]

        dataset, adapt_images = _adapt_from(
            band=band,
            dataset=band.dataset,
            adapt_result=child,
            pixelization_sub_size=pixelization_sub_size,
        )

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
                    source=_pixelized_source_from(
                        redshift=child.instance.galaxies.source.redshift,
                        pixel_scale=band.pixel_scale,
                    ),
                ),
                dataset_model=child.model.dataset_model,
            )
        )

        analysis_list.append(
            al.AnalysisImaging(
                dataset=dataset,
                adapt_images=adapt_images,
                positions_likelihood_list=_positions_list(i, positions_likelihood),
            )
        )

        dataset_list.append(dataset)
        adapt_images_list.append(adapt_images)

    result = _fit_factor_graph(
        name="source_pix[1]",
        model_list=model_list,
        analysis_list=analysis_list,
        settings_search=settings_search,
        n_live=400 + 50 * (len(bands) - 1),
        n_batch=n_batch,
        n_like_max=400000,
    )

    return result, dataset_list, adapt_images_list


"""
__SOURCE PIX PIPELINE 2__

Equivalent to `source_pix_2` in `mgl_slam_pipeline.py`: each band's image mesh is rebuilt from its
`source_pix[1]` reconstruction, and everything except the per-band pixelizations (regularization parameters) is fixed. The bands share no
free parameter here, so this joint fit is equivalent to independent per-band fits.
"""

def source_pix_2(
    settings_search: af.SettingsSearch,
    bands: Sequence[Band],
    source_lp_result,
    source_pix_result_1,
    n_batch: int = 10,
    pixelization_sub_size: int = PIXELIZATION_SUB_SIZE,
):
    model_list, analysis_list, dataset_list, adapt_images_list = [], [], [], []

    for i, band in enumerate(bands):
        lp_child = source_lp_result[i]
        pix1_child = source_pix_result_1[i]

        dataset, adapt_images = _adapt_from(
            band=band,
            dataset=band.dataset,
            adapt_result=pix1_child,
            pixelization_sub_size=pixelization_sub_size,
        )

        model_list.append(
            af.Collection(
                galaxies=af.Collection(
                    lens=af.Model(
                        al.Galaxy,
                        redshift=lp_child.instance.galaxies.lens.redshift,
                        bulge=lp_child.instance.galaxies.lens.bulge,
                        disk=None,
                        mass=pix1_child.instance.galaxies.lens.mass,
                        shear=pix1_child.instance.galaxies.lens.shear,
                    ),
                    source=_pixelized_source_from(
                        redshift=lp_child.instance.galaxies.source.redshift,
                        pixel_scale=band.pixel_scale,
                    ),
                ),
                dataset_model=pix1_child.instance.dataset_model,
            )
        )

        analysis_list.append(al.AnalysisImaging(dataset=dataset, adapt_images=adapt_images))

        dataset_list.append(dataset)
        adapt_images_list.append(adapt_images)

    result = _fit_factor_graph(
        name="source_pix[2]",
        model_list=model_list,
        analysis_list=analysis_list,
        settings_search=settings_search,
        n_live=200 + 25 * (len(bands) - 1),
        n_batch=n_batch,
        n_like_max=50000,
    )

    return result, dataset_list, adapt_images_list


"""
__LIGHT LP PIPELINE__

Equivalent to `light_lp` in `mgl_slam_pipeline.py`: each band gets a fresh 30-Gaussian MGE lens bulge,
centred on that band's `source_lp[1]` lens-light centre, fitted against the band's pixelized source,
which is fixed (mesh and regularization) from `source_pix[2]`
(`al.util.chaining.source_custom_model_from`). Mass, shear and band alignment are fixed from
`source_pix[1]`, so the bands share no free parameter here and the joint fit is equivalent to
independent per-band lens-light fits.
"""

def light_lp(
    settings_search: af.SettingsSearch,
    bands: Sequence[Band],
    dataset_list: Sequence[al.Imaging],
    adapt_images_list: Sequence[al.AdaptImages],
    source_lp_result,
    source_pix_result_1,
    source_pix_result_2,
    mask_radius: float,
    n_batch: int = 10,
):
    model_list, analysis_list = [], []

    for i, band in enumerate(bands):
        pix1_child = source_pix_result_1[i]

        lens_bulge = al.model_util.mge_model_from(
            mask_radius=mask_radius,
            total_gaussians=30,
            gaussian_per_basis=2,
            centre_prior_is_uniform=True,
            centre=tuple(
                float(c) for c in source_lp_result[i].instance.galaxies.lens.bulge.centre
            ),
            sigma_min=band.pixel_scale / 10.0,
        )

        model_list.append(
            af.Collection(
                galaxies=af.Collection(
                    lens=af.Model(
                        al.Galaxy,
                        redshift=pix1_child.instance.galaxies.lens.redshift,
                        bulge=lens_bulge,
                        disk=None,
                        mass=pix1_child.instance.galaxies.lens.mass,
                        shear=pix1_child.instance.galaxies.lens.shear,
                    ),
                    source=al.util.chaining.source_custom_model_from(
                        result=source_pix_result_2[i], source_is_model=False
                    ),
                ),
                dataset_model=pix1_child.instance.dataset_model,
            )
        )

        analysis_list.append(
            al.AnalysisImaging(dataset=dataset_list[i], adapt_images=adapt_images_list[i])
        )

    return _fit_factor_graph(
        name="light[1]",
        model_list=model_list,
        analysis_list=analysis_list,
        settings_search=settings_search,
        n_live=300 + 100 * (len(bands) - 1),
        n_batch=n_batch,
        n_like_max=200000,
    )


"""
__MASS TOTAL PIPELINE__

Equivalent to `mass_total` in `mgl_slam_pipeline.py`: the shared lens mass becomes an elliptical
`PowerLaw`, initialized from the `source_pix[1]` `Isothermal` (`al.util.chaining.mass_from`), with the
lens light fixed from `light[1]` and each band's pixelized source fixed from `source_pix[2]`
(`al.util.chaining.source_from`). The shear and band alignments carry their `source_pix[1]` posterior
priors. The SUBHALO PIPELINE tests the subhalo against this smooth model; if a simulation's lens is not
a power law, the `no_subhalo` control measures how much evidence that mismatch alone gives a subhalo.

`mass_total[1]` is the no-subhalo baseline of the detection, so it is not capped with `n_like_max`
(a search stopped before convergence returns a biased evidence). The analyses built here are returned,
because the SUBHALO PIPELINE refits on exactly these objects: the same datasets, adapt images and
position penalty, whose threshold is computed once, from `source_lp[1]`.
"""

def mass_total(
    settings_search: af.SettingsSearch,
    bands: Sequence[Band],
    dataset_list: Sequence[al.Imaging],
    adapt_images_list: Sequence[al.AdaptImages],
    source_lp_result,
    source_pix_result_1,
    source_pix_result_2,
    light_result,
    positions: al.Grid2DIrregular,
    n_batch: int = 10,
):
    reference = source_pix_result_1[0]

    mass = al.util.chaining.mass_from(
        mass=af.Model(al.mp.PowerLaw),
        mass_result=reference.model.galaxies.lens.mass,
        unfix_mass_centre=True,
    )
    shear = reference.model.galaxies.lens.shear

    positions_likelihood = source_lp_result[0].positions_likelihood_from(
        factor=2.0, positions=positions, minimum_threshold=0.2, maximum_threshold=0.8
    )

    model_list, analysis_list = [], []

    for i in range(len(bands)):
        light_child = light_result[i]

        model_list.append(
            af.Collection(
                galaxies=af.Collection(
                    lens=af.Model(
                        al.Galaxy,
                        redshift=light_child.instance.galaxies.lens.redshift,
                        bulge=light_child.instance.galaxies.lens.bulge,
                        disk=None,
                        mass=mass,
                        shear=shear,
                    ),
                    source=al.util.chaining.source_from(result=source_pix_result_2[i]),
                ),
                dataset_model=source_pix_result_1[i].model.dataset_model,
            )
        )

        analysis_list.append(
            al.AnalysisImaging(
                dataset=dataset_list[i],
                adapt_images=adapt_images_list[i],
                positions_likelihood_list=_positions_list(i, positions_likelihood),
            )
        )

    result = _fit_factor_graph(
        name="mass_total[1]",
        model_list=model_list,
        analysis_list=analysis_list,
        settings_search=settings_search,
        n_live=1000 + 50 * (len(bands) - 1),
        n_batch=n_batch,
    )

    return result, analysis_list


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

The analyses are returned with the result, as `mass_total` returns its own: `subhalo_parametric` refits on
exactly these objects.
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
__MASS PARAMETRIC PIPELINE (NO LENS LIGHT)__

`mass_parametric[1]` as the first search, for lens-light-subtracted data (`bands_from(...,
data_file="data_subtracted.fits")`): no lens light in the model and no earlier search to chain from, so
every prior is set here and is broad (the user's choice, 2026-12-16):

- the shared lens mass, an elliptical `PowerLaw`: Einstein radius uniform on 0 to the mask radius; the
  other parameters keep PyAutoLens' defaults (centre Gaussian sigma 0.1" on (0", 0"), `ell_comps`
  truncated Gaussians sigma 0.3, slope uniform 1.5-3.0);
- the shared `ExternalShear`: defaults (gamma_1, gamma_2 uniform on +-0.3);
- each band's source, a linear `al.lp_linear.Sersic`: centre Gaussian (sigma 0.3", the default width) on
  the band's mask centre, effective radius uniform 0.01"-1.0" (the default, 0-30", is far wider than any
  source in these mocks); `ell_comps` and `sersic_index` (uniform 0.8-5) keep their defaults; the
  intensity is linear;
- each band's alignment: the `_dataset_model_list_from` dataset models, as in `source_lp[1]`.

The lens galaxy carries `bulge=None` explicitly, so the subhalo stage's `child.instance.galaxies.lens.bulge`
is None rather than missing, and `subhalo_parametric` serves both parametric pipelines unchanged.

The position penalty is `source_lp[1]`'s (the data's multiple-image positions, threshold 0.3"), as this
is the first search. `n_live` is `mass_parametric[1]`'s (1000 + 50 per extra band), with no `n_like_max`:
it is the no-subhalo baseline, and a search stopped early returns a biased evidence. The analyses are
returned, because `subhalo_parametric` refits on exactly these objects.

The noise map of `data_subtracted.fits` is the observation's, so it still carries the lens light's
Poisson noise, as a lens-subtracted real image would.
"""

def mass_parametric_no_lens_light(
    settings_search: af.SettingsSearch,
    bands: Sequence[Band],
    dataset_model_list: list,
    positions: al.Grid2DIrregular,
    mask_radius: float,
    redshift_lens: float,
    redshift_source: float,
    n_batch: int = 10,
):
    mass = af.Model(al.mp.PowerLaw)
    mass.einstein_radius = af.UniformPrior(lower_limit=0.0, upper_limit=mask_radius)

    shear = af.Model(al.mp.ExternalShear)

    positions_likelihood = al.PositionsLH(positions=positions, threshold=0.3)

    model_list, analysis_list = [], []

    for i, band in enumerate(bands):
        source_bulge = af.Model(al.lp_linear.Sersic)
        source_bulge.centre.centre_0 = af.GaussianPrior(mean=band.mask_centre[0], sigma=0.3)
        source_bulge.centre.centre_1 = af.GaussianPrior(mean=band.mask_centre[1], sigma=0.3)
        source_bulge.effective_radius = af.UniformPrior(lower_limit=0.01, upper_limit=1.0)

        model_list.append(
            af.Collection(
                galaxies=af.Collection(
                    lens=af.Model(
                        al.Galaxy,
                        redshift=redshift_lens,
                        bulge=None,
                        disk=None,
                        mass=mass,
                        shear=shear,
                    ),
                    source=af.Model(al.Galaxy, redshift=redshift_source, bulge=source_bulge),
                ),
                dataset_model=dataset_model_list[i],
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
__SUBHALO PIPELINE__

The pixelized subhalo searches (the real-data grid search and refine of Nightingale et al. 2024, and
the mock-data truth-centred fit). Each composes its per-band models through
`_subhalo_stage_models_from`, which builds the shared lens mass and shear once from the `mass_total[1]`
reference-band model and fixes each band's lens light and pixelized source from `mass_total[1]`. They
therefore differ from `mass_total[1]` *only* by one shared subhalo `af.Model`. Their
analyses are the very objects `mass_total` fitted, so the reference band's position penalty (the
`source_lp[1]` threshold) is identical in the baseline and in every subhalo fit.
"""

def _subhalo_stage_models_from(mass_result, n_bands: int, subhalo) -> list:
    reference = mass_result[0]

    mass = reference.model.galaxies.lens.mass
    shear = reference.model.galaxies.lens.shear

    model_list = []

    for i in range(n_bands):
        child = mass_result[i]

        galaxies = dict(
            lens=af.Model(
                al.Galaxy,
                redshift=child.instance.galaxies.lens.redshift,
                bulge=child.instance.galaxies.lens.bulge,
                disk=None,
                mass=mass,
                shear=shear,
            ),
            source=al.util.chaining.source_from(result=child),
        )

        if subhalo is not None:
            galaxies["subhalo"] = subhalo

        model_list.append(
            af.Collection(
                galaxies=af.Collection(**galaxies),
                dataset_model=child.model.dataset_model,
            )
        )

    return model_list


"""
__SUBHALO PIPELINE 1__

A `number_of_steps` x `number_of_steps` grid of searches (`af.SearchGridSearch`,
`PyAutoFit:autofit/non_linear/grid/grid_search/__init__.py`). Each cell confines the shared subhalo's
(y, x) centre to one cell of a uniform grid over (-grid_dimension_arcsec, grid_dimension_arcsec),
which splits the multi-modal subhalo-position posterior into single-peaked fits and maps the
evidence gain across the image plane.

The grid search is given the factor graph itself — its global prior model and the `FactorGraphModel`
as the analysis — and the grid priors are the shared subhalo-centre priors, so every cell is a joint
fit of all bands. `FactorGraphSearchGridSearch` (see Helpers) rebuilds the factor graph per cell so
the cell's priors and the factors' models agree. (The workspace's `simultaneous.py` builds the per-band factors here but then passes
only the last band's `model` and `analysis` to the grid search, so its multi-band grid search actually
fits a single band; that is avoided here.)

The JAX analyses are not forked, so cells run sequentially on one process.
"""

def subhalo_grid_search(
    settings_search: af.SettingsSearch,
    analysis_list: Sequence[al.AnalysisImaging],
    mass_result,
    n_bands: int,
    redshift_lens: float,
    redshift_source: float,
    grid_dimension_arcsec: float = 3.0,
    number_of_steps: int = 2,
    n_batch: int = 10,
):
    subhalo = _subhalo_model_from(redshift_lens=redshift_lens, redshift_source=redshift_source)

    subhalo.mass.centre_0 = af.UniformPrior(
        lower_limit=-grid_dimension_arcsec, upper_limit=grid_dimension_arcsec
    )
    subhalo.mass.centre_1 = af.UniformPrior(
        lower_limit=-grid_dimension_arcsec, upper_limit=grid_dimension_arcsec
    )

    factor_graph = af.FactorGraphModel(
        *[
            af.AnalysisFactor(prior_model=model, analysis=analysis)
            for model, analysis in zip(
                _subhalo_stage_models_from(mass_result, n_bands, subhalo=subhalo),
                analysis_list,
            )
        ]
    )

    search = af.Nautilus(
        name="subhalo[1]_[search_lens_plane]",
        **settings_search.search_dict,
        n_live=N_LIVE_SUBHALO,
        n_batch=n_batch,
    )

    grid_search = FactorGraphSearchGridSearch(search=search, number_of_steps=number_of_steps)

    return grid_search.fit(
        model=factor_graph.global_prior_model,
        analysis=factor_graph,
        grid_priors=[subhalo.mass.centre_1, subhalo.mass.centre_0],
        info=settings_search.info,
    )


"""
__SUBHALO PIPELINE 2 (REFINE)__

The subhalo refitted with its centre free across the image plane but initialized on the
highest-*evidence* grid cell: a Gaussian prior centred on that cell's maximum-likelihood subhalo centre,
with a width of half a cell. M_200 keeps the full log-uniform prior and the lens priors are those of
`mass_total[1]`, so only the subhalo-centre prior differs from the grid cells.

The canonical scripts take the cell with the highest *likelihood* (`model_centred_absolute`, via
`GridSearchResult.best_samples`); the detection statistic is the evidence, so the best-evidence cell is
used here.
"""

def best_cell_from(grid_search_result) -> dict:
    """Index, log evidence and maximum-likelihood subhalo of the highest-evidence grid cell."""
    samples_list = list(grid_search_result.samples)
    log_evidences = [samples.log_evidence for samples in samples_list]
    index = int(np.nanargmax(np.asarray(log_evidences, dtype=float)))

    instance = samples_list[index].max_log_likelihood()
    subhalo_mass = _factor_child(instance, 0).galaxies.subhalo.mass

    return dict(
        index=index,
        log_evidence=float(log_evidences[index]),
        centre=tuple(float(c) for c in subhalo_mass.centre),
        mass_at_200=float(subhalo_mass.mass_at_200),
    )


def subhalo_refine(
    settings_search: af.SettingsSearch,
    analysis_list: Sequence[al.AnalysisImaging],
    mass_result,
    grid_search_result,
    n_bands: int,
    redshift_lens: float,
    redshift_source: float,
    grid_dimension_arcsec: float,
    number_of_steps: int,
    n_batch: int = 10,
):
    best_cell = best_cell_from(grid_search_result)
    cell_width = 2.0 * grid_dimension_arcsec / number_of_steps

    subhalo = _subhalo_model_from(redshift_lens=redshift_lens, redshift_source=redshift_source)

    subhalo.mass.centre_0 = af.GaussianPrior(mean=best_cell["centre"][0], sigma=cell_width / 2.0)
    subhalo.mass.centre_1 = af.GaussianPrior(mean=best_cell["centre"][1], sigma=cell_width / 2.0)

    return _fit_factor_graph(
        name="subhalo[2]_[single_plane_refine]",
        model_list=_subhalo_stage_models_from(mass_result, n_bands, subhalo=subhalo),
        analysis_list=analysis_list,
        settings_search=settings_search,
        n_live=N_LIVE_SUBHALO,
        n_batch=n_batch,
    )


"""
__SUBHALO PIPELINE 2 (TRUTH CENTRED)__

The subhalo fitted with its centre free across the image plane under a Gaussian prior on the
simulation's true centre (`info.json` `subhalo_centre`, in the reference band's frame) of width
`centre_sigma`. M_200 keeps the full log-uniform prior and the lens priors are those of
`mass_total[1]`, so only the subhalo is added. The search keeps the name it has in the real-data
script, where it follows the `subhalo[1]` grid search; its prior differs, so its output folder does
too.

The `no_subhalo` simulation records the same centre (its subhalo merely has a negligible mass), so
its control fit tests the same position.
"""

def subhalo_truth_centred(
    settings_search: af.SettingsSearch,
    analysis_list: Sequence[al.AnalysisImaging],
    mass_result,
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
        name="subhalo[2]_[single_plane_refine]",
        model_list=_subhalo_stage_models_from(mass_result, n_bands, subhalo=subhalo),
        analysis_list=analysis_list,
        settings_search=settings_search,
        n_live=N_LIVE_SUBHALO,
        n_batch=n_batch,
    )


"""
__SUBHALO PIPELINE 2 (PARAMETRIC)__

The subhalo with its centre free under a Gaussian prior on the simulation's true centre (`info.json`
`subhalo_centre`, in the reference band's frame) of width `centre_sigma`, and the full log-uniform M_200
prior on [1e6, 1e11] Msun (`_subhalo_model_from`). It is the mock script's subhalo, added to
`mass_parametric[1]`'s model:

- the shared ePL mass and shear: the reference band's `mass_parametric[1]` model, built once and placed
  in every band, so they stay shared;
- each band's lens light: fixed to its `source_lp[1]` MGE, as in `mass_parametric[1]` (None in the
  no-lens-light pipeline, whose `mass_parametric[1]` has no lens light);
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


def subhalo_parametric(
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

The true lens mass and shear, from the reference band's `tracer.json` (the lens is the tracer's first
galaxy). Reading the tracer rather than hard-coding values keeps the summary right for any mock.

The true values, keyed like the parameters in __Parameter Intervals__:

- `lens.<name>`: the lens mass and shear, from the reference band's `tracer.json` (`truth_from`, `MASS_PARAMETERS`);
- `subhalo.log10_mass_at_200`, `subhalo.centre_0/1`: from the reference band's `info.json`. In a
  `no_subhalo` mock the recorded mass is a 1e-8 Msun placeholder, below the 1e6 Msun prior, so its
  `in_3_sigma` is always false and means nothing;
- `source_<band>.<name>`: each band's source light profile, from that band's `tracer.json` (the source
  is the tracer's second galaxy, its light profile the `bulge`).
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
(`samples.values_at_lower_sigma` / `values_at_upper_sigma`, per-parameter marginal quantiles). For each parameter it gives the median, `sigma_1` and `sigma_3` intervals, the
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
__Parametric Detection Summary__

The evidences are the joint ones over all bands, read from each search's top-level `CombinedResult`. The
no-subhalo evidence is `mass_parametric[1]`'s. `pipeline` labels the variant (`parametric`, `parametric_no_lens_light`). The summary keeps every
field of the mock script's
(`delta_log_evidence`, `delta_log_likelihood`, the centre prior, the maximum-likelihood subhalo and its
truth). It adds `parameters`, the intervals of every parameter for both searches (__Parameter
Intervals__), and the over-sampling used. Per band, the two fits are compared with
`aplt.subplot_detection_fits` (`PyAutoLens:autolens/lens/plot/subhalo_plots.py`).

The log likelihood increase must be positive (the subhalo model nests the smooth one). A negative value
means one of the searches did not converge.

Each script passes its own `output_path` folder (e.g. `detection_truth_centred_parametric`), different
from the mock script's `detection_truth_centred`, so summaries never overwrite each other and each
script's `--compare` reads only its own.

`compare_parametric` reads every summary in one such folder under
`output/subhalo_multiband/<dataset_name>/[<subfolder>/]<dataset_type>/<bands>/` and prints one row per (dataset type, band set, over-sampling):
the evidence and likelihood increases, then the subhalo search's slope, log10 M_200 and subhalo centre,
each as median [3 sigma interval]. A `*` marks a truth outside its 3 sigma interval. The `no_subhalo`
mass column carries no star, since its truth is a placeholder below the prior.
"""

def parametric_detection_summary_from(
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
    pipeline: str = "parametric",
) -> dict:
    log_evidence_no_subhalo = float(result_no_subhalo.samples.log_evidence)
    log_evidence_subhalo = float(result_subhalo.samples.log_evidence)

    subhalo_fit = _factor_child(result_subhalo.instance, 0).galaxies.subhalo.mass

    summary = dict(
        dataset_name=dataset_name,
        dataset_type=dataset_type,
        bands=[band.name for band in bands],
        pipeline=pipeline,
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


def _interval_cell(row: dict, precision: int, star: bool = True) -> str:
    cell = f"{row['median']:.{precision}f} [{row['sigma_3'][0]:.{precision}f}, {row['sigma_3'][1]:.{precision}f}]"
    if star and row.get("in_3_sigma") is False:
        cell += "*"
    return cell


def compare_parametric(dataset_name: str, detection_folder: str, subfolder: str = ""):
    root = Path(conf.instance.output_path) / "subhalo_multiband" / dataset_name / subfolder

    rows = []
    for path in sorted(root.glob(f"*/*/{detection_folder}/detection_summary.json")):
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
