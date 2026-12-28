# varwise-null-audit

**Validating and Filtering the 1.92-Million-Object VarWISE Catalog: A 52.8-Million-Exposure NASA NEOWISE-R Single-Exposure Hygiene and Empirical-Null Audit**  
Author: Michael Jacobs, Qluu Lab (Los Angeles, CA)  
Companion NASA archive: [`xo-null-audit`](https://github.com/michaelsamsonjacobs-cpu/xo-null-audit) | [Zenodo DOI 10.5281/zenodo.25668122](https://doi.org/10.5281/zenodo.25668122)

---

## Summary

VarWISE flagged 1.57 million infrared sources with no prior record as variable stars or galaxies (`Paz et al. 2026`). The question is how many really changed in brightness. In our earlier NASA Roman, JWST, and TESS work ([`xo-null-audit`, Jacobs 2026](https://doi.org/10.5281/zenodo.25668122)), we found that a standard test for false alarms could miss the very detector glitches it was meant to catch. Here we checked VarWISE against 52.8 million raw NASA NEOWISE-R measurements, measuring each candidate and 1,200 ordinary stars through the same aperture. Far from the Milky Way plane, 92.3% to 100.0% of candidates in the stricter Pure catalog held up.

Near the plane, light from neighboring stars overlaps. On a basic test, 82.7% of ordinary stars in our crowded field looked variable. We applied NASA's camera flags, accounted for the spacecraft's roll, and judged each star against its own measured noise. Only 20.9% of Extended-only candidates in that field held up (14.3% for long-period variables). Applying those results across the sky by Galactic latitude gives an estimated **440,000 to 560,000** genuine new variables, with roughly 1 million crowded-sky false alarms filtered out of the projection. Matthew Paz and the Caltech/IPAC team made that check possible with an open catalog. Nearly half a million real discoveries is a substantial result.

![Live 52.8-Million-Exposure NASA NEOWISE-R / VarWISE Audit](varwise_null_audit_hero_figure.png)

---

## Related Work (`xo-null-audit`)

This audit builds directly on our earlier verification work across NASA's **Nancy Grace Roman Space Telescope**, **JWST**, and **TESS**:

- Jacobs, M. (2026). *xo-null-audit: Sign-Preserving Empirical Nulls and Upstream PSF Filtering for Roman WFI, TESS, and JWST Moving-Object Stacking* (v1.0.1), Qluu Lab.
  - **Zenodo DOI:** [https://doi.org/10.5281/zenodo.25668122](https://doi.org/10.5281/zenodo.25668122) (Concept DOI: [10.5281/zenodo.25668121](https://doi.org/10.5281/zenodo.25668121))
  - **GitHub:** [https://github.com/michaelsamsonjacobs-cpu/xo-null-audit](https://github.com/michaelsamsonjacobs-cpu/xo-null-audit)
  - **Interactive Brief:** [https://michaelsamsonjacobs-cpu.github.io/xo-null-audit/](https://michaelsamsonjacobs-cpu.github.io/xo-null-audit/)

In `xo-null-audit`, standard sign-flipped (`-z`) nulls missed **4.52x to 11.99x** of real one-sided cosmic-ray false alarms across four Roman WFI detectors (**20.52x** with single-frame clipping; **>114x** on unaligned JWST dithers), while pairing upstream camera hygiene with sign-preserving empirical nulls cut Roman false alarms **39.0% to 49.1%** and shrank 80%-recall human review queues **8.6x to 12.0x** (and caught our own 12.19 SDE false candidate on TESS `HD 50554`). Applying that same discipline to **52.81 million NEOWISE-R exposures** cuts static-star false alarms **13x** (`23.6% -> 1.8%`) and separates real infrared variables from Milky Way crowding noise.

---

## Verified Results

- **Full-Catalog NASA IRSA TAP SQL Census:** Exact count across all `457,080` rows in `varwisepure` (`227,720` new; `29.73%` `suspect_period=1`) and `1,918,082` rows in `varwiseext` (`1,573,362` new; `85.53%` failed Pure; `76.71%` or `1,206,957` inside `|b| < 10 deg`; `23.68%` at `variability_snr <= 5.0`; `6.68%` with `blended_source >= 0.5` or `latent_artifact >= 0.5`).
- **Live Single-Exposure NASA NEOWISE-R L1b Audit:** `52,811,219` Year 1 to Year 10 L1b single-exposure rows streamed from NASA's public AWS S3 Parquet archive (`s3://nasa-irsa-wise/wise/neowiser/catalogs/p1bs_psd/healpix_k5/`) across four complete order-5 HEALPix sky tiles (`|b|=79 deg, 56 deg, 20 deg, 1 deg`; `13.44 deg^2`), auditing `2,284` full-depth 10-year light curves (`323` VarWISE Pure, `761` VarWISE Extended-only, `1,200` aperture-matched static controls; CSV SHA-256 prefix `bfbf54f9b573e122`).
- **Full-Sky Implied Yield (`data/full_sky_implied_yield_census.json`):** Weighting audited uncataloged survival rates across exact NASA IRSA Galactic-latitude bands (`|b| < 10 deg`, `10 to 35 deg`, `|b| >= 35 deg`) gives `505,000` surviving new variables (`95% CI: 448,000 to 563,000`; `444,000` net above residual static-control FPR; `379,000` visit-block null only; `540,000` independent 10-class cross-check), supporting **440,000 to 560,000** genuine new variables.

| Sky Regime / Cohort | Audited N | New (%) | Unapplied IPAC L1b (%) | Error Underestimation (`k_emp`) | Naive SNR >= 5 (%) | W1-W2 Coherent (%) | Strict Survival (%) |
|---|---:|---:|---:|---:|---:|---:|---:|
| High-Lat (`|b| >= 56 deg`) Pure | 21 | 57.1 | 0.3 to 29.2 | 1.13x to 1.17x | 100.0 | **100.0** | **92.3 to 100.0** |
| High-Lat (`|b| >= 56 deg`) Static Controls | 600 | 0.0 | 0.5 to 30.3 | 1.02x to 1.07x | 0.7 to 1.7 | 6.9 to 15.9 | **0.3 to 0.7** |
| Galactic Plane (`|b| = 1 deg`) Pure | 281 | 60.9 | 10.5 | 1.87x | 100.0 | 66.1 | 56.6 |
| Galactic Plane (`|b| = 1 deg`) Ext-Only | 707 | 94.5 | 9.0 | **2.17x** | 100.0 | **22.3** | **20.9** |
| Galactic Plane (`|b| = 1 deg`) Static Controls | 300 | 0.0 | 14.8 | 1.53x | **82.7** | **20.7** | **6.0** |
| **All 4 Tiles: VarWISE Pure** | **323** | **58.8** | **12.5** | **1.77x** | **100.0** | **68.9** | **59.8** |
| **All 4 Tiles: VarWISE Ext-Only** | **761** | **93.3** | **10.5** | **2.14x** | **99.9** | **24.4** | **24.3** |
| **All 4 Tiles: Static Controls** | **1,200** | **0.0** | **20.4** | **1.09x** | **23.6** | **14.5** | **1.8** |

---

## Clean Selection Recipe

1. **NASA IRSA TAP Pre-Filter:** Start with `varwisepure` (or high-latitude `varwiseext` AGN with `ABS(b) > 20`, `variability_snr > 5.0`, `blended_source < 0.2`, `latent_artifact < 0.2`, `confidence >= 0.85`; do not treat `suspect_period = 1` periods as reliable).
2. **Single-Exposure NEOWISE-R `L1b` Check:** Apply `saa_sep >= 5.0`, `moon_masked = '00'`, `nb = 1`, `na = 0`, `sso_flg = 0`, `qual_frame > 0`; measure each star's empirical intra-visit inflation factor `k_emp`; require `SNR_clean / k_emp >= 3.5`, `R2_parity <= 0.45`, and simultaneous W1-W2 rank correlation `rho > 0.30` (`p < 0.05`) for long-period and aperiodic variables.

---

## Files

- `varwise_null_audit_paper.tex` : Camera-ready `aastex631` LaTeX manuscript for arXiv (`astro-ph.IM` / `astro-ph.SR`) and *Research Notes of the AAS* (`RNAAS`).
- `varwise_null_audit_paper.pdf` : Typeset academic preview.
- `RNAAS_arXiv_Upload_Bundle_VarWISE_Jacobs_2026.zip` : Ready-to-upload submission bundle (`.tex` + 300-DPI hero figure).
- `varwise_null_audit_hero_figure.png` : 4-panel 300-DPI publication figure.
- `SOCIAL_SHARE_KIT.md` : Ready-to-post X/Twitter thread, LinkedIn post, and Instagram caption.
- `data/full_sky_implied_yield_census.json` : Exact IRSA latitude-stratified full-sky projection (`440,000 to 560,000`).
- `run_varwise_l1b_audit.py` : 100% deterministic, zero-learned-parameter NASA S3 + IRSA TAP audit script.
- `plot_varwise_audit.py` : Reproduces the 4-panel figure directly from `data/varwise_l1b_audit_objects.csv` and `data/varwise_l1b_audit_summary.json`.

## Reproduce

```bash
pip install numpy pandas scipy pyarrow matplotlib
python run_varwise_l1b_audit.py
python plot_varwise_audit.py
```

## Citation

> Jacobs, M. (2026). *Validating and Filtering the 1.92-Million-Object VarWISE Catalog: A 52.8-Million-Exposure NASA NEOWISE-R Single-Exposure Hygiene and Empirical-Null Audit*. Qluu Lab.  
> Jacobs, M. (2026). *xo-null-audit: Sign-Preserving Empirical Nulls and Upstream PSF Filtering for Roman WFI, TESS, and JWST Moving-Object Stacking* (v1.0.1), Qluu Lab. Zenodo. https://doi.org/10.5281/zenodo.25668122
