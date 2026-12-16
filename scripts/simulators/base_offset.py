"""
Simulator: Base Offset, the Base Lens With the Second Band's Source Outside the Caustic
=======================================================================================

The `base_base` lens (`scripts/simulators/base_base.py`) with a single change: the source in the second
waveband has its centre outside the tangential caustic, at (-0.150", 0.260") instead of (-0.048", 0.083").

There are two wavebands, `base` and `offset`. `base` is exactly a `base_base` band. `offset` has the same
lens, lens light, PSF, sky and exposure time, and the same source centre, axis ratio and position angle;
only its source's centre differs. The noise seeds
are 1 and 2, as in `base_base`. Comparing a `base` + `offset` joint fit with `base_base`'s `base_1` +
`base_2` isolates what a change of source morphology between bands adds to the subhalo detection.

The `offset` source lies on the same line from the lens centre as the `base` source (polar
angle -30 degrees), but at 0.300" instead of 0.095": 0.109" beyond the caustic, which crosses
that line at 0.191". That is about one effective radius, so 90% of its flux falls outside the
caustic and its centre is imaged twice, not four times. The two bands' arcs therefore cover
different parts of the image plane, as when a source's emission in two bands comes from
different regions (e.g. a star-forming clump offset from the stellar disc).

*Source flux per band.* Each band's source flux is set separately, to the same expected peak arc S/N of
50, so the bands differ in source morphology, not depth (see __Source Light__). The script also prints
the peak S/N the second band would have at the `base` band's total flux.

Every dataset type and band is written **twice**, from one noisy observation, to the same folder:

- `data.fits`: the observation, lens light included.
- `data_subtracted.fits`: the same observation minus the noise-free, PSF-convolved lens light.

The observation is always simulated with the lens light present, so the Poisson noise in both files
includes the lens's photons, as it would in a real image. `noise_map.fits` is therefore the same for
both and belongs to both.

Dataset types: a no-subhalo control and an NFW subhalo of M_200 = 10^9.0, 10^9.5 and 10^10.0 Msun at
the same position as in `base_base` (the brightest lensed image of the source centre in the `base` band).
The `offset` band's arcs pass that position faintly (expected S/N ~5, printed by the script), so the
subhalo perturbs mainly the `base` band's arcs.

Parameter choices and the literature behind them:

| quantity              | value                          | source                                                  |
|-----------------------|--------------------------------|---------------------------------------------------------|
| z_lens, z_source      | 0.5, 1.0                       | user                                                    |
| pixel scale, PSF FWHM | 0.05", 0.10"                   | user (ACS/WFC pixel; F814W-like PSF)                    |
| exposure time         | 2100 s                         | one HST orbit in F814W, as in SLACS (Bolton et al. 2008)|
| sky                   | 0.10 e-/s/pixel                | ACS Instrument Handbook, WFC F814W average sky          |
| ePL                   | theta_E 1.5", slope 2.08, q 0.80 | user                                                  |
| shear                 | 0.05 at 120 deg                | user (magnitude); angle chosen, see __Mass Model__      |
| lens light            | n = 4, R_e 2.0", total 600 e-/s | see __Lens Light__                                    |
| source, `base`        | n = 1, r_e 0.10", q 0.70       | user (as `base_base`)                                   |
| source, `offset`      | as `base`, centre (-0.150", 0.260") | user (outside the caustic); position chosen, see __Tangential Caustic__ |
| source flux           | peak arc S/N 50 in each band   | user                                                    |

__Contents__

**Project Paths:** Where the datasets are written.
**Observation:** Pixel scale, exposure time, sky, and the two wavebands' noise seeds and sources.
**Grid:** A 0.05" grid with radial over-sampling.
**PSF:** A Gaussian with FWHM 0.1".
**Simulators:** One `SimulatorImaging` per band, differing only in noise seed (the source differs
through the tracer).
**Mass Model:** The ePL and external shear, and why the shear angle is 120 degrees.
**Lens Light:** A de Vaucouleurs Sersic aligned with the mass, and its size and flux.
**Tangential Caustic:** The caustic, and the check that the source is inside it.
**Source Light:** The source of each band, and its flux set by a peak arc S/N of 50.
**Subhalo Position:** The brightest image of the source centre.
**Dataset Types:** No-subhalo control and M_200 = 10^9.0, 10^9.5, 10^10.0 Msun.
**Simulate:** Ray-trace, convolve, add noise, write `data.fits` and `data_subtracted.fits`.
**Subhalo Signal:** Noise-free (subhalo - no subhalo) / noise per mass and band.
**Positions:** Multiple-image positions of the source centre.
"""
import json
import numpy as np
from matplotlib.path import Path as PolygonPath
from pathlib import Path
from scipy.special import gamma

import autolens as al
import autolens.plot as aplt

"""
__Project Paths__

Datasets are written to `dataset/imaging/base_offset/<dataset_type>/wavebands/<band>/`, the layout read
by `scripts/subhalo_multiband/` and the HPC submit script. Each band folder has `data.fits`,
`data_subtracted.fits`, `noise_map.fits`, `psf.fits`, `info.json`, `tracer.json` and `positions.json`.
"""
project_root = Path(__file__).resolve().parents[2]
dataset_root = project_root / "dataset" / "imaging"

dataset_name = "base_offset"

redshift_lens = 0.5
redshift_source = 1.0

"""
__Observation__

*Exposure time.* 2100 s, one HST orbit. SLACS took one orbit of ACS/WFC F814W imaging per candidate
(Bolton et al. 2008, arXiv:0805.1931), about 2100-2200 s after overheads (e.g. 2128 s for
SDSS J1430+4105; Eichner et al. 2013, arXiv:1209.2140).

*Sky.* 0.10 e-/s per 0.05" pixel. This is the ACS Instrument Handbook's average sky rate for WFC F814W
(average zodiacal light and earthshine, ~0.104 e-/s/pixel; ACS IHB chapter 9). ACS ISR 2012-04 and
2022-01 find measured skies slightly below the ETC's predictions, so 0.10 is a typical value, not a
best case.

*Wavebands.* `base` is a `base_base` band (n = 1, r_e 0.10"); `offset` has source centre (-0.150", 0.260"), outside the caustic. They also
differ in `noise_seed`. Each band's seed is fixed, so all dataset types of a band share the same
noise realisation: differences between dataset types are due to the subhalo alone.
"""
pixel_scales = 0.05
shape_native = (201, 201)

exposure_time = 2100.0
background_sky_level = 0.10
waveband_dict = {
    "base": {
        "noise_seed": 1,
        "source_sersic_index": 1.0,
        "source_effective_radius": 0.10,
        "source_centre": (-0.048, 0.083),
        "source_caustic_position": "inside",
    },
    "offset": {
        "noise_seed": 2,
        "source_sersic_index": 1.0,
        "source_effective_radius": 0.10,
        "source_centre": (-0.150, 0.260),
        "source_caustic_position": "outside",
    },
}

reference_band = "base"

mask_radius = 3.0

"""
__Grid__

A 201 x 201 grid (~10" x 10") with its central pixel at (0.0, 0.0). The lens core uses a 32 x 32
sub-grid (the de Vaucouleurs cusp) and everything beyond 0.3" uses 8 x 8 (0.006" sub-pixels), as in the
JWST two-band simulators. 8 x 8 is converged there for n = 1 sources down to r_e 0.04"
(`scripts/scratch/caustic_offset/converge_flux.py`).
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

A circular Gaussian with FWHM = 0.10", i.e. sigma = 0.0425" (0.85 pixels), on a 21 x 21 kernel
normalised to unit sum (`al.Convolver.from_gaussian`, `PyAutoArray:autoarray/operators/convolver.py`).
"""
psf_fwhm = 0.10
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
source, lens and sky. They differ only in `noise_seed`; the source differs through each band's tracer.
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

An elliptical power law with Einstein radius 1.5", slope 2.08 and axis ratio 0.80 at position angle
45 degrees, plus an external shear of magnitude 0.05.

*The shear angle.* With the mass fixed, the shear angle sets how the two quadrupoles combine. At this
mass angle they cancel at a shear angle of 45 degrees and add at 135 degrees
(`scripts/scratch/base_base/caustic_scan.py`):

| shear angle | caustic, distance from centre |
|-------------|-------------------------------|
| 45 deg      | 0.030" - 0.066"               |
| 0 / 90 deg  | 0.123" - 0.271"               |
| 120 deg     | 0.169" - 0.377"               |
| 135 deg     | 0.177" - 0.392"               |

120 degrees, 15 degrees off the fully adding orientation, gives a caustic large enough for an
r_e = 0.10" source to sit mostly inside it. It also leaves shear and mass not exactly aligned, as in
real lenses, which keeps the two separable in a fit.

`mass_angle` is a Python float on purpose: `al.convert.ell_comps_from` converts a NumPy-array `angle`
to radians in place (`PyAutoGalaxy:autogalaxy/convert.py`).
"""
mass_axis_ratio = 0.80
mass_angle = 45.0
mass_ell_comps = al.convert.ell_comps_from(axis_ratio=mass_axis_ratio, angle=mass_angle)

mass = al.mp.PowerLaw(
    centre=(0.0, 0.0),
    einstein_radius=1.5,
    ell_comps=mass_ell_comps,
    slope=2.08,
)

shear_magnitude = 0.05
shear_angle = 120.0
gamma_1, gamma_2 = al.convert.shear_gamma_1_2_from(magnitude=shear_magnitude, angle=shear_angle)

shear = al.mp.ExternalShear(gamma_1=gamma_1, gamma_2=gamma_2)

"""
__Lens Light__

One `al.lp.Sersic` with n = 4 (de Vaucouleurs), at the mass centre with the mass's ellipticity (axis
ratio 0.80 at 45 degrees).

*Sersic normalisation.* PyAutoGalaxy evaluates the Sersic on the eccentric radius
sqrt(q x'^2 + y'^2 / q) (`PyAutoGalaxy:autogalaxy/profiles/geometry_profiles.py`), so
`effective_radius` is the circularised (intermediate-axis) half-light radius. The total flux is then
the circular formula 2 pi n I_e R_e^2 e^b b^(-2n) Gamma(2n), with no factor of q (checked numerically
in `scripts/scratch/base_base/source_scan.py`). The same holds for the source. SLACS also quotes
intermediate-axis radii (Bolton et al. 2008).

*Effective radius: 2.0".* The SLACS lenses' Einstein radii are typically ~R_e/2 (Koopmans et al.
2006, arXiv:astro-ph/0601628; Bolton et al. 2008). At z ~ 0.5 the BELLS lenses have larger
theta_E / R_e (Brownstein et al. 2012, arXiv:1112.3683), because lenses further away have smaller
apparent sizes. R_e = 2.0" gives theta_E / R_e = 0.75, between the two samples, and ~12 kpc at
z = 0.5. That is large but appropriate for a lens this massive: theta_E = 1.5" with z_s = 1.0 implies
an SIS velocity dispersion of ~350 km/s.

*Total flux: 600 e-/s.* With the ACS/WFC F814W AB zero point of ~25.94 (STScI ACS zero points), this is
F814W(AB) ~ 19.0. That is the bright end of the BOSS CMASS sample (17.5 < i < 19.9) from which BELLS
lenses at z ~ 0.5 were selected (Brownstein et al. 2012).
"""
lens_light_effective_radius = 2.0
lens_light_sersic_index = 4.0
lens_light_total_flux = 600.0


def sersic_intensity_for_total_flux(total_flux, sersic_index, effective_radius):
    """
    The `intensity` (e- / s per pixel at the effective radius) of an `al.lp.Sersic` with this total flux
    (e-/s). Circular formula, valid for any axis ratio because `effective_radius` is circularised.
    """
    sersic_constant = al.lp.Sersic(
        sersic_index=sersic_index, effective_radius=effective_radius
    ).sersic_constant
    unit_flux_per_arcsec2 = (
        2.0
        * np.pi
        * sersic_index
        * effective_radius**2
        * np.exp(sersic_constant)
        * sersic_constant ** (-2.0 * sersic_index)
        * gamma(2.0 * sersic_index)
    )
    return total_flux * pixel_scales**2 / unit_flux_per_arcsec2


lens_light = al.lp.Sersic(
    centre=(0.0, 0.0),
    ell_comps=mass_ell_comps,
    intensity=sersic_intensity_for_total_flux(
        total_flux=lens_light_total_flux,
        sersic_index=lens_light_sersic_index,
        effective_radius=lens_light_effective_radius,
    ),
    effective_radius=lens_light_effective_radius,
    sersic_index=lens_light_sersic_index,
)


def lens_galaxy_from(subhalo_mass):
    return al.Galaxy(
        redshift=redshift_lens,
        bulge=lens_light,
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

The tangential critical curve and caustic of the smooth mass model, from `al.LensCalc`
(`PyAutoGalaxy:autogalaxy/operate/lens_calc.py`) on a 0.005" evaluation grid.

The source centre is (-0.048", 0.083"): along polar angle -30 degrees, halfway (0.095") to the caustic,
which lies 0.191" from the lens centre in that direction. That is inside the caustic but not at its
centre, and away from both cusps and folds. It is imaged four times. This is the `base` band's centre.

The `offset` band's centre, (-0.150", 0.260"), lies on the same line at 0.300" from the lens centre:
0.109" (about one r_e) beyond the caustic. A noise-free scan along the line
(`scripts/scratch/base_variants/offset_scan.py`), with the flux set to peak arc S/N 50 each time:

| distance | flux inside caustic | images | expected S/N at the subhalo |
|----------|---------------------|--------|-----------------------------|
| 0.095"   | 0.75                | 4      | 50.0                        |
| 0.250"   | 0.20                | 2      | 10.7                        |
| 0.300"   | 0.10                | 2      | 5.0                         |
| 0.360"   | 0.04                | 2      | 1.9                         |

0.300" puts 90% of the flux outside while the arcs still reach the subhalo's image. Further out gains
little outside flux and the arcs leave the subhalo.

The block below checks each band's centre is on its intended side of the caustic, so editing the mass
model or the centres cannot silently move one across.
"""
smooth_tracer = al.Tracer(
    galaxies=[
        al.Galaxy(redshift=redshift_lens, mass=mass, shear=shear),
        al.Galaxy(redshift=redshift_source),
    ]
)

lens_calc = al.LensCalc.from_tracer(tracer=smooth_tracer)

tangential_caustic_list = lens_calc.tangential_caustic_list_from(grid=grid, pixel_scale=0.005)
tangential_critical_curve_list = lens_calc.tangential_critical_curve_list_from(
    grid=grid, pixel_scale=0.005
)

tangential_caustic = np.asarray(tangential_caustic_list[0])

source_centre = waveband_dict[reference_band]["source_centre"]

caustic_polygon = PolygonPath(tangential_caustic)

for waveband, props in waveband_dict.items():
    is_inside = caustic_polygon.contains_point(props["source_centre"])
    if is_inside != (props["source_caustic_position"] == "inside"):
        raise ValueError(
            f"{waveband} source centre {props['source_centre']} is not "
            f"{props['source_caustic_position']} the tangential caustic."
        )

caustic_radius = np.hypot(tangential_caustic[:, 0], tangential_caustic[:, 1])
print(
    f"Tangential caustic {caustic_radius.min():.3f}\" - {caustic_radius.max():.3f}\" from the lens centre."
)

"""
__Source Light__

One `al.lp.Sersic` per band, both at the source centre with axis ratio 0.70 at 30 degrees:

- `base`: n = 1 (exponential), r_e = 0.10" (circularised; ~0.8 kpc at z = 1), as in `base_base`;
- `offset`: the same n = 1, r_e = 0.10" source, centred at (-0.150", 0.260"), outside the caustic.

*Flux.* Set separately in each band so that the brightest pixel of that band's lensed source has an
expected S/N of 50, where the noise includes the source, lens light and sky photons:

    S/N = F a t / sqrt((F a + L + B) t),

with `a` the PSF-convolved lensed image of a unit-flux source, `L` the convolved lens light and `B` the
sky (all e-/s per pixel). S/N rises monotonically with F, so a bisection finds it. The flux is rounded to
0.1 e-/s, so the realised peak is within ~0.1 of 50 before noise. The `base` band reproduces
`base_base`'s 20.6 e-/s.

Matching the peak S/N, rather than the total flux, keeps the two bands at the same depth, so a joint fit
tests the change of morphology alone. The alternative is printed: the second band's peak S/N at the
`base` band's total flux.
"""
target_peak_signal_to_noise = 50.0

source_profile_dict = {
    waveband: dict(
        centre=props["source_centre"],
        ell_comps=al.convert.ell_comps_from(axis_ratio=0.70, angle=30.0),
        effective_radius=props["source_effective_radius"],
        sersic_index=props["source_sersic_index"],
    )
    for waveband, props in waveband_dict.items()
}


def convolved_image_from(obj):
    """
    Noise-free, PSF-convolved image of a galaxy or tracer, trimmed back to the grid's shape.
    """
    image = obj.padded_image_2d_from(grid=grid, psf_shape_2d=psf.kernel.shape_native)
    image = psf.convolved_image_from(image=image, blurring_image=None)
    return image.trimmed_after_convolution_from(kernel_shape=psf.kernel.shape_native)


def source_galaxy_from(total_flux, source_profile):
    return al.Galaxy(
        redshift=redshift_source,
        bulge=al.lp.Sersic(
            intensity=sersic_intensity_for_total_flux(
                total_flux=total_flux,
                sersic_index=source_profile["sersic_index"],
                effective_radius=source_profile["effective_radius"],
            ),
            **source_profile,
        ),
    )


lens_light_image = convolved_image_from(
    obj=al.Galaxy(redshift=redshift_lens, bulge=lens_light)
).native.array


def expected_signal_to_noise_from(arc_image):
    return (arc_image * exposure_time) / np.sqrt(
        (arc_image + lens_light_image + background_sky_level) * exposure_time
    )


def source_total_flux_from(unit_arc_image):
    """
    The source total flux (e-/s, rounded to 0.1) whose lensed image has an expected peak S/N of 50.
    """
    flux_low, flux_high = 0.1, 1.0e5
    for _ in range(100):
        flux_mid = np.sqrt(flux_low * flux_high)
        if expected_signal_to_noise_from(flux_mid * unit_arc_image).max() < target_peak_signal_to_noise:
            flux_low = flux_mid
        else:
            flux_high = flux_mid
    return round(float(flux_mid), 1)


unit_arc_image_dict = {}
source_total_flux_dict = {}
expected_arc_signal_to_noise_dict = {}

for waveband, source_profile in source_profile_dict.items():

    unit_arc_image_dict[waveband] = convolved_image_from(
        obj=al.Tracer(
            galaxies=[
                al.Galaxy(redshift=redshift_lens, mass=mass, shear=shear),
                source_galaxy_from(total_flux=1.0, source_profile=source_profile),
            ]
        )
    ).native.array

    source_total_flux_dict[waveband] = source_total_flux_from(unit_arc_image_dict[waveband])
    expected_arc_signal_to_noise_dict[waveband] = expected_signal_to_noise_from(
        source_total_flux_dict[waveband] * unit_arc_image_dict[waveband]
    )

    print(
        f"{waveband}: source total flux {source_total_flux_dict[waveband]} e-/s "
        f"(F814W AB ~{25.94 - 2.5 * np.log10(source_total_flux_dict[waveband]):.1f}): expected peak arc S/N "
        f"{expected_arc_signal_to_noise_dict[waveband].max():.1f}, pixels with expected S/N > 3 = "
        f"{np.sum(expected_arc_signal_to_noise_dict[waveband] > 3.0)}"
    )

equal_flux_peak = expected_signal_to_noise_from(
    source_total_flux_dict[reference_band] * unit_arc_image_dict["offset"]
).max()
print(
    f"At the {reference_band} band's total flux ({source_total_flux_dict[reference_band]} e-/s) the offset band's "
    f"expected peak arc S/N would be {equal_flux_peak:.1f}; lens peak S/N "
    f"{np.max(lens_light_image * exposure_time / np.sqrt((lens_light_image + background_sky_level) * exposure_time)):.1f}"
)

expected_arc_signal_to_noise = expected_arc_signal_to_noise_dict[reference_band]

"""
__Subhalo Position__

The subhalo sits where it does in `base_base`: on the brightest lensed image of the source centre in
the `base` band (identical to a `base_base` band), so the subhalo is the same in both cases. That is
the image of the smooth tracer
(solved with `al.PointSolver`, `PyAutoLens:autolens/point/solver/point_solver.py`) whose pixel has the
highest expected arc S/N, rounded to 0.001". All four images have arc S/N 46-50, so the choice matters
little; taking the brightest puts the subhalo where the data constrain it best.
"""
solver = al.PointSolver.for_grid(
    grid=grid, pixel_scale_precision=0.001, magnification_threshold=0.1
)

smooth_image_positions = solver.solve(
    tracer=smooth_tracer, source_plane_coordinate=source_centre
)
smooth_image_positions = np.asarray(smooth_image_positions.array)
smooth_image_positions = smooth_image_positions[
    np.all(np.isfinite(smooth_image_positions), axis=1)
]

image_signal_to_noise = [
    expected_arc_signal_to_noise[
        grid.mask.geometry.pixel_coordinates_2d_from(scaled_coordinates_2d=tuple(position))
    ]
    for position in smooth_image_positions
]

for position, signal_to_noise in zip(smooth_image_positions, image_signal_to_noise):
    print(f"Image ({position[0]:+.3f}, {position[1]:+.3f}): arc S/N {signal_to_noise:.1f}")

brightest_image = smooth_image_positions[int(np.argmax(image_signal_to_noise))]
subhalo_centre = (round(float(brightest_image[0]), 3), round(float(brightest_image[1]), 3))

print(f"Subhalo centre {subhalo_centre}")

"""
__Dataset Types__

A no-subhalo control (subhalo mass 1e-8 Msun, following the other simulators) and three subhalo masses,
M_200 = 10^9.0, 10^9.5 and 10^10.0 Msun. Dataset type names carry log10(M_200), e.g. `subhalo_m9.5`.
"""
log10_mass_list = [9.0, 9.5, 10.0]

dataset_type_dict = {"no_subhalo": 1.0e-8}
dataset_type_dict.update(
    {f"subhalo_m{log10_mass:.1f}": 10.0**log10_mass for log10_mass in log10_mass_list}
)

"""
__Simulate__

For each dataset type and band: build the tracer, simulate one noisy observation with the lens light,
and write

- `data.fits`, `noise_map.fits`, `psf.fits`: the observation (`aplt.fits_imaging`);
- `data_subtracted.fits`: `data.fits` minus the noise-free, PSF-convolved lens light, computed with the
  same grid and over-sampling as the simulation, so only noise remains where the lens light was;
- `tracer.json`, `info.json`;
- plots: the dataset, the lens-subtracted data, and the source plane with the caustic.

`noise_map.fits` is the noise of the observation and applies to both data files. The bands have
different sources, so `tracer_dict[dataset_type][band]` holds one tracer per band; the lens galaxy,
subhalo included, is shared.
"""
source_galaxy_dict = {
    waveband: source_galaxy_from(
        total_flux=source_total_flux_dict[waveband], source_profile=source_profile_dict[waveband]
    )
    for waveband in waveband_dict
}

lens_light_model = convolved_image_from(obj=al.Galaxy(redshift=redshift_lens, bulge=lens_light))

source_plane_grid = al.Grid2D.uniform(
    shape_native=(300, 300), pixel_scales=0.003, origin=(0.0, 0.0), over_sample_size=1
)

tracer_dict = {}

for dataset_type, subhalo_mass in dataset_type_dict.items():

    lens_galaxy = lens_galaxy_from(subhalo_mass=subhalo_mass)

    tracer_dict[dataset_type] = {}

    dataset_list = []

    for waveband in waveband_dict:

        source_galaxy = source_galaxy_dict[waveband]
        tracer = al.Tracer(galaxies=[lens_galaxy, source_galaxy])
        tracer_dict[dataset_type][waveband] = tracer

        dataset_path = dataset_root / dataset_name / dataset_type / "wavebands" / waveband
        dataset_path.mkdir(parents=True, exist_ok=True)

        aplt.plot_array(
            array=source_galaxy.image_2d_from(grid=source_plane_grid),
            title=f"{waveband} Source Plane ({waveband_dict[waveband]['source_caustic_position']} caustic)",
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

        data_subtracted = dataset.data - lens_light_model

        al.output_to_fits(
            values=data_subtracted.native_for_fits,
            file_path=dataset_path / "data_subtracted.fits",
            overwrite=True,
        )
        aplt.plot_array(
            array=data_subtracted,
            title=f"{waveband} {dataset_type} data, lens light subtracted",
            output_path=dataset_path,
            output_filename="data_subtracted",
            output_format="png",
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
                    "noise_seed": waveband_dict[waveband]["noise_seed"],
                    "exposure_time": exposure_time,
                    "background_sky_level": background_sky_level,
                    "psf_fwhm": psf_fwhm,
                    "data_files": {
                        "data.fits": "observation with lens light",
                        "data_subtracted.fits": "data.fits minus the true PSF-convolved lens light",
                        "noise_map.fits": "noise of the observation (lens + source + sky Poisson); applies to both",
                    },
                    "mass_einstein_radius": mass.einstein_radius,
                    "mass_slope": mass.slope,
                    "mass_axis_ratio": mass_axis_ratio,
                    "mass_angle": mass_angle,
                    "shear_magnitude": shear_magnitude,
                    "shear_angle": shear_angle,
                    "lens_light_sersic_index": lens_light_sersic_index,
                    "lens_light_effective_radius": lens_light_effective_radius,
                    "lens_light_total_flux": lens_light_total_flux,
                    "source_centre": list(waveband_dict[waveband]["source_centre"]),
                    "source_caustic_position": waveband_dict[waveband]["source_caustic_position"],
                    "source_sersic_index": source_profile_dict[waveband]["sersic_index"],
                    "source_effective_radius": source_profile_dict[waveband]["effective_radius"],
                    "source_total_flux": source_total_flux_dict[waveband],
                    "target_peak_signal_to_noise": target_peak_signal_to_noise,
                    "subhalo_mass_at_200": subhalo_mass,
                    "subhalo_centre": list(subhalo_centre),
                    "subhalo_placement": "brightest lensed image of the source centre",
                },
                f,
                indent=4,
            )

        source_signal_to_noise = (data_subtracted / dataset.noise_map).native.array
        print(
            f"{dataset_type} {waveband}: peak arc S/N per pixel (data_subtracted / noise) = "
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
The lens-subtracted noise-free arc of the no-subhalo tracer with the critical curve and the subhalo
position marked, and the arc S/N at the subhalo position, to confirm the subhalo sits on the arc.
"""
no_subhalo_path = dataset_root / dataset_name / "no_subhalo"

arc_image = source_total_flux_dict[reference_band] * al.Array2D.no_mask(
    values=unit_arc_image_dict[reference_band], pixel_scales=pixel_scales
)
aplt.plot_array(
    array=arc_image,
    title=f"No-subhalo {reference_band} arc (noise free) + critical curve + subhalo",
    output_path=no_subhalo_path,
    output_filename="arc_critical_curve",
    output_format="png",
    lines=tangential_critical_curve_list,
    positions=[al.Grid2DIrregular(values=[subhalo_centre])],
)

subhalo_pixel = grid.mask.geometry.pixel_coordinates_2d_from(scaled_coordinates_2d=subhalo_centre)
for waveband in waveband_dict:
    print(
        f"{waveband}: expected arc S/N at the subhalo position {subhalo_centre}: "
        f"{expected_arc_signal_to_noise_dict[waveband][subhalo_pixel]:.1f} "
        f"(peak {expected_arc_signal_to_noise_dict[waveband].max():.1f})"
    )

"""
__Subhalo Signal__

For every subhalo mass and band, the noise-free, PSF-convolved difference between the subhalo and
no-subhalo images, divided by the band's noise-map. The bands' sources differ, so this shows how much
more (or less) of the subhalo's signal the `offset` band carries than `base`. `sum (D/sigma)^2` is the chi-squared a model with the true source and
the smooth mass would leave: an upper bound on the detection signal, since a refit macro model and
source absorb part of it.
"""

print(f"\n{'dataset_type':<15} {'band':<7} {'max |D|/sigma':>14} {'sum (D/sigma)^2':>16}")

for dataset_type in dataset_type_dict:

    if dataset_type == "no_subhalo":
        continue

    for waveband in waveband_dict:

        image_difference = (
            convolved_image_from(obj=tracer_dict[dataset_type][waveband]).native.array
            - convolved_image_from(obj=tracer_dict["no_subhalo"][waveband]).native.array
        )

        dataset_path = dataset_root / dataset_name / dataset_type / "wavebands" / waveband

        noise_map = al.Array2D.from_fits(
            file_path=dataset_path / "noise_map.fits", pixel_scales=pixel_scales
        )

        signal = al.Array2D.no_mask(
            values=image_difference / noise_map.native.array,
            pixel_scales=pixel_scales,
        )

        aplt.plot_array(
            array=signal,
            title=f"{waveband} {dataset_type} (subhalo - no subhalo) / noise",
            output_path=dataset_path,
            output_filename="subhalo_signal",
            output_format="png",
            symmetric=True,
        )

        print(
            f"{dataset_type:<15} {waveband:<7} {np.max(np.abs(signal.native.array)):>14.2f} "
            f"{np.sum(signal.native.array ** 2):>16.1f}"
        )

"""
__Positions__

The multiple-image positions of the source centre in each dataset type's tracer (`al.PointSolver`), for
the positions likelihood in the early parametric stages of a fit, solved per band from that band's
source centre: four images for `base`, two for `offset`. The pipelines attach the position penalty
to the reference (first) band only, so a joint `base,offset` fit uses the `base` positions and a
single-band `offset` fit uses its own.
"""
for dataset_type in dataset_type_dict:

    for waveband in waveband_dict:

        positions = solver.solve(
            tracer=tracer_dict[dataset_type][waveband],
            source_plane_coordinate=waveband_dict[waveband]["source_centre"],
        )
        positions = positions[np.all(np.isfinite(positions.array), axis=1)]

        print(f"{dataset_type} {waveband} positions ({len(positions)}): {positions}")

        al.output_to_json(
            file_path=dataset_root / dataset_name / dataset_type / "wavebands" / waveband / "positions.json",
            obj=positions,
        )
