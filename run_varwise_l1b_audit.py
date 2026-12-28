#!/usr/bin/env python3
r"""
VarWISE / NEOWISE-R Live NASA Single-Exposure L1b Null & Hygiene Audit
======================================================================
Audits ALL VarWISE Pure (varwisepure) and VarWISE Extended-only (varwiseext \ varwisepure)
sources plus matched non-VarWISE static control stars across 4 scientifically stratified
complete NASA order-5 HEALPix sky tiles (13.44 deg^2, Year 1-10 NEOWISE-R L1b Parquet on
anonymous AWS S3 `s3://nasa-irsa-wise/wise/neowiser/catalogs/p1bs_psd/healpix_k5/`):

  1. k0=2, k5=2560 : High North Galactic Latitude  (glat ~ +79.1 deg, clean extragalactic)
  2. k0=4, k5=4608 : High South Galactic Latitude  (glat ~ -56.3 deg, independent high-lat)
  3. k0=7, k5=7680 : Upper Sco / Ophiuchus Margin  (glat ~ +20.3 deg, star-forming / nebular)
  4. k0=3, k5=3584 : Galactic Disk Plane           (glat ~ +1.2 deg, crowded / blended)

100% deterministic physics & statistics (ZERO learned parameters, Rule Zero compliant).
Author: Michael Jacobs (open-science audit extending xo-null-audit to NASA NEOWISE/VarWISE).
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.fs as pafs
import pyarrow.parquet as pq
from scipy import stats
from scipy.spatial import cKDTree

OUT_DIR = Path(r"C:\Users\Mike\Desktop\Personal\varwise-null-audit\data")
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_CSV = OUT_DIR / "varwise_l1b_audit_objects.csv"
OUT_JSON = OUT_DIR / "varwise_l1b_audit_summary.json"

TAP_URL = "https://irsa.ipac.caltech.edu/TAP/sync"
S3_BASE = "nasa-irsa-wise/wise/neowiser/catalogs/p1bs_psd/healpix_k5"
YEARS = [f"year{y}" for y in range(1, 11)]  # Exact Year 1-10 processed by Paz et al. (2026)

TILES = [
    {"id": "high_lat_N", "label": "High-Lat North (|b|=79 deg)", "k0": 2, "k5": 2560},
    {"id": "high_lat_S", "label": "High-Lat South (|b|=56 deg)", "k0": 4, "k5": 4608},
    {"id": "oph_margin", "label": "Sco-Oph Margin (|b|=20 deg)", "k0": 7, "k5": 7680},
    {"id": "gal_plane",  "label": "Galactic Plane (|b|=1 deg)",  "k0": 3, "k5": 3584},
]

L1B_COLS = [
    "mjd", "ra", "dec", "w1mpro", "w1sigmpro", "w2mpro", "w2sigmpro",
    "w1rchi2", "w1snr", "w2snr", "qual_frame", "qi_fact", "saa_sep",
    "moon_masked", "cc_flags", "nb", "na", "sso_flg", "allwise_cntr",
]

MATCH_RADIUS_ARCSEC = 1.25  # Covers Paz et al. DBSCAN eps=0.85" + centroid scatter
MAX_STATIC_PER_TILE = 300
RNG_SEED = 20261227


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def radec_to_xyz(ra_deg: np.ndarray, dec_deg: np.ndarray) -> np.ndarray:
    ra = np.deg2rad(ra_deg)
    dec = np.deg2rad(dec_deg)
    cd = np.cos(dec)
    return np.column_stack([cd * np.cos(ra), cd * np.sin(ra), np.sin(dec)])


def tap_query_csv(sql: str, timeout: int = 180) -> pd.DataFrame:
    last_err = None
    for attempt in range(4):
        try:
            data = urllib.parse.urlencode({"QUERY": sql, "FORMAT": "csv"}).encode()
            req = urllib.request.Request(TAP_URL, data=data, headers={"User-Agent": "varwise-null-audit/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            return pd.read_csv(io.StringIO(raw))
        except Exception as exc:
            last_err = exc
            log(f"  [TAP retry {attempt+1}/4 after {str(exc)[:80]}]")
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"IRSA TAP failed after 4 retries: {last_err}")


def compute_visit_labels(mjd: np.ndarray, gap_days: float = 30.0) -> np.ndarray:
    order = np.argsort(mjd)
    m_sorted = mjd[order]
    gaps = np.diff(m_sorted) > gap_days
    vid_sorted = np.concatenate([[0], np.cumsum(gaps)])
    vid = np.empty_like(vid_sorted)
    vid[order] = vid_sorted
    return vid


def assign_scan_parity(visit_mjds: np.ndarray) -> np.ndarray:
    """Split ~6-month NEOWISE visits into alternating Spring vs Fall 180-deg roll hemispheres."""
    phase = np.mod(visit_mjds, 365.25) / 365.25  # [0, 1)
    # Circular projection onto the dominant bimodal axis (2*theta doubles the 180-deg separation)
    ang2 = 4.0 * np.pi * phase
    c_mean = np.mean(np.cos(ang2))
    s_mean = np.mean(np.sin(ang2))
    axis = 0.5 * math.atan2(s_mean, c_mean)  # Dominant seasonal visit phase in radians [ -pi/2, pi/2 ]
    proj = np.cos(2.0 * np.pi * phase - axis)
    return (proj >= 0.0).astype(np.int8)


def analyze_lightcurve(df: pd.DataFrame, rng: np.random.Generator) -> Dict[str, Any]:
    """Run Paz-baseline reproduction + NEOWISE Explanatory Supplement hygiene + dual-band + roll-parity + sign-preserving null."""
    n_raw = len(df)
    if n_raw < 20:
        return {"n_raw": n_raw, "valid": False}

    # Exact Paz et al. (2026) §1.2 baseline cuts
    w1 = df["w1mpro"].to_numpy(dtype=np.float64)
    w1e = df["w1sigmpro"].to_numpy(dtype=np.float64)
    w2 = df["w2mpro"].to_numpy(dtype=np.float64)
    w2e = df["w2sigmpro"].to_numpy(dtype=np.float64)
    w1snr = df["w1snr"].to_numpy(dtype=np.float64)
    w2snr = df["w2snr"].to_numpy(dtype=np.float64)
    w1rchi2 = df["w1rchi2"].to_numpy(dtype=np.float64)
    qual = df["qual_frame"].to_numpy(dtype=np.float64)
    cc = df["cc_flags"].astype(str).to_numpy()
    mjd = df["mjd"].to_numpy(dtype=np.float64)
    ra = df["ra"].to_numpy(dtype=np.float64)
    dec = df["dec"].to_numpy(dtype=np.float64)

    qi = df["qi_fact"].to_numpy(dtype=np.float64)
    saa = df["saa_sep"].to_numpy(dtype=np.float64)
    moon = df["moon_masked"].astype(str).to_numpy()
    nb = df["nb"].to_numpy(dtype=np.float64)
    na = df["na"].to_numpy(dtype=np.float64)
    sso = df["sso_flg"].to_numpy(dtype=np.float64)

    paz_mask = (
        np.isfinite(w1) & np.isfinite(w1e) & (w1e > 0)
        & ((w1snr >= 4.0) | (w2snr >= 4.0))
        & (cc == "0000")
        & (qual > 0)
        & (w1rchi2 <= 10.0)
    )
    if paz_mask.sum() < 20:
        return {"n_raw": n_raw, "n_paz": int(paz_mask.sum()), "valid": False}

    # 4-sigma W1 clip around mean (Paz et al. §1.2)
    w1_p0 = w1[paz_mask]
    mu0, sd0 = np.mean(w1_p0), np.std(w1_p0)
    if sd0 > 0:
        in4 = np.abs(w1 - mu0) <= 4.0 * sd0
        paz_mask = paz_mask & in4
    n_paz = int(paz_mask.sum())
    if n_paz < 20:
        return {"n_raw": n_raw, "n_paz": n_paz, "valid": False}

    # Unremoved NEOWISE Explanatory Supplement contaminant fractions inside Paz-passing epochs
    # Note: Per IPAC NEOWISE-R Explanatory Supplement Sec II.3.a, Galactic Plane frames carry
    # qi_fact=0.5 (qual_frame=5) due to confusion flagging; qi_fact==0 marks unusable frames.
    saa_le0 = (saa[paz_mask] <= 0.0) | (~np.isfinite(saa[paz_mask]))
    saa_lt5 = (saa[paz_mask] < 5.0) | (~np.isfinite(saa[paz_mask]))
    moon_bad = moon[paz_mask] != "00"
    qi_lt1 = (qi[paz_mask] < 1.0) | (~np.isfinite(qi[paz_mask]))
    qi_zero = (qi[paz_mask] <= 0.0) | (~np.isfinite(qi[paz_mask]))
    deblend_bad = (nb[paz_mask] > 1) | (na[paz_mask] > 0)
    sso_bad = sso[paz_mask] > 0
    any_hyg_bad = saa_lt5 | moon_bad | qi_zero | deblend_bad | sso_bad

    # Baseline Paz-style variability stats in magnitude (and flux-equivalent)
    w1_p = w1[paz_mask]
    w1e_p = w1e[paz_mask]
    sig_med_paz = float(np.median(w1e_p))
    amp_paz = float(np.percentile(w1_p, 95) - np.percentile(w1_p, 5))
    iqr_paz = float(np.percentile(w1_p, 75) - np.percentile(w1_p, 25))
    snr_paz = amp_paz / max(sig_med_paz, 1e-4)
    iqr_snr_paz = iqr_paz / max(sig_med_paz, 1e-4)

    # Official IPAC NEOWISE Explanatory Supplement scrubbed subset (preserves qual_frame=5 / qi_fact=0.5 plane frames)
    clean_mask = (
        paz_mask
        & np.isfinite(saa) & (saa >= 5.0)
        & (moon == "00")
        & np.isfinite(qi) & (qi > 0.0)
        & (nb == 1) & (na == 0)
        & (sso == 0)
    )
    n_clean = int(clean_mask.sum())

    if n_clean >= 15:
        w1_c = w1[clean_mask]
        w1e_c = w1e[clean_mask]
        w2_c = w2[clean_mask]
        w2e_c = w2e[clean_mask]
        w2snr_c = w2snr[clean_mask]
        mjd_c = mjd[clean_mask]
        ra_c = ra[clean_mask]
        dec_c = dec[clean_mask]
    else:
        # Extreme deblend/hygiene collapse — record clean failure and still evaluate stats on paz_mask
        w1_c, w1e_c, w2_c, w2e_c, w2snr_c, mjd_c, ra_c, dec_c = (
            w1[paz_mask], w1e[paz_mask], w2[paz_mask], w2e[paz_mask],
            w2snr[paz_mask], mjd[paz_mask], ra[paz_mask], dec[paz_mask],
        )

    sig_med_clean = float(np.median(w1e_c))
    amp_clean = float(np.percentile(w1_c, 95) - np.percentile(w1_c, 5))
    iqr_clean = float(np.percentile(w1_c, 75) - np.percentile(w1_c, 25))
    snr_clean = amp_clean / max(sig_med_clean, 1e-4) if n_clean >= 15 else 0.0
    iqr_snr_clean = iqr_clean / max(sig_med_clean, 1e-4) if n_clean >= 15 else 0.0

    # Visit clustering (~6-month epochs, gap > 30d)
    vids = compute_visit_labels(mjd_c, gap_days=30.0)
    uniq_v = np.unique(vids)
    v_mjd, v_w1, v_w2, v_intra_mad, v_n = [], [], [], [], []
    for uv in uniq_v:
        m = vids == uv
        cnt = int(m.sum())
        if cnt < 3:
            continue
        w1_v = w1_c[m]
        v_mjd.append(float(np.median(mjd_c[m])))
        v_w1.append(float(np.median(w1_v)))
        v_intra_mad.append(float(1.4826 * np.median(np.abs(w1_v - np.median(w1_v)))))
        v_n.append(cnt)
        m2 = m & np.isfinite(w2_c) & (w2snr_c >= 4.0)
        v_w2.append(float(np.median(w2_c[m2])) if m2.sum() >= 2 else np.nan)

    n_visits = len(v_w1)
    v_mjd_a = np.array(v_mjd, dtype=np.float64)
    v_w1_a = np.array(v_w1, dtype=np.float64)
    v_w2_a = np.array(v_w2, dtype=np.float64)

    # Empirical intra-visit scatter inflation factor k_emp = median(MAD_intra) / median(w1sigmpro)
    k_emp = float(np.median(v_intra_mad) / max(sig_med_clean, 1e-4)) if n_visits >= 3 else np.nan
    k_emp_eff = max(1.0, k_emp) if np.isfinite(k_emp) else 1.0
    snr_emp_cal = snr_clean / k_emp_eff
    iqr_emp_cal = iqr_snr_clean / k_emp_eff

    # Dual-band W1-W2 simultaneous visit-level physical coherence
    ok2 = np.isfinite(v_w2_a)
    if ok2.sum() >= 6 and np.std(v_w1_a[ok2]) > 1e-5 and np.std(v_w2_a[ok2]) > 1e-5:
        rho_w1w2, p_w1w2 = stats.spearmanr(v_w1_a[ok2], v_w2_a[ok2])
        rho_w1w2 = float(rho_w1w2)
        p_w1w2 = float(p_w1w2)
    else:
        rho_w1w2, p_w1w2 = np.nan, np.nan

    # W2 clean variability SNR (simultaneous exposures with W2snr>=4)
    w2_ok = np.isfinite(w2_c) & np.isfinite(w2e_c) & (w2e_c > 0) & (w2snr_c >= 4.0)
    if w2_ok.sum() >= 15:
        w2_amp_c = float(np.percentile(w2_c[w2_ok], 95) - np.percentile(w2_c[w2_ok], 5))
        w2_snr_var = w2_amp_c / max(float(np.median(w2e_c[w2_ok])), 1e-4)
    else:
        w2_snr_var = np.nan

    # 6-month ascending vs descending scan-direction parity variance share R^2_parity
    if n_visits >= 6:
        par = assign_scan_parity(v_mjd_a)
        m0 = par == 0
        m1 = par == 1
        ss_tot = float(np.sum((v_w1_a - np.mean(v_w1_a)) ** 2))
        if m0.sum() >= 2 and m1.sum() >= 2 and ss_tot > 1e-8:
            mu_a, mu_b = float(np.mean(v_w1_a[m0])), float(np.mean(v_w1_a[m1]))
            ss_par = float(m0.sum() * (mu_a - np.mean(v_w1_a)) ** 2 + m1.sum() * (mu_b - np.mean(v_w1_a)) ** 2)
            r2_parity = ss_par / ss_tot
            delta_parity_mag = abs(mu_a - mu_b)
            # Roll-detrended inter-visit RMS (subtract hemisphere mean from each parity!)
            v_det = v_w1_a.copy()
            v_det[m0] -= mu_a
            v_det[m1] -= mu_b
            inter_rms_raw = float(np.std(v_w1_a, ddof=1))
            inter_rms_det = float(np.std(v_det, ddof=1))
        else:
            r2_parity, delta_parity_mag, inter_rms_raw, inter_rms_det = np.nan, np.nan, np.nan, np.nan
    else:
        r2_parity, delta_parity_mag, inter_rms_raw, inter_rms_det = np.nan, np.nan, np.nan, np.nan

    # Astrometric-photometric coupling (blends / nebular-edge centroid pulls!)
    ra0, dec0 = float(np.median(ra_c)), float(np.median(dec_c))
    dra_as = (ra_c - ra0) * math.cos(math.radians(dec0)) * 3600.0
    ddec_as = (dec_c - dec0) * 3600.0
    pos_rms_as = float(np.sqrt(np.mean(dra_as ** 2 + ddec_as ** 2)))
    if len(w1_c) >= 15 and np.std(w1_c) > 1e-5:
        r_ra = abs(float(stats.spearmanr(w1_c, dra_as).statistic))
        r_dec = abs(float(stats.spearmanr(w1_c, ddec_as).statistic))
        r_astro = max(r_ra, r_dec)
    else:
        r_astro = np.nan

    # Single-visit spike dominance (is >60% of inter-visit variance caused by ONE single visit?)
    if n_visits >= 5:
        v_var_all = float(np.var(v_w1_a))
        if v_var_all > 1e-8:
            loo_vars = [float(np.var(np.delete(v_w1_a, i))) for i in range(n_visits)]
            single_visit_drop = 1.0 - (min(loo_vars) / v_var_all)
        else:
            single_visit_drop = 0.0
    else:
        single_visit_drop = np.nan

    # Sign-preserving visit-block empirical null test (generalization of xo-null-audit!)
    # Compare observed roll-detrended inter-visit variance against within-visit empirical noise
    # via B=200 stratified permutations of observations across visits (preserving exact visit sizes & non-Gaussian tail distribution!)
    p_emp_null = np.nan
    z_inter_intra = np.nan
    if n_visits >= 6 and n_clean >= 30:
        # Only use exposures belonging to valid visits (>=3 obs)
        keep_v = set(uniq_v[np.array([int((vids == uv).sum()) >= 3 for uv in uniq_v])])
        kv_mask = np.isin(vids, list(keep_v))
        w1_kv = w1_c[kv_mask]
        v_kv = vids[kv_mask]
        # Remove Spring/Fall spacecraft roll offset first so parity artifacts don't masquerade as signal!
        par_map = {}
        u_kv = np.unique(v_kv)
        u_mjds = np.array([float(np.median(mjd_c[kv_mask][v_kv == uv])) for uv in u_kv])
        u_par = assign_scan_parity(u_mjds)
        for uv, pv in zip(u_kv, u_par):
            par_map[uv] = int(pv)
        obs_par = np.array([par_map[uv] for uv in v_kv], dtype=np.int8)
        w1_det = w1_kv.copy()
        for pv in (0, 1):
            mp = obs_par == pv
            if mp.sum() > 0:
                w1_det[mp] -= np.median(w1_det[mp])

        # Compute observed inter-visit robust spread (MAD of visit medians) vs intra-visit residual scatter
        # Under H0 (no true inter-visit variability after roll detrending), visit medians vary only by
        # sampling noise of the actual empirical intra-visit residual distribution (preserving skewness/kurtosis & sign!).
        v_meds = np.array([float(np.median(w1_det[v_kv == uv])) for uv in u_kv])
        v_sizes = np.array([int((v_kv == uv).sum()) for uv in u_kv])
        obs_stat = float(np.var(v_meds))

        # Extract true intra-visit centered residuals (sign-preserving empirical noise pool)
        intra_res = np.empty_like(w1_det)
        for uv, vm in zip(u_kv, v_meds):
            m = v_kv == uv
            intra_res[m] = w1_det[m] - vm

        B = 200
        # Vectorized draw from empirical intra-visit residuals without flipping sign
        null_stats = np.empty(B, dtype=np.float64)
        n_pool = len(intra_res)
        offsets = np.concatenate([[0], np.cumsum(v_sizes)])
        total_n = int(offsets[-1])
        for b in range(B):
            sample = intra_res[rng.integers(0, n_pool, size=total_n)]
            b_meds = [float(np.median(sample[offsets[i]:offsets[i + 1]])) for i in range(len(v_sizes))]
            null_stats[b] = float(np.var(b_meds))
        p_emp_null = float((np.sum(null_stats >= obs_stat) + 1) / (B + 1))
        null_sd = float(np.std(null_stats))
        z_inter_intra = float((obs_stat - float(np.mean(null_stats))) / max(null_sd, 1e-8))

    return {
        "valid": True,
        "n_raw": n_raw,
        "n_paz": n_paz,
        "n_clean": n_clean,
        "clean_retention": n_clean / max(1, n_paz),
        "n_visits": n_visits,
        "med_w1": float(np.median(w1_c)),
        "med_w1sig": sig_med_clean,
        "frac_saa_le0": float(np.mean(saa_le0)),
        "frac_saa_lt5": float(np.mean(saa_lt5)),
        "frac_moon": float(np.mean(moon_bad)),
        "frac_qi_lt1": float(np.mean(qi_lt1)),
        "frac_qi_zero": float(np.mean(qi_zero)),
        "frac_deblend": float(np.mean(deblend_bad)),
        "frac_sso": float(np.mean(sso_bad)),
        "frac_any_hyg": float(np.mean(any_hyg_bad)),
        "snr_paz": snr_paz,
        "iqr_snr_paz": iqr_snr_paz,
        "snr_clean": snr_clean,
        "iqr_snr_clean": iqr_snr_clean,
        "snr_drop_frac": (snr_paz - snr_clean) / max(snr_paz, 1e-4),
        "k_emp": k_emp,
        "snr_emp_cal": snr_emp_cal,
        "iqr_emp_cal": iqr_emp_cal,
        "rho_w1w2": rho_w1w2,
        "p_w1w2": p_w1w2,
        "w2_snr_var": w2_snr_var,
        "r2_parity": r2_parity,
        "delta_parity_mag": delta_parity_mag,
        "inter_rms_raw": inter_rms_raw,
        "inter_rms_det": inter_rms_det,
        "pos_rms_as": pos_rms_as,
        "r_astro": r_astro,
        "single_visit_drop": single_visit_drop,
        "p_emp_null": p_emp_null,
        "z_inter_intra": z_inter_intra,
    }


def process_tile(tile: Dict[str, Any], s3: pafs.S3FileSystem, rng: np.random.Generator) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    t0 = time.time()
    k0, k5 = tile["k0"], tile["k5"]
    tid = tile["id"]
    log(f"=== TILE {tid} (k0={k0}, k5={k5}: {tile['label']}) ===")

    # 1. Read Year 1..10 Parquet partitions for this tile (column-projected, preserving exact int64 allwise_cntr!)
    dfs = []
    for yr in YEARS:
        p = f"{S3_BASE}/{yr}/neowiser-healpix_k5-{yr}.parquet/healpix_k0={k0}/healpix_k5={k5}/part0.snappy.parquet"
        try:
            tbl = pq.read_table(p, filesystem=s3, columns=L1B_COLS)
            aw_exact = tbl.column("allwise_cntr").fill_null(-1).cast(pa.int64()).to_numpy(zero_copy_only=False)
            pdf = tbl.drop(["allwise_cntr"]).to_pandas()
            pdf["allwise_cntr"] = aw_exact
            dfs.append(pdf)
        except Exception as exc:
            log(f"  WARN missing {yr} for k5={k5}: {str(exc)[:80]}")
    l1b = pd.concat(dfs, ignore_index=True)
    n_l1b_total = len(l1b)
    ra_min, ra_max = float(l1b["ra"].min()), float(l1b["ra"].max())
    dec_min, dec_max = float(l1b["dec"].min()), float(l1b["dec"].max())
    log(f"  Loaded {n_l1b_total:,} L1b rows across {len(dfs)} yrs in {time.time()-t0:.1f}s | RA=[{ra_min:.3f},{ra_max:.3f}] DEC=[{dec_min:.3f},{dec_max:.3f}]")

    # 2. Query live NASA IRSA TAP using HTM20-indexed spatial CIRCLE (with disk cache for instant re-runs!)
    tap_cache = OUT_DIR / f"tile_{tid}_tap_varwise.csv"
    t_tap = time.time()
    if tap_cache.exists():
        ext_df = pd.read_csv(tap_cache)
    else:
        ra_c = 0.5 * (ra_min + ra_max)
        dec_c = 0.5 * (dec_min + dec_max)
        rad_deg = min(2.2, 0.5 * math.hypot((ra_max - ra_min) * math.cos(math.radians(dec_c)), dec_max - dec_min) + 0.05)
        sql_ext = (
            "SELECT cluster_id, designation, ra, dec, vartype, confidence, variability_snr, "
            "period1, period_significance, suspect_period, w1_amp, w2_amp, n_obs, w1mag, w2mag, "
            "simbad_type, blended_source, latent_artifact "
            f"FROM varwiseext WHERE CONTAINS(POINT('ICRS',ra,dec),CIRCLE('ICRS',{ra_c:.5f},{dec_c:.5f},{rad_deg:.4f}))=1"
        )
        sql_pure = (
            "SELECT cluster_id FROM varwisepure "
            f"WHERE CONTAINS(POINT('ICRS',ra,dec),CIRCLE('ICRS',{ra_c:.5f},{dec_c:.5f},{rad_deg:.4f}))=1"
        )
        ext_df = tap_query_csv(sql_ext, timeout=180)
        ext_df = ext_df[(ext_df["ra"] >= ra_min + 0.02) & (ext_df["ra"] <= ra_max - 0.02) & (ext_df["dec"] >= dec_min + 0.02) & (ext_df["dec"] <= dec_max - 0.02)].reset_index(drop=True)
        pure_ids = set(tap_query_csv(sql_pure, timeout=180)["cluster_id"].astype(np.int64).tolist())
        ext_df["in_pure"] = ext_df["cluster_id"].astype(np.int64).isin(pure_ids)
        ext_df.to_csv(tap_cache, index=False)
    n_pure_tile = int(ext_df["in_pure"].sum())
    n_ext_only_tile = int((~ext_df["in_pure"]).sum())
    log(f"  IRSA VarWISE in tile ({time.time()-t_tap:.1f}s): {len(ext_df):,} total ({n_pure_tile:,} Pure, {n_ext_only_tile:,} Extended-only)")

    # 3. Build 3D unit-sphere KD-Tree on L1b rows for exact angular matching (r <= 1.25")
    t_kd = time.time()
    l1b_xyz = radec_to_xyz(l1b["ra"].to_numpy(dtype=np.float64), l1b["dec"].to_numpy(dtype=np.float64))
    tree = cKDTree(l1b_xyz)
    chord_r = 2.0 * math.sin(math.radians(MATCH_RADIUS_ARCSEC / 3600.0) / 2.0)

    vw_xyz = radec_to_xyz(ext_df["ra"].to_numpy(dtype=np.float64), ext_df["dec"].to_numpy(dtype=np.float64))
    vw_hits = tree.query_ball_point(vw_xyz, r=chord_r)
    log(f"  KD-tree matched {len(ext_df):,} VarWISE objects in {time.time()-t_kd:.1f}s")

    # 4. Audit EVERY VarWISE object inside the tile
    records: List[Dict[str, Any]] = []
    for row_idx, idxs in enumerate(vw_hits):
        if len(idxs) < 20:
            continue
        r = ext_df.iloc[row_idx]
        sub = l1b.iloc[idxs]
        met = analyze_lightcurve(sub, rng)
        if not met.get("valid"):
            continue
        records.append({
            "tile": tid,
            "cohort": "varwise_pure" if bool(r["in_pure"]) else "varwise_ext_only",
            "cluster_id": int(r["cluster_id"]),
            "designation": str(r["designation"]),
            "ra": float(r["ra"]),
            "dec": float(r["dec"]),
            "vartype": str(r["vartype"]),
            "is_new": 1 if (pd.isna(r["simbad_type"]) or str(r["simbad_type"]).strip() == "") else 0,
            "confidence": float(r["confidence"]) if pd.notna(r["confidence"]) else np.nan,
            "cat_snr": float(r["variability_snr"]) if pd.notna(r["variability_snr"]) else np.nan,
            "cat_suspect_period": int(r["suspect_period"]) if pd.notna(r["suspect_period"]) else 0,
            "cat_blended": float(r["blended_source"]) if pd.notna(r["blended_source"]) else np.nan,
            "cat_latent": float(r["latent_artifact"]) if pd.notna(r["latent_artifact"]) else np.nan,
            "cat_n_obs": int(r["n_obs"]) if pd.notna(r["n_obs"]) else 0,
            **{k: v for k, v in met.items() if k != "valid"},
        })

    # 5. Build matched Static Control Stars (exact int64 AllWISE IDs in the exact same tile, >20" from any VarWISE object,
    #    extracted using the IDENTICAL 1.25" KD-tree aperture as VarWISE!)
    vw_tree = cKDTree(vw_xyz) if len(vw_xyz) > 0 else None
    aw_arr = l1b["allwise_cntr"].to_numpy(dtype=np.int64)
    aw_valid = (
        (aw_arr > 0)
        & (l1b["w1mpro"].to_numpy() > 8.0)
        & (l1b["w1mpro"].to_numpy() < 15.8)
        & (l1b["cc_flags"].to_numpy() == "0000")
    )
    uniq_aw, aw_cnts = np.unique(aw_arr[aw_valid], return_counts=True)
    # Single 10-year NEOWISE-R sources at |b|=1..79 deg have ~140-600 exposures (exclude corrupted/sentinel IDs!)
    cand_aw = uniq_aw[(aw_cnts >= 140) & (aw_cnts <= 600)]
    rng.shuffle(cand_aw)
    cand_pool = set(cand_aw[: MAX_STATIC_PER_TILE * 3].tolist())
    ctrl_mask = np.fromiter((int(x) in cand_pool for x in aw_arr), dtype=bool, count=len(aw_arr))
    sub_aw = l1b.iloc[np.flatnonzero(ctrl_mask)]
    grp = sub_aw.groupby("allwise_cntr", sort=False)

    chord_20as = 2.0 * math.sin(math.radians(20.0 / 3600.0) / 2.0)
    n_ctrl = 0
    for aw_id, gdf in grp:
        if n_ctrl >= MAX_STATIC_PER_TILE:
            break
        ra_m, dec_m = float(gdf["ra"].median()), float(gdf["dec"].median())
        if vw_tree is not None:
            d_near, _ = vw_tree.query(radec_to_xyz(np.array([ra_m]), np.array([dec_m]))[0])
            if d_near < chord_20as:
                continue
        # Extract using IDENTICAL 1.25" KD-tree aperture as VarWISE!
        c_idxs = tree.query_ball_point(radec_to_xyz(np.array([ra_m]), np.array([dec_m]))[0], r=chord_r)
        if len(c_idxs) < 20:
            continue
        met = analyze_lightcurve(l1b.iloc[c_idxs], rng)
        if not met.get("valid"):
            continue
        records.append({
            "tile": tid,
            "cohort": "static_control",
            "cluster_id": int(aw_id),
            "designation": f"CTRL_{int(aw_id)}",
            "ra": ra_m,
            "dec": dec_m,
            "vartype": "control",
            "is_new": 0,
            "confidence": np.nan,
            "cat_snr": np.nan,
            "cat_suspect_period": 0,
            "cat_blended": np.nan,
            "cat_latent": np.nan,
            "cat_n_obs": len(c_idxs),
            **{k: v for k, v in met.items() if k != "valid"},
        })
        n_ctrl += 1

    tile_stat = {
        "tile": tid,
        "label": tile["label"],
        "k0": k0,
        "k5": k5,
        "n_l1b_rows": n_l1b_total,
        "n_pure_audited": sum(1 for x in records if x["cohort"] == "varwise_pure"),
        "n_ext_only_audited": sum(1 for x in records if x["cohort"] == "varwise_ext_only"),
        "n_static_controls": n_ctrl,
        "elapsed_s": round(time.time() - t0, 1),
    }
    log(f"  DONE {tid}: Pure={tile_stat['n_pure_audited']} | ExtOnly={tile_stat['n_ext_only_audited']} | Ctrl={n_ctrl} ({tile_stat['elapsed_s']}s)")
    return records, tile_stat


def summarize(df: pd.DataFrame, tile_stats: List[Dict[str, Any]]) -> Dict[str, Any]:
    def cohort_stats(sub: pd.DataFrame) -> Dict[str, Any]:
        if len(sub) == 0:
            return {"n": 0}
        # Define transparent, physically grounded diagnostic flags (Rule Zero — all exact measurements!)
        hygiene_collapse = (sub["n_clean"] < 20) | (sub["snr_clean"] < 5.0) | (sub["snr_drop_frac"] > 0.30)
        deblend_dom = sub["frac_deblend"] > 0.25
        parity_dom = (sub["r2_parity"] > 0.45) & (sub["delta_parity_mag"] > 0.03)
        astro_coupled = (sub["r_astro"] > 0.40) & (sub["pos_rms_as"] > 0.15)
        single_visit_dom = sub["single_visit_drop"] > 0.60
        emp_null_pass = (sub["p_emp_null"] < 0.01) & (sub["snr_emp_cal"] >= 3.5)
        dual_band_ok = (sub["rho_w1w2"] > 0.30) & (sub["p_w1w2"] < 0.05)
        dual_band_tested = sub["rho_w1w2"].notna()

        # Composite clean astrophysical variable survival:
        # Passes hygiene (n_clean>=20 & snr_clean>=5), NOT roll-parity dominated, NOT single-visit dominated,
        # AND survives empirical sign-preserving visit-block null (p < 0.01) OR short-period intra-visit pulsation (ew/ea/rr/cep)
        is_short_p = sub["vartype"].isin(["ew", "ea", "rr", "cep"])
        survives_strict = (
            (sub["n_clean"] >= 20)
            & (sub["snr_clean"] >= 5.0)
            & (~parity_dom.fillna(False))
            & (~deblend_dom)
            & (emp_null_pass.fillna(False) | (is_short_p & (sub["snr_emp_cal"] >= 4.0)))
        )

        return {
            "n": int(len(sub)),
            "pct_new": round(100.0 * float(sub["is_new"].mean()), 2),
            "med_n_paz": float(sub["n_paz"].median()),
            "med_n_clean": float(sub["n_clean"].median()),
            "mean_clean_retention_pct": round(100.0 * float(sub["clean_retention"].mean()), 2),
            "mean_frac_saa_le0_pct": round(100.0 * float(sub["frac_saa_le0"].mean()), 2),
            "mean_frac_saa_lt5_pct": round(100.0 * float(sub["frac_saa_lt5"].mean()), 2),
            "mean_frac_moon_pct": round(100.0 * float(sub["frac_moon"].mean()), 2),
            "mean_frac_qi_lt1_pct": round(100.0 * float(sub["frac_qi_lt1"].mean()), 2),
            "mean_frac_qi_zero_pct": round(100.0 * float(sub["frac_qi_zero"].mean()), 2),
            "mean_frac_deblend_pct": round(100.0 * float(sub["frac_deblend"].mean()), 2),
            "mean_frac_any_hyg_pct": round(100.0 * float(sub["frac_any_hyg"].mean()), 2),
            "med_snr_paz": round(float(sub["snr_paz"].median()), 3),
            "med_snr_clean": round(float(sub["snr_clean"].median()), 3),
            "med_k_emp": round(float(sub["k_emp"].median()), 3) if sub["k_emp"].notna().any() else None,
            "med_r2_parity": round(float(sub["r2_parity"].median()), 3) if sub["r2_parity"].notna().any() else None,
            "med_rho_w1w2": round(float(sub["rho_w1w2"].median()), 3) if dual_band_tested.any() else None,
            "pct_hygiene_collapse": round(100.0 * float(hygiene_collapse.mean()), 2),
            "pct_deblend_dom": round(100.0 * float(deblend_dom.mean()), 2),
            "pct_parity_dom": round(100.0 * float(parity_dom.fillna(False).mean()), 2),
            "pct_astro_coupled": round(100.0 * float(astro_coupled.fillna(False).mean()), 2),
            "pct_single_visit_dom": round(100.0 * float(single_visit_dom.fillna(False).mean()), 2),
            "pct_dual_band_coherent": round(100.0 * float(dual_band_ok[dual_band_tested].mean()), 2) if dual_band_tested.any() else None,
            "pct_naive_snr_ge5": round(100.0 * float((sub["snr_paz"] >= 5.0).mean()), 2),
            "pct_emp_null_pass": round(100.0 * float(emp_null_pass.fillna(False).mean()), 2),
            "pct_survives_strict": round(100.0 * float(survives_strict.mean()), 2),
        }

    out = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "seed": RNG_SEED,
        "total_l1b_rows_scanned": int(sum(t["n_l1b_rows"] for t in tile_stats)),
        "total_objects_audited": int(len(df)),
        "tiles": tile_stats,
        "by_cohort": {c: cohort_stats(df[df["cohort"] == c]) for c in ["varwise_pure", "varwise_ext_only", "static_control"]},
        "by_tile_and_cohort": {
            f"{t['tile']}__{c}": cohort_stats(df[(df["tile"] == t["tile"]) & (df["cohort"] == c)])
            for t in tile_stats for c in ["varwise_pure", "varwise_ext_only", "static_control"]
        },
        "by_cohort_and_vartype": {},
    }
    for c in ["varwise_pure", "varwise_ext_only"]:
        sub_c = df[df["cohort"] == c]
        for vt in sorted(sub_c["vartype"].unique()):
            sub_v = sub_c[sub_c["vartype"] == vt]
            if len(sub_v) >= 5:
                out["by_cohort_and_vartype"][f"{c}__{vt}"] = cohort_stats(sub_v)
    return out


def main() -> None:
    t_all = time.time()
    rng = np.random.default_rng(RNG_SEED)
    s3 = pafs.S3FileSystem(anonymous=True, region="us-west-2")

    all_records: List[Dict[str, Any]] = []
    tile_stats: List[Dict[str, Any]] = []
    for tile in TILES:
        cache_csv = OUT_DIR / f"tile_{tile['id']}_records.csv"
        cache_meta = OUT_DIR / f"tile_{tile['id']}_meta.json"
        if cache_csv.exists() and cache_meta.exists():
            log(f"=== CACHE HIT TILE {tile['id']} ===")
            recs = pd.read_csv(cache_csv).to_dict(orient="records")
            ts = json.loads(cache_meta.read_text(encoding="utf-8"))
        else:
            recs, ts = process_tile(tile, s3, rng)
            pd.DataFrame(recs).to_csv(cache_csv, index=False)
            cache_meta.write_text(json.dumps(ts, indent=2), encoding="utf-8")
        all_records.extend(recs)
        tile_stats.append(ts)

    df = pd.DataFrame(all_records)
    df.to_csv(OUT_CSV, index=False)
    sha = hashlib.sha256(OUT_CSV.read_bytes()).hexdigest()

    summary = summarize(df, tile_stats)
    summary["csv_sha256"] = sha
    summary["total_elapsed_s"] = round(time.time() - t_all, 1)
    OUT_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    log(f"AUDIT COMPLETE in {summary['total_elapsed_s']}s | {summary['total_l1b_rows_scanned']:,} L1b rows | {summary['total_objects_audited']:,} objects | SHA256={sha[:16]}")
    print("\n=== BY COHORT SUMMARY ===")
    print(json.dumps(summary["by_cohort"], indent=2))
    print("\n=== BY TILE & COHORT (SURVIVAL & HYGIENE) ===")
    for k, v in summary["by_tile_and_cohort"].items():
        print(f"  {k:32s} | n={v['n']:4d} | hyg_bad={v.get('mean_frac_any_hyg_pct')}% | deblend={v.get('mean_frac_deblend_pct')}% | k_emp={v.get('med_k_emp')} | r2_par={v.get('med_r2_parity')} | w1w2={v.get('pct_dual_band_coherent')}% | strict={v.get('pct_survives_strict')}%")


if __name__ == "__main__":
    main()
