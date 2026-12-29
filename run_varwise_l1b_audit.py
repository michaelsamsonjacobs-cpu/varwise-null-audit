#!/usr/bin/env python3
"""
VarWISE / NEOWISE-R 14-Tile Live Single-Exposure Audit (v2.0.0)
===============================================================
Deterministic statistical audit (zero learned weights) evaluating VarWISE Pure
(`varwisepure`) and Extended-only (`varwiseext \\ varwisepure`) against
magnitude-stratified, held-out non-VarWISE AllWISE comparison sources across
14 complete NASA order-5 HEALPix sky tiles (47.0 deg^2 nominal pixel area,
Year 1-10 NEOWISE-R L1b Parquet on anonymous AWS S3):

  Stratum 1: plane_core_lt3  (|b| < 3 deg, 5 tiles across Q1, Q3, Q4)
  Stratum 2: plane_edge_3_10 (3 <= |b| < 10 deg, 3 tiles: Bulge, Cygnus, Outer)
  Stratum 3: mid_10_35       (10 <= |b| < 35 deg, 3 tiles: Sco-Oph, Outer, Q1 South)
  Stratum 4: high_ge35       (|b| >= 35 deg, 3 tiles: NGP, South SAA, Outer High-Lat)

Key v2.0.0 methodology:
  1. Reproduces Paz et al. (2026) `variability_snr` in raw W1 flux:
     `snr_paz_flux = (P90(w1flux) - P10(w1flux)) / median(w1sigflux)`
     (median ratio 0.99999, IQR 0.99993-1.00004, r = 0.99064 across 11,262 objects).
  2. Eliminates short-period self-cancellation: calibrates total-range (`T_total`)
     and parity-detrended inter-visit (`T_inter`) statistics using tile- and
     W1-bin-stratified comparison-source noise `k_ctrl = max(1.0, med(k_emp_flux))`
     fitted strictly on hygiene-passing `ctrl_cal` sources.
  3. Approximately equal deterministic SHA-256 hash split (`ctrl_cal` vs held-out
     `ctrl_val`) applying the identical composite rule across all cohorts.
  4. Strict missingness (NaN, zero unclean fallback) when `n_clean < 20`.
  5. Exact hygiene-count equality assertion, paired W1/W2 exposure masks,
     synthetic time-series injection recovery, 0.85" vs 1.25" radius sensitivity,
     exact analytical order-5 nested HEALPix entry accounting, joint within-tile Pure+ExtOnly cluster
     covariance, and leave-one-tile-out projection sensitivity.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import gc
import hashlib
import io
import json
import math
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.fs as pafs
import pyarrow.parquet as pq
from scipy import stats
from scipy.spatial import cKDTree

REPO_ROOT = Path(__file__).resolve().parent
OUT_DIR = REPO_ROOT / "data"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_CSV = OUT_DIR / "varwise_l1b_audit_objects_v2.csv"
OUT_JSON = OUT_DIR / "varwise_l1b_audit_summary_v2.json"
INJ_JSON = OUT_DIR / "varwise_injection_recovery_v2.json"
RAD_JSON = OUT_DIR / "varwise_radius_sensitivity_v2.json"

TAP_URL = "https://irsa.ipac.caltech.edu/TAP/sync"
S3_BASE = "nasa-irsa-wise/wise/neowiser/catalogs/p1bs_psd/healpix_k5"
YEARS = [f"year{y}" for y in range(1, 11)]

TILES = [
    # Stratum 1: Galactic Plane Core (|b| < 3 deg) — 5 independent tiles across all 4 Galactic quadrants
    {"id": "gal_q1_inner",   "zone": "plane_core_lt3",  "label": "Plane Core Q1 Inner (l=25, b=-2.4)",   "k0": 7,  "k5": 7552},
    {"id": "gal_q1_cygnus",  "zone": "plane_core_lt3",  "label": "Plane Core Q1 Cygnus (l=56, b=+1.3)",  "k0": 3,  "k5": 3584},
    {"id": "gal_q3_outer",   "zone": "plane_core_lt3",  "label": "Plane Core Q3 Outer (l=234, b=-0.1)",  "k0": 5,  "k5": 5376},
    {"id": "gal_q4_norma",   "zone": "plane_core_lt3",  "label": "Plane Core Q4 Norma (l=329, b=+0.4)",  "k0": 10, "k5": 10624},
    {"id": "gal_edge_q4",    "zone": "plane_core_lt3",  "label": "Plane Core Q4 Crux (l=299, b=-2.4)",   "k0": 10, "k5": 10752},
    # Stratum 2: Galactic Plane Edge (3 <= |b| < 10 deg) — 3 independent tiles (Bulge, Q1, Outer)
    {"id": "gal_edge_bulge", "zone": "plane_edge_3_10", "label": "Plane Edge Bulge (l=357, b=+5.8)",     "k0": 7,  "k5": 7296},
    {"id": "gal_edge_q1",    "zone": "plane_edge_3_10", "label": "Plane Edge Q1 Cygnus (l=72, b=+5.1)",  "k0": 3,  "k5": 3680},
    {"id": "gal_edge_outer", "zone": "plane_edge_3_10", "label": "Plane Edge Outer (l=220, b=-5.2)",     "k0": 5,  "k5": 5504},
    # Stratum 3: Intermediate Latitude (10 <= |b| < 35 deg) — 3 independent tiles
    {"id": "oph_margin",     "zone": "mid_10_35",       "label": "Mid-Lat Sco-Oph (l=359, b=+20.3)",     "k0": 7,  "k5": 7680},
    {"id": "mid_outer",      "zone": "mid_10_35",       "label": "Mid-Lat Outer (l=198, b=+17.5)",       "k0": 1,  "k5": 1536},
    {"id": "mid_q1",         "zone": "mid_10_35",       "label": "Mid-Lat Q1 South (l=50, b=-27.6)",     "k0": 3,  "k5": 3072},
    # Stratum 4: High Latitude (|b| >= 35 deg) — 3 independent tiles
    {"id": "high_lat_N",     "zone": "high_ge35",       "label": "High-Lat NGP (|b|=79.1)",              "k0": 2,  "k5": 2560},
    {"id": "high_lat_S",     "zone": "high_ge35",       "label": "High-Lat South SAA (|b|=56.3)",        "k0": 4,  "k5": 4608},
    {"id": "high_lat_E",     "zone": "high_ge35",       "label": "High-Lat Outer (l=135, b=-41.2)",      "k0": 0,  "k5": 512},
]

L1B_COLS = [
    "mjd", "ra", "dec", "w1mpro", "w1sigmpro", "w2mpro", "w2sigmpro",
    "w1flux", "w1sigflux", "w2flux", "w2sigflux",
    "w1rchi2", "w1snr", "w2snr", "qual_frame", "qi_fact", "saa_sep",
    "moon_masked", "cc_flags", "nb", "na", "sso_flg", "allwise_cntr",
]

MATCH_RADIUS_ARCSEC = 1.25
W1_BINS = [(8.0, 11.0, "08-11"), (11.0, 12.0, "11-12"), (12.0, 13.0, "12-13"), (13.0, 14.0, "13-14"), (14.0, 16.0, "14-16")]
CTRL_PER_BIN = 120  # Up to ~600 magnitude-stratified comparison sources per tile (50/50 cal/val)
CODE_VERSION = "v2.0.0"
GATOR_URL = "https://irsa.ipac.caltech.edu/cgi-bin/Gator/nph-query"
BULK_PARQUET: Optional[Path] = None
_BULK_DF: Optional[pd.DataFrame] = None


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def w1_to_bin(val: float) -> str:
    if not np.isfinite(val):
        return "other"
    for lo, hi, lbl in W1_BINS:
        if lo <= val < hi:
            return lbl
    if val < 8.0:
        return "08-11"
    return "14-16"


def ang2pix_nest_np(nside: int, ra_deg: np.ndarray, dec_deg: np.ndarray) -> np.ndarray:
    """Exact Gorski et al. (2005) analytical HEALPix NESTED ang2pix in equatorial (ICRS) coordinates."""
    theta = np.deg2rad(90.0 - dec_deg)
    phi = np.mod(np.deg2rad(ra_deg), 2.0 * np.pi)
    z = np.cos(theta)
    za = np.abs(z)
    tt = phi / (0.5 * np.pi)
    face = np.empty(len(ra_deg), dtype=np.int64)
    ix = np.empty(len(ra_deg), dtype=np.int64)
    iy = np.empty(len(ra_deg), dtype=np.int64)
    eq = za <= 2.0 / 3.0
    if np.any(eq):
        t1 = nside * (0.5 + tt[eq])
        t2 = nside * z[eq] * 0.75
        jp = np.floor(t1 - t2).astype(np.int64)
        jm = np.floor(t1 + t2).astype(np.int64)
        ifp, ifm = jp // nside, jm // nside
        face[eq] = np.where(ifp == ifm, ifp | 4, np.where(ifp < ifm, ifp, ifm + 8))
        ix[eq] = jm & (nside - 1)
        iy[eq] = nside - (jp & (nside - 1)) - 1
    pol = ~eq
    if np.any(pol):
        ntt = np.minimum(np.floor(tt[pol]).astype(np.int64), 3)
        tp = tt[pol] - ntt
        tmp = nside * np.sqrt(3.0 * (1.0 - za[pol]))
        jp = np.minimum(np.floor(tp * tmp).astype(np.int64), nside - 1)
        jm = np.minimum(np.floor((1.0 - tp) * tmp).astype(np.int64), nside - 1)
        north = z[pol] >= 0.0
        face[pol] = np.where(north, ntt, ntt + 8)
        ix[pol] = np.where(north, nside - jm - 1, jp)
        iy[pol] = np.where(north, nside - jp - 1, jm)
    pix = np.zeros(len(ra_deg), dtype=np.int64)
    for bit in range(int(round(math.log2(nside)))):
        pix |= ((ix >> bit) & 1) << (2 * bit)
        pix |= ((iy >> bit) & 1) << (2 * bit + 1)
    return (face * (nside * nside)) + pix


def radec_to_xyz(ra_deg: np.ndarray, dec_deg: np.ndarray) -> np.ndarray:
    ra = np.deg2rad(ra_deg)
    dec = np.deg2rad(dec_deg)
    cd = np.cos(dec)
    return np.column_stack([cd * np.cos(ra), cd * np.sin(ra), np.sin(dec)])


def eq_to_gal(ra_deg: float, dec_deg: float) -> Tuple[float, float]:
    ra, dec = math.radians(ra_deg), math.radians(dec_deg)
    v = np.array([math.cos(dec) * math.cos(ra), math.cos(dec) * math.sin(ra), math.sin(dec)])
    R = np.array([
        [-0.0548755604, -0.8734370902, -0.4838350155],
        [ 0.4941094279, -0.4448296300,  0.7469822445],
        [-0.8676661490, -0.1980763734,  0.4559837762],
    ])
    gx, gy, gz = R @ v
    b = math.degrees(math.asin(max(-1.0, min(1.0, float(gz)))))
    l = math.degrees(math.atan2(float(gy), float(gx))) % 360.0
    return l, b


def tap_query_csv(sql: str, timeout: int = 180) -> pd.DataFrame:
    last_err = None
    for attempt in range(4):
        try:
            data = urllib.parse.urlencode({"QUERY": sql, "FORMAT": "csv"}).encode()
            req = urllib.request.Request(TAP_URL, data=data, headers={"User-Agent": "varwise-null-audit/2.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            return pd.read_csv(io.StringIO(raw))
        except Exception as exc:
            last_err = exc
            time.sleep(4 * (attempt + 1))
    raise RuntimeError(f"IRSA TAP failed after 4 retries: {last_err}")


def norm_str_flag(arr: np.ndarray) -> np.ndarray:
    return np.array([str(x).strip() if pd.notna(x) else "" for x in arr], dtype=object)


def compute_visit_labels(mjd: np.ndarray, gap_days: float = 30.0) -> np.ndarray:
    order = np.argsort(mjd)
    m_sorted = mjd[order]
    gaps = np.diff(m_sorted) > gap_days
    vid_sorted = np.concatenate([[0], np.cumsum(gaps)])
    vid = np.empty_like(vid_sorted)
    vid[order] = vid_sorted
    return vid


def assign_scan_parity(visit_mjds: np.ndarray) -> np.ndarray:
    phase = np.mod(visit_mjds, 365.25) / 365.25
    ang2 = 4.0 * np.pi * phase
    axis = 0.5 * math.atan2(float(np.mean(np.sin(ang2))), float(np.mean(np.cos(ang2))))
    proj = np.cos(2.0 * np.pi * phase - axis)
    return (proj >= 0.0).astype(np.int8)


def analyze_lightcurve_v2(df: pd.DataFrame, flux_mult: np.ndarray | None = None) -> Dict[str, Any]:
    """Deterministic light-curve metrics with exact Paz flux-SNR reproduction and zero unclean fallback."""
    n_raw = len(df)
    if n_raw < 20:
        return {"n_raw": n_raw, "paz_valid": False}

    mjd = df["mjd"].to_numpy(dtype=np.float64)
    ra = df["ra"].to_numpy(dtype=np.float64)
    dec = df["dec"].to_numpy(dtype=np.float64)
    w1 = df["w1mpro"].to_numpy(dtype=np.float64)
    w1e = df["w1sigmpro"].to_numpy(dtype=np.float64)
    f1 = df["w1flux"].to_numpy(dtype=np.float64)
    f1e = df["w1sigflux"].to_numpy(dtype=np.float64)
    w2 = df["w2mpro"].to_numpy(dtype=np.float64)
    f2 = df["w2flux"].to_numpy(dtype=np.float64)
    w1snr = df["w1snr"].to_numpy(dtype=np.float64)
    w2snr = df["w2snr"].to_numpy(dtype=np.float64)
    w1rchi2 = df["w1rchi2"].to_numpy(dtype=np.float64)
    qual = df["qual_frame"].to_numpy(dtype=np.float64)
    cc = norm_str_flag(df["cc_flags"].to_numpy())
    qi = df["qi_fact"].to_numpy(dtype=np.float64)
    saa = df["saa_sep"].to_numpy(dtype=np.float64)
    moon = norm_str_flag(df["moon_masked"].to_numpy())
    nb = df["nb"].to_numpy(dtype=np.float64)
    na = df["na"].to_numpy(dtype=np.float64)
    sso = df["sso_flg"].to_numpy(dtype=np.float64)

    if flux_mult is not None:
        # Synthetic signal injection BEFORE clipping/hygiene (preserves exact timestamps & cadence!)
        f1 = f1 * flux_mult
        w1 = w1 - 2.5 * np.log10(np.maximum(flux_mult, 1e-6))

    paz_mask = (
        np.isfinite(mjd) & np.isfinite(w1) & np.isfinite(w1e) & (w1e > 0)
        & np.isfinite(f1) & np.isfinite(f1e) & (f1e > 0)
        & ((w1snr >= 4.0) | (w2snr >= 4.0))
        & (cc == "0000")
        & np.isfinite(qual) & (qual > 0)
        & np.isfinite(w1rchi2) & (w1rchi2 <= 10.0)
    )
    if paz_mask.sum() < 20:
        return {"n_raw": n_raw, "n_paz": int(paz_mask.sum()), "paz_valid": False}

    # Exact Paz et al. §1.2 4-sigma W1 clip
    w1_p0 = w1[paz_mask]
    mu0, sd0 = float(np.mean(w1_p0)), float(np.std(w1_p0))
    if sd0 > 0:
        paz_mask = paz_mask & (np.abs(w1 - mu0) <= 4.0 * sd0)
    n_paz = int(paz_mask.sum())
    if n_paz < 20:
        return {"n_raw": n_raw, "n_paz": n_paz, "paz_valid": False}

    # Exact Paz et al. variability_snr reproduction in W1 flux: (P90 - P10) / median(w1sigflux)
    f1_p, f1e_p = f1[paz_mask], f1e[paz_mask]
    w1_p, w1e_p = w1[paz_mask], w1e[paz_mask]
    snr_paz_flux = float((np.percentile(f1_p, 90) - np.percentile(f1_p, 10)) / max(float(np.median(f1e_p)), 1e-9))
    d90_paz_mag = float((np.percentile(w1_p, 95) - np.percentile(w1_p, 5)) / max(float(np.median(w1e_p)), 1e-6))
    med_w1_paz = float(np.median(w1_p))

    # IPAC NEOWISE-R Explanatory Supplement hygiene cuts — exact disjoint/union accounting
    saa_missing = ~np.isfinite(saa[paz_mask])
    saa_lt5 = np.isfinite(saa[paz_mask]) & (saa[paz_mask] < 5.0)
    saa_le0 = np.isfinite(saa[paz_mask]) & (saa[paz_mask] <= 0.0)
    moon_bad = moon[paz_mask] != "00"
    qi_bad = (~np.isfinite(qi[paz_mask])) | (qi[paz_mask] <= 0.0)
    deblend_bad = (~np.isfinite(nb[paz_mask])) | (nb[paz_mask] != 1) | (~np.isfinite(na[paz_mask])) | (na[paz_mask] != 0)
    sso_bad = (~np.isfinite(sso[paz_mask])) | (sso[paz_mask] != 0)

    clean_mask = (
        paz_mask
        & np.isfinite(saa) & (saa >= 5.0)
        & (moon == "00")
        & np.isfinite(qi) & (qi > 0.0)
        & np.isfinite(nb) & (nb == 1)
        & np.isfinite(na) & (na == 0)
        & np.isfinite(sso) & (sso == 0)
    )
    any_hyg_bad = saa_missing | saa_lt5 | moon_bad | qi_bad | deblend_bad | sso_bad
    assert int(any_hyg_bad.sum()) == int((paz_mask & ~clean_mask).sum()), "Hygiene union mismatch!"

    n_clean = int(clean_mask.sum())
    base_out: Dict[str, Any] = {
        "paz_valid": True,
        "clean_eligible": n_clean >= 20,
        "n_raw": n_raw,
        "n_paz": n_paz,
        "n_clean": n_clean,
        "clean_retention": n_clean / max(1, n_paz),
        "med_w1_paz": med_w1_paz,
        "w1_bin": w1_to_bin(med_w1_paz),
        "med_w1sig_paz": float(np.median(w1e_p)),
        "snr_paz_flux": snr_paz_flux,
        "d90_paz_mag": d90_paz_mag,
        "frac_saa_le0": float(np.mean(saa_le0)),
        "frac_saa_lt5": float(np.mean(saa_lt5)),
        "frac_saa_miss": float(np.mean(saa_missing)),
        "frac_moon": float(np.mean(moon_bad)),
        "frac_deblend": float(np.mean(deblend_bad)),
        "frac_sso": float(np.mean(sso_bad)),
        "frac_any_hyg": float(np.mean(any_hyg_bad)),
    }

    if n_clean < 20:
        # Strict Rule Zero: ZERO unclean fallback! Leave all clean diagnostics explicitly NaN.
        base_out.update({
            "n_visits": 0, "med_n_per_visit": np.nan, "med_w1_clean": np.nan, "med_w1sig_clean": np.nan,
            "snr_clean_flux": np.nan, "d90_clean_mag": np.nan, "k_emp_flux": np.nan, "k_emp_mag": np.nan,
            "r2_parity": np.nan, "delta_parity_mag": np.nan, "inter_rms_det_flux": np.nan,
            "t_inter_raw": np.nan, "single_visit_drop": np.nan,
            "dual_band_n_visits": 0, "rho_w1w2_sim": np.nan, "p_w1w2_sim": np.nan,
        })
        return base_out

    mjd_c = mjd[clean_mask]
    w1_c, w1e_c = w1[clean_mask], w1e[clean_mask]
    f1_c, f1e_c = f1[clean_mask], f1e[clean_mask]
    w2_c, f2_c, w2snr_c = w2[clean_mask], f2[clean_mask], w2snr[clean_mask]

    med_f1e_c = max(float(np.median(f1e_c)), 1e-9)
    med_w1e_c = max(float(np.median(w1e_c)), 1e-6)
    snr_clean_flux = float((np.percentile(f1_c, 90) - np.percentile(f1_c, 10)) / med_f1e_c)
    d90_clean_mag = float((np.percentile(w1_c, 95) - np.percentile(w1_c, 5)) / med_w1e_c)

    # Visit grouping (~6-month epochs, >30d gap, visits with >=3 clean rows)
    vids = compute_visit_labels(mjd_c, gap_days=30.0)
    uniq_v = np.unique(vids)
    valid_vs = [uv for uv in uniq_v if int((vids == uv).sum()) >= 3]
    n_visits = len(valid_vs)

    v_mjd, v_f1_med, v_w1_med, v_intra_mad_f1, v_intra_mad_w1, v_cnt = [], [], [], [], [], []
    # Simultaneous paired W1-W2 visit medians on IDENTICAL exposure masks (both W1 & W2 valid, w2snr>=4)
    v_sim_w1, v_sim_w2 = [], []
    for uv in valid_vs:
        m = vids == uv
        f1v, w1v = f1_c[m], w1_c[m]
        v_mjd.append(float(np.median(mjd_c[m])))
        v_f1_med.append(float(np.median(f1v)))
        v_w1_med.append(float(np.median(w1v)))
        v_intra_mad_f1.append(float(1.4826 * np.median(np.abs(f1v - np.median(f1v)))))
        v_intra_mad_w1.append(float(1.4826 * np.median(np.abs(w1v - np.median(w1v)))))
        v_cnt.append(int(m.sum()))
        m_sim = m & np.isfinite(w2_c) & np.isfinite(f2_c) & (w2snr_c >= 4.0)
        if int(m_sim.sum()) >= 3:
            v_sim_w1.append(float(np.median(w1_c[m_sim])))
            v_sim_w2.append(float(np.median(w2_c[m_sim])))

    # Denominator of k_emp computed over the EXACT same valid-visit exposures as numerator!
    in_valid_v = np.isin(vids, valid_vs)
    med_f1e_vv = max(float(np.median(f1e_c[in_valid_v])), 1e-9) if in_valid_v.any() else np.nan
    med_w1e_vv = max(float(np.median(w1e_c[in_valid_v])), 1e-6) if in_valid_v.any() else np.nan
    k_emp_flux = float(np.median(v_intra_mad_f1) / med_f1e_vv) if n_visits >= 3 else np.nan
    k_emp_mag = float(np.median(v_intra_mad_w1) / med_w1e_vv) if n_visits >= 3 else np.nan
    med_n_per_visit = float(np.median(v_cnt)) if n_visits >= 1 else np.nan

    # Unified parity detrending (identical visit-median hemisphere medians for BOTH R^2_parity & T_inter!)
    r2_parity, delta_parity_mag, inter_rms_det_flux, t_inter_raw, single_visit_drop = (
        np.nan, np.nan, np.nan, np.nan, np.nan
    )
    if n_visits >= 6:
        vmjd_a = np.array(v_mjd, dtype=np.float64)
        vw1_a = np.array(v_w1_med, dtype=np.float64)
        vf1_a = np.array(v_f1_med, dtype=np.float64)
        par = assign_scan_parity(vmjd_a)
        m0, m1 = (par == 0), (par == 1)
        if int(m0.sum()) >= 2 and int(m1.sum()) >= 2:
            # Magnitude-space parity share (matches delta_parity_mag in mag)
            mu_all_w1 = float(np.mean(vw1_a))
            ss_tot = float(np.sum((vw1_a - mu_all_w1) ** 2))
            med_a_w1, med_b_w1 = float(np.median(vw1_a[m0])), float(np.median(vw1_a[m1]))
            delta_parity_mag = abs(med_a_w1 - med_b_w1)
            mu_a_w1, mu_b_w1 = float(np.mean(vw1_a[m0])), float(np.mean(vw1_a[m1]))
            if ss_tot > 1e-10:
                ss_par = float(m0.sum() * (mu_a_w1 - mu_all_w1) ** 2 + m1.sum() * (mu_b_w1 - mu_all_w1) ** 2)
                r2_parity = min(1.0, ss_par / ss_tot)
            else:
                r2_parity = 0.0
            # Flux-space parity-detrended inter-visit RMS (subtract hemisphere median in flux)
            vf1_det = vf1_a.copy()
            vf1_det[m0] -= float(np.median(vf1_a[m0]))
            vf1_det[m1] -= float(np.median(vf1_a[m1]))
            inter_rms_det_flux = float(np.std(vf1_det, ddof=1))
            # Dimensionless inter-visit SNR before comparison-star calibration:
            # inter-visit RMS / (single-exposure median flux error / sqrt(median_n_per_visit))
            t_inter_raw = inter_rms_det_flux / max(med_f1e_vv / math.sqrt(max(med_n_per_visit, 1.0)), 1e-9)
            # Single-visit leverage diagnostic on detrended flux variance
            v_var_det = float(np.var(vf1_det))
            if v_var_det > 1e-12:
                loo_vars = [float(np.var(np.delete(vf1_det, i))) for i in range(n_visits)]
                single_visit_drop = 1.0 - (min(loo_vars) / v_var_det)
            else:
                single_visit_drop = 0.0

    # Strict simultaneous paired W1-W2 coherence
    dual_n = len(v_sim_w1)
    if dual_n >= 6 and np.std(v_sim_w1) > 1e-5 and np.std(v_sim_w2) > 1e-5:
        sp = stats.spearmanr(v_sim_w1, v_sim_w2)
        rho_sim, p_sim = float(sp.statistic), float(sp.pvalue)
    else:
        rho_sim, p_sim = np.nan, np.nan

    base_out.update({
        "n_visits": n_visits,
        "med_n_per_visit": med_n_per_visit,
        "med_w1_clean": float(np.median(w1_c)),
        "med_w1sig_clean": med_w1e_c,
        "snr_clean_flux": snr_clean_flux,
        "d90_clean_mag": d90_clean_mag,
        "k_emp_flux": k_emp_flux,
        "k_emp_mag": k_emp_mag,
        "r2_parity": r2_parity,
        "delta_parity_mag": delta_parity_mag,
        "inter_rms_det_flux": inter_rms_det_flux,
        "t_inter_raw": t_inter_raw,
        "single_visit_drop": single_visit_drop,
        "dual_band_n_visits": dual_n,
        "rho_w1w2_sim": rho_sim,
        "p_w1w2_sim": p_sim,
    })
    return base_out


def gator_cone_query(catalog: str, ra_c: float, dec_c: float, rad_deg: float, selcols: str, timeout: int = 90) -> pd.DataFrame:
    """Query NASA IRSA Gator API (IPAC fixed-width table) — resilient fallback if TAP is unavailable."""
    params = {
        "catalog": catalog,
        "spatial": "cone",
        "objstr": f"{ra_c:.5f} {dec_c:+.5f}",
        "radius": f"{rad_deg * 3600.0:.1f}",
        "radunits": "arcsec",
        "outfmt": "1",
        "selcols": selcols,
    }
    url = GATOR_URL + "?" + urllib.parse.urlencode(params)
    last_err = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "varwise-null-audit/2.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            lines = raw.splitlines()
            col_line = None
            skip = 0
            for idx, ln in enumerate(lines):
                if ln.startswith("|"):
                    if col_line is None:
                        col_line = ln
                    skip = idx + 1
                elif col_line is not None and not ln.startswith("\\"):
                    break
                else:
                    skip = idx + 1
            if col_line is None:
                return pd.DataFrame()
            pipes = [i for i, ch in enumerate(col_line) if ch == "|"]
            colspecs = [(pipes[i] + 1, pipes[i + 1]) for i in range(len(pipes) - 1)]
            names = [col_line[a:b].strip().lower() for a, b in colspecs]
            body = "\n".join(lines[skip:])
            if not body.strip():
                return pd.DataFrame(columns=names)
            return pd.read_fwf(io.StringIO(body), colspecs=colspecs, names=names, na_values=["null", "NULL", "NaN", ""])
        except Exception as exc:
            last_err = exc
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"IRSA Gator failed after 4 retries: {last_err}")


def fetch_tile_varwise(tid: str, ra_min: float, ra_max: float, dec_min: float, dec_max: float, ra_c: float, dec_c: float) -> Tuple[pd.DataFrame, int]:
    """Load tile VarWISE candidates from local official IRSA catalog cache, tile cache, Gator API, or TAP."""
    tap_cache = OUT_DIR / f"v2_tile_{tid}_tap.csv"
    if tap_cache.exists():
        ext_df = pd.read_csv(tap_cache)
        return ext_df, len(ext_df)

    if _BULK_DF is not None:
        m_box = (
            (_BULK_DF["ra"] >= ra_min) & (_BULK_DF["ra"] <= ra_max)
            & (_BULK_DF["dec"] >= dec_min) & (_BULK_DF["dec"] <= dec_max)
        )
        ext_all = _BULK_DF.loc[m_box].copy()
        n_raw = len(ext_all)
        ext_df = ext_all[
            (ext_all["ra"] >= ra_min + 0.02) & (ext_all["ra"] <= ra_max - 0.02)
            & (ext_all["dec"] >= dec_min + 0.02) & (ext_all["dec"] <= dec_max - 0.02)
        ].reset_index(drop=True)
        ext_df.to_csv(tap_cache, index=False)
        return ext_df, n_raw

    rad_deg = min(2.2, 0.5 * math.hypot((ra_max - ra_min) * math.cos(math.radians(dec_c)), dec_max - dec_min) + 0.08)
    cols = "cluster_id,designation,ra,dec,vartype,confidence,variability_snr,period1,period_significance,suspect_period,w1_amp,w2_amp,n_obs,w1mag,w2mag,simbad_type,blended_source,latent_artifact"
    try:
        ext_all = gator_cone_query("varwiseext", ra_c, dec_c, rad_deg, cols)
        pure_df = gator_cone_query("varwisepure", ra_c, dec_c, rad_deg, "cluster_id")
        pure_ids = set(pure_df["cluster_id"].astype(np.int64).tolist()) if len(pure_df) else set()
    except Exception:
        sql_ext = f"SELECT {cols} FROM varwiseext WHERE CONTAINS(POINT('ICRS',ra,dec),CIRCLE('ICRS',{ra_c:.5f},{dec_c:.5f},{rad_deg:.4f}))=1"
        sql_pure = f"SELECT cluster_id FROM varwisepure WHERE CONTAINS(POINT('ICRS',ra,dec),CIRCLE('ICRS',{ra_c:.5f},{dec_c:.5f},{rad_deg:.4f}))=1"
        ext_all = tap_query_csv(sql_ext)
        pure_ids = set(tap_query_csv(sql_pure)["cluster_id"].astype(np.int64).tolist())
    ext_all["in_pure"] = ext_all["cluster_id"].astype(np.int64).isin(pure_ids)
    n_raw = len(ext_all)
    ext_df = ext_all[
        (ext_all["ra"] >= ra_min + 0.02) & (ext_all["ra"] <= ra_max - 0.02)
        & (ext_all["dec"] >= dec_min + 0.02) & (ext_all["dec"] <= dec_max - 0.02)
    ].reset_index(drop=True)
    ext_df.to_csv(tap_cache, index=False)
    return ext_df, n_raw


def process_tile_v2(tile: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    t0 = time.time()
    tid, zone, k0, k5 = tile["id"], tile["zone"], tile["k0"], tile["k5"]

    # Check per-tile disk cache for instant resumability
    c_rec = OUT_DIR / f"v2_cache_{tid}_records.csv"
    c_meta = OUT_DIR / f"v2_cache_{tid}_meta.json"
    c_inj = OUT_DIR / f"v2_cache_{tid}_inj.csv"
    c_rad = OUT_DIR / f"v2_cache_{tid}_rad.csv"
    if c_rec.exists() and c_meta.exists():
        meta = json.loads(c_meta.read_text(encoding="utf-8"))
        meta["zone"] = zone
        meta["label"] = tile["label"]
        cdf = pd.read_csv(c_rec)
        cdf["zone"] = zone
        recs = cdf.to_dict(orient="records")
        injs = pd.read_csv(c_inj).to_dict(orient="records") if (c_inj.exists() and c_inj.stat().st_size > 10) else []
        rads = pd.read_csv(c_rad).to_dict(orient="records") if (c_rad.exists() and c_rad.stat().st_size > 10) else []
        log(f"CACHED {tid:15s} | L1b={meta['n_l1b_rows']:10,d} | Pure={meta['n_pure_audited']:4d} | ExtOnly={meta['n_ext_only_audited']:4d}")
        return recs, meta, injs, rads

    log(f"START  {tid:15s} (k0={k0}, k5={k5}) — streaming S3 Year 1..10 Parquet...")
    s3 = pafs.S3FileSystem(anonymous=True, region="us-west-2")

    # 1. Enumerate and load ALL Parquet files in each year1..year10 partition (fail loud!)
    dfs = []
    n_files = 0
    for yr in YEARS:
        prefix = f"{S3_BASE}/{yr}/neowiser-healpix_k5-{yr}.parquet/healpix_k0={k0}/healpix_k5={k5}"
        infos = s3.get_file_info(pafs.FileSelector(prefix, recursive=True))
        pfiles = sorted([f.path for f in infos if f.is_file and f.path.endswith(".parquet")])
        if not pfiles:
            raise RuntimeError(f"Missing Parquet files for {tid} ({yr}): {prefix}")
        for fp in pfiles:
            tbl = pq.read_table(fp, filesystem=s3, columns=L1B_COLS)
            aw_exact = tbl.column("allwise_cntr").fill_null(-1).cast(pa.int64()).to_numpy(zero_copy_only=False)
            pdf = tbl.drop(["allwise_cntr"]).to_pandas()
            pdf["allwise_cntr"] = aw_exact
            dfs.append(pdf)
            n_files += 1
    l1b = pd.concat(dfs, ignore_index=True)
    del dfs
    gc.collect()
    n_l1b = len(l1b)
    ra_min, ra_max = float(l1b["ra"].min()), float(l1b["ra"].max())
    dec_min, dec_max = float(l1b["dec"].min()), float(l1b["dec"].max())
    ra_c, dec_c = 0.5 * (ra_min + ra_max), 0.5 * (dec_min + dec_max)
    gal_l, gal_b = eq_to_gal(ra_c, dec_c)
    log(f"S3 OK  {tid:15s} | {n_l1b:10,d} rows ({n_files} files) in {time.time()-t0:.1f}s | (l={gal_l:.1f}, b={gal_b:+.1f})")

    # 2. Fetch tile VarWISE entries
    ext_df, n_tap_raw = fetch_tile_varwise(tid, ra_min, ra_max, dec_min, dec_max, ra_c, dec_c)
    log(f"CAT OK {tid:15s} | {len(ext_df):4d} interior VarWISE sources (raw={n_tap_raw}) — building KD-tree...")

    # 3. 3D unit-sphere KD-tree positional association
    l1b_xyz = radec_to_xyz(l1b["ra"].to_numpy(dtype=np.float64), l1b["dec"].to_numpy(dtype=np.float64))
    tree = cKDTree(l1b_xyz)
    chord_r = 2.0 * math.sin(math.radians(MATCH_RADIUS_ARCSEC / 3600.0) / 2.0)
    vw_xyz = radec_to_xyz(ext_df["ra"].to_numpy(dtype=np.float64), ext_df["dec"].to_numpy(dtype=np.float64))
    vw_hits = tree.query_ball_point(vw_xyz, r=chord_r)

    # Optional radius sensitivity check (0.85" vs 1.25") on gal_q1_cygnus and high_lat_N
    rad_rows: List[Dict[str, Any]] = []
    if tid in ("gal_q1_cygnus", "high_lat_N") and len(ext_df) > 0:
        chord_085 = 2.0 * math.sin(math.radians(0.85 / 3600.0) / 2.0)
        hits_085 = tree.query_ball_point(vw_xyz, r=chord_085)
        for i in range(min(250, len(ext_df))):
            m125 = analyze_lightcurve_v2(l1b.iloc[vw_hits[i]])
            m085 = analyze_lightcurve_v2(l1b.iloc[hits_085[i]])
            if m125.get("paz_valid") and m085.get("paz_valid"):
                rad_rows.append({
                    "tile": tid, "cohort": "varwise_pure" if bool(ext_df.iloc[i]["in_pure"]) else "varwise_ext_only",
                    "cat_snr": float(ext_df.iloc[i]["variability_snr"]),
                    "snr_125": m125["snr_paz_flux"], "snr_085": m085["snr_paz_flux"],
                    "n_125": m125["n_paz"], "n_085": m085["n_paz"],
                    "k_125": m125["k_emp_flux"], "k_085": m085["k_emp_flux"],
                })

    # 4. Audit EVERY VarWISE candidate in the interior tile box
    records: List[Dict[str, Any]] = []
    n_matched_ge20 = 0
    n_paz_valid = 0
    for i, idxs in enumerate(vw_hits):
        if len(idxs) < 20:
            continue
        n_matched_ge20 += 1
        r = ext_df.iloc[i]
        met = analyze_lightcurve_v2(l1b.iloc[idxs])
        if not met.get("paz_valid"):
            continue
        n_paz_valid += 1
        simbad_val = "" if pd.isna(r["simbad_type"]) else str(r["simbad_type"]).strip()
        records.append({
            "tile": tid, "zone": zone,
            "cohort": "varwise_pure" if bool(r["in_pure"]) else "varwise_ext_only",
            "ctrl_split": "candidate",
            "cluster_id": int(r["cluster_id"]),
            "designation": str(r["designation"]),
            "ra": float(r["ra"]), "dec": float(r["dec"]),
            "vartype": str(r["vartype"]),
            "simbad_type": simbad_val,
            "is_null_simbad": 1 if simbad_val == "" else 0,
            "confidence": float(r["confidence"]) if pd.notna(r["confidence"]) else np.nan,
            "cat_snr": float(r["variability_snr"]) if pd.notna(r["variability_snr"]) else np.nan,
            "cat_suspect_period": int(r["suspect_period"]) if pd.notna(r["suspect_period"]) else 0,
            "cat_blended": float(r["blended_source"]) if pd.notna(r["blended_source"]) else np.nan,
            "cat_latent": float(r["latent_artifact"]) if pd.notna(r["latent_artifact"]) else np.nan,
            "cat_n_obs": int(r["n_obs"]) if pd.notna(r["n_obs"]) else 0,
            **{k: v for k, v in met.items() if k != "paz_valid"},
        })

    # 5. Magnitude-stratified, truly ID-shuffled non-VarWISE AllWISE comparison sources (50/50 cal/val split!)
    vw_tree = cKDTree(vw_xyz) if len(vw_xyz) > 0 else None
    aw_arr = l1b["allwise_cntr"].to_numpy(dtype=np.int64)
    w1_arr = l1b["w1mpro"].to_numpy(dtype=np.float64)
    cc_arr = norm_str_flag(l1b["cc_flags"].to_numpy())
    aw_ok = (aw_arr > 0) & np.isfinite(w1_arr) & (w1_arr > 8.0) & (w1_arr < 15.8) & (cc_arr == "0000")
    uniq_aw, aw_cnts = np.unique(aw_arr[aw_ok], return_counts=True)
    cand_aw = np.sort(uniq_aw[(aw_cnts >= 100) & (aw_cnts <= 700)])  # Stable ID sort first!

    # Independent per-tile deterministic RNG seeded from tile ID
    tile_seed = int(hashlib.sha256(f"{CODE_VERSION}:{tid}".encode()).hexdigest()[:8], 16)
    rng = np.random.default_rng(tile_seed)
    rng.shuffle(cand_aw)

    # Pre-index row indices for a generous pool (up to 8,000 shuffled IDs) in true shuffled order!
    pool_ids = cand_aw[:8000]
    pool_set = set(pool_ids.tolist())
    row_mask = np.fromiter((int(x) in pool_set for x in aw_arr), dtype=bool, count=len(aw_arr))
    sub_aw = l1b.iloc[np.flatnonzero(row_mask)]
    grp_map = {int(k): v.index.to_numpy() for k, v in sub_aw.groupby("allwise_cntr", sort=False)}

    chord_20as = 2.0 * math.sin(math.radians(20.0 / 3600.0) / 2.0)
    bin_counts = {lbl: 0 for _, _, lbl in W1_BINS}
    ctrl_val_curves: List[Tuple[int, str, np.ndarray]] = []  # For synthetic injection recovery!
    n_ctrl_total = 0

    for aw_id in pool_ids:
        if all(bin_counts[lbl] >= CTRL_PER_BIN for _, _, lbl in W1_BINS):
            break
        r_idxs = grp_map.get(int(aw_id))
        if r_idxs is None or len(r_idxs) < 20:
            continue
        gdf = l1b.iloc[r_idxs]
        w1_vals = gdf["w1mpro"].to_numpy(dtype=np.float64)
        if not np.isfinite(w1_vals).any():
            continue
        med_w1_est = float(np.nanmedian(w1_vals))
        b_lbl = w1_to_bin(med_w1_est)
        if b_lbl not in bin_counts or bin_counts[b_lbl] >= CTRL_PER_BIN:
            continue
        ra_m, dec_m = float(np.nanmedian(gdf["ra"].to_numpy(dtype=np.float64))), float(np.nanmedian(gdf["dec"].to_numpy(dtype=np.float64)))
        if not (np.isfinite(ra_m) and np.isfinite(dec_m)):
            continue
        if not (ra_min + 0.02 <= ra_m <= ra_max - 0.02 and dec_min + 0.02 <= dec_m <= dec_max - 0.02):
            continue
        pt_xyz = radec_to_xyz(np.array([ra_m]), np.array([dec_m]))[0]
        if vw_tree is not None:
            d_near, _ = vw_tree.query(pt_xyz)
            if d_near < chord_20as:
                continue
        # Extract via IDENTICAL 1.25" positional association radius
        c_idxs = tree.query_ball_point(pt_xyz, r=chord_r)
        if len(c_idxs) < 20:
            continue
        met = analyze_lightcurve_v2(l1b.iloc[c_idxs])
        if not met.get("paz_valid"):
            continue
        final_bin = met["w1_bin"]
        if final_bin not in bin_counts:
            continue
        # Deterministic 50/50 cal/val split via SHA-256 of ID
        is_cal = (int(hashlib.sha256(str(int(aw_id)).encode()).hexdigest()[-1], 16) % 2) == 0
        split_lbl = "ctrl_cal" if is_cal else "ctrl_val"
        records.append({
            "tile": tid, "zone": zone,
            "cohort": "comparison_ctrl",
            "ctrl_split": split_lbl,
            "cluster_id": int(aw_id),
            "designation": f"CTRL_{int(aw_id)}",
            "ra": ra_m, "dec": dec_m,
            "vartype": "comparison",
            "simbad_type": "",
            "is_null_simbad": 0,
            "confidence": np.nan, "cat_snr": np.nan, "cat_suspect_period": 0,
            "cat_blended": np.nan, "cat_latent": np.nan, "cat_n_obs": len(c_idxs),
            **{k: v for k, v in met.items() if k != "paz_valid"},
        })
        bin_counts[final_bin] += 1
        n_ctrl_total += 1
        if (not is_cal) and tid in ("gal_q1_cygnus", "high_lat_N") and len(ctrl_val_curves) < 60:
            ctrl_val_curves.append((int(aw_id), met["w1_bin"], np.array(c_idxs, dtype=np.int64)))

    # 6. Synthetic Signal Injection Recovery on held-out comparison light curves (pre-clipping!)
    inj_rows: List[Dict[str, Any]] = []
    if ctrl_val_curves:
        inj_rng = np.random.default_rng(tile_seed + 999)
        scenarios = [
            ("EW_0.35d_sin", 0.35, "sin"),
            ("RR_0.55d_sin", 0.55, "sin"),
            ("LPV_300d_sin", 300.0, "sin"),
            ("EA_2.1d_ecl10", 2.10, "eclipse"),
        ]
        for sc_name, period_d, wave in scenarios:
            for amp_mag in [0.05, 0.10, 0.20, 0.40]:
                for aw_id, w1b, c_idxs in ctrl_val_curves:
                    sub = l1b.iloc[c_idxs]
                    mjd_v = sub["mjd"].to_numpy(dtype=np.float64)
                    phi0 = float(inj_rng.uniform(0, 2 * math.pi))
                    phase = (2 * math.pi * (mjd_v - mjd_v.min()) / period_d + phi0) % (2 * math.pi)
                    if wave == "sin":
                        # Semi-amplitude = amp_mag/2 (peak-to-peak = amp_mag)
                        dm = 0.5 * amp_mag * np.sin(phase)
                    else:
                        # 10% duty-cycle triangular eclipse dimming by amp_mag
                        u = phase / (2 * math.pi)
                        dm = np.where(u < 0.10, amp_mag * (1.0 - np.abs(u - 0.05) / 0.05), 0.0)
                    fmult = 10.0 ** (-0.4 * dm)
                    m_inj = analyze_lightcurve_v2(sub, flux_mult=fmult)
                    if m_inj.get("paz_valid"):
                        inj_rows.append({
                            "tile": tid, "w1_bin": w1b, "scenario": sc_name, "amp_mag": amp_mag,
                            "clean_eligible": bool(m_inj["clean_eligible"]),
                            "snr_clean_flux": m_inj["snr_clean_flux"],
                            "t_inter_raw": m_inj["t_inter_raw"],
                            "frac_deblend": m_inj["frac_deblend"],
                            "r2_parity": m_inj["r2_parity"],
                            "delta_parity_mag": m_inj["delta_parity_mag"],
                        })

    tile_meta = {
        "tile": tid, "zone": zone, "label": tile["label"], "k0": k0, "k5": k5,
        "ra_center": round(ra_c, 3), "dec_center": round(dec_c, 3),
        "gal_l": round(gal_l, 2), "gal_b": round(gal_b, 2),
        "n_parquet_files": n_files, "n_l1b_rows": n_l1b,
        "flow_tap_raw": n_tap_raw, "flow_interior_box": len(ext_df),
        "flow_matched_ge20": n_matched_ge20, "flow_paz_valid": n_paz_valid,
        "n_pure_audited": sum(1 for x in records if x["cohort"] == "varwise_pure"),
        "n_ext_only_audited": sum(1 for x in records if x["cohort"] == "varwise_ext_only"),
        "n_ctrl_cal": sum(1 for x in records if x["ctrl_split"] == "ctrl_cal"),
        "n_ctrl_val": sum(1 for x in records if x["ctrl_split"] == "ctrl_val"),
        "ctrl_bins": bin_counts,
        "elapsed_s": round(time.time() - t0, 1),
    }
    log(f"DONE   {tid:15s} | L1b={n_l1b:10,d} | Pure={tile_meta['n_pure_audited']:4d} | ExtOnly={tile_meta['n_ext_only_audited']:4d} | Ctrl={n_ctrl_total:3d} ({tile_meta['elapsed_s']}s)")
    # Save tile disk cache and free memory promptly
    pd.DataFrame(records).to_csv(c_rec, index=False)
    c_meta.write_text(json.dumps(tile_meta, indent=2), encoding="utf-8")
    if inj_rows:
        pd.DataFrame(inj_rows).to_csv(c_inj, index=False)
    if rad_rows:
        pd.DataFrame(rad_rows).to_csv(c_rad, index=False)
    del l1b, l1b_xyz, tree
    gc.collect()
    return records, tile_meta, inj_rows, rad_rows


def calibrate_and_score(df: pd.DataFrame, inj_df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, Any], Dict[str, Any]]:
    """
    Strictly fit magnitude-matched noise scale `k_ctrl(tile, W1_bin)` per (tile, W1_bin)
    and low-variance empirical 99th-percentile thresholds `thr_total_99(zone, W1_bin)`
    and `thr_inter_99(zone, W1_bin)` ONLY on hygiene-passing `ctrl_cal` sources
    (clean_eligible & frac_deblend <= 0.25 & not parity-dominated), then apply the
    100% IDENTICAL composite rule to `varwise_pure`, `varwise_ext_only`, held-out
    `ctrl_val`, and synthetic injections!
    """
    # Apply identical hygiene + deblend + parity pre-gate when selecting calibration controls
    cal_raw = df[df["ctrl_split"] == "ctrl_cal"].copy()
    cal_par_known = cal_raw["r2_parity"].notna() & cal_raw["delta_parity_mag"].notna()
    cal_par_dom = cal_par_known & (cal_raw["r2_parity"] > 0.45) & (cal_raw["delta_parity_mag"] > 0.03)
    cal = cal_raw[
        (cal_raw["clean_eligible"] == True)
        & (cal_raw["frac_deblend"] <= 0.25)
        & (~cal_par_dom)
    ].copy()

    # Stage 1: fit tile- and W1-bin-specific median noise inflation `k_ctrl(tile, W1_bin)`
    k_map: Dict[str, float] = {}
    k_meta: Dict[str, Dict[str, Any]] = {}
    for tid in df["tile"].unique():
        t_cal = cal[cal["tile"] == tid]
        tile_k = max(1.0, float(t_cal["k_emp_flux"].median())) if t_cal["k_emp_flux"].notna().any() else 1.0
        for _, _, blbl in W1_BINS:
            b_cal = t_cal[t_cal["w1_bin"] == blbl]
            if b_cal["k_emp_flux"].notna().sum() >= 12:
                k_b = max(1.0, float(b_cal["k_emp_flux"].median()))
                fb = False
            else:
                k_b, fb = tile_k, True
            key = f"{tid}__{blbl}"
            k_map[key] = k_b
            k_meta[key] = {"n_cal_k": int(b_cal["k_emp_flux"].notna().sum()), "k_ctrl": round(k_b, 4), "k_fallback": fb}

    # Compute normalized T_total and T_inter on calibration set using k_ctrl(tile, W1_bin)
    cal_keys = cal["tile"].astype(str) + "__" + cal["w1_bin"].astype(str)
    cal_k = cal_keys.map(lambda k: k_map.get(k, 1.0)).to_numpy(dtype=np.float64)
    cal["T_total_cal"] = cal["snr_clean_flux"].to_numpy(dtype=np.float64) / cal_k
    cal["T_inter_cal"] = cal["t_inter_raw"].to_numpy(dtype=np.float64) / cal_k

    # Stage 2: fit low-variance 99th-percentile thresholds pooled by (zone, W1_bin) (n_cal ~ 100-240 per cell!)
    thr_map: Dict[str, Dict[str, Any]] = {}
    for z in df["zone"].unique():
        z_cal = cal[cal["zone"] == z]
        zt_v = z_cal["T_total_cal"].dropna().to_numpy()
        zi_v = z_cal["T_inter_cal"].dropna().to_numpy()
        z_thr_tot = float(np.quantile(zt_v, 0.99)) if len(zt_v) >= 20 else 6.0
        z_thr_int = float(np.quantile(zi_v, 0.99)) if len(zi_v) >= 20 else 3.5
        for _, _, blbl in W1_BINS:
            zb = z_cal[z_cal["w1_bin"] == blbl]
            tv = zb["T_total_cal"].dropna().to_numpy()
            iv = zb["T_inter_cal"].dropna().to_numpy()
            if len(tv) >= 40 and len(iv) >= 40:
                tt = float(np.quantile(tv, 0.99))
                ti = float(np.quantile(iv, 0.99))
                fb = False
            else:
                tt, ti, fb = z_thr_tot, z_thr_int, True
            thr_map[f"{z}__{blbl}"] = {
                "n_cal_thr": int(len(tv)),
                "thr_total_99": round(tt, 4),
                "thr_inter_99": round(ti, 4),
                "thr_zone_fallback": fb,
            }

    cal_table: Dict[str, Any] = {"k_by_tile_w1": k_meta, "thr_by_zone_w1": thr_map}

    # Build tile->zone mapping so synthetic injection DataFrame also resolves thresholds cleanly
    tile_to_zone = {t["id"]: t["zone"] for t in TILES}

    def apply_rule(frame: pd.DataFrame) -> pd.DataFrame:
        frame = frame.copy()
        if "zone" not in frame.columns:
            frame["zone"] = frame["tile"].map(tile_to_zone)
        k_keys = frame["tile"].astype(str) + "__" + frame["w1_bin"].astype(str)
        z_keys = frame["zone"].astype(str) + "__" + frame["w1_bin"].astype(str)
        k_ctrl = k_keys.map(lambda k: k_map.get(k, 1.0)).to_numpy(dtype=np.float64)
        thr_tot = z_keys.map(lambda k: thr_map.get(k, {"thr_total_99": 6.0})["thr_total_99"]).to_numpy(dtype=np.float64)
        thr_int = z_keys.map(lambda k: thr_map.get(k, {"thr_inter_99": 3.5})["thr_inter_99"]).to_numpy(dtype=np.float64)

        frame["k_ctrl"] = k_ctrl
        frame["T_total"] = frame["snr_clean_flux"] / k_ctrl
        frame["T_inter"] = frame["t_inter_raw"] / k_ctrl
        frame["thr_total_99"] = thr_tot
        frame["thr_inter_99"] = thr_int

        # Explicit hygiene & parity eligibility (100% IDENTICAL for candidates & held-out controls!)
        clean_ok = frame["clean_eligible"].fillna(False).to_numpy(dtype=bool)
        deblend_ok = (frame["frac_deblend"] <= 0.25).fillna(False).to_numpy(dtype=bool)
        parity_known = frame["r2_parity"].notna().to_numpy(dtype=bool) & frame["delta_parity_mag"].notna().to_numpy(dtype=bool)
        parity_dom = parity_known & (frame["r2_parity"] > 0.45).fillna(False).to_numpy(dtype=bool) & (frame["delta_parity_mag"] > 0.03).fillna(False).to_numpy(dtype=bool)
        parity_ok = (~parity_dom)

        pass_total = clean_ok & deblend_ok & parity_ok & frame["T_total"].notna().to_numpy(dtype=bool) & (frame["T_total"].to_numpy(dtype=np.float64) >= thr_tot)
        pass_inter = clean_ok & deblend_ok & parity_ok & parity_known & frame["T_inter"].notna().to_numpy(dtype=bool) & (frame["T_inter"].to_numpy(dtype=np.float64) >= thr_int)
        pass_v2 = pass_total | pass_inter

        frame["pass_hygiene_gates"] = clean_ok & deblend_ok & parity_ok
        frame["pass_total_branch"] = pass_total
        frame["pass_inter_branch"] = pass_inter
        frame["pass_v2"] = pass_v2
        return frame

    df_scored = apply_rule(df)
    inj_summary: Dict[str, Any] = {}
    if len(inj_df) > 0:
        inj_scored = apply_rule(inj_df)
        for (tid, sc, amp), g in inj_scored.groupby(["tile", "scenario", "amp_mag"]):
            inj_summary[f"{tid}__{sc}__{amp:.2f}mag"] = {
                "n": int(len(g)),
                "recall_total_pct": round(100.0 * float(g["pass_total_branch"].mean()), 1),
                "recall_inter_pct": round(100.0 * float(g["pass_inter_branch"].mean()), 1),
                "recall_composite_pct": round(100.0 * float(g["pass_v2"].mean()), 1),
            }
    return df_scored, cal_table, inj_summary


def summarize_v2(df: pd.DataFrame, tile_metas: List[Dict[str, Any]], cal_table: Dict[str, Any], inj_summary: Dict[str, Any]) -> Dict[str, Any]:
    def grp_stats(sub: pd.DataFrame) -> Dict[str, Any]:
        n = int(len(sub))
        if n == 0:
            return {"n": 0}
        clean_sub = sub[sub["clean_eligible"] == True]
        db_sub = sub[sub["rho_w1w2_sim"].notna()]
        db_ok = (db_sub["rho_w1w2_sim"] > 0.30) & (db_sub["p_w1w2_sim"] < 0.05)
        return {
            "n": n,
            "n_null_simbad": int(sub["is_null_simbad"].sum()),
            "n_clean_elig": int(len(clean_sub)),
            "med_w1_paz": round(float(sub["med_w1_paz"].median()), 2),
            "med_snr_paz_flux": round(float(sub["snr_paz_flux"].median()), 3),
            "pct_snr_paz_flux_ge5": round(100.0 * float((sub["snr_paz_flux"] >= 5.0).mean()), 2),
            "med_k_emp_flux": round(float(clean_sub["k_emp_flux"].median()), 3) if clean_sub["k_emp_flux"].notna().any() else None,
            "mean_frac_any_hyg_pct": round(100.0 * float(sub["frac_any_hyg"].mean()), 2),
            "mean_frac_deblend_pct": round(100.0 * float(sub["frac_deblend"].mean()), 2),
            "n_pass_inter": int(sub["pass_inter_branch"].sum()),
            "pct_pass_inter": round(100.0 * float(sub["pass_inter_branch"].mean()), 2),
            "n_pass_total": int(sub["pass_total_branch"].sum()),
            "pct_pass_total": round(100.0 * float(sub["pass_total_branch"].mean()), 2),
            "n_pass_v2": int(sub["pass_v2"].sum()),
            "pct_pass_v2": round(100.0 * float(sub["pass_v2"].mean()), 2),
            "n_dual_band_tested": int(len(db_sub)),
            "n_dual_band_coh": int(db_ok.sum()),
            "pct_dual_band_coh_of_tested": round(100.0 * float(db_ok.mean()), 2) if len(db_sub) > 0 else None,
        }

    # Exact Paz variability_snr reproduction verification across all audited VarWISE objects
    vw = df[df["cohort"] != "comparison_ctrl"].copy()
    valid_cmp = vw[vw["cat_snr"].notna() & (vw["cat_snr"] > 0)]
    rat = valid_cmp["snr_paz_flux"] / valid_cmp["cat_snr"]
    paz_snr_validation = {
        "n_compared": int(len(valid_cmp)),
        "median_ratio_our_to_cat": round(float(rat.median()), 5),
        "iqr_ratio": [round(float(rat.quantile(0.25)), 5), round(float(rat.quantile(0.75)), 5)],
        "median_abs_diff": round(float((valid_cmp["snr_paz_flux"] - valid_cmp["cat_snr"]).abs().median()), 4),
        "pearson_r": round(float(valid_cmp["snr_paz_flux"].corr(valid_cmp["cat_snr"])), 5),
        "threshold5_agreement_pct": round(100.0 * float(((valid_cmp["snr_paz_flux"] >= 5.0) == (valid_cmp["cat_snr"] >= 5.0)).mean()), 2),
    }

    # Independent analytical HEALPix order-5 (NSIDE=32, NESTED; Gorski et al. 2005) pixel-membership accounting
    ra_r, dec_r = np.deg2rad(df["ra"]), np.deg2rad(df["dec"])
    sin_b_all = -0.8676661490*np.cos(dec_r)*np.cos(ra_r) - 0.1980763734*np.cos(dec_r)*np.sin(ra_r) + 0.4559837762*np.sin(dec_r)
    abs_b_all = np.abs(np.rad2deg(np.arcsin(np.clip(sin_b_all, -1.0, 1.0))))
    df["true_zone"] = np.select(
        [abs_b_all < 3.0, abs_b_all < 10.0, abs_b_all < 35.0],
        ["plane_core_lt3", "plane_edge_3_10", "mid_10_35"],
        default="high_ge35",
    )

    vw_df_only = df[df["cohort"] != "comparison_ctrl"]
    ctrl_df_only = df[df["cohort"] == "comparison_ctrl"]
    hpix_entry = []
    tot_box_h = tot_in_k5 = tot_aud_in_k5 = tot_aud_h = 0
    tot_ctrl_in_k5 = tot_ctrl_h = 0
    for tm in tile_metas:
        tid, k5_val = tm["tile"], int(tm["k5"])
        tap_p = OUT_DIR / f"v2_tile_{tid}_tap.csv"
        c_sub = ctrl_df_only[ctrl_df_only["tile"] == tid]
        c_k5 = ang2pix_nest_np(32, c_sub["ra"].to_numpy(dtype=np.float64), c_sub["dec"].to_numpy(dtype=np.float64)) if len(c_sub) > 0 else np.array([], dtype=np.int64)
        n_c_k5, n_c = int((c_k5 == k5_val).sum()), int(len(c_sub))
        tot_ctrl_in_k5 += n_c_k5; tot_ctrl_h += n_c
        if tap_p.exists():
            tap_df = pd.read_csv(tap_p)
            tap_k5 = ang2pix_nest_np(32, tap_df["ra"].to_numpy(dtype=np.float64), tap_df["dec"].to_numpy(dtype=np.float64))
            in_k5 = tap_k5 == k5_val
            aud_ids = set(vw_df_only[vw_df_only["tile"] == tid]["designation"].astype(str))
            is_aud = tap_df["designation"].astype(str).isin(aud_ids).to_numpy()
            n_b, n_k5 = int(len(tap_df)), int(in_k5.sum())
            n_a_k5, n_a = int((in_k5 & is_aud).sum()), int(is_aud.sum())
            tot_box_h += n_b; tot_in_k5 += n_k5; tot_aud_in_k5 += n_a_k5; tot_aud_h += n_a
            hpix_entry.append({
                "tile": tid, "k5": k5_val, "box_interior": n_b, "exact_healpix_k5": n_k5,
                "audited_in_k5": n_a_k5, "missed_in_k5": n_k5 - n_a_k5,
                "audited_edge_outside_k5": n_a - n_a_k5,
                "pct_of_exact_k5_audited": round(100.0 * n_a_k5 / max(1, n_k5), 2),
                "ctrl_audited_in_k5": n_c_k5, "ctrl_audited_total": n_c,
            })

    census_path = OUT_DIR / "irsa_tap_exact_census_v2.json"
    cond_proj: Dict[str, Any] = {}
    if census_path.exists():
        cen = json.loads(census_path.read_text(encoding="utf-8"))
        zmap = {row["zone"]: row for row in cen["by_4zone_gal_lat"]}
        tot_point = 0.0
        tot_var_joint_cluster = 0.0
        tot_var_hybrid_with_cov = 0.0
        cell_details = {}
        tile_kn_table = []

        for z in ["plane_core_lt3", "plane_edge_3_10", "mid_10_35", "high_ge35"]:
            z_tiles = [t["tile"] for t in tile_metas if t["zone"] == z]
            M = len(z_tiles)
            # Build per-tile linearized ratio residuals for BOTH Pure and Ext-Only simultaneously
            # so within-tile Pure + Ext-Only covariance is captured exactly!
            u_tile = np.zeros(M, dtype=np.float64)
            z_binom_var_floor = 0.0
            for coh, pop_key in [("varwise_pure", "n_null_simbad_pure"), ("varwise_ext_only", "n_null_simbad_ext_only")]:
                N_pop = int(zmap[z][pop_key])
                sub = df[(df["zone"] == z) & (df["cohort"] == coh) & (df["is_null_simbad"] == 1)]
                t_ks, t_ns, t_rates = [], [], []
                for tm_id in z_tiles:
                    ts = sub[sub["tile"] == tm_id]
                    km, nm = int(ts["pass_v2"].sum()), int(len(ts))
                    t_ks.append(km); t_ns.append(nm)
                    t_rates.append(round(100.0 * km / nm, 2) if nm > 0 else None)
                    tile_kn_table.append({"zone": z, "tile": tm_id, "cohort": coh, "k_null_pass": km, "n_null": nm})
                k_sum, n_sum = sum(t_ks), sum(t_ns)
                p_hat = (k_sum / n_sum) if n_sum > 0 else 0.0
                # Pure ratio-estimator cluster variance for this cell
                var_cluster = (M / (M - 1)) * sum((km - p_hat * nm) ** 2 for km, nm in zip(t_ks, t_ns)) / (n_sum ** 2) if (M >= 2 and n_sum > 0) else 0.0
                # Jeffreys / continuity-corrected binomial floor (so 18/18 & 14/14 never get zero SE!)
                p_jef = (k_sum + 0.5) / (n_sum + 1.0)
                var_binom_jef = p_jef * (1.0 - p_jef) / max(n_sum + 1.0, 1.0)
                var_hybrid = max(var_cluster, var_binom_jef)
                # Accumulate linearized per-tile contribution N_pop * (k_m - p_hat * n_m) / n_sum
                if n_sum > 0:
                    for idx_m, (km, nm) in enumerate(zip(t_ks, t_ns)):
                        u_tile[idx_m] += N_pop * (km - p_hat * nm) / n_sum
                z_binom_var_floor += (N_pop ** 2) * var_binom_jef
                est_cnt = N_pop * p_hat
                tot_point += est_cnt
                cell_details[f"{z}__{coh}"] = {
                    "N_pop_null_simbad": N_pop,
                    "n_tiles": M,
                    "tile_k": t_ks, "tile_n": t_ns,
                    "tile_rates_pct": t_rates,
                    "k": k_sum, "n": n_sum,
                    "pooled_rate_pct": round(100.0 * p_hat, 2),
                    "pure_ratio_cluster_se_pct": round(100.0 * math.sqrt(var_cluster), 2),
                    "jeffreys_binom_se_pct": round(100.0 * math.sqrt(var_binom_jef), 2),
                    "hybrid_se_pct": round(100.0 * math.sqrt(var_hybrid), 2),
                    "est_accepted": round(est_cnt),
                }
            # Exact joint within-stratum tile variance INCLUDING Pure <-> Ext-Only within-tile covariance:
            var_z_joint = (M / (M - 1)) * float(np.sum(u_tile ** 2)) if M >= 2 else 0.0
            tot_var_joint_cluster += var_z_joint
            tot_var_hybrid_with_cov += max(var_z_joint, z_binom_var_floor)

        se_joint_pure = math.sqrt(tot_var_joint_cluster)
        se_hybrid = math.sqrt(tot_var_hybrid_with_cov)

        # True object-level |b| zone projection & leave-one-tile-out sensitivity
        def _proj_by(frame: pd.DataFrame, zcol: str) -> float:
            acc = 0.0
            for z in ["plane_core_lt3", "plane_edge_3_10", "mid_10_35", "high_ge35"]:
                for coh, pkey in [("varwise_pure", "n_null_simbad_pure"), ("varwise_ext_only", "n_null_simbad_ext_only")]:
                    g = frame[(frame[zcol] == z) & (frame["cohort"] == coh) & (frame["is_null_simbad"] == 1)]
                    if len(g) > 0:
                        acc += int(zmap[z][pkey]) * float(g["pass_v2"].mean())
            return acc

        obj_lat_point = _proj_by(df, "true_zone")
        loo_tile_z = {tm["tile"]: round(_proj_by(df[df["tile"] != tm["tile"]], "zone")) for tm in tile_metas}
        loo_obj_z = {tm["tile"]: round(_proj_by(df[df["tile"] != tm["tile"]], "true_zone")) for tm in tile_metas}

        # Net-above-heldout-comparison-pass-rate & full W1 x zone table
        net_point = 0.0
        for z in ["plane_core_lt3", "plane_edge_3_10", "mid_10_35", "high_ge35"]:
            ctrl_z = df[(df["zone"] == z) & (df["ctrl_split"] == "ctrl_val")]
            fpr_z = float(ctrl_z["pass_v2"].mean()) if len(ctrl_z) > 0 else 0.0
            for coh, pop_key in [("varwise_pure", "n_null_simbad_pure"), ("varwise_ext_only", "n_null_simbad_ext_only")]:
                p_hat = cell_details[f"{z}__{coh}"]["pooled_rate_pct"] / 100.0
                net_point += int(zmap[z][pop_key]) * max(0.0, p_hat - fpr_z)
        w1_strat_point = 0.0
        w1_cells = []
        for row in cen.get("by_zone_and_w1_bin_null_simbad", []):
            z, wb = row["zone"], row["w1_bin"]
            for coh, pkey in [("varwise_pure", "n_null_pure"), ("varwise_ext_only", "n_null_ext_only")]:
                N_zw = int(row[pkey])
                sub_zw = df[(df["zone"] == z) & (df["w1_bin"] == wb) & (df["cohort"] == coh) & (df["is_null_simbad"] == 1)]
                used_fb = len(sub_zw) < 5
                r_zw = float(sub_zw["pass_v2"].mean()) if not used_fb else (cell_details[f"{z}__{coh}"]["pooled_rate_pct"] / 100.0)
                w1_strat_point += N_zw * r_zw
                w1_cells.append({
                    "zone": z, "w1_bin": wb, "cohort": coh, "N_pop": N_zw,
                    "k": int(sub_zw["pass_v2"].sum()), "n": int(len(sub_zw)),
                    "used_zone_fallback": used_fb, "rate_pct": round(100.0 * r_zw, 2),
                    "est": round(N_zw * r_zw),
                })

        cond_proj = {
            "estimand_note": "Conditional 4-zone, 14-tile stratified rule-acceptance projection (purposive tile sample; model-based dispersion diagnostic, NOT a probability-sample sky-population CI or astrophysical purity proof).",
            "n_tiles": len(tile_metas),
            "point_accepted_tile_zone": round(tot_point),
            "point_accepted_object_lat_zone": round(obj_lat_point),
            "projected_nonpasses_tile_zone": 1573362 - round(tot_point),
            "pct_of_1573362": round(100.0 * tot_point / 1573362.0, 2),
            "joint_ratio_cluster_se_with_cov": round(se_joint_pure),
            "hybrid_se_with_cov_and_jeffreys_floor": round(se_hybrid),
            "loo_range_tile_zone": [min(loo_tile_z.values()), max(loo_tile_z.values())],
            "loo_range_object_lat_zone": [min(loo_obj_z.values()), max(loo_obj_z.values())],
            "loo_by_dropped_tile_zone": loo_tile_z,
            "loo_by_dropped_object_lat_zone": loo_obj_z,
            "net_above_heldout_ctrl_pass_rate": round(net_point),
            "w1_and_zone_stratified_reweight": round(w1_strat_point),
            "cells": cell_details,
            "tile_kn_table": tile_kn_table,
            "w1_zone_cells": w1_cells,
            "healpix_exact_k5_entry": {
                "method": "Analytical Gorski et al. (2005) HEALPix NSIDE=32 NESTED ang2pix on all interior-box catalog coordinates and all audited control coordinates (independent of audited sample).",
                "total_interior_box": tot_box_h,
                "total_in_exact_k5": tot_in_k5,
                "total_audited_in_k5": tot_aud_in_k5,
                "total_missed_in_k5": tot_in_k5 - tot_aud_in_k5,
                "total_audited_edge_outside_k5": tot_aud_h - tot_aud_in_k5,
                "total_audited_paz_valid": tot_aud_h,
                "pct_of_exact_k5_audited": round(100.0 * tot_aud_in_k5 / max(1, tot_in_k5), 2),
                "cand_partition_match_pct": round(100.0 * tot_aud_in_k5 / max(1, tot_aud_h), 3),
                "ctrl_audited_in_k5": tot_ctrl_in_k5,
                "ctrl_audited_total": tot_ctrl_h,
                "all_audited_in_k5": tot_aud_in_k5 + tot_ctrl_in_k5,
                "all_audited_total": tot_aud_h + tot_ctrl_h,
                "all_partition_match_pct": round(100.0 * (tot_aud_in_k5 + tot_ctrl_in_k5) / max(1, tot_aud_h + tot_ctrl_h), 3),
                "by_tile": hpix_entry,
            },
        }
        (OUT_DIR / "projection_tables_v2.json").write_text(json.dumps(cond_proj, indent=2), encoding="utf-8")

    # Positive controls: ALL SIMBAD-classified `varwisepure` sources (include ALL classes, even n=1!)
    pos_ctrl = df[(df["cohort"] == "varwise_pure") & (df["is_null_simbad"] == 0)]
    pos_by_class = {vt: grp_stats(g) for vt, g in pos_ctrl.groupby("vartype")}
    pos_simbad_types = {str(k): {"n": int(len(g)), "n_pass_v2": int(g["pass_v2"].sum()), "pct_pass_v2": round(100.0 * float(g["pass_v2"].mean()), 1)} for k, g in pos_ctrl.groupby("simbad_type")}
    # Missing-parity total-branch pass accounting
    par_miss = df["r2_parity"].isna() | df["delta_parity_mag"].isna()
    missing_parity_audit = {
        lbl: {"n": int(mask.sum()), "n_parity_missing": int((mask & par_miss).sum()), "n_pass_with_missing_parity": int((mask & par_miss & df["pass_v2"]).sum())}
        for lbl, mask in [
            ("varwise_pure", df["cohort"] == "varwise_pure"),
            ("varwise_ext_only", df["cohort"] == "varwise_ext_only"),
            ("ctrl_val_heldout", df["ctrl_split"] == "ctrl_val"),
        ]
    }

    out = {
        "code_version": CODE_VERSION,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "total_l1b_rows_scanned": int(sum(t["n_l1b_rows"] for t in tile_metas)),
        "total_objects_audited": int(len(df)),
        "nominal_area_deg2": round(len(tile_metas) * (41252.96125 / 12288.0), 2),
        "paz_snr_validation": paz_snr_validation,
        "tiles": tile_metas,
        "by_cohort_split": {
            "varwise_pure": grp_stats(df[df["cohort"] == "varwise_pure"]),
            "varwise_ext_only": grp_stats(df[df["cohort"] == "varwise_ext_only"]),
            "ctrl_cal": grp_stats(df[df["ctrl_split"] == "ctrl_cal"]),
            "ctrl_val_heldout": grp_stats(df[df["ctrl_split"] == "ctrl_val"]),
        },
        "by_zone_and_cohort": {
            f"{z}__{lbl}": grp_stats(df[(df["zone"] == z) & mask])
            for z in ["plane_core_lt3", "plane_edge_3_10", "mid_10_35", "high_ge35"]
            for lbl, mask in [
                ("varwise_pure", df["cohort"] == "varwise_pure"),
                ("varwise_ext_only", df["cohort"] == "varwise_ext_only"),
                ("ctrl_val_heldout", df["ctrl_split"] == "ctrl_val"),
            ]
        },
        "by_tile_and_cohort": {
            f"{t['tile']}__{lbl}": grp_stats(df[(df["tile"] == t["tile"]) & mask])
            for t in tile_metas
            for lbl, mask in [
                ("varwise_pure", df["cohort"] == "varwise_pure"),
                ("varwise_ext_only", df["cohort"] == "varwise_ext_only"),
                ("ctrl_val_heldout", df["ctrl_split"] == "ctrl_val"),
            ]
        },
        "by_cohort_and_vartype": {
            f"{coh}__{vt}": grp_stats(df[(df["cohort"] == coh) & (df["vartype"] == vt)])
            for coh in ["varwise_pure", "varwise_ext_only"]
            for vt in sorted(df[df["cohort"] == coh]["vartype"].unique())
            if int(((df["cohort"] == coh) & (df["vartype"] == vt)).sum()) >= 5
        },
        "plane_core_by_w1_bin": {
            f"{lbl}__{blbl}": grp_stats(df[(df["zone"] == "plane_core_lt3") & mask & (df["w1_bin"] == blbl)])
            for _, _, blbl in W1_BINS
            for lbl, mask in [
                ("varwise_pure", df["cohort"] == "varwise_pure"),
                ("varwise_ext_only", df["cohort"] == "varwise_ext_only"),
                ("ctrl_val_heldout", df["ctrl_split"] == "ctrl_val"),
            ]
        },
        "positive_controls_simbad_pure": {"all": grp_stats(pos_ctrl), "by_vartype": pos_by_class, "by_simbad_type": pos_simbad_types},
        "missing_parity_audit": missing_parity_audit,
        "conditional_14tile_projection": cond_proj,
        "calibration_table_sample": cal_table,
        "injection_recovery": inj_summary,
    }
    return out


def main() -> None:
    global _BULK_DF
    parser = argparse.ArgumentParser(description="VarWISE / NEOWISE-R 14-tile L1b empirical-null audit (v2.0)")
    parser.add_argument("--bulk-parquet", type=str, default=os.environ.get("VARWISE_BULK_PARQUET", ""), help="Optional local pre-parsed VarWISE parquet cache")
    parser.add_argument("--workers", type=int, default=2, help="Parallel S3 tile workers (default 2 for lean RAM)")
    parser.add_argument("--tiles", type=str, default="", help="Optional comma-separated subset of tile IDs to run")
    args = parser.parse_args()

    if args.bulk_parquet and Path(args.bulk_parquet).exists():
        log(f"Loading local official VarWISE bulk catalog: {args.bulk_parquet}")
        _BULK_DF = pd.read_parquet(args.bulk_parquet)
        log(f"Loaded {len(_BULK_DF):,} VarWISE rows from local bulk archive.")

    run_tiles = [t for t in TILES if (not args.tiles or t["id"] in args.tiles.split(","))]

    t_all = time.time()
    all_records: List[Dict[str, Any]] = []
    tile_metas: List[Dict[str, Any]] = []
    all_inj: List[Dict[str, Any]] = []
    all_rad: List[Dict[str, Any]] = []

    if args.workers <= 1 or len(run_tiles) == 1:
        results_by_id = {t["id"]: process_tile_v2(t) for t in run_tiles}
    else:
        ex = concurrent.futures.ThreadPoolExecutor(max_workers=args.workers)
        try:
            futs = {ex.submit(process_tile_v2, t): t["id"] for t in run_tiles}
            results_by_id = {}
            for fut in concurrent.futures.as_completed(futs):
                tid = futs[fut]
                try:
                    results_by_id[tid] = fut.result()
                except Exception:
                    import traceback
                    log(f"ERROR in tile {tid}:")
                    traceback.print_exc()
                    ex.shutdown(wait=False, cancel_futures=True)
                    raise
        finally:
            ex.shutdown(wait=False, cancel_futures=True)

    # Reassemble in exact deterministic TILES order!
    for t in run_tiles:
        recs, meta, inj, rad = results_by_id[t["id"]]
        all_records.extend(recs)
        tile_metas.append(meta)
        all_inj.extend(inj)
        all_rad.extend(rad)

    df_raw = pd.DataFrame(all_records)
    inj_df = pd.DataFrame(all_inj)
    df_scored, cal_table, inj_summary = calibrate_and_score(df_raw, inj_df)
    df_scored.to_csv(OUT_CSV, index=False)
    sha = hashlib.sha256(OUT_CSV.read_bytes()).hexdigest()

    summary = summarize_v2(df_scored, tile_metas, cal_table, inj_summary)
    summary["csv_sha256"] = sha
    summary["aggregation_elapsed_s"] = round(time.time() - t_all, 1)
    summary["sum_tile_extraction_elapsed_s"] = round(sum(float(t["elapsed_s"]) for t in tile_metas), 1)
    OUT_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (OUT_DIR / "calibration_table_v2.json").write_text(json.dumps(cal_table, indent=2), encoding="utf-8")
    INJ_JSON.write_text(json.dumps(inj_summary, indent=2), encoding="utf-8")

    # Radius sensitivity summary
    if all_rad:
        rdf = pd.DataFrame(all_rad)
        rad_sum = {
            "n_tested": int(len(rdf)),
            "med_n_ratio_085_to_125": round(float((rdf["n_085"] / rdf["n_125"]).median()), 4),
            "med_snr_ratio_085_to_125": round(float((rdf["snr_085"] / rdf["snr_125"]).median()), 4),
            "med_snr_085_to_cat": round(float((rdf["snr_085"] / rdf["cat_snr"]).median()), 4),
            "med_snr_125_to_cat": round(float((rdf["snr_125"] / rdf["cat_snr"]).median()), 4),
        }
        RAD_JSON.write_text(json.dumps(rad_sum, indent=2), encoding="utf-8")

    log(f"ALL {len(tile_metas)} TILES COMPLETE (agg {summary['aggregation_elapsed_s']}s, tile sum {summary['sum_tile_extraction_elapsed_s']}s) | {summary['total_l1b_rows_scanned']:,} rows | {summary['total_objects_audited']:,} objects | SHA256={sha[:16]}")
    print("PAZ SNR VALIDATION:", json.dumps(summary["paz_snr_validation"]))
    print("BY COHORT:", json.dumps(summary["by_cohort_split"], indent=2))
    print("CONDITIONAL 14-TILE PROJECTION:", json.dumps(summary["conditional_14tile_projection"], indent=2))


if __name__ == "__main__":
    main()
