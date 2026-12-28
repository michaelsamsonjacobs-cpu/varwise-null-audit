#!/usr/bin/env python3
"""
Render publication-grade academic PDF preview for varwise_null_audit_paper.tex (AAS/PNAS journal style
with Mike-voiced top Summary stating the bolded 440,000 to 560,000 implied surviving range out of
1.57 million and integrated citations to our prior NASA Roman/TESS/JWST xo-null-audit work) and
package the ready-to-upload arXiv / RNAAS bundle.
"""
from __future__ import annotations

import base64
import zipfile
from pathlib import Path

import fitz
from playwright.sync_api import sync_playwright

ROOT = Path(r"C:\Users\Mike\Desktop\Personal\varwise-null-audit")
HOT_DIR = Path(r"c:\Users\Mike\Desktop\commander_qluu\hot_folder")
TEX_PATH = ROOT / "varwise_null_audit_paper.tex"
PNG_PATH = ROOT / "varwise_null_audit_hero_figure.png"
PDF_PATH = ROOT / "varwise_null_audit_paper.pdf"
ZIP_PATH = ROOT / "RNAAS_arXiv_Upload_Bundle_VarWISE_Jacobs_2026.zip"


def main() -> None:
    img_b64 = base64.b64encode(PNG_PATH.read_bytes()).decode("ascii")

    html_doc = f"""<!doctype html><html><head><meta charset="utf-8"><style>
    @page {{
      size: letter;
      margin: 0.52in 0.68in 0.54in 0.68in;
      @top-left {{ content: "JACOBS (2026)"; font-family: Georgia, serif; font-size: 7.8pt; letter-spacing: 0.08em; color: #555; }}
      @top-right {{ content: "VARWISE / NEOWISE-R L1B AUDIT"; font-family: Georgia, serif; font-size: 7.8pt; letter-spacing: 0.06em; color: #555; }}
      @bottom-center {{ content: counter(page); font-family: Georgia, serif; font-size: 8.8pt; color: #444; }}
    }}
    @page :first {{ @top-left {{ content: none; }} @top-right {{ content: none; }} }}
    body {{ font-family: Georgia, 'Times New Roman', serif; font-size: 8.95pt; line-height: 1.33; color: #111; }}
    a {{ color: #1b5e91; text-decoration: none; }}
    .hdr {{ text-align: center; margin-bottom: 11pt; }}
    .hdr .kicker {{ font-family: 'Segoe UI', Arial, sans-serif; font-size: 7.4pt; letter-spacing: 0.14em; text-transform: uppercase; color: #64748b; margin-bottom: 5pt; }}
    .hdr h1 {{ font-size: 14.4pt; line-height: 1.24; font-weight: bold; margin: 0 0 6pt 0; color: #0f172a; }}
    .hdr .author {{ font-size: 10.2pt; margin: 0 0 2pt 0; }}
    .hdr .affil {{ font-size: 8.6pt; font-style: italic; color: #475569; margin: 0; }}
    .summary {{ margin: 0 0.05in 11pt 0.05in; padding: 10pt 13pt; background: #f8fafc; border-top: 1.2pt solid #334155; border-bottom: 0.75pt solid #cbd5e1; font-size: 9.15pt; line-height: 1.46; color: #1e293b; }}
    .summary-title {{ font-family: 'Segoe UI', Arial, sans-serif; font-size: 8.2pt; font-weight: 700; letter-spacing: 0.10em; text-transform: uppercase; color: #0f172a; margin-bottom: 5pt; }}
    .summary p {{ margin: 0 0 6pt 0; text-align: justify; }}
    .summary p:last-child {{ margin-bottom: 0; }}
    .abstract {{ margin: 0 0.05in 8pt 0.05in; padding: 8pt 12pt; border-left: 2pt solid #94a3b8; font-size: 8.65pt; line-height: 1.39; color: #1e293b; }}
    .abstract strong.lbl {{ font-family: 'Segoe UI', Arial, sans-serif; font-size: 8.0pt; letter-spacing: 0.08em; text-transform: uppercase; color: #334155; }}
    .keywords {{ font-size: 8.1pt; color: #475569; margin: 0 0.05in 8pt 0.05in; }}
    h2 {{ font-family: 'Segoe UI', Arial, sans-serif; font-size: 9.7pt; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; color: #0f172a; margin: 9pt 0 4pt 0; border-bottom: 0.75pt solid #cbd5e1; padding-bottom: 2pt; page-break-after: avoid; }}
    h3 {{ font-size: 9.2pt; font-weight: bold; margin: 6.5pt 0 2.5pt 0; color: #1e293b; page-break-after: avoid; }}
    p {{ margin: 0 0 4.6pt 0; text-align: justify; }}
    ul, ol {{ margin: 2pt 0 5pt 0; padding-left: 17pt; }}
    li {{ margin: 0 0 2.3pt 0; text-align: justify; }}
    code {{ font-family: Consolas, 'Courier New', monospace; font-size: 8.05pt; background: #f1f5f9; padding: 0.4pt 2.4pt; border-radius: 2pt; }}
    table {{ width: 100%; border-collapse: collapse; margin: 5pt 0 7pt 0; font-size: 7.7pt; page-break-inside: avoid; }}
    caption {{ caption-side: top; text-align: left; font-weight: bold; font-size: 8.15pt; margin-bottom: 2.5pt; color: #1e293b; }}
    th {{ border-top: 1.5pt solid #111; border-bottom: 0.8pt solid #111; padding: 2.5pt 3.5pt; text-align: right; font-family: 'Segoe UI', Arial, sans-serif; font-size: 7.15pt; }}
    th:first-child, td:first-child {{ text-align: left; white-space: nowrap; }}
    table.t2 th:nth-child(2), table.t2 td:nth-child(2) {{ text-align: left; white-space: nowrap; }}
    td {{ padding: 1.45pt 3.5pt; text-align: right; border-bottom: 0.35pt solid #e2e8f0; }}
    tr.tot td {{ border-top: 0.9pt solid #111; border-bottom: 1.5pt solid #111; font-weight: bold; background: #f8fafc; }}
    tr.sep td {{ border-top: 0.7pt solid #94a3b8; }}
    .fig {{ margin: 4pt 0 6pt 0; page-break-inside: avoid; text-align: center; }}
    .fig img {{ width: 80%; height: auto; border: 0.5pt solid #e2e8f0; }}
    .figcap {{ font-size: 7.85pt; line-height: 1.32; color: #334155; margin-top: 3pt; text-align: justify; }}
    .refs p {{ font-size: 7.85pt; line-height: 1.30; text-indent: -0.20in; padding-left: 0.20in; margin-bottom: 2.0pt; text-align: left; }}
    </style></head><body>

    <div class="hdr">
      <div class="kicker">Preprint &middot; astro-ph.IM / astro-ph.SR</div>
      <h1>Validating and Filtering the 1.92-Million-Object VarWISE Catalog:<br>A 52.8-Million-Exposure NASA NEOWISE-R Single-Exposure Hygiene and Empirical-Null Audit</h1>
      <div class="author">Michael Jacobs</div>
      <div class="affil">Qluu Lab, Los Angeles, CA 90016, USA &middot; December 2026</div>
    </div>

    <div class="summary">
      <div class="summary-title">Summary</div>
      <p>VarWISE flagged 1.57 million infrared sources with no prior record as variable stars or galaxies (Paz et al. 2026). The question is how many really changed in brightness. In our earlier NASA Roman, JWST, and TESS work (<a href="https://doi.org/10.5281/zenodo.25668122"><code>xo-null-audit</code>, Jacobs 2026</a>), we found that a standard test for false alarms could miss the very detector glitches it was meant to catch. Here we checked VarWISE against 52.8 million raw NASA NEOWISE-R measurements, measuring each candidate and 1,200 ordinary stars through the same aperture. Far from the Milky Way plane, 92.3% to 100.0% of candidates in the stricter Pure catalog held up.</p>
      <p>Near the plane, light from neighboring stars overlaps. On a basic test, 82.7% of ordinary stars in our crowded field looked variable. We applied NASA's camera flags, accounted for the spacecraft's roll, and judged each star against its own measured noise. Only 20.9% of Extended-only candidates in that field held up (14.3% for long-period variables). Applying those results across the sky by Galactic latitude gives an estimated <strong>440,000 to 560,000</strong> genuine new variables, with roughly 1 million crowded-sky false alarms filtered out of the projection. Matthew Paz and the Caltech/IPAC team made that check possible with an open catalog. Nearly half a million real discoveries is a substantial result.</p>
    </div>

    <div class="abstract">
      <strong class="lbl">Abstract.</strong> Extending the sign-preserving empirical-null and upstream detector-hygiene framework previously demonstrated on NASA Roman WFI, TESS, and JWST data (<code>xo-null-audit</code>; Jacobs 2026, doi:10.5281/zenodo.25668122), we pair an exact population-wide NASA IRSA TAP SQL census of VarWISE (<code>varwisepure</code>, N=457,080; <code>varwiseext</code>, N=1,918,082; 1,573,362 uncataloged) with a live single-exposure audit of 52,811,219 Year 1&ndash;10 NEOWISE-R <code>L1b</code> rows across four complete order-5 HEALPix sky tiles (13.44 deg&sup2;, |b|=79&deg;, 56&deg;, 20&deg;, 1&deg;; 2,284 light curves including 1,200 aperture-matched static control stars). High-latitude <code>varwisepure</code> (|b|&ge;56&deg;) and <code>varwiseext</code> AGN validate cleanly: 92.3%&ndash;100.0% survive strict IPAC <code>L1b</code> hygiene, 6-month roll-parity detrending, and sign-preserving visit-block null testing, with 100.0% simultaneous W1&ndash;W2 coherence (med &rho;<sub>W1W2</sub>=0.89) against a 0.33%&ndash;0.67% static-control false-positive rate. Conversely, 85.53% (1,345,642 / 1,573,362) of uncataloged VarWISE objects failed Pure thresholds, 76.71% (1,206,957) sit within |b|&lt;10&deg; of the Galactic plane, and 23.68% (454,293) of <code>varwiseext</code> sit at <code>variability_snr&le;5.0</code>. In the crowded Galactic plane (|b|=1&deg;), formal <code>w1sigmpro</code> underestimates empirical intra-visit scatter by k<sub>emp</sub>=1.87&times; (Pure), 2.17&times; (Extended-only), and 1.53&times; (static controls), pushing 82.7% of Galactic-plane static stars (23.6% overall) past naive SNR&ge;5. Our sign-preserving empirical null reduces the overall static-control false-positive rate 13&times; to 1.83% while showing that only 20.9% of Galactic-plane Extended-only candidates (14.3% for Extended-only LPVs) survive, with dual-band coherence (22.3%) indistinguishable from static controls (20.7%). Weighting audited uncataloged survival rates by exact full-sky Galactic-latitude strata implies <strong>440,000 to 560,000</strong> genuine new variables (point estimate 505,000; 95% CI 448,000&ndash;563,000; 444,000 net above the static-control floor).
    </div>
    <div class="keywords"><strong>Keywords:</strong> Infrared astronomy (786) &middot; Variable stars (1761) &middot; Time domain astronomy (2109) &middot; Astronomy data analysis (1858) &middot; Catalogs (205)</div>

    <h2 style="page-break-before: always;">1. Introduction</h2>
    <p>The VarWISE catalog (Paz et al. 2026) draws on ten years of infrared observations from NASA's NEOWISE-R mission (Mainzer et al. 2014). Hosted at NASA/IPAC IRSA, its Extended catalog (<code>varwiseext</code>) contains 1,918,082 objects, of which 457,080 meet the team's stricter Pure criteria (<code>varwisepure</code>). Among the 1,573,362 objects with no prior SIMBAD variability classification, 1,345,642 (85.53%) appear only in Extended. A full-sky NASA IRSA census places 76.71% (1,206,957) of the newly flagged objects within 10&deg; of the Milky Way plane. In these crowded fields, the light measured through an aperture can come from more than one star, so an apparent change in brightness need not be a change in the source itself.</p>
    <p>Our earlier audit of NASA Roman WFI (PID 1083), JWST NIRCam (PID 2736), and TESS SPOC data examined how well standard tests reproduced real noise in space-telescope measurements (<code>xo-null-audit</code>; Jacobs 2026, <a href="https://doi.org/10.5281/zenodo.25668122">doi:10.5281/zenodo.25668122</a>; <a href="https://github.com/michaelsamsonjacobs-cpu/xo-null-audit">github.com/michaelsamsonjacobs-cpu/xo-null-audit</a>). Across four Roman cameras, reversing the sign of the data (&minus;z) underestimated one-sided detector glitches by 4.52&times; to 11.99&times; (20.52&times; under drop-1 clipping; &gt;114&times; on unaligned JWST dithers). Pairing upstream 3&times;3 PSF hygiene with sign-preserving empirical nulls cut Roman false alarms 39.0% to 49.1%, shrank 80%-recall review queues 8.6&times; to 12.0&times;, and caught our own 12.19 SDE false candidate on TESS HD 50554. For VarWISE, ordinary stars in the same sky field offer a direct empirical check on how often NEOWISE-R measurement noise and unapplied data-quality flags (Cutri et al. 2015) pass for variability.</p>
    <p>We ask two questions. How often do ordinary, nonvariable stars pass a variability test as the field grows more crowded? How many newly flagged VarWISE sources still show evidence of variability once we account for camera flags, spacecraft roll, and measured noise? We examine all 1,918,082 cataloged rows via NASA IRSA TAP SQL and audit 2,284 full 10-year light curves across 52,811,219 single exposures in four complete sky tiles, using the identical aperture for candidates and static controls. We report results separately for Pure and Extended-only sources, then weight audited survival rates by the exact full-sky latitude distribution of newly flagged objects to estimate how many survive across the sky.</p>

    <h2>2. Data and Audit Methodology</h2>
    <h3>2.1 Full-Catalog NASA IRSA TAP Census</h3>
    <p>We queried the live NASA/IPAC IRSA TAP tables <code>varwisepure</code> and <code>varwiseext</code> directly across all ten published classes (Table 1). Two structural properties appear immediately: (1) 85.53% (1,345,642 / 1,573,362) of uncataloged VarWISE objects reside exclusively in <code>varwiseext \ varwisepure</code>, with three classes (<code>lpv</code>: 432,327; <code>rr</code>: 422,613, representing 99.95% of all uncataloged RR Lyrae; <code>ew</code>: 258,073) comprising 82.71% of the Extended-only tail, while 76.71% (1,206,957) of all uncataloged objects sit at |b|&lt;10&deg;; and (2) 23.68% (454,293) of <code>varwiseext</code> sit at <code>variability_snr&le;5.0</code> (including 50.1% of Extended <code>agn</code>), 6.68% (128,204) carry <code>blended_source&ge;0.5</code> or <code>latent_artifact&ge;0.5</code> (stored as continuous <code>F4.2</code> scores capped at &le;0.50 in <code>varwisepure</code>, whereas Paz et al. Table 5 lists binary 0/1 flags), and 29.73% (135,874) of <code>varwisepure</code> carry <code>suspect_period=1</code>.</p>

    <table>
      <caption>Table 1. Exact Full-Catalog NASA IRSA TAP Census of VarWISE Pure (N=457,080) and Extended (N=1,918,082)</caption>
      <thead><tr><th>Class</th><th>Pure Total</th><th>Pure New</th><th>Pure Susp. Per.</th><th>Ext Total</th><th>Ext-Only New</th><th>Ext Art.&ge;0.5</th><th>Ext SNR&le;5</th></tr></thead>
      <tbody>
        <tr><td><code>lpv</code></td><td>179,051</td><td>115,522</td><td>59,790 (33.4%)</td><td>664,671</td><td>432,327</td><td>34,632 (5.2%)</td><td>54,425 (8.2%)</td></tr>
        <tr><td><code>rr</code></td><td>12,752</td><td>204</td><td>1 (0.0%)</td><td>443,991</td><td>422,613</td><td>17,614 (4.0%)</td><td>158,097 (35.6%)</td></tr>
        <tr><td><code>ew</code></td><td>73,360</td><td>2,826</td><td>243 (0.3%)</td><td>349,398</td><td>258,073</td><td>30,474 (8.7%)</td><td>91,187 (26.1%)</td></tr>
        <tr><td><code>agn</code></td><td>85,467</td><td>67,653</td><td>65,684 (76.9%)</td><td>187,428</td><td>88,913</td><td>11,888 (6.3%)</td><td>93,882 (50.1%)</td></tr>
        <tr><td><code>ea</code></td><td>46,353</td><td>4,944</td><td>15 (0.0%)</td><td>95,765</td><td>34,989</td><td>8,696 (9.1%)</td><td>13,057 (13.6%)</td></tr>
        <tr><td><code>cv</code></td><td>34,316</td><td>21,514</td><td>3,227 (9.4%)</td><td>69,418</td><td>32,063</td><td>12,222 (17.6%)</td><td>19,996 (28.8%)</td></tr>
        <tr><td><code>unclear</code></td><td>317</td><td>262</td><td>98 (30.9%)</td><td>51,567</td><td>50,452</td><td>4,777 (9.3%)</td><td>9,945 (19.3%)</td></tr>
        <tr><td><code>yso</code></td><td>12,651</td><td>7,913</td><td>6,638 (52.5%)</td><td>24,827</td><td>10,938</td><td>2,578 (10.4%)</td><td>3,792 (15.3%)</td></tr>
        <tr><td><code>cep</code></td><td>3,217</td><td>668</td><td>178 (5.5%)</td><td>21,142</td><td>15,118</td><td>5,145 (24.3%)</td><td>9,907 (46.9%)</td></tr>
        <tr><td><code>sn</code></td><td>9,596</td><td>6,209</td><td>0 (0.0%)</td><td>9,875</td><td>161</td><td>178 (1.8%)</td><td>5 (0.1%)</td></tr>
        <tr class="tot"><td>Total</td><td>457,080</td><td>227,720</td><td>135,874 (29.7%)</td><td>1,918,082</td><td>1,345,642</td><td>128,204 (6.7%)</td><td>454,293 (23.7%)</td></tr>
      </tbody>
    </table>

    <h3>2.2 Live 52.8-Million-Exposure NEOWISE-R Single-Exposure Audit</h3>
    <p>We streamed all ten mission years (<code>year1</code>&ndash;<code>year10</code>) from NASA's public NEOWISE-R <code>L1b</code> AWS S3 Parquet archive across four complete order-5 HEALPix tiles (13.44 deg&sup2; total): <code>high_lat_N</code> (k<sub>0</sub>=2, k<sub>5</sub>=2560, |b|=79&deg;, 8.97M rows), <code>high_lat_S</code> (k<sub>0</sub>=4, k<sub>5</sub>=4608, |b|=56&deg;, 8.04M rows), <code>oph_margin</code> (k<sub>0</sub>=7, k<sub>5</sub>=7680, |b|=20&deg;, 13.10M rows), and <code>gal_plane</code> (k<sub>0</sub>=3, k<sub>5</sub>=3584, |b|=1&deg;, 22.70M rows). Every VarWISE object in each tile plus 300 randomly drawn non-VarWISE AllWISE static control stars per tile (1,200 total, exact 64-bit integer <code>allwise_cntr</code>, &gt;20&Prime; from VarWISE) were extracted through the identical r&le;1.25&Prime; 3D unit-sphere k-d tree aperture, yielding 2,284 full-depth 10-year light curves with tightly matched median Paz-filtered epochs (241.0 Pure, 225.0 Ext-Only, 235.5 Controls).</p>
    <p>On every light curve we reproduced Paz et al. Section 1.2 cuts (<code>cc_flags='0000'</code>, <code>qual_frame&gt;0</code>, <code>w1rchi2&le;10</code>, SNR&ge;4, 4&sigma; clip) and evaluated: (1) unapplied IPAC NEOWISE-R Explanatory Supplement flags (<code>saa_sep&lt;5&deg;</code>, <code>moon_masked&ne;'00'</code>, <code>nb&gt;1|na&gt;0</code>, <code>sso_flg&gt;0</code>, preserving valid Galactic-plane <code>qual_frame=5</code> frames); (2) empirical intra-visit error underestimation k<sub>emp</sub> = med(1.4826&middot;MAD<sub>intra</sub>)/med(<code>w1sigmpro</code>); (3) simultaneous visit-level Spearman &rho;(W1,W2) coherence (&rho;&gt;0.30, p&lt;0.05); (4) 6-month spacecraft roll-parity variance share R&sup2;<sub>parity</sub>; and (5) a sign-preserving visit-block empirical null adapting Jacobs (2026) from imaging stacks to infrared light curves (B=200 stratified resamples from centered intra-visit residuals without flipping sign, requiring p<sub>emp</sub>&lt;0.01 and SNR<sub>clean</sub>/k<sub>emp</sub>&ge;3.5, with a short-period allowance SNR<sub>clean</sub>/k<sub>emp</sub>&ge;4.0 for <code>ew/ea/rr/cep</code>).</p>

    <div class="fig">
      <img src="data:image/png;base64,{img_b64}" alt="VarWISE 4-panel audit figure">
      <div class="figcap"><strong>Figure 1.</strong> Live NASA NEOWISE-R / VarWISE single-exposure audit across 52,811,219 Year 1&ndash;10 <code>L1b</code> exposures and 2,284 audited objects (323 Pure, 761 Extended-only, 1,200 aperture-matched static controls; SHA-256 <code>bfbf54f9b573e122</code>). (A) Unapplied IPAC <code>L1b</code> hygiene flags inside Paz-filtered epochs. (B) Empirical formal error underestimation k<sub>emp</sub> rising from 1.02&times;&ndash;1.25&times; at high latitude to 1.87&times; (Pure) and 2.17&times; (Ext-Only) in the Galactic plane. (C) Simultaneous W1&ndash;W2 coherence vs. 6-month roll-parity share R&sup2;<sub>parity</sub>. (D) Naive Paz SNR&ge;5 vs. strict IPAC hygiene, roll-parity, and empirical null survival, cutting static-control FPR 13&times; (23.6% to 1.8%).</div>
    </div>

    <h2>3. Results</h2>
    <h3>3.1 High-Latitude VarWISE and AGN/CV/YSO Subsets Validate Cleanly</h3>
    <p>At |b|&ge;56&deg;, VarWISE validates strongly (Figure 1, Table 2). Every audited <code>varwisepure</code> source in <code>high_lat_N</code> (n=13) and <code>high_lat_S</code> (n=8) exhibits simultaneous W1&ndash;W2 coherence (100.0%, median &rho;<sub>W1W2</sub>=0.89), near-nominal formal errors (k<sub>emp</sub>=1.13&times;&ndash;1.17&times;), and 92.3%&ndash;100.0% strict null survival against just 0.33%&ndash;0.67% false positives among 600 matched static controls. Across all four tiles, Pure <code>agn</code> (n=31; 93.6% strict survival, 96.8% coherent), Pure <code>cv</code> (n=28; 82.1% strict, 100.0% coherent), Pure <code>ea</code> (n=24; 83.3% strict), and Extended-only <code>agn</code> (n=25; 88.0% strict, k<sub>emp</sub>=1.23&times;, &rho;<sub>W1W2</sub>=0.72) represent genuine discovery pools.</p>

    <table class="t2">
      <caption>Table 2. Live NASA NEOWISE-R Single-Exposure Audit Results by Sky Tile and Cohort (52.81M L1b Rows)</caption>
      <thead><tr><th>Tile (|b|)</th><th>Cohort</th><th>N</th><th>New (%)</th><th>Unapp. L1b (%)</th><th>k<sub>emp</sub></th><th>Naive &ge;5 (%)</th><th>W1W2 Coh. (%)</th><th>Strict Surv. (%)</th></tr></thead>
      <tbody>
        <tr><td>High-Lat N (79&deg;)</td><td>VarWISE Pure</td><td>13</td><td>38.5</td><td>0.25</td><td>1.13&times;</td><td>100.0</td><td>100.0</td><td>92.3</td></tr>
        <tr><td>High-Lat N (79&deg;)</td><td>VarWISE Ext-Only</td><td>8</td><td>50.0</td><td>0.52</td><td>1.25&times;</td><td>100.0</td><td>75.0</td><td>100.0</td></tr>
        <tr><td>High-Lat N (79&deg;)</td><td>Static Control</td><td>300</td><td>0.0</td><td>0.50</td><td>1.07&times;</td><td>0.7</td><td>15.9</td><td>0.7</td></tr>
        <tr class="sep"><td>High-Lat S (56&deg;)</td><td>VarWISE Pure</td><td>8</td><td>87.5</td><td>29.20</td><td>1.17&times;</td><td>100.0</td><td>100.0</td><td>100.0</td></tr>
        <tr><td>High-Lat S (56&deg;)</td><td>VarWISE Ext-Only</td><td>14</td><td>85.7</td><td>29.18</td><td>1.15&times;</td><td>100.0</td><td>78.6</td><td>85.7</td></tr>
        <tr><td>High-Lat S (56&deg;)</td><td>Static Control</td><td>300</td><td>0.0</td><td>30.29</td><td>1.02&times;</td><td>1.7</td><td>6.9</td><td>0.3</td></tr>
        <tr class="sep"><td>Sco-Oph (20&deg;)</td><td>VarWISE Pure</td><td>21</td><td>33.3</td><td>40.88</td><td>1.38&times;</td><td>100.0</td><td>75.0</td><td>66.7</td></tr>
        <tr><td>Sco-Oph (20&deg;)</td><td>VarWISE Ext-Only</td><td>32</td><td>81.3</td><td>37.36</td><td>1.23&times;</td><td>96.9</td><td>32.3</td><td>53.1</td></tr>
        <tr><td>Sco-Oph (20&deg;)</td><td>Static Control</td><td>300</td><td>0.0</td><td>36.00</td><td>1.03&times;</td><td>9.3</td><td>9.7</td><td>0.3</td></tr>
        <tr class="sep"><td>Gal. Plane (1&deg;)</td><td>VarWISE Pure</td><td>281</td><td>60.9</td><td>10.47</td><td>1.87&times;</td><td>100.0</td><td>66.1</td><td>56.6</td></tr>
        <tr><td>Gal. Plane (1&deg;)</td><td>VarWISE Ext-Only</td><td>707</td><td>94.5</td><td>8.99</td><td>2.17&times;</td><td>100.0</td><td>22.3</td><td>20.9</td></tr>
        <tr><td>Gal. Plane (1&deg;)</td><td>Static Control</td><td>300</td><td>0.0</td><td>14.83</td><td>1.53&times;</td><td>82.7</td><td>20.7</td><td>6.0</td></tr>
        <tr class="tot"><td>All 4 Tiles</td><td>VarWISE Pure</td><td>323</td><td>58.8</td><td>12.50</td><td>1.77&times;</td><td>100.0</td><td>68.9</td><td>59.8</td></tr>
        <tr class="tot"><td>All 4 Tiles</td><td>VarWISE Ext-Only</td><td>761</td><td>93.3</td><td>10.47</td><td>2.14&times;</td><td>99.9</td><td>24.4</td><td>24.3</td></tr>
        <tr class="tot"><td>All 4 Tiles</td><td>Static Control</td><td>1,200</td><td>0.0</td><td>20.41</td><td>1.09&times;</td><td>23.6</td><td>14.5</td><td>1.8</td></tr>
      </tbody>
    </table>

    <h3>3.2 Unapplied IPAC L1b Flags and Galactic-Plane Formal Error Collapse</h3>
    <p>In southern and intermediate fields (<code>high_lat_S</code>, <code>oph_margin</code>), 29.2%&ndash;40.9% of Paz-passing epochs retain unremoved <code>saa_sep&lt;5&deg;</code> (20.1%&ndash;26.5%, including 14.6%&ndash;19.6% inside the SAA boundary) or <code>moon_masked&ne;'00'</code> (10.0%&ndash;16.2%) exposures. In <code>gal_plane</code>, 9.0%&ndash;10.5% of Paz-passing epochs undergo active PSF deblending (<code>nb&gt;1|na&gt;0</code>), and 11.8% of Pure (30.8% Pure <code>yso</code>) plus 13.7% of Extended-only sources have &gt;25% deblended epochs. Galactic-plane crowding causes formal <code>w1sigmpro</code> to underestimate true intra-visit scatter by 1.53&times; for ordinary static stars (pushing 82.7%, or 248/300, past naive SNR&ge;5) and <strong>2.17&times;</strong> for <code>varwise_ext_only</code> (n=707, 94.5% uncataloged). Under empirical calibration, only 20.9% of Galactic-plane Extended-only objects survive, with W1&ndash;W2 coherence (22.3%, median &rho;=0.226) matching static controls (20.7%). Extended-only <code>lpv</code> (n=470) drops to 14.3% strict survival, <code>unclear</code> (n=24) to 16.7%, <code>rr</code> (n=87) to 11.5% W1&ndash;W2 coherence (4.6% visit-block null; 29.9% with short-period allowance), and <code>ew</code> (n=103) to 24.8% coherence (36.9% with short-period allowance).</p>

    <h3>3.3 Implied Full-Sky Yield Among the 1.57 Million Uncataloged Candidates</h3>
    <p>Weighting audited strict survival rates of uncataloged (<code>simbad_type IS NULL</code>) sources (100.0% high-lat Pure, 100.0% mid-lat Pure, 43.3% plane Pure; 93.8% high-lat Ext-Only, 53.9% mid-lat Ext-Only, 18.0% plane Ext-Only) by exact full-sky NASA IRSA TAP counts across |b|&lt;10&deg; (1,206,957), 10&deg;&le;|b|&lt;35&deg; (290,082), and |b|&ge;35&deg; (76,323) implies 505,000 surviving new variables (32.1% of 1,573,362; 95% CI 448,000&ndash;563,000; 444,000 net above the residual static-control floor; 379,000 under the visit-block null alone; 540,000 under an independent 10-class stratification). Taken together, these four sky tiles support a full-sky estimate of <strong>440,000 to 560,000</strong> genuine new variables.</p>

    <h2>4. Recommended Clean-Selection Recipe and Open Release</h2>
    <ol>
      <li><strong>IRSA TAP Pre-Filter:</strong> Start from <code>varwisepure</code> (or extragalactic <code>varwiseext</code> <code>agn</code> with |b|&gt;20&deg;, <code>variability_snr&gt;5.0</code>, <code>blended_source&lt;0.2</code>, <code>latent_artifact&lt;0.2</code>, <code>confidence&ge;0.85</code>; do not rely on <code>suspect_period=1</code>).</li>
      <li><strong>Single-Exposure L1b Verification:</strong> Enforce <code>saa_sep&ge;5.0</code>, <code>moon_masked='00'</code>, <code>nb=1</code>, <code>na=0</code>, <code>sso_flg=0</code>, <code>qual_frame&gt;0</code>, compute per-object k<sub>emp</sub>, and require SNR<sub>clean</sub>/k<sub>emp</sub>&ge;3.5, R&sup2;<sub>parity</sub>&le;0.45, and &rho;<sub>W1W2</sub>&gt;0.30 (p&lt;0.05) for long-period and aperiodic classes.</li>
    </ol>
    <p>All scripts, IRSA census tables, full-sky yield logs, and SHA-256-verified outputs (prefix <code>bfbf54f9b573e122</code>) are released openly alongside our companion NASA Roman, TESS, and JWST archive (<a href="https://github.com/michaelsamsonjacobs-cpu/xo-null-audit"><code>xo-null-audit</code></a>, <a href="https://doi.org/10.5281/zenodo.25668122">Zenodo DOI 10.5281/zenodo.25668122</a>).</p>

    <h2>References</h2>
    <div class="refs">
      <p>Cutri, R. M., Mainzer, A., Conrow, T., et al. 2015, Explanatory Supplement to the NEOWISE Data Release Products (IPAC/Caltech)</p>
      <p>Jacobs, M. 2026, <em>xo-null-audit: Sign-Preserving Empirical Nulls and Upstream PSF Filtering for Roman WFI, TESS, and JWST Moving-Object Stacking</em> (v1.0.1), Qluu Lab, Zenodo, <a href="https://doi.org/10.5281/zenodo.25668122">doi:10.5281/zenodo.25668122</a> (Concept DOI: 10.5281/zenodo.25668121; <a href="https://github.com/michaelsamsonjacobs-cpu/xo-null-audit">github.com/michaelsamsonjacobs-cpu/xo-null-audit</a>; interactive brief: <a href="https://michaelsamsonjacobs-cpu.github.io/xo-null-audit/">michaelsamsonjacobs-cpu.github.io/xo-null-audit</a>)</p>
      <p>Mainzer, A., Bauer, J., Cutri, R. M., et al. 2014, ApJ, 792, 30</p>
      <p>Paz, M., Kirkpatrick, J. D., et al. 2026, arXiv:2605.19059 (VarWISE; IRSA DOIs 10.26131/IRSA656, IRSA657, IRSA658)</p>
    </div>
    </body></html>"""

    tmp = ROOT / "_paper_render.html"
    tmp.write_text(html_doc, encoding="utf-8")
    with sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page()
        pg.goto(tmp.as_uri(), wait_until="networkidle")
        pg.pdf(path=str(PDF_PATH), prefer_css_page_size=True, print_background=True)
        br.close()
    tmp.unlink(missing_ok=True)

    # Package arXiv / RNAAS Upload Bundle (.tex + 300-DPI PNG)
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(TEX_PATH, arcname=TEX_PATH.name)
        zf.write(PNG_PATH, arcname=PNG_PATH.name)

    if HOT_DIR.is_dir():
        (HOT_DIR / PDF_PATH.name).write_bytes(PDF_PATH.read_bytes())
        (HOT_DIR / ZIP_PATH.name).write_bytes(ZIP_PATH.read_bytes())

    d = fitz.open(PDF_PATH)
    n = len(d)
    for old_qa in ROOT.glob("qa_paper_p*.png"):
        old_qa.unlink()
    for i in range(n):
        d[i].get_pixmap(dpi=130).save(str(ROOT / f"qa_paper_p{i+1}.png"))
    d.close()
    print(f"BUILT PAPER PDF ({n} pages): {PDF_PATH}")
    print(f"BUILT ARXIV/RNAAS BUNDLE: {ZIP_PATH} ({ZIP_PATH.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
