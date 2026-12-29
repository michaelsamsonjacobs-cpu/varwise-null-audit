# VarWISE 238.5M-Detection Audit (v2.0.0): Social Share Kit (Michael Jacobs Voice)

**Live Interactive Brief:** `https://michaelsamsonjacobs-cpu.github.io/varwise-null-audit/`  
**GitHub Code & Papers (v2.0.0):** `https://github.com/michaelsamsonjacobs-cpu/varwise-null-audit`  
**Attach Primary Swap Graphic:** `varwise_null_audit_linkedin_visual.png` (Real NASA Milky Way BEFORE vs. AFTER plate: 82 audited candidates -> 22 rule-accepted; exact list in `data/cygnus_cutout_82_objects.csv`)  
**Companion NASA Archive (`xo-null-audit`):** `https://michaelsamsonjacobs-cpu.github.io/xo-null-audit/` | `https://doi.org/10.5281/zenodo.25668122`  
**Audit Data CSV SHA-256 Prefix (v2.0.0):** `6f03ecf283881706` (`data/varwise_l1b_audit_objects_v2.csv`)

---

## 1. LinkedIn Post / Updated Copy (Swap Graphic With `varwise_null_audit_linkedin_visual.png`)

VarWISE lists 1.57 million infrared sources with a null `simbad_type` catalog field. After expanding our audit to 238.5 million raw NASA NEOWISE-R single-exposure detections across 14 sky tiles, applying our observed rule-pass rates across four Galactic-latitude strata conditionally projects roughly **599,000** rule-accepted candidates (582,000 to 610,000 leave-one-tile-out under tile-zone assignment, or 541,000 to 609,000 under object-latitude assignment, with roughly 975,000 projected non-passes across the sky).

Where you point the telescope matters most. Far from the Milky Way plane, all 31 of 31 audited candidates in the stricter VarWISE Pure catalog passed across three sky tiles, and 85.5% (620 of 725) of SIMBAD-classified Pure sources across all 14 tiles passed, including fast-varying binaries and pulsators.

Near the Milky Way plane, overlapping light from neighboring stars inflates scatter well above NASA's default error bars. We measured 7,877 brightness-stratified non-VarWISE comparison stars through the exact same matching radius as the candidates (split approximately 50/50 for calibration and held-out validation). On a basic SNR >= 5 test, 54.2% of held-out faint Milky Way comparison stars (W1 13 to 14) looked variable.

Once we applied NASA's built-in camera flags, removed annual-phase scan-parity offsets, and calibrated every candidate against brightness-stratified comparison stars in the same sky field, held-out comparison acceptance was 2.6% overall (102 of 3,959, rising to 7.9% in the dense Galactic bulge). Inside 10 degrees of the Milky Way plane, only 19% to 20% of Extended-only candidates passed (dropping to 13.5% for faint plane-core sources at W1 13 to 14, where paired two-band infrared correlation was similar to comparison stars). On the real NASA Milky Way sky patch below, 60 of 82 audited candidates (73%) do not pass the filter.

This builds directly on our earlier NASA Roman, JWST, and TESS noise audit (`xo-null-audit`, Zenodo DOI: https://doi.org/10.5281/zenodo.25668122).

Matthew Paz and the Caltech/IPAC team deserve real credit for publishing VarWISE and the NEOWISE-R archive openly so anyone can test the raw detections. If you work with telescope or sensor data, run the open script and always check ordinary background sources before trusting the candidates.

Full paper, live NASA data, and open Python audit script (v2.0.0):
https://michaelsamsonjacobs-cpu.github.io/varwise-null-audit/
https://github.com/michaelsamsonjacobs-cpu/varwise-null-audit

#NASA #Astronomy #OpenScience #DataScience #NEOWISE #SpaceTelescope

---

## 2. X / Twitter Thread (4 Standard-Length Posts, All <=280 Characters)

**Post 1 (279 chars | Attach `varwise_null_audit_linkedin_visual.png`):**
VarWISE lists 1.57M sources with a null SIMBAD catalog field. Auditing 238.5M raw NASA NEOWISE-R detections across 14 sky tiles conditionally projects ~599K rule passes (541K-610K combined LOO across both lat. methods) & ~975K non-passes.

Real NASA Milky Way patch (82->22): 1/4

**Post 2 (226 chars):**
Away from the Milky Way plane, 31/31 audited Pure candidates passed across 3 sky tiles. Across all 14 tiles, 85.5% (620/725) of SIMBAD-classified Pure sources passed, including fast-varying binaries and RR Lyrae pulsators. 2/4

**Post 3 (273 chars | Optional: attach `varwise_null_audit_hero_figure.png`):**
Near the Milky Way plane, crowded starlight inflates scatter. 54.2% of held-out faint comparison stars (W1 13 to 14) passed naive SNR >= 5. After camera flags, parity removal & local calibration, held-out controls pass at 2.6% while faint plane Ext-Only drops to 13.5%. 3/4

**Post 4 (253 chars):**
Builds on our NASA Roman/JWST/TESS noise audit (xo-null-audit, doi:10.5281/zenodo.25668122). Credit to Matthew Paz & Caltech/IPAC for making VarWISE open.

Full v2.0 paper, data & script:
https://michaelsamsonjacobs-cpu.github.io/varwise-null-audit/ 4/4
