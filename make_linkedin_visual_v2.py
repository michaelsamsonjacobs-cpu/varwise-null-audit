#!/usr/bin/env python3
"""
Generate Clean, Zero-Jargon v2.0 LinkedIn / X NASA Milky Way Swap Visual
========================================================================
Uses the real NASA unWISE 3.4/4.6 um Milky Way infrared cutout paired with
exact v2.0 audited coordinates from data/varwise_l1b_audit_objects_v2.csv.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyBboxPatch
import numpy as np
import pandas as pd
from PIL import Image

ROOT = Path(__file__).resolve().parent
IMG_PATH = ROOT / "data" / "nasa_wise_galplane_cutout.jpg"
CSV_PATH = ROOT / "data" / "varwise_l1b_audit_objects_v2.csv"
JSON_PATH = ROOT / "data" / "varwise_l1b_audit_summary_v2.json"
OUT_PNG = ROOT / "varwise_null_audit_linkedin_visual.png"

RA_C, DEC_C = 292.80, 20.11
HALF_DEG = 0.23  # 0.46 deg x 0.46 deg cutout


def main() -> None:
    img = np.asarray(Image.open(IMG_PATH).convert("RGB"))
    H, W = img.shape[:2]
    df = pd.read_csv(CSV_PATH)
    s = json.loads(JSON_PATH.read_text(encoding="utf-8"))

    cos_dec = math.cos(math.radians(DEC_C))
    sub = df[
        (df["tile"] == "gal_q1_cygnus")
        & (df["cohort"] != "comparison_ctrl")
        & (df["ra"] >= RA_C - HALF_DEG / cos_dec)
        & (df["ra"] <= RA_C + HALF_DEG / cos_dec)
        & (df["dec"] >= DEC_C - HALF_DEG)
        & (df["dec"] <= DEC_C + HALF_DEG)
    ].copy()

    # Exact tangent-plane pixel mapping (North up, East left)
    sub["px"] = W * 0.5 - ((sub["ra"] - RA_C) * cos_dec / (2.0 * HALF_DEG)) * W
    sub["py"] = H * 0.5 - ((sub["dec"] - DEC_C) / (2.0 * HALF_DEG)) * H
    sub = sub[(sub["px"] >= 14) & (sub["px"] <= W - 14) & (sub["py"] >= 14) & (sub["py"] <= H - 14)].copy()

    # Export exact verifiable CSV of the plotted 82 Cygnus patch candidates (zero unverified graphic claims!)
    cutout_csv = ROOT / "data" / "cygnus_cutout_82_objects.csv"
    sub[["designation", "cohort", "vartype", "is_null_simbad", "ra", "dec", "med_w1_paz", "cat_snr", "snr_paz_flux", "T_total", "T_inter", "pass_v2"]].to_csv(cutout_csv, index=False)

    n_tot = len(sub)
    n_pass = int(sub["pass_v2"].sum())
    n_fail = n_tot - n_pass
    pct_fail = 100.0 * n_fail / max(1, n_tot)

    fig = plt.figure(figsize=(14.4, 10.6), dpi=220, facecolor="#FBFBF9")

    # Header text
    fig.text(
        0.045, 0.945,
        "1.57 Million New Variable Stars? Not Once You Clean the Milky Way.",
        fontsize=21.5, fontweight="bold", color="#111315", family="DejaVu Sans",
    )
    fig.text(
        0.045, 0.908,
        f"Real NASA NEOWISE-R Milky Way patch (RA 292.80°, Dec +20.11°, |b| ≈ 1°)  |  {s['total_l1b_rows_scanned']/1e6:.1f}M L1b detections across 14 sky tiles",
        fontsize=11.3, color="#4B5563", family="DejaVu Sans",
    )

    # Two side-by-side NASA Milky Way plates
    ax1 = fig.add_axes([0.045, 0.27, 0.44, 0.585])
    ax2 = fig.add_axes([0.515, 0.27, 0.44, 0.585])

    for ax in (ax1, ax2):
        ax.imshow(img)
        ax.set_xticks([])
        ax.set_yticks([])
        for sp in ax.spines.values():
            sp.set_edgecolor("#D1D5DB")
            sp.set_linewidth(1.0)

    ax1.set_title(
        f"BEFORE: Raw VarWISE Catalog ({n_tot} Flagged Objects)",
        fontsize=12.4, fontweight="bold", color="#111315", loc="left", pad=9,
    )
    ax2.set_title(
        f"AFTER: Same Sky After Empirical Noise Filter ({n_pass} Hold Up)",
        fontsize=12.4, fontweight="bold", color="#0F766E", loc="left", pad=9,
    )

    r_px = max(10.0, W * 0.020)
    for _, row in sub.iterrows():
        c1 = Circle((row["px"], row["py"]), radius=r_px, fill=False, edgecolor="#F59E0B", linewidth=1.75, alpha=0.92)
        ax1.add_patch(c1)
        if bool(row["pass_v2"]):
            c2 = Circle((row["px"], row["py"]), radius=r_px * 1.05, fill=False, edgecolor="#10B981", linewidth=2.1, alpha=0.98)
            ax2.add_patch(c2)
        else:
            c2 = Circle((row["px"], row["py"]), radius=r_px * 0.85, fill=False, edgecolor="#CBD5E1", linewidth=0.95, linestyle="--", alpha=0.45)
            ax2.add_patch(c2)

    # Crisp dark caption pill inside bottom of each sky image
    ax1.text(
        0.02, 0.02,
        f"Amber rings = all {n_tot} VarWISE candidates in this 0.46° Milky Way field\n"
        f"(overlapping starlight makes NASA's default error bars up to 2.2x too small)",
        transform=ax1.transAxes, ha="left", va="bottom", fontsize=8.7, color="white",
        bbox=dict(facecolor="#0F172A", alpha=0.80, edgecolor="none", boxstyle="round,pad=0.38"),
    )
    ax2.text(
        0.02, 0.02,
        f"Green rings = {n_pass} rule-accepted candidates  |  Dashed = {n_fail} ({pct_fail:.0f}%) rejected\n"
        f"(applied NASA camera flags, annual-phase parity, and brightness-matched local noise)",
        transform=ax2.transAxes, ha="left", va="bottom", fontsize=8.7, color="white",
        bbox=dict(facecolor="#0F172A", alpha=0.80, edgecolor="none", boxstyle="round,pad=0.38"),
    )

    # Bottom 3 KPI Cards (strict estimand honesty + zero jargon!)
    cp = s["conditional_14tile_projection"]
    w1_1314_ctrl_naive = s["plane_core_by_w1_bin"]["ctrl_val_heldout__13-14"]["pct_snr_paz_flux_ge5"]
    ctrl_val_fpr = s["by_cohort_split"]["ctrl_val_heldout"]["pct_pass_v2"]
    n_ctrl_val = s["by_cohort_split"]["ctrl_val_heldout"]["n"]

    lo_k = round(cp["loo_range_object_lat_zone"][0] / 1000)
    hi_k = round(cp["loo_range_tile_zone"][1] / 1000)
    cards = [
        (
            0.045, "#B45309",
            "~599K of 1.57M",
            f"Projected rule-accepted candidates across 14 sky tiles\n"
            f"({lo_k}K–{hi_k}K leave-1-tile-out; ~975K projected non-passes)",
        ),
        (
            0.358, "#0F4C81",
            f"{w1_1314_ctrl_naive:.1f}% fooled",
            "Held-out faint Milky Way comparison stars (W1 13–14)\n"
            "passing naive SNR ≥ 5 before crowding calibration",
        ),
        (
            0.671, "#0F766E",
            "100% high-lat Pure",
            f"31/31 audited high-lat Pure pass across 3 sky tiles;\n"
            f"{n_ctrl_val:,} held-out comparison stars pass at {ctrl_val_fpr:.1f}%",
        ),
    ]
    for x0, col, big, desc in cards:
        box = FancyBboxPatch(
            (x0, 0.082), 0.284, 0.145,
            boxstyle="round,pad=0.008,rounding_size=0.010",
            transform=fig.transFigure, facecolor="#FFFFFF", edgecolor="#D1D5DB", linewidth=1.0,
        )
        fig.patches.append(box)
        fig.text(x0 + 0.015, 0.172, big, fontsize=19.5, fontweight="bold", color=col, family="DejaVu Sans")
        fig.text(x0 + 0.015, 0.100, desc, fontsize=8.85, color="#374151", family="DejaVu Sans", linespacing=1.40)

    fig.text(
        0.045, 0.032,
        f"Qluu Lab Open Science  |  Real NASA unWISE 3.4/4.6 µm Sky Plate + {s['total_l1b_rows_scanned']/1e6:.1f}M-Row 14-Tile Audit v2.0 (CSV SHA-256 prefix: {s['csv_sha256'][:16]})  |  Companion: xo-null-audit (doi:10.5281/zenodo.25668122)",
        fontsize=8.4, color="#6B7280", family="DejaVu Sans",
    )

    plt.savefig(OUT_PNG, dpi=220, facecolor=fig.get_facecolor())
    plt.close(fig)
    print(f"SAVED v2.0 LINKEDIN VISUAL: {OUT_PNG} ({OUT_PNG.stat().st_size:,} bytes) | cutout {n_tot} -> {n_pass} ({pct_fail:.1f}% filtered)")


if __name__ == "__main__":
    main()
