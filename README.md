# varwise-null-audit (v2.0.0)

**Auditing the 1.92-Million-Object VarWISE Catalog Across 238.5 Million NASA NEOWISE-R Single-Exposure Detections**  
Author: Michael Jacobs, Qluu Lab (Los Angeles, CA)  
Interactive Brief: [https://michaelsamsonjacobs-cpu.github.io/varwise-null-audit/](https://michaelsamsonjacobs-cpu.github.io/varwise-null-audit/)  
Companion NASA archive: [`xo-null-audit`](https://github.com/michaelsamsonjacobs-cpu/xo-null-audit) | [Zenodo DOI 10.5281/zenodo.25668122](https://doi.org/10.5281/zenodo.25668122)

---

## Summary

VarWISE flagged 1,573,362 infrared sources (`82.03%`) with no prior SIMBAD classification (`simbad_type IS NULL`; Paz et al. 2026). Building on [`xo-null-audit`](https://doi.org/10.5281/zenodo.25668122), I audited VarWISE against **238,545,515 raw Year 1 to 10 NASA NEOWISE-R L1b single-exposure detections** across **14 complete order-5 HEALPix sky tiles** (`47.0 deg^2` nominal pixel area; `19,139` light curves, including `7,877` brightness-stratified non-VarWISE AllWISE comparison sources split approximately 50/50 into `ctrl_cal` and held-out `ctrl_val`).

- **Near-Unity Flux-SNR Reproduction (`n = 11,262`):** Live L1b extraction reproduces IRSA's `variability_snr` as `(P90(w1flux) - P10(w1flux)) / median(w1sigflux)` to median ratio `0.99999` (IQR `0.99993 to 1.00004`, `r = 0.99064`, `99.74%` agreement at `SNR = 5`; `0.85"` vs. `1.25"` matching ratio `1.0000` on `n = 30`).
- **Short-Period Recovery & Held-Out Calibration:** Calibrating total-range (`T_total`) and annual-phase parity-detrended inter-visit (`T_inter`) statistics strictly on hygiene-passing `ctrl_cal` sources recovers **85.5%** (`620/725`) of SIMBAD-classified Pure sources (`100.0%` AGN, `94.2%` CV, `91.7%` RR, `89.5%` LPV, `74.0%` EA, `72.8%` EW) while yielding **2.58%** (`102/3,959`) held-out `ctrl_val` acceptance (`7.92%` in the dense bulge).
- **High-Latitude Validation vs. Inner-Galaxy Crowding:** All `31/31` (`100.0%`) audited high-latitude Pure and `28/29` (`96.6%`) Extended-only sources pass. Inside `|b| < 10 deg`, Extended-only acceptance drops to `19.1%` (plane core) and `20.0%` (plane edge), falling to `13.5%` (`210/1,553`) at plane-core `W1 = 13 to 14` where `54.2%` (`147/271`) of held-out comparison sources pass naive `SNR >= 5`.
- **Conditional 14-Tile Rule-Acceptance Projection:** Applying observed SIMBAD-null rule-pass fractions across four latitude strata and two cohorts projects **598,652** rule passes (`594,679` by object latitude; leave-one-tile-out `582,082 to 609,501` tile-zone and `541,442 to 608,661` object-latitude; joint within-tile-covariance cluster SE `+/-17,001`, or `+/-23,443` with Jeffreys boundary floor; `W1 x zone` reweight `567,409`; `974,710` projected non-passes), conditional on the audited fields representing their strata.

![Live 238.5-Million-Detection NASA NEOWISE-R / VarWISE Audit v2.0](varwise_null_audit_hero_figure.png)

## Release Files

- `varwise_null_audit_paper.tex` / `varwise_null_audit_paper.pdf` : Full v2.0.0 `aastex631` arXiv & Zenodo technical manuscript.
- `rnaas_varwise_null_audit.tex` : Strictly AAS-compliant *Research Notes of the AAS* manuscript (1022 total words, 145-word abstract, 1 figure, 0 tables).
- `arXiv_Upload_Bundle_VarWISE_v2_Jacobs_2026.zip` & `RNAAS_Upload_Bundle_VarWISE_v2_Jacobs_2026.zip` : Venue-ready upload bundles.
- `varwise_null_audit_hero_figure.png` & `varwise_null_audit_linkedin_visual.png` : Publication 4-panel chart and real NASA Milky Way sky plate (`82 -> 22`, exact object table in `data/cygnus_cutout_82_objects.csv`).
- `run_varwise_l1b_audit.py`, `plot_varwise_audit.py`, `make_linkedin_visual_v2.py`, `build_paper_pdf_and_bundle.py` : Portable deterministic pipeline.
- `data/varwise_l1b_audit_objects_v2.csv` (SHA-256 prefix `6f03ecf283881706`), `data/varwise_l1b_audit_summary_v2.json`, `data/projection_tables_v2.json`, `data/calibration_table_v2.json`, `data/irsa_tap_exact_census_v2.json`, `data/census_v2_by_class.csv`, `data/cygnus_cutout_82_objects.csv`, `data/varwise_injection_recovery_v2.json`, `data/varwise_radius_sensitivity_v2.json`.
