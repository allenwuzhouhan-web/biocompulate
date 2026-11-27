#!/usr/bin/env python3
"""
Generate classic academic journal figures (Fig1–Fig4) for PLOS ONE submission.

Design style: understated PNAS / Physical Review / JACS / Science scientific plots
(4-sided thin black frame, inward ticks, zero gridlines, frameless legends, compact
journal dimensions, monochrome + uploaded mint green #89E485 only).

All plotted values are read directly from:
  - biocompulate/runs/paper-draft-v1/benchmark_run.json
  - biocompulate/runs/paper-draft-v1/task1_sqrt4_metrics.csv
  - biocompulate/runs/paper-draft-v1/task2_hampath_metrics.csv
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, LogLocator, NullFormatter
import numpy as np
from PIL import Image

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "runs" / "paper-draft-v1"
OUT_DIR = REPO_ROOT / "figures"

JSON_PATH = DATA_DIR / "benchmark_run.json"
TASK1_CSV = DATA_DIR / "task1_sqrt4_metrics.csv"
TASK2_CSV = DATA_DIR / "task2_hampath_metrics.csv"

# ---------------------------------------------------------------------------
# Palette: Monochrome + Exact Uploaded Mint Green (#89E485) & Darker Same Hue
# ---------------------------------------------------------------------------
GREEN_MINT = "#89E485"   # Exact user swatch
GREEN_MID  = "#2E8B2A"   # Same-hue print-legible green for curves/bars
GREEN_DARK = "#1B5E18"   # Deep green for primary DNA curves/outlines

BLACK      = "#000000"
DARK_GRAY  = "#4D4D4D"
MID_GRAY   = "#888888"
LIGHT_GRAY = "#CCCCCC"
RULE_GRAY  = "#AAAAAA"
WHITE      = "#FFFFFF"

# Exact physical / model constants (matching biocompulate/core/thermodynamics.py)
R_CAL = 1.9872           # cal / (mol * K)
K_MAX_M_S = 3.0e6        # M^-1 s^-1 (Zhang & Winfree 2009 / Model 2)
DG_HALF_KCAL = -7.5      # kcal / mol (Model 2 midpoint)
LUNAR_MASS_G = 7.35e25   # g
BENCH_MASS_G = 1.0       # g


# ---------------------------------------------------------------------------
# Classic Academic Journal Style
# ---------------------------------------------------------------------------
def configure_style() -> None:
    mpl.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
        "mathtext.fontset": "custom",
        "mathtext.rm": "Arial",
        "mathtext.it": "Arial:italic",
        "mathtext.bf": "Arial:bold",
        "axes.edgecolor": BLACK,
        "axes.linewidth": 0.7,
        "axes.labelcolor": BLACK,
        "axes.labelsize": 7.8,
        "axes.titlesize": 7.8,
        "xtick.color": BLACK,
        "ytick.color": BLACK,
        "xtick.labelsize": 6.9,
        "ytick.labelsize": 6.9,
        "xtick.major.width": 0.6,
        "ytick.major.width": 0.6,
        "xtick.minor.width": 0.45,
        "ytick.minor.width": 0.45,
        "xtick.major.size": 3.2,
        "ytick.major.size": 3.2,
        "xtick.minor.size": 1.8,
        "ytick.minor.size": 1.8,
        "xtick.direction": "in",
        "ytick.direction": "in",
        "xtick.top": True,
        "ytick.right": True,
        "legend.fontsize": 6.4,
        "legend.frameon": False,
        "legend.borderpad": 0.15,
        "legend.labelspacing": 0.24,
        "legend.handlelength": 1.7,
        "legend.handletextpad": 0.4,
        "figure.facecolor": WHITE,
        "axes.facecolor": WHITE,
        "savefig.facecolor": WHITE,
        "savefig.dpi": 300,
    })


def style_journal_axes(
    ax: plt.Axes,
    ylog: bool = True,
    categorical_x: bool = False,
    y_numticks: int = 7,
) -> None:
    """Apply classic 4-sided box frame, inward ticks, zero gridlines."""
    for spine in ax.spines.values():
        spine.set_visible(True)
        spine.set_color(BLACK)
        spine.set_linewidth(0.7)

    ax.grid(False)
    ax.tick_params(
        axis="y", which="both", direction="in", left=True, right=True, pad=2.5
    )
    if categorical_x:
        ax.tick_params(
            axis="x", which="major", direction="out", bottom=True, top=False,
            length=2.8, pad=2.5
        )
        ax.tick_params(axis="x", which="minor", bottom=False, top=False)
    else:
        ax.tick_params(
            axis="x", which="both", direction="in", bottom=True, top=True, pad=2.8
        )

    if ylog:
        ax.set_yscale("log")
        ax.yaxis.set_major_locator(LogLocator(base=10.0, numticks=y_numticks))
        ax.yaxis.set_minor_locator(
            LogLocator(base=10.0, subs=np.arange(2, 10) * 0.1, numticks=15)
        )
        ax.yaxis.set_minor_formatter(NullFormatter())


def add_panel_letter(ax: plt.Axes, letter: str) -> None:
    ax.text(
        0.0, 1.035, letter,
        transform=ax.transAxes,
        fontsize=9.2,
        fontweight="bold",
        color=BLACK,
        va="bottom",
        ha="left",
    )


def save_plos_figure(fig: plt.Figure, stem: str, dpi: int = 300) -> dict:
    """Save exact 300 DPI PNG preview and RGB LZW-compressed TIFF."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    png_path = OUT_DIR / f"{stem}.png"
    tif_path = OUT_DIR / f"{stem}.tif"

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, facecolor=WHITE)
    buf.seek(0)
    png_bytes = buf.getvalue()
    png_path.write_bytes(png_bytes)

    with Image.open(io.BytesIO(png_bytes)) as im:
        rgb = im.convert("RGB")
        rgb.save(
            tif_path,
            format="TIFF",
            compression="tiff_lzw",
            dpi=(dpi, dpi),
        )

    with Image.open(tif_path) as check:
        w_px, h_px = check.size
        dpi_val = check.info.get("dpi", (dpi, dpi))
        mode = check.mode
        comp = check.info.get("compression", "")
    size_mb = tif_path.stat().st_size / (1024 * 1024)
    return {
        "stem": stem,
        "tif_path": str(tif_path),
        "png_path": str(png_path),
        "px": (w_px, h_px),
        "inches": (w_px / dpi_val[0], h_px / dpi_val[1]),
        "dpi": dpi_val,
        "mode": mode,
        "compression": comp,
        "size_mb": size_mb,
    }


# ---------------------------------------------------------------------------
# Data Loading Helpers
# ---------------------------------------------------------------------------
def load_all_data() -> tuple[dict, list[dict], list[dict]]:
    with JSON_PATH.open("r", encoding="utf-8") as f:
        bench = json.load(f)
    with TASK1_CSV.open("r", encoding="utf-8", newline="") as f:
        t1_rows = list(csv.DictReader(f))
    with TASK2_CSV.open("r", encoding="utf-8", newline="") as f:
        t2_rows = list(csv.DictReader(f))
    return bench, t1_rows, t2_rows


def get_t1_row(t1_rows: list[dict], threshold: str, level: str, substrate: str) -> dict:
    for r in t1_rows:
        if r["threshold"] == threshold and r["level"] == level and r["substrate"] == substrate:
            return r
    raise KeyError(f"Missing Task 1 row: {threshold}, {level}, {substrate}")


def get_t2_series(
    t2_rows: list[dict], threshold: str, level: str, solver: str
) -> list[dict]:
    sub = [
        r for r in t2_rows
        if r["threshold"] == threshold and r["level"] == level and r["solver"] == solver
    ]
    return sorted(sub, key=lambda r: int(r["n_nodes"]))


def model2_kf(dg_kcal_mol: np.ndarray | float, temp_c: float) -> np.ndarray | float:
    """Exact Model 2 sigmoidal toehold strand-displacement rate (M^-1 s^-1)."""
    rt_kcal = (R_CAL * (temp_c + 273.15)) / 1000.0
    exponent = np.clip((dg_kcal_mol - DG_HALF_KCAL) / rt_kcal, -40.0, 40.0)
    return K_MAX_M_S / (1.0 + np.exp(exponent))


def plot_bf_split(
    ax: plt.Axes,
    rows: list[dict],
    y_key: str,
    color: str = BLACK,
    lw: float = 1.05,
    ms: float = 2.8,
    zorder: int = 4,
) -> None:
    """Plot Silicon BF: solid + filled squares (n <= 10), dashed + open squares (n >= 11)."""
    ns_m, ys_m, ns_p, ys_p = [], [], [], []
    for r in rows:
        n = int(r["n_nodes"])
        y = float(r[y_key])
        if r["completed"] == "True":
            ns_m.append(n)
            ys_m.append(y)
        else:
            ns_p.append(n)
            ys_p.append(y)

    ax.plot(
        ns_m, ys_m,
        color=color, linestyle="-", linewidth=lw,
        marker="s", markersize=ms, markerfacecolor=color, markeredgecolor=color,
        markeredgewidth=0.55, zorder=zorder,
    )
    if ns_m and ns_p:
        ax.plot(
            [ns_m[-1]] + ns_p, [ys_m[-1]] + ys_p,
            color=color, linestyle="--", linewidth=lw,
            zorder=zorder,
        )
        ax.plot(
            ns_p, ys_p,
            color="none", linestyle="none",
            marker="s", markersize=ms,
            markerfacecolor=WHITE, markeredgecolor=color, markeredgewidth=0.65,
            zorder=zorder + 1,
        )


# ---------------------------------------------------------------------------
# FIGURE 1 (5.6 x 2.35 in): Box One Energy/op + Model 2 Strand-Displacement Rate
# ---------------------------------------------------------------------------
def make_fig1(bench: dict, t1_rows: list[dict]) -> dict:
    fig = plt.figure(figsize=(5.6, 2.35))
    gs = fig.add_gridspec(
        1, 2,
        left=0.115, right=0.975, top=0.895, bottom=0.195,
        wspace=0.33,
    )

    # ---- Panel A: Box One single-step energy per operation (J/op) ----
    axA = fig.add_subplot(gs[0, 0])
    style_journal_axes(axA, ylog=True, categorical_x=True, y_numticks=8)
    add_panel_letter(axA, "A")

    landauer_j = float(bench["constants"]["landauer_j_per_bit_300k"])
    thresholds = ["T1", "T2", "T3"]
    dna_eop = [float(get_t1_row(t1_rows, t, "L1", "bio_dna")["energy_per_op_j"]) for t in thresholds]
    si_eop  = [float(get_t1_row(t1_rows, t, "L1", "silicon_cmos")["energy_per_op_j"]) for t in thresholds]

    x = np.arange(len(thresholds))
    w = 0.28

    # Bars rise from the thermodynamic Landauer floor (2.87e-21 J), leaving the
    # sub-Landauer region clean and unobscured for the plain dashed reference label.
    axA.bar(
        x - w / 2 - 0.015,
        [v - landauer_j for v in dna_eop],
        width=w,
        bottom=landauer_j,
        color=GREEN_MINT,
        edgecolor=BLACK,
        linewidth=0.7,
        label="DNA",
        zorder=3,
    )
    axA.bar(
        x + w / 2 + 0.015,
        [v - landauer_j for v in si_eop],
        width=w,
        bottom=landauer_j,
        color=DARK_GRAY,
        edgecolor=BLACK,
        linewidth=0.7,
        label="Silicon",
        zorder=3,
    )

    axA.axhline(landauer_j, color=BLACK, linestyle="--", linewidth=0.7, zorder=4)
    axA.text(
        1.0, landauer_j * 0.56,
        "Landauer limit",
        ha="center", va="top", fontsize=6.6, color=BLACK,
    )

    axA.set_xlim(-0.55, 2.55)
    axA.set_ylim(5e-22, 2e-15)
    axA.set_xticks(x)
    axA.set_xticklabels(thresholds)
    axA.set_xlabel("Operating tier", labelpad=2.5)
    axA.set_ylabel("Box One energy / op (J)", labelpad=2.5)
    axA.legend(loc="upper left", bbox_to_anchor=(0.02, 0.98), handlelength=1.2)

    # ---- Panel B: Model 2 strand-displacement rate vs -dG°_toehold ----
    axB = fig.add_subplot(gs[0, 1])
    style_journal_axes(axB, ylog=True, categorical_x=False, y_numticks=6)
    add_panel_letter(axB, "B")

    temp_c = float(bench["constants"]["dna_temp_c"])
    neg_dg_grid = np.linspace(3.0, 10.0, 280)
    kf_grid = model2_kf(-neg_dg_grid, temp_c)

    axB.plot(neg_dg_grid, kf_grid, color=BLACK, linestyle="-", linewidth=1.0, zorder=3)
    axB.axhline(K_MAX_M_S, color=DARK_GRAY, linestyle="--", linewidth=0.65, zorder=2)
    axB.text(
        3.25, K_MAX_M_S * 1.32,
        r"$k_{\max} = 3\times 10^{6}$ M$^{-1}$ s$^{-1}$",
        ha="left", va="bottom", fontsize=6.3, color=DARK_GRAY,
    )

    # Plot actual T1, T2, T3 operating points from benchmark_run.json
    pts = []
    for th in thresholds:
        dg = float(bench["task1_sqrt4"]["by_threshold"][th]["bio_toehold_dg_kcal_mol"])
        kf_val = float(model2_kf(dg, temp_c))
        pts.append((th, -dg, kf_val))

    axB.scatter(
        [p[1] for p in pts],
        [p[2] for p in pts],
        s=20,
        facecolor=GREEN_MINT,
        edgecolor=BLACK,
        linewidths=0.8,
        zorder=5,
    )

    # Clean plain labels right next to each operating point (Zhang & Winfree style)
    offsets_b = {
        "T1": (0.28, 0.72, "left", "top"),
        "T2": (-0.24, 1.35, "right", "bottom"),
        "T3": (0.26, 0.72, "left", "top"),
    }
    for th, neg_dg, kf_val in pts:
        dx, ymul, ha, va = offsets_b[th]
        axB.text(
            neg_dg + dx, kf_val * ymul,
            th,
            ha=ha, va=va, fontsize=6.8, color=BLACK,
        )

    axB.set_xlim(3.0, 10.0)
    axB.set_ylim(6e2, 1.6e7)
    axB.set_xticks([3, 4, 5, 6, 7, 8, 9, 10])
    axB.set_xlabel(r"$-\Delta G^{\circ}_{\mathrm{toehold}}$ (kcal mol$^{-1}$)", labelpad=2.5)
    axB.set_ylabel(r"$k_{f}$ (M$^{-1}$ s$^{-1}$)", labelpad=2.5)

    meta = save_plos_figure(fig, "Fig1")
    plt.close(fig)
    return meta


# ---------------------------------------------------------------------------
# FIGURE 2 (6.4 x 2.30 in): Task 1 — 4-Bit Floor Square Root
# ---------------------------------------------------------------------------
def make_fig2(bench: dict, t1_rows: list[dict]) -> dict:
    fig = plt.figure(figsize=(6.4, 2.30))
    gs = fig.add_gridspec(
        1, 3,
        width_ratios=[1.06, 1.0, 1.0],
        left=0.088, right=0.985, top=0.895, bottom=0.20,
        wspace=0.35,
    )

    # ---- Panel A: Per-input DNA completion time across x = 0..15 ----
    axA = fig.add_subplot(gs[0, 0])
    style_journal_axes(axA, ylog=True, categorical_x=False, y_numticks=6)
    add_panel_letter(axA, "A")

    tr_t1 = bench["task1_sqrt4"]["by_threshold"]["T1"]["input_traces"]
    tr_t2 = bench["task1_sqrt4"]["by_threshold"]["T2"]["input_traces"]
    tr_t3 = bench["task1_sqrt4"]["by_threshold"]["T3"]["input_traces"]

    xs = [int(tr["x"]) for tr in tr_t2]
    t2_s = [float(tr["bio_completion_s"]) for tr in tr_t2]
    t3_s = [float(tr["bio_completion_s"]) for tr in tr_t3]
    timeout_s = float(tr_t1[0]["bio_completion_s"])

    si_t3_ns = float(get_t1_row(t1_rows, "T3", "L1", "silicon_cmos")["time_to_solution_s"]) * 1e9
    si_t1_ns = float(get_t1_row(t1_rows, "T1", "L1", "silicon_cmos")["time_to_solution_s"]) * 1e9

    axA.plot(
        xs, t2_s,
        color=GREEN_MID, linestyle="-", linewidth=1.0,
        marker="o", markersize=3.2, markerfacecolor=GREEN_MINT,
        markeredgecolor=GREEN_DARK, markeredgewidth=0.6,
        label="DNA T2", zorder=4,
    )
    axA.plot(
        xs, t3_s,
        color=GREEN_DARK, linestyle="-", linewidth=1.0,
        marker="s", markersize=2.9, markerfacecolor=GREEN_DARK,
        markeredgecolor=GREEN_DARK, markeredgewidth=0.5,
        label="DNA T3", zorder=4,
    )

    axA.axhline(timeout_s, color=BLACK, linestyle="--", linewidth=0.7, zorder=3)
    axA.text(
        0.3, timeout_s * 1.32,
        "10 h timeout (T1)",
        ha="left", va="bottom", fontsize=6.4, color=BLACK,
    )
    axA.text(
        0.3, 1.25e1,
        f"Si: {si_t3_ns:.2f}–{si_t1_ns:.1f} ns",
        ha="left", va="bottom", fontsize=6.4, color=DARK_GRAY,
    )

    axA.set_xlim(-0.7, 15.7)
    axA.set_ylim(7.0, 2.2e5)
    axA.set_xticks([0, 5, 10, 15])
    axA.set_xticks(range(16), minor=True)
    axA.set_xlabel("Input $x$", labelpad=2.5)
    axA.set_ylabel("Completion time (s)", labelpad=2.5)
    axA.legend(loc="center right", bbox_to_anchor=(0.98, 0.69), handlelength=1.4)

    # Bar configuration for Panels B and C
    series_cfg = [
        ("bio_dna",      "T2", "DNA T2", GREEN_MINT),
        ("bio_dna",      "T3", "DNA T3", GREEN_MID),
        ("silicon_cmos", "T1", "Si T1",  LIGHT_GRAY),
        ("silicon_cmos", "T2", "Si T2",  MID_GRAY),
        ("silicon_cmos", "T3", "Si T3",  BLACK),
    ]
    levels_csv = ["L1", "L2", "L3"]
    box_labels = ["Box One", "Box Two", "Box Three"]
    gx = np.arange(len(levels_csv))
    bw = 0.145
    offsets = (np.arange(len(series_cfg)) - (len(series_cfg) - 1) / 2.0) * (bw + 0.008)

    # ---- Panel B: Task 1 Total Energy (J) ----
    axB = fig.add_subplot(gs[0, 1])
    style_journal_axes(axB, ylog=True, categorical_x=True, y_numticks=7)
    add_panel_letter(axB, "B")

    base_e = 1e-16
    for idx, (sub, th, lbl, fc) in enumerate(series_cfg):
        vals = [float(get_t1_row(t1_rows, th, lv, sub)["energy_to_solution_j"]) for lv in levels_csv]
        axB.bar(
            gx + offsets[idx],
            [v - base_e for v in vals],
            width=bw,
            bottom=base_e,
            color=fc,
            edgecolor=BLACK,
            linewidth=0.55,
            label=lbl,
            zorder=3,
        )

    axB.set_xlim(-0.52, 2.52)
    axB.set_ylim(base_e, 1.5e6)
    axB.yaxis.set_major_locator(FixedLocator([1e-16, 1e-12, 1e-8, 1e-4, 1e0, 1e4]))
    axB.yaxis.set_minor_locator(FixedLocator([10.0**e for e in range(-15, 7) if e % 4 != 0]))
    axB.yaxis.set_minor_formatter(NullFormatter())
    axB.set_xticks(gx)
    axB.set_xticklabels(box_labels, fontsize=6.6)
    axB.set_xlabel("Accounting boundary", labelpad=2.5)
    axB.set_ylabel("Total energy (J)", labelpad=2.0)
    axB.legend(
        loc="upper left",
        bbox_to_anchor=(0.01, 0.99),
        fontsize=6.1,
        handlelength=1.0,
        labelspacing=0.18,
    )

    # ---- Panel C: Task 1 Energy-Delay Product (J·s) ----
    axC = fig.add_subplot(gs[0, 2])
    style_journal_axes(axC, ylog=True, categorical_x=True, y_numticks=8)
    add_panel_letter(axC, "C")

    base_edp = 1e-25
    for idx, (sub, th, lbl, fc) in enumerate(series_cfg):
        vals = [float(get_t1_row(t1_rows, th, lv, sub)["edp_js"]) for lv in levels_csv]
        axC.bar(
            gx + offsets[idx],
            [v - base_edp for v in vals],
            width=bw,
            bottom=base_edp,
            color=fc,
            edgecolor=BLACK,
            linewidth=0.55,
            zorder=3,
        )

    axC.set_xlim(-0.52, 2.52)
    axC.set_ylim(base_edp, 1e11)
    axC.yaxis.set_major_locator(FixedLocator([1e-25, 1e-20, 1e-15, 1e-10, 1e-5, 1e0, 1e5, 1e10]))
    axC.yaxis.set_minor_locator(FixedLocator([10.0**e for e in range(-24, 11) if e % 5 != 0]))
    axC.yaxis.set_minor_formatter(NullFormatter())
    axC.set_xticks(gx)
    axC.set_xticklabels(box_labels, fontsize=6.6)
    axC.set_xlabel("Accounting boundary", labelpad=2.5)
    axC.set_ylabel(r"EDP (J$\cdot$s)", labelpad=2.0)

    meta = save_plos_figure(fig, "Fig2")
    plt.close(fig)
    return meta


# ---------------------------------------------------------------------------
# FIGURE 3 (6.4 x 2.30 in): Task 2 — Hamiltonian Path Search (n = 5..20)
# ---------------------------------------------------------------------------
def add_subtle_divider(ax: plt.Axes) -> None:
    ax.axvline(10.5, color=RULE_GRAY, linestyle=":", linewidth=0.65, zorder=1)
    ax.text(
        10.1, 0.96, "Meas.",
        transform=ax.get_xaxis_transform(),
        ha="right", va="top", fontsize=5.8, color=MID_GRAY,
    )
    ax.text(
        10.9, 0.96, "Proj.",
        transform=ax.get_xaxis_transform(),
        ha="left", va="top", fontsize=5.8, color=MID_GRAY,
    )


def make_fig3(t2_rows: list[dict]) -> dict:
    fig = plt.figure(figsize=(6.4, 2.30))
    gs = fig.add_gridspec(
        1, 3,
        left=0.090, right=0.985, top=0.895, bottom=0.20,
        wspace=0.36,
    )

    dna_t1 = get_t2_series(t2_rows, "T1", "L2", "bio_dna")
    dna_t2 = get_t2_series(t2_rows, "T2", "L2", "bio_dna")
    dna_t3 = get_t2_series(t2_rows, "T3", "L2", "bio_dna")
    dna_t3_b3 = get_t2_series(t2_rows, "T3", "L3", "bio_dna")
    bf_t3  = get_t2_series(t2_rows, "T3", "L2", "silicon_bf")
    dp_t3  = get_t2_series(t2_rows, "T3", "L2", "silicon_dp")
    ns = [int(r["n_nodes"]) for r in dna_t3]

    # ---- Panel A: Runtime (s) vs n ----
    axA = fig.add_subplot(gs[0, 0])
    style_journal_axes(axA, ylog=True, categorical_x=False, y_numticks=7)
    add_panel_letter(axA, "A")
    add_subtle_divider(axA)

    axA.plot(
        ns, [float(r["time_to_solution_s"]) for r in dna_t1],
        color=GREEN_MID, linestyle="--", linewidth=0.95,
        marker="D", markersize=2.3, markerfacecolor=WHITE, markeredgecolor=GREEN_MID,
        markeredgewidth=0.55, label="DNA T1", zorder=4,
    )
    axA.plot(
        ns, [float(r["time_to_solution_s"]) for r in dna_t2],
        color=GREEN_MID, linestyle="-.", linewidth=1.0,
        marker="s", markersize=2.3, markerfacecolor=GREEN_MINT, markeredgecolor=GREEN_MID,
        markeredgewidth=0.55, label="DNA T2", zorder=4,
    )
    axA.plot(
        ns, [float(r["time_to_solution_s"]) for r in dna_t3],
        color=GREEN_DARK, linestyle="-", linewidth=1.15,
        marker="o", markersize=2.5, markerfacecolor=GREEN_MINT, markeredgecolor=GREEN_DARK,
        markeredgewidth=0.6, label="DNA T3", zorder=5,
    )
    plot_bf_split(axA, bf_t3, "time_to_solution_s", color=BLACK, lw=1.05, ms=2.4, zorder=4)
    axA.plot(
        ns, [float(r["time_to_solution_s"]) for r in dp_t3],
        color=DARK_GRAY, linestyle=":", linewidth=1.0,
        marker="^", markersize=2.5, markerfacecolor=WHITE, markeredgecolor=DARK_GRAY,
        markeredgewidth=0.55, label="Si H–K T3", zorder=3,
    )

    # Compact direct tags for DNA curves + minimal frameless legend for Silicon in lower right
    axA.text(5.0, 5.5e8, "DNA T1", fontsize=5.9, color=GREEN_MID, ha="left", va="bottom")
    axA.text(5.0, 2.2e5, "DNA T2", fontsize=5.9, color=GREEN_MID, ha="left", va="bottom")
    axA.text(5.0, 1.3e3, "DNA T3", fontsize=5.9, color=GREEN_DARK, ha="left", va="top")

    leg_a = [
        Line2D([0], [0], color=BLACK, lw=1.05, ls="-", marker="s", ms=2.5,
               mfc=BLACK, mec=BLACK, label="Si BF T3"),
        Line2D([0], [0], color=DARK_GRAY, lw=1.0, ls=":", marker="^", ms=2.6,
               mfc=WHITE, mec=DARK_GRAY, label="Si H–K T3"),
    ]
    axA.legend(handles=leg_a, loc="lower right", bbox_to_anchor=(0.99, 0.16),
               fontsize=6.0, handlelength=1.4, labelspacing=0.2)

    axA.set_xlim(4.4, 20.6)
    axA.set_ylim(1e-6, 1e12)
    axA.yaxis.set_major_locator(FixedLocator([1e-6, 1e-3, 1e0, 1e3, 1e6, 1e9, 1e12]))
    axA.yaxis.set_minor_locator(FixedLocator([10.0**e for e in range(-6, 13) if e % 3 != 0]))
    axA.yaxis.set_minor_formatter(NullFormatter())
    axA.set_xticks([5, 10, 15, 20])
    axA.set_xticks(range(5, 21), minor=True)
    axA.set_xlabel("Vertices $n$", labelpad=2.5)
    axA.set_ylabel("Runtime (s)", labelpad=2.0)

    # ---- Panel B: T3 Energy (J) vs n (Box Two & Box Three) ----
    axB = fig.add_subplot(gs[0, 1])
    style_journal_axes(axB, ylog=True, categorical_x=False, y_numticks=7)
    add_panel_letter(axB, "B")
    add_subtle_divider(axB)

    axB.plot(
        ns, [float(r["energy_to_solution_j"]) for r in dna_t3_b3],
        color=GREEN_MID, linestyle="--", linewidth=1.0,
        marker="o", markersize=2.4, markerfacecolor=WHITE, markeredgecolor=GREEN_MID,
        markeredgewidth=0.6, zorder=4,
    )
    axB.plot(
        ns, [float(r["energy_to_solution_j"]) for r in dna_t3],
        color=GREEN_DARK, linestyle="-", linewidth=1.15,
        marker="o", markersize=2.5, markerfacecolor=GREEN_MINT, markeredgecolor=GREEN_DARK,
        markeredgewidth=0.6, zorder=5,
    )
    plot_bf_split(axB, bf_t3, "energy_to_solution_j", color=BLACK, lw=1.05, ms=2.4, zorder=4)
    axB.plot(
        ns, [float(r["energy_to_solution_j"]) for r in dp_t3],
        color=DARK_GRAY, linestyle=":", linewidth=1.0,
        marker="^", markersize=2.5, markerfacecolor=WHITE, markeredgecolor=DARK_GRAY,
        markeredgewidth=0.55, zorder=3,
    )

    leg_b = [
        Line2D([0], [0], color=GREEN_DARK, lw=1.15, ls="-", marker="o", ms=2.6,
               mfc=GREEN_MINT, mec=GREEN_DARK, label="DNA Box Two"),
        Line2D([0], [0], color=GREEN_MID, lw=1.0, ls="--", marker="o", ms=2.5,
               mfc=WHITE, mec=GREEN_MID, label="DNA Box Three"),
        Line2D([0], [0], color=BLACK, lw=1.05, ls="-", marker="s", ms=2.5,
               mfc=BLACK, mec=BLACK, label="Si BF (Box Two)"),
        Line2D([0], [0], color=DARK_GRAY, lw=1.0, ls=":", marker="^", ms=2.6,
               mfc=WHITE, mec=DARK_GRAY, label="Si H–K (Box Two)"),
    ]
    axB.legend(handles=leg_b, loc="upper left", bbox_to_anchor=(0.01, 0.89),
               fontsize=5.8, handlelength=1.35, labelspacing=0.18,
               frameon=True, edgecolor="none", facecolor=WHITE, framealpha=0.92)

    axB.set_xlim(4.4, 20.6)
    axB.set_ylim(1e-5, 1e13)
    axB.yaxis.set_major_locator(FixedLocator([1e-3, 1e0, 1e3, 1e6, 1e9, 1e12]))
    axB.yaxis.set_minor_locator(FixedLocator([10.0**e for e in range(-5, 14) if e % 3 != 0]))
    axB.yaxis.set_minor_formatter(NullFormatter())
    axB.set_xticks([5, 10, 15, 20])
    axB.set_xticks(range(5, 21), minor=True)
    axB.set_xlabel("Vertices $n$", labelpad=2.5)
    axB.set_ylabel("T3 energy (J)", labelpad=2.0)

    # ---- Panel C: T3 Box Two EDP (J·s) vs n ----
    axC = fig.add_subplot(gs[0, 2])
    style_journal_axes(axC, ylog=True, categorical_x=False, y_numticks=7)
    add_panel_letter(axC, "C")
    add_subtle_divider(axC)

    axC.plot(
        ns, [float(r["edp_js"]) for r in dna_t3],
        color=GREEN_DARK, linestyle="-", linewidth=1.15,
        marker="o", markersize=2.5, markerfacecolor=GREEN_MINT, markeredgecolor=GREEN_DARK,
        markeredgewidth=0.6, zorder=5,
    )
    plot_bf_split(axC, bf_t3, "edp_js", color=BLACK, lw=1.05, ms=2.4, zorder=4)
    axC.plot(
        ns, [float(r["edp_js"]) for r in dp_t3],
        color=DARK_GRAY, linestyle=":", linewidth=1.0,
        marker="^", markersize=2.5, markerfacecolor=WHITE, markeredgecolor=DARK_GRAY,
        markeredgewidth=0.55, zorder=3,
    )

    leg_c = [
        Line2D([0], [0], color=GREEN_DARK, lw=1.15, ls="-", marker="o", ms=2.6,
               mfc=GREEN_MINT, mec=GREEN_DARK, label="DNA T3"),
        Line2D([0], [0], color=BLACK, lw=1.05, ls="-", marker="s", ms=2.5,
               mfc=BLACK, mec=BLACK, label="Si BF T3"),
        Line2D([0], [0], color=DARK_GRAY, lw=1.0, ls=":", marker="^", ms=2.6,
               mfc=WHITE, mec=DARK_GRAY, label="Si H–K T3"),
    ]
    axC.legend(handles=leg_c, loc="upper left", bbox_to_anchor=(0.01, 0.89),
               fontsize=5.9, handlelength=1.4, labelspacing=0.18,
               frameon=True, edgecolor="none", facecolor=WHITE, framealpha=0.92)

    axC.set_xlim(4.4, 20.6)
    axC.set_ylim(1e-11, 1e24)
    axC.yaxis.set_major_locator(FixedLocator([1e-10, 1e-5, 1e0, 1e5, 1e10, 1e15, 1e20]))
    axC.yaxis.set_minor_locator(FixedLocator([10.0**e for e in range(-10, 24) if e % 5 != 0]))
    axC.yaxis.set_minor_formatter(NullFormatter())
    axC.set_xticks([5, 10, 15, 20])
    axC.set_xticks(range(5, 21), minor=True)
    axC.set_xlabel("Vertices $n$", labelpad=2.5)
    axC.set_ylabel(r"T3 Box Two EDP (J$\cdot$s)", labelpad=2.0)

    meta = save_plos_figure(fig, "Fig3")
    plt.close(fig)
    return meta


# ---------------------------------------------------------------------------
# FIGURE 4 (5.6 x 2.35 in): Required ssDNA Mass & Box One Intrinsic Energy
# ---------------------------------------------------------------------------
def make_fig4(t2_rows: list[dict]) -> dict:
    fig = plt.figure(figsize=(5.6, 2.35))
    gs = fig.add_gridspec(
        1, 2,
        left=0.125, right=0.975, top=0.895, bottom=0.195,
        wspace=0.35,
    )

    dna_t1 = get_t2_series(t2_rows, "T1", "L1", "bio_dna")
    dna_t2 = get_t2_series(t2_rows, "T2", "L1", "bio_dna")
    dna_t3 = get_t2_series(t2_rows, "T3", "L1", "bio_dna")
    bf_t3  = get_t2_series(t2_rows, "T3", "L1", "silicon_bf")
    dp_t3  = get_t2_series(t2_rows, "T3", "L1", "silicon_dp")
    ns = [int(r["n_nodes"]) for r in dna_t3]

    # ---- Panel A: Required ssDNA mass (g) vs n ----
    axA = fig.add_subplot(gs[0, 0])
    style_journal_axes(axA, ylog=True, categorical_x=False, y_numticks=7)
    add_panel_letter(axA, "A")

    axA.axhline(BENCH_MASS_G, color=BLACK, linestyle="--", linewidth=0.7, zorder=2)
    axA.text(4.9, BENCH_MASS_G * 6.0, "1 g", ha="left", va="bottom", fontsize=6.5, color=BLACK)

    axA.axhline(LUNAR_MASS_G, color=BLACK, linestyle="--", linewidth=0.7, zorder=2)
    axA.text(
        4.9, LUNAR_MASS_G * 4.0,
        r"Lunar mass ($7.35\times 10^{25}$ g)",
        ha="left", va="bottom", fontsize=6.3, color=BLACK,
    )

    axA.plot(
        ns, [float(r["dna_mass_g"]) for r in dna_t1],
        color=GREEN_MID, linestyle="--", linewidth=1.0,
        marker="D", markersize=2.8, markerfacecolor=WHITE, markeredgecolor=GREEN_MID,
        markeredgewidth=0.65, label="DNA T1", zorder=4,
    )
    axA.plot(
        ns, [float(r["dna_mass_g"]) for r in dna_t2],
        color=GREEN_MID, linestyle="-.", linewidth=1.05,
        marker="s", markersize=2.8, markerfacecolor=GREEN_MINT, markeredgecolor=GREEN_MID,
        markeredgewidth=0.6, label="DNA T2", zorder=4,
    )
    axA.plot(
        ns, [float(r["dna_mass_g"]) for r in dna_t3],
        color=GREEN_DARK, linestyle="-", linewidth=1.2,
        marker="o", markersize=3.1, markerfacecolor=GREEN_MINT, markeredgecolor=GREEN_DARK,
        markeredgewidth=0.65, label="DNA T3", zorder=5,
    )

    axA.set_xlim(4.4, 20.6)
    axA.set_ylim(1e-16, 1e30)
    axA.yaxis.set_major_locator(FixedLocator([1e-12, 1e-6, 1e0, 1e6, 1e12, 1e18, 1e24]))
    axA.yaxis.set_minor_locator(FixedLocator([10.0**e for e in range(-15, 30, 3) if e % 6 != 0]))
    axA.yaxis.set_minor_formatter(NullFormatter())
    axA.set_xticks([5, 10, 15, 20])
    axA.set_xticks(range(5, 21), minor=True)
    axA.set_xlabel("Vertices $n$", labelpad=2.5)
    axA.set_ylabel("Required ssDNA mass (g)", labelpad=2.5)
    axA.legend(loc="upper left", bbox_to_anchor=(0.01, 0.87), fontsize=6.3, handlelength=1.6)

    # ---- Panel B: Box One intrinsic energy (J) vs n ----
    axB = fig.add_subplot(gs[0, 1])
    style_journal_axes(axB, ylog=True, categorical_x=False, y_numticks=7)
    add_panel_letter(axB, "B")
    add_subtle_divider(axB)

    axB.plot(
        ns, [float(r["energy_to_solution_j"]) for r in dna_t1],
        color=GREEN_MID, linestyle="--", linewidth=1.0,
        marker="D", markersize=2.6, markerfacecolor=WHITE, markeredgecolor=GREEN_MID,
        markeredgewidth=0.6, zorder=4,
    )
    axB.plot(
        ns, [float(r["energy_to_solution_j"]) for r in dna_t2],
        color=GREEN_MID, linestyle="-.", linewidth=1.05,
        marker="s", markersize=2.6, markerfacecolor=GREEN_MINT, markeredgecolor=GREEN_MID,
        markeredgewidth=0.55, zorder=4,
    )
    axB.plot(
        ns, [float(r["energy_to_solution_j"]) for r in dna_t3],
        color=GREEN_DARK, linestyle="-", linewidth=1.2,
        marker="o", markersize=2.8, markerfacecolor=GREEN_MINT, markeredgecolor=GREEN_DARK,
        markeredgewidth=0.6, zorder=5,
    )
    plot_bf_split(axB, bf_t3, "energy_to_solution_j", color=BLACK, lw=1.05, ms=2.6, zorder=4)
    axB.plot(
        ns, [float(r["energy_to_solution_j"]) for r in dp_t3],
        color=DARK_GRAY, linestyle=":", linewidth=1.0,
        marker="^", markersize=2.6, markerfacecolor=WHITE, markeredgecolor=DARK_GRAY,
        markeredgewidth=0.55, zorder=3,
    )

    leg_b = [
        Line2D([0], [0], color=GREEN_MID, lw=1.0, ls="--", marker="D", ms=2.6,
               mfc=WHITE, mec=GREEN_MID, label="DNA T1"),
        Line2D([0], [0], color=GREEN_MID, lw=1.05, ls="-.", marker="s", ms=2.6,
               mfc=GREEN_MINT, mec=GREEN_MID, label="DNA T2"),
        Line2D([0], [0], color=GREEN_DARK, lw=1.2, ls="-", marker="o", ms=2.8,
               mfc=GREEN_MINT, mec=GREEN_DARK, label="DNA T3"),
        Line2D([0], [0], color=BLACK, lw=1.05, ls="-", marker="s", ms=2.6,
               mfc=BLACK, mec=BLACK, label="Si BF T3"),
        Line2D([0], [0], color=DARK_GRAY, lw=1.0, ls=":", marker="^", ms=2.6,
               mfc=WHITE, mec=DARK_GRAY, label="Si H–K T3"),
    ]
    axB.legend(handles=leg_b, loc="upper left", bbox_to_anchor=(0.01, 0.90),
               fontsize=6.1, handlelength=1.5, labelspacing=0.18,
               frameon=True, edgecolor="none", facecolor=WHITE, framealpha=0.92)

    axB.set_xlim(4.4, 20.6)
    axB.set_ylim(1e-16, 1e29)
    axB.yaxis.set_major_locator(FixedLocator([1e-12, 1e-6, 1e0, 1e6, 1e12, 1e18, 1e24]))
    axB.yaxis.set_minor_locator(FixedLocator([10.0**e for e in range(-15, 30, 3) if e % 6 != 0]))
    axB.yaxis.set_minor_formatter(NullFormatter())
    axB.set_xticks([5, 10, 15, 20])
    axB.set_xticks(range(5, 21), minor=True)
    axB.set_xlabel("Vertices $n$", labelpad=2.5)
    axB.set_ylabel("Box One energy (J)", labelpad=2.5)

    meta = save_plos_figure(fig, "Fig4")
    plt.close(fig)
    return meta


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    configure_style()
    bench, t1_rows, t2_rows = load_all_data()

    results = [
        make_fig1(bench, t1_rows),
        make_fig2(bench, t1_rows),
        make_fig3(t2_rows),
        make_fig4(t2_rows),
    ]

    print("\n=== PLOS ONE CLASSIC JOURNAL FIGURE VERIFICATION ===")
    for r in results:
        w_in, h_in = r["inches"]
        w_px, h_px = r["px"]
        ok = (2.63 <= w_in <= 7.50) and (h_in <= 8.75) and (r["size_mb"] < 10.0) and (r["mode"] == "RGB")
        print(
            f"{r['stem']}: {'PASS' if ok else 'FAIL'} | {w_px}x{h_px} px "
            f"({w_in:.2f}x{h_in:.2f} in) | DPI={r['dpi']} | {r['mode']} | "
            f"{r['compression']} | {r['size_mb']:.2f} MB | {r['tif_path']}"
        )


if __name__ == "__main__":
    main()
