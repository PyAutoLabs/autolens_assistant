"""
Simulator: Two-Band Lens, Offset Case With the Subhalo on Both Bands' Southern Images
====================================================================================

The offset case (`jwst_pl_base_offset_two_band.py`) with the subhalo moved. The lens, both bands'
sources, PSF, noise and subhalo mass sweep are all the offset case's:

| band  | source centre    | position vs tangential caustic | images | southern image (y, x) |
|-------|------------------|--------------------------------|--------|-----------------------|
| F150W | (0.080", 0.060") | 0.082" inside (base case)      | 4      | (-1.691", -0.267")    |
| F444W | (0.212", 0.159") | 0.082" outside                 | 2      | (-1.514", -0.444")    |

In the offset case the subhalo is at (-0.10", -1.90"). That is on the F150W quad's left arc (arc S/N 30)
but on the faint tail of the F444W double (S/N 8). Part of the low F444W signal there may come from the
subhalo missing the bright arc. Here the subhalo sits on the southern image of both bands instead. The
two southern images are 0.25" (~4 pixels) apart, so the subhalo goes at their midpoint,
(-1.603", -0.356"). Both arcs are bright there (see __Subhalo Position__).

Comparing this case with the offset case separates two effects of moving a source out of the caustic.
One is the source's lower magnification; the other is where its images fall relative to the subhalo.

The no-subhalo control's data, noise map and PSF are byte-identical to the offset case's; only its
1e-8 Msun placeholder subhalo has moved. It is simulated again so the dataset folder is complete for the
pipeline.

__Contents__

**Project Paths:** Where the simulated datasets are written.
**Wavebands:** Pixel scale, PSF and noise, identical in both bands except the noise seed.
**Grid:** One shared 0.06" grid with radial over-sampling.
**PSF:** One Gaussian PSF used for both bands.
**Simulators:** One `SimulatorImaging` per band, differing only in noise seed.
**Mass Model:** A more elliptical power law + external shear + NFW subhalo.
**Lens Light:** Two Sersics, identical in both bands.
**Tangential Caustic:** The caustic of the smooth mass model, and the mirrored source centres.
**Subhalo Position:** The midpoint of the two bands' southern images.
**Source Light:** One smooth Sersic, identical in both bands except its centre.
**Dataset Types:** No-subhalo control and M_200 = 10^8.5 ... 10^11 Msun.
**Simulate:** Ray-trace, convolve, add noise and output each band.
**Subhalo Signal:** Noise-free (subhalo - no subhalo) / noise per band and mass, outside vs inside.
**Positions:** Multiple-image positions of each band's source centre (4 inside, 2 outside).
"""
import json
import numpy as np
from matplotlib.path import Path as PolygonPath
from pathlib import Path

import autolens as al
import autolens.plot as aplt

"""
__Project Paths__

Datasets are written to `dataset/imaging/<dataset_name>/<dataset_type>/wavebands/<band>/`, the layout
read by `scripts/subhalo_multiband/subhalo_multiband_mock_data_slam.py` and the HPC submit script.
"""
project_root = Path(__file__).resolve().parents[2]
dataset_root = project_root / "dataset" / "imaging"

dataset_name = "jwst_pl_base_offset_south_two_band"

redshift_lens = 0.5
redshift_source = 1.0

"""
__Wavebands__

The two bands' instruments are identical except for `noise_seed`: independent detectors give
independent noise. Each band's seed is fixed, so all dataset types of a band share the same noise
realisation and differences between dataset types are due to the subhalo alone. The seeds are those of
the base case (and cases 1 and 2), so F150W reproduces the base case's F150W data.

The sky level (0.9 e-/s per 0.06" pixel) and exposure time (55 s) are those of cases 1 and 2, which give
a brightest-pixel arc S/N of ~50.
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
uses a 32 x 32 sub-grid and everything beyond 0.3" uses 8 x 8 (0.0075" sub-pixels), as in cases 1 and 2.
Case 2 showed 8 x 8 converges (<= 0.14 sigma per pixel) for an n = 1 source five times smaller than
this one (`scripts/scratch/caustic_offset/converge_flux.py`).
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

The elliptical power law and external shear of cases 1 and 2 (Einstein radius 1.926", slope 2.073,
position angle 76.8 degrees, shear gamma_2 = 0.05), with the axis ratio lowered from 0.95 to 0.70.

*Why a more elliptical lens.* The tangential caustic's size is set by the lens's quadrupole (ellipticity
plus shear; here the two partly cancel, since the mass is elongated near the y axis and the shear along
x). In cases 1 and 2 the caustic is small, 0.09" to 0.18" from its centre, so a source of a realistic
size (r_e ~0.1") could not sit inside it. Lowering the axis ratio, with angle and Einstein radius fixed,
grows it (`scripts/scratch/base_case/scan_caustic_fixed.py`):

| axis ratio | caustic, distance from centre | critical curve at the subhalo's polar angle |
|------------|-------------------------------|---------------------------------------------|
| 0.95       | 0.086" - 0.181"               | 1.88"                                       |
| 0.80       | 0.120" - 0.260"               | 1.74"                                       |
| 0.75       | 0.147" - 0.329"               | 1.68"                                       |
| 0.70       | 0.179" - 0.410"               | 1.62"                                       |
| 0.65       | 0.213" - 0.503"               | 1.56"                                       |

0.70 is a typical lens axis ratio, makes the caustic ~2.3x larger than in cases 1 and 2, and leaves room
for the later offset case to move a band's source well inside or outside the caustic.

*The subhalo.* It is a spherical NFW with a Ludlow et al. 2016 mass-concentration relation
(`al.mp.NFWMCRLudlowSph`, `PyAutoGalaxy:autogalaxy/profiles/mass/dark/nfw_mcr.py`) at the lens
redshift. Its centre, `subhalo_centre`, is set in __Subhalo Position__ from the images of the smooth
model. In the offset case it was at (-0.10", -1.90").

`mass_angle` is a Python float on purpose: `al.convert.ell_comps_from` converts a NumPy-array `angle`
to radians in place (`PyAutoGalaxy:autogalaxy/convert.py`), so reusing an array angle silently rotates
the lens on the second call.
"""
mass_axis_ratio = 0.70
mass_angle = 76.8

mass = al.mp.PowerLaw(
    centre=(0.0, 0.0),
    einstein_radius=1.926,
    ell_comps=al.convert.ell_comps_from(axis_ratio=mass_axis_ratio, angle=mass_angle),
    slope=2.073,
)

shear = al.mp.ExternalShear(gamma_1=0.0, gamma_2=0.05)

"""
__Lens Light__

The two-Sersic lens light (bulge + envelope) of cases 1 and 2, identical in both bands. Surface
brightnesses are in e-/s/arcsec^2 at the effective radius, converted to e-/s per 0.06" pixel.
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
    """
    The lens galaxy with a subhalo of mass `subhalo_mass` at `subhalo_centre` (set in __Subhalo Position__).
    """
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

The tangential critical curve and caustic of the smooth mass model (no subhalo), from `al.LensCalc`
(`PyAutoGalaxy:autogalaxy/operate/lens_calc.py`) on a 0.005" evaluation grid, as in case 2. A
finite-difference check (zero contour of 1 - kappa - |gamma| from the deflection field,
`scripts/scratch/base_case/brute_caustic.py`) agrees to 0.001" at axis ratio 0.75.

The caustic is a four-cusp diamond 0.179" to 0.410" from the lens centre, with cusps near polar angles
0, 90, 180 and -90 degrees. The 53-degree line through the base-case source centre, (0.08", 0.06"),
points at a fold, where the caustic lies 0.182" from the lens centre.

*The mirrored centre.* The base-case source (F150W here) is 0.100" from the lens centre, 0.082" inside
the fold along that line. The F444W centre is on the same line, 0.082" outside the fold: 0.182" +
0.082" = 0.265" from the lens centre, at (0.212", 0.159"). The fold is nearly straight there, so the
shortest distance to the caustic is also the same on both sides (0.080" inside, 0.080" outside, against
0.082" along the line). Mirroring across the nearest caustic point instead, at (0.186", 0.181"), gives
almost the same arc (`scripts/scratch/offset_case/scan_offset.py`):

| centre                                 | flux inside caustic | images | pixels with S/N > 3 | 10^10 subhalo sum (D/sigma)^2 |
|----------------------------------------|---------------------|--------|---------------------|-------------------------------|
| (0.080", 0.060"), base, inside         | 0.76                | 4      | 1,629               | 3,005                         |
| **(0.212", 0.159"), radial mirror**    | **0.22**            | **2**  | **1,187**           | **1,737**                     |
| (0.186", 0.181"), nearest-point mirror | 0.22                | 2      | 1,196               | 1,855                         |

The radial mirror keeps every case of the series on the same 53-degree line. A source this size always
straddles the fold a little (0.10" r_e against 0.08" from the fold): 24% of the inside source's flux is
outside the caustic, and 22% of the outside source's flux is inside it.

The block below checks each band's centre is on the intended side of the caustic, so editing the mass
model or a centre cannot silently move it across.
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
tangential_critical_curve = np.asarray(tangential_critical_curve_list[0])

source_centre_dict = {
    "F150W": (0.080, 0.060),
    "F444W": (0.212, 0.159),
}
caustic_position_dict = {"F150W": "inside", "F444W": "outside"}

for waveband, centre in source_centre_dict.items():
    is_inside = PolygonPath(tangential_caustic).contains_point(centre)
    if is_inside != (caustic_position_dict[waveband] == "inside"):
        raise ValueError(
            f"{waveband} source centre {centre} is not {caustic_position_dict[waveband]} the tangential caustic."
        )

caustic_radius = np.hypot(tangential_caustic[:, 0], tangential_caustic[:, 1])
print(
    f"Tangential caustic {caustic_radius.min():.3f}\" - {caustic_radius.max():.3f}\" from the lens centre."
)

"""
__Subhalo Position__

The images of each band's source centre in the smooth model (no subhalo), solved with `al.PointSolver`
as in __Positions__. Each band's southern image is the one with the most negative y. The subhalo goes
at the midpoint of the two, rounded to 0.001".

Noise-free arc S/N at the candidate centres, and the subhalo signal sum (D/sigma)^2 (see __Subhalo
Signal__). The S/N uses the expected noise, so it differs slightly from the realised values
(`scripts/scratch/offset_south/candidates.py`):

| subhalo centre (y, x)               | F150W arc S/N | F444W arc S/N | 10^8.5, F150W / F444W | 10^10, F150W / F444W |
|-------------------------------------|---------------|---------------|-----------------------|----------------------|
| (-0.100", -1.900"), offset case     | 30.1          | 7.9           | 16.6 / 7.7            | 3,005 / 1,736        |
| (-1.691", -0.267"), F150W south     | 48.2          | 22.5          | 13.1 / 7.7            | 2,334 / 1,128        |
| (-1.514", -0.444"), F444W south     | 21.1          | 46.7          | 13.8 / 6.9            | 2,466 / 987          |
| **(-1.602", -0.356"), midpoint**    | **41.7**      | **35.4**      | **13.4 / 7.3**        | **2,371 / 1,037**    |

Each arc peaks (S/N ~50) at its own southern image and falls to ~21 at the other band's. No single
point lies on both images, so the midpoint was chosen (by the user): it puts the subhalo on both arcs at
S/N > 35. (The scan used (-1.602", -0.356"); the solved midpoint rounds to (-1.603", -0.356").)

At every candidate the F444W signal is about half the F150W one, even on F444W's own bright image. The
offset case's low F444W signal is therefore not just the subhalo missing that band's bright arc.
"""
solver = al.PointSolver.for_grid(
    grid=grid, pixel_scale_precision=0.001, magnification_threshold=0.1
)

southern_image_dict = {}

for waveband, centre in source_centre_dict.items():
    images = solver.solve(tracer=smooth_tracer, source_plane_coordinate=centre)
    images = np.asarray(images.array)
    images = images[np.all(np.isfinite(images), axis=1)]
    southern_image_dict[waveband] = images[np.argmin(images[:, 0])]
    print(f"{waveband} southern image (smooth model): {southern_image_dict[waveband].round(4)}")

subhalo_centre = tuple(
    float(c) for c in np.round(np.mean(list(southern_image_dict.values()), axis=0), 3)
)
print(f"Subhalo centre (midpoint of the southern images): {subhalo_centre}")

"""
__Source Light__

One standard `al.lp.Sersic`, identical in both bands except its centre (`source_centre_dict`, see
__Tangential Caustic__): n = 1 (exponential, no central cusp, so no core
is needed for the simulation to converge), r_e = 0.10", axis ratio 0.68 at 50 degrees (case 2's
ellipticity and index), total flux `source_total_flux` (e-/s).

*Why r_e 0.10".* The source has to be resolved and lie mostly inside the caustic. 0.10" is ~1.7 image
pixels and ~0.8 kpc at z = 1, a compact but ordinary star-forming galaxy, 2.5x case 2's compact
source. It is about half the caustic's radius along the line to the source centre, so 76% of its flux
falls inside the caustic. A noise-free scan (`scripts/scratch/base_case/scan_source3.py`), with each
set-up's flux scaled to a peak arc S/N of 50, gave at this centre:

| axis ratio | r_e   | flux inside caustic | flux for S/N 50 (e-/s) | pixels with S/N > 3 | 10^10 subhalo sum (D/sigma)^2 |
|------------|-------|---------------------|------------------------|---------------------|-------------------------------|
| 0.70       | 0.06" | 0.89                | 340                    | 780                 | 3,880                         |
| 0.70       | 0.08" | 0.82                | 482                    | 1,169               | 3,387                         |
| 0.70       | 0.10" | 0.76                | 646                    | 1,630               | 3,131                         |
| 0.65       | 0.10" | 0.85                | 662                    | 1,426               | 2,713                         |

r_e 0.10" leaves a clear contrast for the later compact case (e.g. case 2's 0.04"). A source this size
always has some light beyond the fold, which is 0.08" (~0.8 r_e) from its centre; most of it is inside.

*Why 646 e-/s in both bands.* It gives the base (inside) arc a peak S/N of ~50, as in every case. The
outside source is less magnified overall, but its brightest pixel is about as bright (peak S/N 50.6 at
646 e-/s, against 50.0 for a flux rescaled to exactly 50, i.e. 632 e-/s). The flux is therefore kept
equal, so the centre is the only thing that differs between the bands.

`source_intensity` is computed once at the F150W centre. The integral does not depend on the centre,
since the fine grid is centred on the profile.

`intensity_for_total_flux` sets the `intensity` by integrating the profile numerically on a fine
(0.001") grid. The image is linear in `intensity`, and numerical integration avoids depending on the
profile's internal normalisation convention.
"""
source_total_flux = 646.0

source_profile = dict(
    ell_comps=al.convert.ell_comps_from(axis_ratio=0.68, angle=50.0),
    effective_radius=0.10,
    sersic_index=1.0,
)

fine_pixel_scale = 0.001
fine_half_width = 0.8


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


source_intensity = intensity_for_total_flux(
    al.lp.Sersic, source_total_flux, centre=source_centre_dict["F150W"], **source_profile
)


def source_galaxy_from(waveband):
    """
    The source galaxy of a band: the base-case source, centred inside the caustic in F150W and outside
    it in F444W.
    """
    return al.Galaxy(
        redshift=redshift_source,
        bulge=al.lp.Sersic(
            intensity=source_intensity, centre=source_centre_dict[waveband], **source_profile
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
`psf.fits`, `info.json` and the true `tracer.json`, plus the noise-free image, the lens-subtracted data,
a source-plane image with the tangential caustic overlaid, and the lens-subtracted data with the
critical curve overlaid (to check the subhalo sits on the arc).
"""


def convolved_image_from(obj):
    """
    Noise-free, PSF-convolved image of a galaxy or tracer, trimmed back to the grid's shape.
    """
    image = obj.padded_image_2d_from(grid=grid, psf_shape_2d=psf.kernel.shape_native)
    image = psf.convolved_image_from(image=image, blurring_image=None)
    return image.trimmed_after_convolution_from(kernel_shape=psf.kernel.shape_native)


source_plane_grid = al.Grid2D.uniform(
    shape_native=(300, 300), pixel_scales=0.003, origin=(0.0, 0.0), over_sample_size=1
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
            title=f"{waveband} Source Plane ({caustic_position_dict[waveband]} caustic)",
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
                    "mass_axis_ratio": mass_axis_ratio,
                    "source_centre": list(source_centre_dict[waveband]),
                    "source_caustic_position": caustic_position_dict[waveband],
                    "source_sersic_index": source_profile["sersic_index"],
                    "source_effective_radius": source_profile["effective_radius"],
                    "source_total_flux": source_total_flux,
                    "subhalo_mass_at_200": subhalo_mass,
                    "subhalo_centre": list(subhalo_centre),
                    "subhalo_placement": "midpoint of the F150W and F444W southern images",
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
For each band, the lens-subtracted noise-free arc of the no-subhalo image with the critical curve and
the subhalo position marked, and the arc S/N at the subhalo position. This confirms the subhalo sits on
both southern arcs, of the quad (F150W, inside) and of the double (F444W, outside).
"""
no_subhalo_path = dataset_root / dataset_name / "no_subhalo"

subhalo_pixel = grid.mask.geometry.pixel_coordinates_2d_from(scaled_coordinates_2d=subhalo_centre)
lens_image_no_subhalo = convolved_image_from(obj=lens_galaxy_from(subhalo_mass=1.0e-8))

for waveband in waveband_dict:

    arc_image = convolved_image_from(obj=tracer_dict[("no_subhalo", waveband)]) - lens_image_no_subhalo

    aplt.plot_array(
        array=arc_image,
        title=f"{waveband} no-subhalo arc (lens subtracted, noise free) + critical curve + subhalo",
        output_path=no_subhalo_path / "wavebands" / waveband,
        output_filename="arc_critical_curve",
        output_format="png",
        lines=tangential_critical_curve_list,
        positions=[al.Grid2DIrregular(values=[subhalo_centre])],
    )

    noise_map_no_subhalo = al.Array2D.from_fits(
        file_path=no_subhalo_path / "wavebands" / waveband / "noise_map.fits", pixel_scales=pixel_scales
    )
    arc_signal_to_noise = arc_image.native.array / noise_map_no_subhalo.native.array
    print(
        f"{waveband} arc S/N at the subhalo position {subhalo_centre}: "
        f"{arc_signal_to_noise[subhalo_pixel]:.1f} (peak {arc_signal_to_noise.max():.1f})"
    )

"""
__Subhalo Signal__

For every subhalo mass and band, the noise-free, PSF-convolved difference between the subhalo and
no-subhalo images, divided by the noise-map. The last column is F444W / F150W (outside / inside). It
is 1.00 in the base case, and 0.47 (10^8.5) to 0.68 (10^11) in the offset case, where the subhalo is at
(-0.10", -1.90").

`sum (D/sigma)^2` is the chi-squared a model with the true source and the smooth mass would leave. It is
an upper bound on the detection signal: the untruncated NFW also slightly changes the deflection around
the whole ring, and a refit macro model and source absorb part of the difference.
"""
no_subhalo_image_dict = {
    waveband: convolved_image_from(obj=tracer_dict[("no_subhalo", waveband)])
    for waveband in waveband_dict
}

print(f"\n{'dataset_type':<15} {'band':<6} {'max |D|/sigma':>14} {'sum (D/sigma)^2':>16} {'F444W/F150W':>12}")

for dataset_type in dataset_type_dict:

    if dataset_type == "no_subhalo":
        continue

    chi_squared_dict = {}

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

        chi_squared_dict[waveband] = np.sum(signal.native.array**2)
        ratio = (
            f"{chi_squared_dict['F444W'] / chi_squared_dict['F150W']:>12.2f}"
            if waveband == "F444W"
            else ""
        )

        print(
            f"{dataset_type:<15} {waveband:<6} {np.max(np.abs(signal.native.array)):>14.2f} "
            f"{chi_squared_dict[waveband]:>16.1f} {ratio}"
        )

"""
__Positions__

The multiple-image positions of the source centre, solved in the image plane with `al.PointSolver`
(`PyAutoLens:autolens/point/solver/point_solver.py`), for the positions likelihood in the early
(parametric) SLaM stages. The bands have different source centres, so each band's folder gets its own
`positions.json`: four images for the inside (F150W) source, two for the outside (F444W) one. The
solver is the one from __Subhalo Position__.
"""
for dataset_type in dataset_type_dict:

    for waveband in waveband_dict:

        positions = solver.solve(
            tracer=tracer_dict[(dataset_type, waveband)],
            source_plane_coordinate=source_centre_dict[waveband],
        )
        positions = positions[np.all(np.isfinite(positions.array), axis=1)]

        print(f"{dataset_type} {waveband} positions: {positions}")

        al.output_to_json(
            file_path=dataset_root / dataset_name / dataset_type / "wavebands" / waveband / "positions.json",
            obj=positions,
        )
