---
title: CASSOWARY 19 (CSWA 19)
type: entity
topics: [specific-lens, group-lensing, mass-models]
sources:
  - arXiv:2504.11445
status: drafted
---

# CASSOWARY 19 (CSWA 19)

## What it is

A **group-scale** strong lens from the CASSOWARY sample. It is the reference system
for the **group** regime: member galaxies plus a dominant group-scale dark halo,
lensing one main extended source.

TODO: add a CASSOWARY catalogue reference before recording the SDSS designation
(SDSS J0900+2234 in the parent plan) or describing the arc morphology.

## Key facts

- Ding et al. 2025 published the first high-precision model of the system, from HST
  imaging, using **PyAutoLens**
  ([[sources-specific-lenses#ding-2025-cassowary-19-pixel-level-model]]).
- The mass model uses sixteen member galaxies (selected by the red-sequence method)
  and the main group halo, each a dual pseudo-isothermal elliptical (dPIE) profile,
  plus an external shear.
- The source is fitted with a search chain that starts with multiple Sérsic profiles
  and ends with a brightness-adaptive pixelization of 1000 source pixels.
- Total mass within the Einstein radius M(<θ_E) ≈ 1.41 × 10¹³ M_⊙. The average slope
  of the total mass density, ρ ∝ r^-γ, is γ ≈ 1.33 within the effective radius.
- **Why it matters for PyAutoLens:** it is a refereed group-lens result produced with
  PyAutoLens. A tutorial on this system can therefore reproduce a published model:
  dPIE members plus an optional group halo, with the source modelled at pixel level.
  That makes it a candidate system for the halo-choice tutorial in
  `autolens_workspace/*/group/features/group_halo/`.

## Papers

- Ding et al. 2025: pixel-level PyAutoLens model (`Ding2025`, arXiv:2504.11445).

## See also

- [[cluster-lensing]]
- [[sdss-j1011-0143]]: the multi_galaxy-regime flagship.
- [[abell-2744]]: the cluster-regime flagship.
- [[sl2s]]: another source of group-scale lenses.
- [[pyautolens]]
- [[sources-specific-lenses]]
