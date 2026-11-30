"""
Simulator: Two-Band Lens, Compact Smooth Source Inside vs Outside the Tangential Caustic
=======================================================================================

A phenomenological two-band (F150W, F444W) strong-lens simulation built to be *interpreted*, not to be
a realistic galaxy. The two bands differ in exactly one thing: where the source centre sits relative to
the tangential caustic.

- **F150W, inside:** the source sits inside the tangential caustic, so most of its light is imaged
  four times.
- **F444W, outside:** the source sits outside the tangential caustic, so most of its light is imaged
  only twice and is less magnified.

The source is compact, with a half-light radius (0.04") below the caustic's size (0.09" to 0.18" from
its centre), so it lies mostly on one side of the caustic: 88% of the F150W source's flux falls inside
it and 8% of the F444W source's. The profile is the same smooth Sersic (n = 1, exponential) in both
bands, with the same effective radius, ellipticity and total flux. Everything else is identical too:
pixel scale (0.06"), PSF (one Gaussian), noise (sky and exposure time) and lens light. Mass is shared because lensing is achromatic. A
difference in subhalo sensitivity between the bands, or a gain from fitting them jointly, can therefore
only come from the source position.

The mass model, redshifts, subhalo position, lens light, PSF and noise are those of
`jwst_pl_steep_smooth_two_band.py` (case 1 of this phenomenological series). The source has case 1's
smooth F444W shape (n = 1, axis ratio 0.68 at 50 degrees) at a 7.5x smaller size, in both bands, and
the two centres sit either side of case 1's centre.
The subhalo mass is swept over M_200 = 10^8.5 ... 10^11 Msun in 0.5 dex steps, with a matched no-subhalo
control. All dataset types share one noise realisation per band.

__Contents__

**Why The Caustic Matters:** The expected effect of the source position on subhalo detection.
**Project Paths:** Where the simulated datasets are written.
**Wavebands:** Pixel scale, PSF and noise, identical in both bands except the noise seed.
**Grid:** One shared 0.06" grid with radial over-sampling.
**PSF:** One Gaussian PSF used for both bands.
**Simulators:** One `SimulatorImaging` per band, differing only in noise seed.
**Mass Model:** Power law + external shear + NFW subhalo, shared by both bands.
**Lens Light:** Two Sersics, identical in both bands.
**Tangential Caustic:** The caustic of the smooth mass model, and where the two source centres sit.
**Source Light:** One smooth Sersic per band, identical except for its centre.
**Dataset Types:** No-subhalo control and M_200 = 10^8.5 ... 10^11 Msun.
**Simulate:** Ray-trace, convolve, add noise and output each band.
**Subhalo Signal:** Noise-free (subhalo - no subhalo) / noise per band and mass.
**Positions:** Multiple-image positions of each band's source centre.
"""
import json
import numpy as np
from matplotlib.path import Path as PolygonPath
from pathlib import Path

import autolens as al
import autolens.plot as aplt

"""
__Why The Caustic Matters__

A subhalo adds a small deflection, alpha_sub, which moves where each image pixel lands in the source
plane. To first order, the change in the lensed image is

    delta I(x) ~ - grad S(beta) . alpha_sub(x),

the source's surface-brightness gradient dotted with the subhalo deflection (Koopmans 2005,
arXiv:astro-ph/0501324; Vegetti & Koopmans 2009, arXiv:0805.0201). The subhalo sits on the arc at
(y, x) = (-0.10", -1.90"). How much source light, and how much gradient, is mapped onto that spot depends
on where the source sits relative to the tangential caustic:

- **Inside**, the source centre is imaged four times, in a cross around the lens. Two of the images lie
  on the arc either side of the subhalo, at about (-1.06", -1.67") and (1.29", -1.32"), so the subhalo
  sits between two bright, stretched images.
- **Outside**, the source centre is imaged only twice, at about (-1.77", -0.27") and (1.52", 1.56").
  The subhalo sees only the source's faint outer light, at lower magnification.

What sets the subhalo signal is how bright the source is, and how steep its gradient, where the
subhalo's position maps back to the source plane. A source just inside the caustic and one just outside
it, at the same distance, have nearly the same light there and give nearly the same signal. Only a
source small next to its distance from the caustic separates the two cases (see __Source Light__).
Whether the bands then differ in a fit with a pixelized source, and whether the two together beat either
alone, is what fits to these datasets measure.
"""

"""
__Project Paths__

Datasets are written to `dataset/imaging/<dataset_name>/<dataset_type>/wavebands/<band>/`, the layout
read by `scripts/subhalo_multiband/subhalo_multiband_mock_data_slam.py` and the HPC submit script.
"""
project_root = Path(__file__).resolve().parents[2]
dataset_root = project_root / "dataset" / "imaging"

dataset_name = "jwst_pl_smooth_caustic_offset_two_band"

redshift_lens = 0.5
redshift_source = 1.0

"""
__Wavebands__

The two bands are identical except for `noise_seed`: independent detectors give independent noise.
Each band's seed is fixed, so all dataset types of a band share the same noise realisation and
differences between dataset types are due to the subhalo alone.

The sky level (0.9 e-/s per 0.06" pixel) and exposure time (55 s) are those of case 1,
`jwst_pl_steep_smooth_two_band.py`, which set the exposure for a brightest-pixel S/N of ~50. The compact
source is fainter than case 1's (see __Source Light__), so its peak arc S/N is also ~50.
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

"""
__Grid__

Both bands share one 201 x 201 grid (~12" x 12") whose central pixel is at (0.0, 0.0). The lens core
uses a 32 x 32 sub-grid and everything beyond 0.3" uses 8 x 8 (0.0075" sub-pixels), as in case 1. That
resolves the lensed source: even for a source half this size (0.02"), 8 x 8 and 16 x 16 agree to
<= 0.14 sigma per pixel (sum (D/sigma)^2 <= 0.15 over the image; check in
`scripts/scratch/caustic_offset/converge_flux.py`).
"""
grid = al.Grid2D.uniform(shape_native=shape_native, pixel_scales=pixel_scales)

over_sample_size = al.util.over_sample.over_sample_size_via_radial_bins_from(
    grid=grid,
    sub_size_list=[32, 8, 8],
    radial_list=[0.3, 0.6],
    centre_list=[(0.0, 0.0)],
)

grid = grid.apply_over_sampling(over_sample_size=over_sample_size)

"""
__PSF__

A circular Gaussian with FWHM = 0.145" (the JWST F444W value), i.e. sigma = 0.0616", on a 21 x 21
kernel normalised to unit sum (`al.Convolver.from_gaussian`,
`PyAutoArray:autoarray/operators/convolver.py`). The same PSF is used for both bands.
"""
psf_fwhm = 0.145
psf_sigma = psf_fwhm / (2.0 * np.sqrt(2.0 * np.log(2.0)))

psf = al.Convolver.from_gaussian(
    shape_native=(21, 21),
    pixel_scales=pixel_scales,
    sigma=psf_sigma,
    normalize=True,
)

"""
__Simulators__

One `al.SimulatorImaging` per band (`PyAutoLens:autolens/imaging/simulator.py`), with Poisson noise from
source, lens and sky. They differ only in `noise_seed`.
"""
simulator_dict = {
    waveband: al.SimulatorImaging(
        exposure_time=exposure_time,
        psf=psf,
        background_sky_level=background_sky_level,
        add_poisson_noise_to_data=True,
        noise_seed=props["noise_seed"],
    )
    for waveband, props in waveband_dict.items()
}

"""
__Mass Model__

The elliptical power law and external shear of case 1 (Einstein radius 1.926", slope 2.073). The
subhalo is a spherical NFW with a Ludlow et al. 2016 mass-concentration relation
(`al.mp.NFWMCRLudlowSph`, `PyAutoGalaxy:autogalaxy/profiles/mass/dark/nfw_mcr.py`) at the lens
redshift, at (y, x) = (-0.10, -1.90) on the arc.
"""
mass = al.mp.PowerLaw(
    centre=(0.0, 0.0),
    einstein_radius=1.926,
    ell_comps=(0.011517, -0.023202),
    slope=2.073,
)

shear = al.mp.ExternalShear(gamma_1=0.0, gamma_2=0.05)

subhalo_centre = (-0.10, -1.90)

"""
__Lens Light__

The two-Sersic lens light (bulge + envelope) of case 1, identical in both bands. Surface brightnesses are
in e-/s/arcsec^2 at the effective radius, converted to e-/s per 0.06" pixel.
"""
lens_bulge = al.lp.Sersic(
    centre=(0.0, 0.0),
    ell_comps=(0.0, -0.05),
    intensity=250.0 * pixel_scales**2,
    effective_radius=0.60,
    sersic_index=3.0,
)
lens_envelope = al.lp.Sersic(
    centre=(0.0, 0.0),
    ell_comps=(0.02, -0.05),
    intensity=250.0 * pixel_scales**2,
    effective_radius=3.80,
    sersic_index=1.2,
)


def lens_galaxy_from(subhalo_mass):
    return al.Galaxy(
        redshift=redshift_lens,
        bulge=lens_bulge,
        envelope=lens_envelope,
        mass=mass,
        subhalo=al.mp.NFWMCRLudlowSph(
            centre=subhalo_centre,
            mass_at_200=subhalo_mass,
            redshift_object=redshift_lens,
            redshift_source=redshift_source,
        ),
        shear=shear,
    )


"""
__Tangential Caustic__

The tangential caustic of the smooth mass model (no subhalo), from `al.LensCalc`
(`PyAutoGalaxy:autogalaxy/operate/lens_calc.py`) on a 0.005" evaluation grid. It is a four-cusp diamond
around the lens centre, 0.086" to 0.181" from its centre, with cusps at polar angles of about 35, 126,
-145 and -54 degrees (measured from +x towards +y).

Case 1's source centre, (0.08", 0.06"), lies at 0.100" from the lens centre at 53 degrees, between the
35-degree cusp and the fold, and the caustic crosses that line at 0.100": the case 1 centre is on the
caustic. The two centres here lie on the same line, 0.07" either side of it:

| band  | position | centre (y, x)    | distance from lens centre |
|-------|----------|------------------|---------------------------|
| F150W | inside   | (0.024", 0.018") | 0.03"                     |
| F444W | outside  | (0.136", 0.102") | 0.17"                     |

The offset is 70% of the caustic's radius in that direction and 1.75 times the source's 0.04" effective
radius, so each source lies mostly on its own side (see __Source Light__). For the no-subhalo tracer and
every subhalo mass, the inside centre has four images and the outside centre two.

The block below recomputes the caustic and checks each centre is on the intended side, so editing the
mass model or the centres cannot silently swap them.
"""
smooth_tracer = al.Tracer(
    galaxies=[
        al.Galaxy(redshift=redshift_lens, mass=mass, shear=shear),
        al.Galaxy(redshift=redshift_source),
    ]
)

tangential_caustic_list = al.LensCalc.from_tracer(tracer=smooth_tracer).tangential_caustic_list_from(
    grid=grid, pixel_scale=0.005
)

source_dict = {
    "F150W": dict(position="inside", centre=(0.024, 0.018)),
    "F444W": dict(position="outside", centre=(0.136, 0.102)),
}

caustic_polygon = PolygonPath(np.asarray(tangential_caustic_list[0]))

for waveband, source in source_dict.items():
    is_inside = caustic_polygon.contains_point(source["centre"])
    if is_inside != (source["position"] == "inside"):
        raise ValueError(
            f"{waveband} source centre {source['centre']} is not {source['position']} the tangential caustic."
        )

"""
__Source Light__

One Sersic per band with the same profile: n = 1 (exponential), r_e = 0.04", axis ratio 0.68 at 50
degrees, and the same total flux, `source_total_flux` (e-/s). Only the centre differs. A standard
`al.lp.Sersic` is used: unlike case 1's n = 4 source, an n = 1 profile has no central cusp, so it needs
no core for the simulation to converge.

*Why 0.04" and 0.07".* The source has to be small next to its distance from the caustic for its position
to matter. A noise-free scan (`scripts/scratch/caustic_offset/scan_size_offset.py`), with the flux of
each set-up scaled to a peak arc S/N of 50, gave the fraction of each band's source flux inside the
caustic and the ratio of the inside to the outside subhalo signal at M_200 = 10^10 Msun:

| r_e   | offset | flux inside caustic (F150W / F444W) | subhalo signal ratio |
|-------|--------|-------------------------------------|----------------------|
| 0.04" | 0.03"  | 0.73 / 0.24                         | 0.97                 |
| 0.04" | 0.05"  | 0.83 / 0.14                         | 1.17                 |
| 0.04" | 0.07"  | 0.88 / 0.08                         | 1.34                 |
| 0.06" | 0.07"  | 0.74 / 0.12                         | 1.14                 |
| 0.08" | 0.03"  | 0.50 / 0.26                         | 0.90                 |
| 0.10" | 0.07"  | 0.49 / 0.15                         | 1.08                 |

Earlier versions of this case used r_e = 0.30" with 0.03" offsets, which gave both bands nearly the same
ring and the same signal, and then r_e = 0.02" (signal ratio ~2), a third of an image pixel and
unrealistically small. 0.04" (~320 pc at z = 1) is a compact star-forming clump whose half-light diameter
is larger than a pixel. The price is that the centres sit well inside and well outside the caustic, not
just either side of it.

*Why 180 e-/s.* At case 1's 500 e-/s the compact, highly magnified source would be far brighter than
case 1's arcs. A total flux of 180 e-/s, the same in both bands, gives the brighter band a peak arc S/N
of ~50, as in case 1.

`intensity_for_total_flux` sets the `intensity` by integrating the profile numerically on a fine
(0.001") grid. The image is linear in `intensity`, and numerical integration avoids depending on the profile's
internal normalisation convention. The two bands' profiles differ only by a shift, so they get the same
intensity.
"""
source_total_flux = 180.0

source_profile = dict(
    ell_comps=al.convert.ell_comps_from(axis_ratio=0.68, angle=50.0),
    effective_radius=0.04,
    sersic_index=1.0,
)

fine_pixel_scale = 0.001
fine_half_width = 0.5


def intensity_for_total_flux(profile_cls, total_flux, **kwargs):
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


def source_galaxy_from(waveband):
    kwargs = dict(centre=source_dict[waveband]["centre"], **source_profile)

    return al.Galaxy(
        redshift=redshift_source,
        bulge=al.lp.Sersic(
            intensity=intensity_for_total_flux(al.lp.Sersic, source_total_flux, **kwargs),
            **kwargs,
        ),
    )


"""
__Dataset Types__

A no-subhalo control (subhalo mass 1e-8 Msun, following the parent simulators) and six subhalo masses,
M_200 = 10^8.5, 10^9.0, ..., 10^11.0 Msun. Dataset type names carry log10(M_200), e.g. `subhalo_m9.5`.
"""
log10_mass_list = [8.5, 9.0, 9.5, 10.0, 10.5, 11.0]

dataset_type_dict = {"no_subhalo": 1.0e-8}
dataset_type_dict.update(
    {f"subhalo_m{log10_mass:.1f}": 10.0**log10_mass for log10_mass in log10_mass_list}
)

"""
__Simulate__

For each dataset type and band: build the tracer, simulate, and write `data.fits`, `noise_map.fits`,
`psf.fits`, `info.json` and the true `tracer.json`, plus the noise-free image, the lens-subtracted data
and a source-plane image with the tangential caustic overlaid. Both bands' source-plane images are
centred on the case 1 centre, (0.08", 0.06"), so the offset between them is visible.
"""


def convolved_image_from(obj):
    """
    Noise-free, PSF-convolved image of a galaxy or tracer, trimmed back to the grid's shape.
    """
    image = obj.padded_image_2d_from(grid=grid, psf_shape_2d=psf.kernel.shape_native)
    image = psf.convolved_image_from(image=image, blurring_image=None)
    return image.trimmed_after_convolution_from(kernel_shape=psf.kernel.shape_native)


source_plane_grid = al.Grid2D.uniform(
    shape_native=(200, 200), pixel_scales=0.003, origin=(0.08, 0.06), over_sample_size=1
)

tracer_dict = {}

for dataset_type, subhalo_mass in dataset_type_dict.items():

    dataset_list = []

    for waveband in waveband_dict:

        dataset_path = dataset_root / dataset_name / dataset_type / "wavebands" / waveband
        dataset_path.mkdir(parents=True, exist_ok=True)

        lens_galaxy = lens_galaxy_from(subhalo_mass=subhalo_mass)
        source_galaxy = source_galaxy_from(waveband=waveband)

        tracer = al.Tracer(galaxies=[lens_galaxy, source_galaxy])
        tracer_dict[(dataset_type, waveband)] = tracer

        tracer_image = tracer.image_2d_from(grid=grid)
        aplt.plot_array(
            array=tracer_image,
            title=f"{waveband} Tracer Image",
            output_path=dataset_path,
            output_filename="image_2d",
            output_format="png",
        )
        al.output_to_fits(
            values=tracer_image.native_for_fits,
            file_path=dataset_path / "image_2d.fits",
            overwrite=True,
        )

        aplt.plot_array(
            array=source_galaxy.image_2d_from(grid=source_plane_grid),
            title=f"{waveband} Source Plane ({source_dict[waveband]['position']} caustic)",
            output_path=dataset_path,
            output_filename="source_plane",
            output_format="png",
            lines=tangential_caustic_list,
        )

        dataset = simulator_dict[waveband].via_tracer_from(tracer=tracer, grid=grid)
        dataset_list.append(dataset)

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
                    "source_centre": list(source_dict[waveband]["centre"]),
                    "source_caustic_position": source_dict[waveband]["position"],
                    "source_sersic_index": source_profile["sersic_index"],
                    "source_effective_radius": source_profile["effective_radius"],
                    "source_total_flux": source_total_flux,
                    "subhalo_mass_at_200": subhalo_mass,
                    "subhalo_centre": list(subhalo_centre),
                },
                f,
                indent=4,
            )

        lens_image = convolved_image_from(obj=lens_galaxy)
        data_no_lens = dataset.data - lens_image

        aplt.plot_array(
            array=data_no_lens,
            title=f"{waveband} Data No Lens",
            output_path=dataset_path,
            output_filename="data_no_lens",
            output_format="png",
        )
        al.output_to_fits(
            values=data_no_lens.native_for_fits,
            file_path=dataset_path / "data_no_lens.fits",
            overwrite=True,
        )

        source_signal_to_noise = (data_no_lens / dataset.noise_map).native.array
        print(
            f"{dataset_type} {waveband}: peak arc S/N per pixel (lens subtracted) = "
            f"{np.max(source_signal_to_noise):.1f}, pixels with S/N > 3 = "
            f"{np.sum(source_signal_to_noise > 3.0)}"
        )

    aplt.subplot_imaging_dataset_list(
        dataset_list=dataset_list,
        output_path=dataset_root / dataset_name / dataset_type,
        output_filename="subplot_dataset_combined",
        output_format="png",
    )
    print(f"Simulated {(dataset_root / dataset_name / dataset_type).resolve()}")

"""
__Subhalo Signal__

For every subhalo mass and band, the noise-free, PSF-convolved difference between the subhalo and
no-subhalo images, divided by the noise-map. Comparing F150W (inside) with F444W (outside) at fixed mass
isolates the effect of the source position, because everything else is the same.

`sum (D/sigma)^2` is the chi-squared a model with the true source and the smooth mass would leave. It is
an upper bound on the detection signal: the untruncated NFW also slightly changes the deflection around
the whole ring, and a refit macro model and source absorb part of the difference.
"""
no_subhalo_image_dict = {
    waveband: convolved_image_from(obj=tracer_dict[("no_subhalo", waveband)])
    for waveband in waveband_dict
}

print(f"\n{'dataset_type':<15} {'band':<6} {'max |D|/sigma':>14} {'sum (D/sigma)^2':>16}")

for dataset_type in dataset_type_dict:

    if dataset_type == "no_subhalo":
        continue

    for waveband in waveband_dict:

        output_path = dataset_root / dataset_name / dataset_type / "wavebands" / waveband

        noise_map = al.Array2D.from_fits(
            file_path=output_path / "noise_map.fits", pixel_scales=pixel_scales
        )

        image_subhalo = convolved_image_from(obj=tracer_dict[(dataset_type, waveband)])

        signal = al.Array2D.no_mask(
            values=(
                image_subhalo.native.array - no_subhalo_image_dict[waveband].native.array
            )
            / noise_map.native.array,
            pixel_scales=pixel_scales,
        )

        aplt.plot_array(
            array=signal,
            title=f"{waveband} {dataset_type} (subhalo - no subhalo) / noise",
            output_path=output_path,
            output_filename="subhalo_signal",
            output_format="png",
            symmetric=True,
        )

        print(
            f"{dataset_type:<15} {waveband:<6} {np.max(np.abs(signal.native.array)):>14.2f} "
            f"{np.sum(signal.native.array ** 2):>16.1f}"
        )

"""
__Positions__

The multiple-image positions of each band's source centre, solved in the image plane with
`al.PointSolver` (`PyAutoLens:autolens/point/solver/point_solver.py`), for the positions likelihood in
the early (parametric) SLaM stages. Unlike case 1, the bands have different source centres, so each band
gets its own positions: four for the inside band, two for the outside band. The
pipeline reads the reference band's (the first in `--bands`).
"""
solver = al.PointSolver.for_grid(
    grid=grid, pixel_scale_precision=0.001, magnification_threshold=0.1
)

for dataset_type in dataset_type_dict:

    for waveband in waveband_dict:

        positions = solver.solve(
            tracer=tracer_dict[(dataset_type, waveband)],
            source_plane_coordinate=source_dict[waveband]["centre"],
        )
        positions = positions[np.all(np.isfinite(positions.array), axis=1)]

        print(f"{dataset_type} {waveband} ({source_dict[waveband]['position']}) positions: {positions}")

        al.output_to_json(
            file_path=dataset_root / dataset_name / dataset_type / "wavebands" / waveband / "positions.json",
            obj=positions,
        )
