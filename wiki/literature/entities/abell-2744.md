---
title: Abell 2744
type: entity
topics: [specific-lens, cluster-lensing]
sources:
  - arXiv:2207.09416
  - arXiv:2303.10210
  - arXiv:2212.04381
  - arXiv:1512.04555
  - arXiv:1605.06567
status: drafted
---

# Abell 2744

## What it is

A massive galaxy cluster at z = 0.3072 and one of the six
[[hubble-frontier-fields]] clusters. Many background galaxies are multiply imaged
across a wide redshift range, so the cluster is modelled from multiple-image
positions with one mass model shared by every source. It is the reference system
for the **cluster** regime.

## Key facts

- **Pre-JWST spectroscopic gold sample.** Bergamini et al. 2023 (A&A 670, A60) built
  their model from archival HST imaging and MUSE spectroscopy. It uses 90
  spectroscopically confirmed multiple images from 30 sources, which was the
  largest secure sample for this cluster before JWST. It also includes 225 cluster
  members (202 spectroscopically confirmed) and velocity dispersions for 85 of them,
  which give an independent check on the subhalo mass
  ([[sources-cluster-lensing#bergamini-2023-abell-2744-gold-sample]]).
- **JWST-era models.** GLASS-JWST, UNCOVER and DDT imaging, combined with new MUSE
  data, raised the constraints to 149 multiple images over 1.03 < z < 9.76 and
  added two external sub-clusters about 160″ from the main cluster
  ([[sources-cluster-lensing#bergamini-2023-glass-jwst-abell-2744]]). UNCOVER
  imaging revealed 75 new multiple images and candidates of 16 sources around the
  northern and north-western sub-structures
  ([[sources-cluster-lensing#furtak-2023-uncover-abell-2744]]).
- **More than one mass concentration.** The JWST models above constrain lensing by
  sub-clusters well outside the main core, so Abell 2744 teaches that a cluster
  model may need one or more host halos. For a single-core cluster with a compact,
  well-constrained strong-lensing configuration, point to Abell S1063
  (RXC J2248.7-4431), modelled with 47 multiple images of 16 sources at
  z = 1.0–6.1 ([[sources-cluster-lensing#caminha-2016-abell-s1063]]).
  TODO: cite a paper that establishes Abell 2744's merger dynamics before calling it
  "merging" here; S1063's dynamical state is debated, so do not call it relaxed
  without a citation.
- **Why it matters for PyAutoLens:** `autolens_workspace/*/cluster/start_here.py`
  fits the pre-JWST gold sample on purpose, because it is fast and robust. When a
  user asks how this compares with the published JWST models, say that those use
  about 66% more images (149 against 90) and a wider field.

## Papers

- Bergamini et al. 2023 (A&A): spectroscopic gold-sample model
  (`Bergamini2023A2744`, arXiv:2207.09416).
- Bergamini et al. 2023 (ApJ): GLASS-JWST model with the infalling regions
  (`Bergamini2023GLASS`, arXiv:2303.10210).
- Furtak et al. 2023: UNCOVER extended structures (`Furtak2023`, arXiv:2212.04381).
- Caminha et al. 2016: Abell S1063, the single-core counterpoint (`Caminha2016`,
  arXiv:1512.04555).
- Lotz et al. 2017: Frontier Fields survey design (`Lotz2017`, arXiv:1605.06567).

## See also

- [[cluster-lensing]]
- [[hubble-frontier-fields]]
- [[sdss-j1011-0143]]: the multi_galaxy-regime flagship.
- [[cassowary-19]]: the group-regime flagship.
- [[sources-cluster-lensing]]
