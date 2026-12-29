#!/usr/bin/env python3
"""
Generate Publication-Grade 4-Panel Hero Figure (v2.0) for VarWISE / NEOWISE-R Audit
===================================================================================
Portable script reading strictly from live v2.0 NASA audit outputs:
  - data/varwise_l1b_audit_objects_v2.csv
  - data/varwise_l1b_audit_summary_v2.json
  - data/varwise_injection_recovery_v2.json
Produces 300-DPI figure:
  - varwise_null_audit_hero_figure.png
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
CSV_PATH = ROOT / "data" / "varwise_l1b_audit_objects_v2.csv"
JSON_PATH = ROOT / "data" / "varwise_l1b_audit_summary_v2.json"
INJ_PATH = ROOT / "data" / "varwise_injection_recovery_v2.json"
OUT_PNG = ROOT / "varwise_null_audit_hero_figure.png"


def main() -> None:
    df = pd.read_csv(CSV_PATH)
    s = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    inj = json.loads(INJ_PATH.read_text(encoding="utf-8"))

    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 9.2,
        "axes.titlesize": 10.2,
        "axes.titleweight": "bold",
        "axes.labelsize": 9.0,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
    })

    fig, axes = plt.subplots(2, 2, figsize=(13.0, 9.0), dpi=300)
    fig.subplots_adjust(hspace=0.38, wspace=0.25, top=0.90, bottom=0.085, left=0.075, right=0.975)

    c_pure = "#0F4C81"   # Deep Cobalt Navy
    c_ext = "#D97706"    # Warm Amber
    c_ctrl = "#64748B"   # Cool Slate
    c_teal = "#0F766E"   # Pine Teal

    # ── PANEL A: Plane Core (|b| < 3 deg) Rule Acceptance by W1 Magnitude Bin ──
    ax = axes[0, 0]
    bins = ["08-11", "11-12", "12-13", "13-14", "14-16"]
    x = np.arange(len(bins))
    w = 0.26
    for i, (ckey, clab, col) in enumerate([
        ("varwise_pure", "VarWISE Pure", c_pure),
        ("varwise_ext_only", "VarWISE Ext-Only", c_ext),
        ("ctrl_val_heldout", "Held-Out Controls (ctrl_val)", c_ctrl),
    ]):
        vals = [s["plane_core_by_w1_bin"].get(f"{ckey}__{b}", {}).get("pct_pass_v2", 0.0) for b in bins]
        bars = ax.bar(x + (i - 1) * w, vals, width=w, label=clab, color=col, alpha=0.93, edgecolor="white", linewidth=0.5)
        for b_bar, v in zip(bars, vals):
            if v >= 0.2:
                lbl = f"{v:.1f}%" if v < 10.0 else f"{v:.0f}%"
                ax.text(b_bar.get_x() + b_bar.get_width() / 2, v + 1.3, lbl, ha="center", va="bottom", fontsize=6.8, color="#1F2937")
    ax.set_xticks(x)
    ax.set_xticklabels([f"W1 {b}" for b in bins], fontsize=8.4)
    ax.set_ylabel("v2.0 Rule Acceptance (%)")
    ax.set_title("A. Plane Core (|b|<3°) Acceptance by W1 Magnitude Bin")
    ax.set_ylim(0, 112)
    ax.grid(axis="y", linestyle=":", alpha=0.45)
    ax.legend(frameon=False, fontsize=7.6, loc="upper left")
    pv = s["paz_snr_validation"]
    ax.text(
        0.98, 0.96,
        f"Paz Flux-SNR check (n={pv['n_compared']:,}):\nratio={pv['median_ratio_our_to_cat']:.5f}, r={pv['pearson_r']:.3f}",
        transform=ax.transAxes, ha="right", va="top", fontsize=7.2, color="#1E293B",
        bbox=dict(facecolor="#F8FAFC", edgecolor="#CBD5E1", boxstyle="round,pad=0.3"),
    )

    # ── PANEL B: 4-Zone Acceptance & 14-Tile Crowding Dispersion ──
    ax = axes[0, 1]
    zones = [
        ("high_ge35", "High-Lat\n(|b|≥35°, 3 tiles)"),
        ("mid_10_35", "Mid-Lat\n(10–35°, 3 tiles)"),
        ("plane_edge_3_10", "Plane Edge\n(3–10°, 3 tiles)"),
        ("plane_core_lt3", "Plane Core\n(|b|<3°, 5 tiles)"),
    ]
    xz = np.arange(len(zones))
    for i, (ckey, clab, col) in enumerate([
        ("varwise_pure", "VarWISE Pure", c_pure),
        ("varwise_ext_only", "VarWISE Ext-Only", c_ext),
        ("ctrl_val_heldout", "Held-Out Controls", c_ctrl),
    ]):
        vals = [
            100.0 * s["by_zone_and_cohort"][f"{z}__{ckey}"]["n_pass_v2"] / max(1, s["by_zone_and_cohort"][f"{z}__{ckey}"]["n"])
            for z, _ in zones
        ]
        bars = ax.bar(xz + (i - 1) * w, vals, width=w, label=clab, color=col, alpha=0.90, edgecolor="white", linewidth=0.5)
        for zi_b, (b_bar, v) in enumerate(zip(bars, vals)):
            if ckey == "varwise_ext_only" and v > 40:
                ax.text(b_bar.get_x() + b_bar.get_width() / 2, v - 22.0, f"{v:.1f}%", ha="center", va="top", fontsize=6.9, fontweight="bold", color="white")
            elif ckey == "varwise_ext_only":
                ax.text(b_bar.get_x() + b_bar.get_width() / 2 - 0.03, v * 0.48, f"{v:.1f}%", ha="center", va="center", fontsize=6.8, fontweight="bold", color="white")
            else:
                ax.text(b_bar.get_x() + b_bar.get_width() / 2, v + 1.6, f"{v:.1f}%", ha="center", va="bottom", fontsize=6.9, fontweight="bold", color="#111827")
    # Overlay individual tile Ext-Only pass rates slightly right-offset inside the amber bar so zero labels collide
    for zi, (z, _) in enumerate(zones):
        t_vals = [
            s["by_tile_and_cohort"][f"{t['tile']}__varwise_ext_only"]["pct_pass_v2"]
            for t in s["tiles"] if t["zone"] == z
        ]
        ax.scatter(
            np.full(len(t_vals), zi + 0.06), t_vals,
            marker="D", s=24, facecolors="white", edgecolors="#9A3412", linewidths=1.1, zorder=5,
            label="Individual tile Ext-Only" if zi == 0 else None,
        )
    ax.set_xticks(xz)
    ax.set_xticklabels([lbl for _, lbl in zones], fontsize=8.1)
    ax.set_ylabel("v2.0 Rule Acceptance (%)")
    ax.set_title("B. Stratified Acceptance Across 4 Latitude Zones (14 Tiles)")
    ax.set_ylim(0, 122)
    ax.grid(axis="y", linestyle=":", alpha=0.45)
    ax.legend(frameon=False, fontsize=7.3, loc="upper right", ncol=2)

    # ── PANEL C: Positive Controls (725 SIMBAD Pure) & Synthetic Injection Curves ──
    ax = axes[1, 0]
    pos_classes = ["agn", "sn", "cv", "rr", "lpv", "cep", "ea", "ew", "yso"]
    pc_map = s["positive_controls_simbad_pure"]["by_vartype"]
    pc_vals = [pc_map[c]["pct_pass_v2"] for c in pos_classes]
    pc_ns = [pc_map[c]["n"] for c in pos_classes]
    xc = np.arange(len(pos_classes))
    bars = ax.bar(xc, pc_vals, width=0.58, color=c_teal, alpha=0.90, edgecolor="white")
    for b_bar, v, n_c in zip(bars, pc_vals, pc_ns):
        y_off = 3.2 if abs(v - 85.5) < 4.0 else 1.8
        ax.text(b_bar.get_x() + b_bar.get_width() / 2, v + y_off, f"{v:.0f}%\n(n={n_c})", ha="center", va="bottom", fontsize=6.7, color="#111827")
    ax.axhline(s["positive_controls_simbad_pure"]["all"]["pct_pass_v2"], color="#0F4C81", linestyle="--", linewidth=1.1,
               label=f"All SIMBAD Pure (n={s['positive_controls_simbad_pure']['all']['n']}): {s['positive_controls_simbad_pure']['all']['pct_pass_v2']:.1f}%")
    ax.set_xticks(xc)
    ax.set_xticklabels([c.upper() for c in pos_classes], fontsize=8.3)
    ax.set_ylabel("v2.0 Positive-Control Recall (%)")
    ax.set_title("C. SIMBAD-Classified Pure Source Recall (All 9 Classes)")
    ax.set_ylim(0, 122)
    ax.grid(axis="y", linestyle=":", alpha=0.45)
    ax.legend(frameon=False, fontsize=7.6, loc="upper right")
    # Small inset box summarizing synthetic 0.40-mag injection recovery in Cygnus Plane Core
    inj_ew = inj["gal_q1_cygnus__EW_0.35d_sin__0.40mag"]["recall_composite_pct"]
    inj_rr = inj["gal_q1_cygnus__RR_0.55d_sin__0.40mag"]["recall_composite_pct"]
    inj_lpv = inj["gal_q1_cygnus__LPV_300d_sin__0.40mag"]["recall_composite_pct"]
    inj_ea = inj["gal_q1_cygnus__EA_2.1d_ecl10__0.40mag"]["recall_composite_pct"]
    ax.text(
        0.02, 0.04,
        f"Cygnus 0.40-mag synthetic injection (n=60 ctrl_val):\n"
        f"LPV(300d): {inj_lpv:.0f}% | EW(0.35d): {inj_ew:.0f}% | RR(0.55d): {inj_rr:.0f}% | Narrow EA(10%): {inj_ea:.0f}%",
        transform=ax.transAxes, ha="left", va="bottom", fontsize=6.9, color="#1E293B",
        bbox=dict(facecolor="white", alpha=0.92, edgecolor="#CBD5E1", boxstyle="round,pad=0.3"),
    )

    # ── PANEL D: Cohort Comparison (Naive Flux-SNR>=5 vs v2.0 Empirical Null vs Dual-Band W1-W2) ──
    ax = axes[1, 1]
    groups = [
        ("varwise_pure", f"VarWISE Pure\n(n={s['by_cohort_split']['varwise_pure']['n']:,})"),
        ("varwise_ext_only", f"VarWISE Ext-Only\n(n={s['by_cohort_split']['varwise_ext_only']['n']:,})"),
        ("ctrl_val_heldout", f"Held-Out Controls\n(n={s['by_cohort_split']['ctrl_val_heldout']['n']:,})"),
    ]
    xg = np.arange(len(groups))
    w2 = 0.25
    v_naive = [s["by_cohort_split"][k]["pct_snr_paz_flux_ge5"] for k, _ in groups]
    v_pass = [s["by_cohort_split"][k]["pct_pass_v2"] for k, _ in groups]
    v_db = [s["by_cohort_split"][k]["pct_dual_band_coh_of_tested"] for k, _ in groups]

    b1 = ax.bar(xg - w2, v_naive, width=w2, label="Naive Paz Flux-SNR ≥ 5", color="#94A3B8", edgecolor="white")
    b2 = ax.bar(xg, v_pass, width=w2, label="v2.0 Hygiene + Parity + Emp. Null", color=c_teal, edgecolor="white")
    b3 = ax.bar(xg + w2, v_db, width=w2, label="Paired W1–W2 Coherent (of tested)", color=c_pure, edgecolor="white")
    for bars_g in (b1, b2, b3):
        for b_bar in bars_g:
            v = b_bar.get_height()
            ax.text(b_bar.get_x() + b_bar.get_width() / 2, v + 1.5, f"{v:.1f}%", ha="center", va="bottom", fontsize=7.3, fontweight="bold", color="#111827")
    ax.set_xticks(xg)
    ax.set_xticklabels([gl for _, gl in groups], fontsize=8.4)
    ax.set_ylabel("Audited Fraction (%)")
    ax.set_title("D. Overall Survival & Dual-Band Physical Coherence (14 Tiles)")
    ax.set_ylim(0, 128)
    ax.grid(axis="y", linestyle=":", alpha=0.45)
    ax.legend(frameon=True, facecolor="white", framealpha=0.94, edgecolor="#E5E7EB", fontsize=7.4, loc="upper right")

    n_rows = s["total_l1b_rows_scanned"]
    n_obj = s["total_objects_audited"]
    cp = s["conditional_14tile_projection"]
    lo_loo = min(cp["loo_range_object_lat_zone"][0], cp["loo_range_tile_zone"][0])
    hi_loo = max(cp["loo_range_object_lat_zone"][1], cp["loo_range_tile_zone"][1])
    fig.suptitle(
        f"Live NASA NEOWISE-R / VarWISE Audit v2.0 ({n_rows/1e6:.1f}M L1b Detections, {n_obj:,} Light Curves, 14 Tiles / {s['nominal_area_deg2']:.1f} deg² nom.)\n"
        f"Conditional 4-Zone Rule-Acceptance Projection: {cp['point_accepted_tile_zone']:,} / 1,573,362 ({cp['pct_of_1573362']:.1f}%; combined LOO: {lo_loo:,}–{hi_loo:,}; hybrid SE ±{cp['hybrid_se_with_cov_and_jeffreys_floor']:,})",
        fontsize=10.3, fontweight="bold", y=0.975, color="#0F172A",
    )
    plt.savefig(OUT_PNG, dpi=300)
    plt.close(fig)
    print(f"SAVED v2.0 HERO FIGURE: {OUT_PNG} ({OUT_PNG.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
