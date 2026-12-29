---
title: Mass profile catalogue
sources:
  - project: PyAutoGalaxy
    paths:
      - autogalaxy/profiles/mass/total/
      - autogalaxy/profiles/mass/stellar/
      - autogalaxy/profiles/mass/sheets/
      - autogalaxy/profiles/mass/point/
    pinned_commit: 2547ca175a82f365a64af261923e0ac7232655ac
  - project: PyAutoGalaxy
    paths:
      - autogalaxy/profiles/mass/dark/
    pinned_commit: 8f7b57e3d9159309da0e39d2c4abcd1ddc175760
  - project: PyAutoGalaxy
    paths:
      - autogalaxy/galaxy/mass_field.py
    pinned_commit: dfb04cc6cc51fecbe5cdeadd584a9de0d1b561de
last_updated: 2026-12-29
content_sha256: db302ca8dc510300cd99365b97aa7f7af5b0c97fdcbdf4066bd79a9f06c867f5
---

# Mass profile catalogue

Every mass profile PyAutoGalaxy ships. Exposed through PyAutoLens as `al.mp.*`.

Concept page: [`../concepts/mass_profiles`](../concepts/mass_profiles.md).

## Total mass

For single-component models of the full (luminous + dark) mass.

| Class | Parameters | Notes |
|---|---|---|
| `Isothermal` | centre, ell_comps, einstein_radius | SIE — the canonical baseline |
| `IsothermalSph` | centre, einstein_radius | Spherical SIS |
| `IsothermalCore` | + core_radius | SIE with finite core |
| `PowerLaw` | centre, ell_comps, einstein_radius, slope | Generalised SIE; `slope=2` reduces to Isothermal |
| `PowerLawSph` | centre, einstein_radius, slope | Spherical PowerLaw |
| `PowerLawCore` | + core_radius | PowerLaw with finite core |
| `PowerLawBroken` | + inner_slope, outer_slope, break_radius | Broken-slope power law |
| `PowerLawMultipole` | + multipole_comps (m=3 or m=4) | PowerLaw + angular multipole |
| `PIEMass` / `dPIEMass` | centre, ell_comps, normalization, core/radius terms | Pseudo-isothermal alternatives |

Source: `PyAutoGalaxy:autogalaxy/profiles/mass/total/`.

## Dark matter

The NFW family, used in decomposed light + dark fits. `kappa_s` is the dimensionless
normalisation and `scale_radius` the NFW scale radius in arc-seconds.

| Class | Parameters | Notes |
|---|---|---|
| `NFW` / `NFWSph` | `centre`, (`ell_comps`,) `kappa_s`, `scale_radius` | standard NFW |
| `gNFW` / `gNFWSph` | `centre`, (`ell_comps`,) `kappa_s`, `inner_slope`, `scale_radius` | generalised NFW with a free inner slope |
| `cNFW` / `cNFWSph` | `centre`, (`ell_comps`,) `kappa_s`, `scale_radius`, `core_radius` | cored NFW |
| `NFWTruncatedSph` | `centre`, `kappa_s`, `scale_radius`, `truncation_radius` | NFW truncated at a finite radius |
| `KaplinghatCoredNFWSph` | `centre`, `kappa_s`, `scale_radius`, `sigma_over_m`, `t_age`, `interaction_radius` | self-interacting dark matter core |
| `YangSIDMSph` | `centre`, `kappa_s`, `scale_radius`, `tau` | self-interacting dark matter with gravothermal evolution |
| `NFWApertureMass` / `NFWApertureMassSph` | `centre`, (`ell_comps`,) `mass_ap`, `scale_radius`, `theta_ap` | NFW set by its projected mass inside an aperture |
| `gNFWApertureMass` / `gNFWApertureMassSph` | as above `+ inner_slope` | gNFW set by its projected mass inside an aperture |

### Halos set by their mass

Simulations and observations describe a halo by its mass, not by `kappa_s`. The `M200` classes
take a mass and a concentration, and convert them to `kappa_s` and `scale_radius`. There is one
class per halo shape:

| Class | Parameters added to `centre`, (`ell_comps`,) `mass_at_200`, `c200`, `redshift_object`, `redshift_source` |
|---|---|
| `NFWM200` / `NFWM200Sph` | none |
| `gNFWM200` / `gNFWM200Sph` | `inner_slope` |
| `cNFWM200` / `cNFWM200Sph` | `f_c`, the core radius in units of the scale radius |
| `NFWTruncatedM200Sph` | `truncation_factor`, the truncation radius in units of r200 |
| `KaplinghatCoredNFWM200Sph` | `sigma_over_m`, `t_age` |
| `YangSIDMM200Sph` | `sigma_over_m`, `velocity_exponent`, `velocity_ref`, `t_age` |

- `mass_at_200` is the mass in solar masses inside r200, the radius within which the mean density
  is 200 times the critical density at the halo's redshift.
- `c200` is the concentration, r200 divided by the scale radius. It is a number or a
  mass-concentration relation: `al.mp.Ludlow16(scatter_sigma=0.0)`, which is the default if
  `c200` is omitted, or `al.mp.Duffy08()`. Every relation works with every halo shape.
- For another relation, subclass `al.mp.ConcentrationRelation` and write its
  `concentration_from` method.

```python
halo = al.mp.NFWM200Sph(mass_at_200=1.0e12)  # c200 from the Ludlow16 relation
halo = al.mp.NFWM200Sph(mass_at_200=1.0e12, c200=al.mp.Duffy08())
halo = al.mp.NFWM200Sph(mass_at_200=1.0e12, c200=10.0)

model = af.Model(al.mp.NFWM200Sph)  # free: centre, mass_at_200
model.c200 = af.Model(al.mp.Ludlow16)  # adds c200.scatter_sigma, prior N(0, 1)
model.c200 = af.UniformPrior(lower_limit=2.0, upper_limit=20.0)  # or free, with no relation
```

Adapted from `autolens_workspace:scripts/guides/profiles/light_and_mass_profiles.py`.

### Old names, kept for existing scripts

Older scripts and results use one class per combination of halo shape and relation. Those classes
still work. Do not use them in new models: the `M200` class gives the same halo.

| Old class | Same halo in new models |
|---|---|
| `NFWMCRLudlow` / `NFWMCRLudlowSph` | `NFWM200` / `NFWM200Sph` |
| `NFWMCRScatterLudlow` / `NFWMCRScatterLudlowSph` | `NFWM200` / `NFWM200Sph` with `c200=Ludlow16(scatter_sigma=...)` |
| `NFWMCRDuffySph` | `NFWM200Sph` with `c200=Duffy08()` |
| `NFWVirialMassConcSph` | `NFWM200Sph` with `c200=concentration`, for `virial_overdens=200` only |
| `gNFWMCRLudlow` | `gNFWM200` |
| `gNFWVirialMassConcSph` | `gNFWM200Sph` with `c200=(2 - inner_slope) * c_2`, for `overdens=200` only |
| `gNFWVirialMassgNFWConcSph` | `gNFWM200Sph` with `c200=c_gNFW`, for `overdens=200` only |
| `cNFWMCRLudlow` / `cNFWMCRLudlowSph` | `cNFWM200` / `cNFWM200Sph` |
| `cNFWMCRScatterLudlow` / `cNFWMCRScatterLudlowSph` | `cNFWM200` / `cNFWM200Sph` with `c200=Ludlow16(scatter_sigma=...)` |
| `NFWTruncatedMCRLudlowSph` | `NFWTruncatedM200Sph` |
| `NFWTruncatedMCRScatterLudlowSph` | `NFWTruncatedM200Sph` with `c200=Ludlow16(scatter_sigma=...)` |
| `NFWTruncatedMCRDuffySph` | `NFWTruncatedM200Sph` with `c200=Duffy08()` |
| `KaplinghatCoredNFWMCRLudlowSph` | `KaplinghatCoredNFWM200Sph` |
| `YangSIDMMCRLudlowSph` | `YangSIDMM200Sph` |

The default `mass_at_200` differs between some old and new classes, so input it.

Source: `PyAutoGalaxy:autogalaxy/profiles/mass/dark/`.

## Stellar mass

Mass profiles tied to a light profile via a mass-to-light ratio. Used in
decomposed Light + Dark fits.

| Class | Notes |
|---|---|
| `Sersic` (stellar) | Sersic light + linked mass via M/L |
| `SersicSph` (stellar) | Spherical Sersic stellar mass |
| `Exponential` (stellar) | Exponential light + linked mass via M/L |
| `ExponentialSph` (stellar) | Spherical exponential stellar mass |
| `DevVaucouleurs` / `DevVaucouleursSph` | de Vaucouleurs stellar mass |
| `Gaussian` (stellar) | Gaussian light + linked mass via M/L |
| `Chameleon` / `ChameleonSph` | Chameleon stellar mass |

Source: `PyAutoGalaxy:autogalaxy/profiles/mass/stellar/`.

## Sheets and line-of-sight

| Class | Parameters | Notes |
|---|---|---|
| `ExternalShear` | gamma_1, gamma_2 | Constant background shear; almost always included with an SIE |
| `MassSheet` | centre, kappa | Uniform convergence sheet |
| `ExternalPotential` | centre, ell_comps, normalization | External potential term |

Source: `PyAutoGalaxy:autogalaxy/profiles/mass/sheets/`.

In a lens model, compose these external profiles in `al.MassField` at their
redshift and pass the field through the top-level `fields=field` slot. For a
constructed tracer, pass `fields=[field]`. The field is separate from any galaxy.

## Point masses

Compact point-like deflectors and black-hole components.

| Class | Notes |
|---|---|
| `PointMass` | Ideal point lens / microlens |
| `SMBH` | Supermassive black hole |
| `SMBHBinary` | Binary SMBH system |

Source: `PyAutoGalaxy:autogalaxy/profiles/mass/point/`.

## Picking a mass model at a glance

| Lens type / goal | Mass model |
|---|---|
| First-fit, galaxy-scale | `Isothermal` + `ExternalShear` |
| Total-mass-slope measurement | `PowerLaw` + `ExternalShear` |
| Decomposed stellar + dark | stellar `Sersic` + `NFW` or `NFWM200` + `ExternalShear` |
| Subhalo / substructure | base SIE + free `NFWM200Sph` or `NFWTruncatedM200Sph` at suspected position |
| Boxy/disky resolved lens | `PowerLawMultipole` + `ExternalShear` |
| Group lens | multiple `Isothermal` galaxies + `ExternalShear` |
| Cluster lens | scaling-relation–tied `Isothermal` cluster members + `NFW` halo |

## See also

- [`../concepts/mass_profiles`](../concepts/mass_profiles.md) — conceptual page.
- [`../concepts/lensing_basics`](../concepts/lensing_basics.md) — physical
  meaning of κ, α, µ.
- [`../../../skills/al_build_imaging_model.md`](../../../skills/al_build_imaging_model.md) —
  using mass profiles in a model.
- [`../../../skills/al_custom_profile.md`](../../../skills/al_custom_profile.md) — writing
  your own.
