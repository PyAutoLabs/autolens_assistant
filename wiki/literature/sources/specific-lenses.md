---
title: Sources — specific lenses, oddities, and miscellaneous
type: sources
topics: [specific-lenses]
status: drafted
---

# Sources: specific lenses and oddities

## Tuntsov 2016 — dynamic plasma lenses

**Reference:** Tuntsov 2016 — dynamic plasma lenses
**Concepts:** unusual lensing
**Summary:** Plasma-lensing effects in radio sources rather than strong
gravitational lensing in the canonical sense — adjacent.

## Young 2022 — colour regularisation

**Reference:** Young 2022 — colour regularisation
**Concepts:** [[source-reconstruction]],
[[regularization]]
**Summary:** Joint multi-band source reconstruction with a
colour-regularisation prior.

## Shajib 2022 — strong lens compilation

**Reference:** Shajib 2022 — strong lens compilation
**Concepts:** [[lens-statistics]]
**Summary:** Compilation and review of strong-lens science.

## Bolton 2006 — SDSS J1011 Einstein cross

**Canonical BibTeX key:** `Bolton2006J1011`
**Reference:** ApJ 646, L45--L48; arXiv:astro-ph/0606210; doi:10.1086/506446
**Concepts:** [[sdss-j1011-0143]], [[cluster-lensing]]

**Supports:**
- Discovery of SDSS J1011+0143, an Einstein cross of a Lyman-alpha emitter at
  z = 2.701 around an SDSS luminous red galaxy at z = 0.331, confirmed with Keck
  imaging and spectroscopy.
- One of the widest-separation galaxy-scale lenses known (θ_E ~ 1.84″).

**Use when:**
- Citing the discovery or the basic redshifts and Einstein radius of SDSS J1011+0143.

**Do not use for:**
- The two-deflector model or the mass/light offsets (cite Shu 2016).

## Shu 2016 — SDSS J1011 mass-light offsets

**Canonical BibTeX key:** `Shu2016J1011`
**Reference:** ApJ 820, 43; arXiv:1602.02927; doi:10.3847/0004-637X/820/1/43
**Concepts:** [[sdss-j1011-0143]], [[mass-models]]

**Supports:**
- SDSS J1011+0143 is a close galaxy pair (projected separation ≈ 4.2 kpc) lensing
  a Lyman-alpha emitter, modelled from HST F555W and F814W imaging.
- Mass/light offsets as large as 1.72 ± 0.24 ± 0.34 kpc in both bands, which are
  not seen in isolated field lenses or relaxed groups.
- The offsets may be related to the interaction between the two lens galaxies; the
  authors also name them a possible test of self-interacting dark matter, with
  other mechanisms not excluded.

**Use when:**
- Motivating free per-deflector mass models in the multi_galaxy regime.

**Do not use for:**
- A general statement about how often lenses have co-dominant secondary deflectors.

## Ding 2025 — CASSOWARY 19 pixel-level model

**Canonical BibTeX key:** `Ding2025`
**Reference:** RAA 25, 065013; arXiv:2504.11445; doi:10.1088/1674-4527/add0a0
**Concepts:** [[cassowary-19]], [[cluster-lensing]], [[pyautolens]]

**Supports:**
- First high-precision model of the group-scale lens CASSOWARY 19, from HST imaging,
  made with PyAutoLens.
- Mass model: sixteen red-sequence member galaxies and the main halo, all dPIE, plus
  external shear.
- Source fitted by a search chain that goes from multiple Sérsic profiles to a
  1000-pixel brightness-adaptive pixelization.
- M(<θ_E) ≈ 1.41 × 10¹³ M_⊙; average total-density slope γ ≈ 1.33 within the
  effective radius.

**Use when:**
- Citing a published PyAutoLens group-scale model, or the group regime's
  halo-plus-members composition.

## See also

- [[lens-statistics]]
- [[selection-effects]]
