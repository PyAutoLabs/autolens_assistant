---
title: Sources — cluster lensing
type: sources
topics: [cluster-lensing]
status: drafted
---

# Sources: cluster lensing

## Richard 2017 — HFF mass models

**Reference:** Richard 2017 — HFF mass models
**Concepts:** [[hubble-frontier-fields]]
**Summary:** Public Hubble Frontier Fields mass and magnification models
from the CATS / LENSTOOL collaboration. These models became a reference
deliverable for the HFF program because they translate the imaging and
multiple-image constraints into magnification maps that downstream
high-redshift source papers could actually use.

## Atek 2015 — HFF UV LF

**Reference:** Atek 2015 — HFF UV LF
**Concepts:** [[hubble-frontier-fields]],
[[lensed-source-science]]
**Summary:** Early HFF science result using lensing magnification to push
the UV luminosity function to much fainter intrinsic galaxies at
`z ~ 6-8` than blank-field surveys could reach. The paper is a good
example of cluster lens models being used as a tool for source-population
inference, not only for cluster physics.

## Jullo 2008 — cosmological constraints

**Reference:** Jullo 2008 — cosmological constraints
**Concepts:** [[cluster-lensing]]
**Summary:** Demonstrates that a cluster with many multiply-imaged sources
at different redshifts can be used as a cosmographic probe. The core idea
is geometric: the angular-diameter-distance ratios entering the lens
equation vary with `Omega_m` and `w`, so a well-constrained cluster lens
model can in principle inform cosmology as well as mass structure.

## Harrington 2016 — Planck SL sources

**Reference:** Harrington 2016 — Planck SL sources
**Concepts:** [[cluster-lensing]],
[[lensed-source-science]]
**Summary:** Builds a sample of extremely bright high-redshift dusty
galaxies selected by Planck and followed up with Herschel and the Large
Millimeter Telescope. For this wiki, the important point is that some of
the most luminous submillimetre sources are cluster-lensed DSFGs, making
cluster lensing a route into high-redshift ISM and gas studies.

## Abedi 2026 — LEGGOS II arc magnifications

**Canonical BibTeX key:** `Abedi2026`
**Reference:** arXiv:2606.20804; doi:10.48550/arXiv.2606.20804 (submitted to ApJ)
**Concepts:** [[cluster-lensing]], [[lensed-source-science]]

**Supports:**
- The magnification of an extended arc can be computed as its image-plane area over the
  source-plane area it maps from, with the source-plane area the sum over the arc's pixels
  of pixel area divided by that pixel's magnification (their Eq. 6-7).
- The magnification of a compact clump is taken as the lens model's magnification-map
  value at the pixel containing the clump's centroid.
- Arc masks are kept on the arc's own side of the critical curve, recomputed for each
  posterior model, so that masks of separate images do not merge.
- Magnification uncertainties are estimated from the spread over 300 models drawn from
  the Lenstool MCMC posterior.
- Applied to the JWST + HST model of the cluster SDSSJ1110+6459 and its giant arc at
  z = 2.48.

**Use when:**
- Citing the area (pixel-inversion) definition of an arc's magnification, or the
  map-value magnification of a clump, in cluster or giant-arc source science.
- Motivating per-image segmentation by the critical curve and posterior-draw
  magnification errors.

**Do not use for:**
- Galaxy-scale lens modelling methodology, or claims about PyAutoLens itself (the paper
  uses Lenstool).

## Bergamini 2023 — Abell 2744 gold sample

**Canonical BibTeX key:** `Bergamini2023A2744`
**Reference:** A&A 670, A60; arXiv:2207.09416; doi:10.1051/0004-6361/202244575
**Concepts:** [[abell-2744]], [[cluster-lensing]], [[hubble-frontier-fields]]

**Supports:**
- A strong-lensing model of Abell 2744 (z = 0.3072) from archival HST imaging and
  MUSE spectroscopy, using 90 spectroscopically confirmed multiple images from 30
  sources: the largest secure sample for the cluster before JWST.
- Includes 225 cluster members (202 spectroscopically confirmed) and measures the
  internal velocity dispersion of 85 cluster galaxies to estimate the subhalo mass
  component independently.

**Use when:**
- Citing the constraint set that `autolens_workspace` cluster `start_here` fits.

**Do not use for:**
- JWST-era image counts (cite Bergamini 2023 GLASS-JWST or Furtak 2023).

## Bergamini 2023 — GLASS-JWST Abell 2744

**Canonical BibTeX key:** `Bergamini2023GLASS`
**Reference:** ApJ 952, 84; arXiv:2303.10210; doi:10.3847/1538-4357/acd643
**Concepts:** [[abell-2744]], [[cluster-lensing]]

**Supports:**
- A JWST-based model of Abell 2744 constrained by 149 multiple images over
  1.03 < z < 9.76, about 66% more than the earlier gold-sample model.
- Identifies 32 multiple images from 11 sources lensed by two external sub-clusters
  about 160″ from the main cluster.

**Use when:**
- Explaining how the JWST-era constraint set differs from the pre-JWST one.

## Furtak 2023 — UNCOVER Abell 2744

**Canonical BibTeX key:** `Furtak2023`
**Reference:** MNRAS 523, 4568--4582; arXiv:2212.04381; doi:10.1093/mnras/stad1627
**Concepts:** [[abell-2744]], [[cluster-lensing]]

**Supports:**
- A parametric lens model of Abell 2744 from ultra-deep JWST UNCOVER imaging,
  with a field of about 45 arcmin².
- 75 newly uncovered multiple images and candidates of 16 sources around the
  northern and north-western sub-structures.

**Use when:**
- Citing the extended, multi-halo structure of Abell 2744 seen with JWST.

## Caminha 2016 — Abell S1063

**Canonical BibTeX key:** `Caminha2016`
**Reference:** A&A 587, A80; arXiv:1512.04555; doi:10.1051/0004-6361/201527670
**Concepts:** [[cluster-lensing]], [[abell-2744]]

**Supports:**
- High-precision strong-lensing models of RXC J2248.7-4431 (Abell S1063, z = 0.348)
  from CLASH HST imaging with VIMOS and MUSE spectroscopy.
- 16 background sources over z = 1.0–6.1, multiply lensed into 47 images, 24 of
  them spectroscopically confirmed.

**Use when:**
- Pointing to a single-core cluster with a compact, well-constrained lensing
  configuration as a counterpoint to Abell 2744.

**Do not use for:**
- The dynamical state of Abell S1063 (relaxed or merging); this paper does not
  establish it.

## Lotz 2017 — Frontier Fields survey design

**Canonical BibTeX key:** `Lotz2017`
**Reference:** ApJ 837, 97; arXiv:1605.06567; doi:10.3847/1538-4357/837/1/97
**Concepts:** [[hubble-frontier-fields]], [[cluster-lensing]]

**Supports:**
- The Frontier Fields survey design: six clusters (Abell 2744, MACSJ0416.1-2403,
  MACSJ0717.5+3745, MACSJ1149.5+2223, Abell S1063 and Abell 370), selected for
  lensing strength and observability, with coordinated HST and Spitzer imaging.

**Use when:**
- Citing the HFF programme or why these six clusters were chosen.

## See also

- [[cluster-lensing]]
- [[hubble-frontier-fields]]
