"""
Simulator: Two-Band Lens, Base Case Without Noise (No Subhalo)
==============================================================

A noise-free copy of the `no_subhalo` dataset of the phenomenological base case
(`jwst_pl_smooth_base_two_band.py`). It is a diagnostic. Fits of the noisy base case recover a
`mass_total[1]` power-law slope that sometimes misses the truth (2.073) by more than 3 sigma. Fitting this
dataset with the same pipeline separates the two candidate causes:

- **Noise.** If the slope bias comes from this particular noise realisation, it disappears here. The
  data equal the true model, so the posterior should be centred on the truth.
- **Systematics.** If the bias remains, it comes from the modelling: the Delaunay source, the PSF or
  pixel sampling, over-sampling, or the priors and chaining.

`data.fits` is the noise-free, PSF-convolved image (sky subtracted). `noise_map.fits` is the base case's
noise map, unchanged: `al.SimulatorImaging` with `add_poisson_noise_to_data=False` and
`include_poisson_noise_in_noise_map=True` (`PyAutoArray:autoarray/dataset/imaging/simulator.py`) still
draws the Poisson realisation from the same seed, but uses it only to build the noise map. Every fit
therefore weights the pixels exactly as on the noisy base case, and the only difference between the two
datasets is the noise in the data. The script checks both points against the base dataset when it is
on disk.

The lens, source, PSF, pixel grid, exposure time and sky are copied from the base case, which documents
them in full.

__Contents__

**Project Paths:** Where the dataset is written.
**Base Case Model:** The base case's grid, PSF, mass, lens light and source, copied unchanged.
**Simulators:** Noise-free data with the base case's noise maps.
**Simulate:** Ray-trace, convolve and output each band.
**Check Against The Base Case:** Identical noise map; data differ only by the noise.
**Positions:** Multiple-image positions of the source centre.
"""
import json
import numpy as np
from pathlib import Path

import autolens as al
import autolens.plot as aplt

"""
__Project Paths__

`dataset/imaging/jwst_pl_smooth_base_two_band_no_noise/no_subhalo/wavebands/<band>/`, the layout the
multi-band pipelines read. Only `no_subhalo` is simulated: the diagnostic is about the smooth mass model.
"""
project_root = Path(__file__).resolve().parents[2]
dataset_root = project_root / "dataset" / "imaging"

dataset_name = "jwst_pl_smooth_base_two_band_no_noise"
dataset_type = "no_subhalo"
base_dataset_path = dataset_root / "jwst_pl_smooth_base_two_band" / dataset_type

redshift_lens = 0.5
redshift_source = 1.0

"""
__Base Case Model__

Copied from `jwst_pl_smooth_base_two_band.py`, where every choice is explained:

- 201 x 201 grid of 0.06" pixels, over-sampled 32 x 32 within 0.3" and 8 x 8 beyond.
- Gaussian PSF of FWHM 0.145" on a 21 x 21 kernel.
- 55 s exposure, sky 0.9 e-/s per pixel, noise seeds 1 (F150W) and 2 (F444W).
- `PowerLaw` (Einstein radius 1.926", slope 2.073, axis ratio 0.70 at 76.8 deg) + shear gamma_2 = 0.05.
- Two-Sersic lens light.
- Source: `Sersic` n = 1, r_e 0.10", axis ratio 0.68 at 50 deg, total flux 646 e-/s, centre (0.08", 0.06").
- The no-subhalo control carries the base case's negligible 1e-8 Msun subhalo at (-0.10", -1.90"), so
  its tracer matches the base case's exactly.

`mass_angle` is a Python float on purpose (`al.convert.ell_comps_from` converts an array angle in place).
"""
pixel_scales = 0.06
shape_native = (201, 201)

waveband_dict = {
    "F150W": {"noise_seed": 1},
    "F444W": {"noise_seed": 2},
}

exposure_time = 55.0
background_sky_level = 0.9
mask_radius = 3.5

grid = al.Grid2D.uniform(shape_native=shape_native, pixel_scales=pixel_scales)

over_sample_size = al.util.over_sample.over_sample_size_via_radial_bins_from(
    grid=grid,
    sub_size_list=[32, 8, 8],
    radial_list=[0.3, 0.6],
    centre_list=[(0.0, 0.0)],
)

grid = grid.apply_over_sampling(over_sample_size=over_sample_size)

psf_fwhm = 0.145
psf_sigma = psf_fwhm / (2.0 * np.sqrt(2.0 * np.log(2.0)))

psf = al.Convolver.from_gaussian(
    shape_native=(21, 21),
    pixel_scales=pixel_scales,
    sigma=psf_sigma,
    normalize=True,
)

mass_axis_ratio = 0.70
mass_angle = 76.8

mass = al.mp.PowerLaw(
    centre=(0.0, 0.0),
    einstein_radius=1.926,
    ell_comps=al.convert.ell_comps_from(axis_ratio=mass_axis_ratio, angle=mass_angle),
    slope=2.073,
)

shear = al.mp.ExternalShear(gamma_1=0.0, gamma_2=0.05)

subhalo_centre = (-0.10, -1.90)
subhalo_mass = 1.0e-8

lens_galaxy = al.Galaxy(
    redshift=redshift_lens,
    bulge=al.lp.Sersic(
        centre=(0.0, 0.0),
        ell_comps=(0.0, -0.05),
        intensity=250.0 * pixel_scales**2,
        effective_radius=0.60,
        sersic_index=3.0,
    ),
    envelope=al.lp.Sersic(
        centre=(0.0, 0.0),
        ell_comps=(0.02, -0.05),
        intensity=250.0 * pixel_scales**2,
        effective_radius=3.80,
        sersic_index=1.2,
    ),
    mass=mass,
    subhalo=al.mp.NFWMCRLudlowSph(
        centre=subhalo_centre,
        mass_at_200=subhalo_mass,
        redshift_object=redshift_lens,
        redshift_source=redshift_source,
    ),
    shear=shear,
)

source_centre = (0.08, 0.06)
source_total_flux = 646.0

source_profile = dict(
    centre=source_centre,
    ell_comps=al.convert.ell_comps_from(axis_ratio=0.68, angle=50.0),
    effective_radius=0.10,
    sersic_index=1.0,
)

fine_pixel_scale = 0.001
fine_half_width = 0.8


def intensity_for_total_flux(profile_cls, total_flux, **kwargs):
    """The base case's flux normalisation: integrate the unit-intensity profile on a 0.001" grid."""
    n_pix = int(round(2 * fine_half_width / fine_pixel_scale)) + 1
    fine_grid = al.Grid2D.uniform(
        shape_native=(n_pix, n_pix),
        pixel_scales=fine_pixel_scale,
        origin=kwargs["centre"],
        over_sample_size=1,
    )
    unit_image = profile_cls(intensity=1.0, **kwargs).image_2d_from(grid=fine_grid)
    unit_flux_per_arcsec2 = np.sum(unit_image.array) * fine_pixel_scale**2
    return total_flux * pixel_scales**2 / unit_flux_per_arcsec2


source_galaxy = al.Galaxy(
    redshift=redshift_source,
    bulge=al.lp.Sersic(
        intensity=intensity_for_total_flux(al.lp.Sersic, source_total_flux, **source_profile),
        **source_profile,
    ),
)

tracer = al.Tracer(galaxies=[lens_galaxy, source_galaxy])

"""
__Simulators__

As in the base case, except `add_poisson_noise_to_data=False`. `include_poisson_noise_in_noise_map=True`
(the default) keeps the noise map built from the seeded Poisson realisation, i.e. the base case's.
"""
simulator_dict = {
    waveband: al.SimulatorImaging(
        exposure_time=exposure_time,
        psf=psf,
        background_sky_level=background_sky_level,
        add_poisson_noise_to_data=False,
        include_poisson_noise_in_noise_map=True,
        noise_seed=props["noise_seed"],
    )
    for waveband, props in waveband_dict.items()
}

"""
__Simulate__

Each band gets `data.fits`, `noise_map.fits`, `psf.fits`, `info.json` (with `noise_added: false`) and the
true `tracer.json`, plus the usual dataset subplot.
"""
dataset_dict = {}

for waveband in waveband_dict:

    dataset_path = dataset_root / dataset_name / dataset_type / "wavebands" / waveband
    dataset_path.mkdir(parents=True, exist_ok=True)

    dataset = simulator_dict[waveband].via_tracer_from(tracer=tracer, grid=grid)
    dataset_dict[waveband] = dataset

    aplt.subplot_imaging_dataset(
        dataset=dataset,
        output_path=dataset_path,
        output_filename="subplot_dataset",
        output_format="png",
    )

    aplt.fits_imaging(
        dataset=dataset,
        data_path=dataset_path / "data.fits",
        psf_path=dataset_path / "psf.fits",
        noise_map_path=dataset_path / "noise_map.fits",
        overwrite=True,
    )

    al.output_to_json(obj=tracer, file_path=dataset_path / "tracer.json")

    with open(dataset_path / "info.json", "w") as f:
        json.dump(
            {
                "pixel_scale": pixel_scales,
                "mask_radius": mask_radius,
                "redshift_lens": redshift_lens,
                "redshift_source": redshift_source,
                "waveband": waveband,
                "exposure_time": exposure_time,
                "background_sky_level": background_sky_level,
                "psf_fwhm": psf_fwhm,
                "noise_added": False,
                "noise_map": "base case (jwst_pl_smooth_base_two_band), same noise seed",
                "mass_axis_ratio": mass_axis_ratio,
                "source_centre": list(source_centre),
                "source_caustic_position": "inside",
                "source_sersic_index": source_profile["sersic_index"],
                "source_effective_radius": source_profile["effective_radius"],
                "source_total_flux": source_total_flux,
                "subhalo_mass_at_200": subhalo_mass,
                "subhalo_centre": list(subhalo_centre),
            },
            f,
            indent=4,
        )

    print(f"Simulated {dataset_path.resolve()}")

"""
__Check Against The Base Case__

If the noisy base case is on disk, confirm that (a) the noise maps are identical and (b) the noisy data
minus the noise-free data, divided by the noise map, look like pure noise: mean ~0, standard deviation
~1 inside the mask. (a) shows the two fits use the same pixel weights. (b) shows this dataset is the
base case's model without its noise.
"""
mask = al.Mask2D.circular(
    shape_native=shape_native, pixel_scales=pixel_scales, radius=mask_radius
)

for waveband in waveband_dict:

    base_band_path = base_dataset_path / "wavebands" / waveband

    if not (base_band_path / "data.fits").exists():
        print(f"{waveband}: base case not on disk, skipping the comparison.")
        continue

    base_data = al.Array2D.from_fits(file_path=base_band_path / "data.fits", pixel_scales=pixel_scales)
    base_noise_map = al.Array2D.from_fits(
        file_path=base_band_path / "noise_map.fits", pixel_scales=pixel_scales
    )

    dataset = dataset_dict[waveband]
    noise_map_identical = np.array_equal(base_noise_map.native.array, dataset.noise_map.native.array)

    residual = (base_data.native.array - dataset.data.native.array) / dataset.noise_map.native.array
    residual = residual[~mask.array]

    print(
        f"{waveband}: noise map identical to base case: {noise_map_identical}; "
        f"(noisy - noise-free) / noise in the mask: mean {residual.mean():+.3f}, std {residual.std():.3f}"
    )

"""
__Positions__

The multiple-image positions of the source centre, as in the base case, for the position penalty of the
early SLaM stages.
"""
solver = al.PointSolver.for_grid(
    grid=grid, pixel_scale_precision=0.001, magnification_threshold=0.1
)

positions = solver.solve(tracer=tracer, source_plane_coordinate=source_centre)
positions = positions[np.all(np.isfinite(positions.array), axis=1)]

print(f"Positions: {positions}")

for waveband in waveband_dict:
    al.output_to_json(
        file_path=dataset_root / dataset_name / dataset_type / "wavebands" / waveband / "positions.json",
        obj=positions,
    )
