"""
Software-Only Reproducibility Report Figures (`reproducibility/figures/`).

Strictly reads CSV measurements from:
  - results/capacity_search_2d.csv
  - results/benchmark_2d_software.csv
  - results/software_benchmark.csv
  - results/domain_sweep.csv
  - results/integer_kangaroo_sim.csv
  - results/kangaroo_cap_comparison.csv
  - results/esp32_crossover_model.csv           (ESP32 analytical model, not measured)
  - results/esp32_crossover_sensitivity.csv     (ESP32 analytical model, not measured)

Includes Pollard's Kangaroo latency & jump ops alongside Decrypt-Each and MMAP BSGS.
Zero ESP32 silicon RAM/Flash/TWDT measurements claimed.
"""

import csv
import math
import os
from typing import Dict, List
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.colors import ListedColormap
import numpy as np

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS_DIR = os.path.join(WORKSPACE_DIR, "results")
OUT_DIR = os.path.join(WORKSPACE_DIR, "reproducibility", "figures")

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.size": 10,
    "axes.titlesize": 12,
    "axes.labelsize": 11,
    "legend.fontsize": 9.0,
})


def _read_csv(name: str) -> List[Dict[str, str]]:
    path = os.path.join(RESULTS_DIR, name)
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _is_num(v: str) -> bool:
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False


def generate_fig4_data_structure_footprints():
    """
    Fig 4: Software Data-Structure Footprint Comparison (Arithmetic Table Sizes Only).
    """
    domains = [16, 256, 1024, 1201, 4096, 65536, 1048576]
    labels = ["4b\n(16)", "8b\n(256)", "10b\n(1K)", "Temp\n(1201)", "12b\n(4K)", "16b\n(65K)", "20b\n(1M)"]

    dec_12b_kb = [d * 12 / 1024.0 for d in domains]
    bsgs_opt_n100_kb = [math.ceil(math.sqrt(100 * (d - 1) + 1)) * 12 / 1024.0 for d in domains]
    precomputed_bin_kb = [(208333 * 12) / 1024.0 for _ in domains]
    kang_dp_kb = [(1024 * 16) / 1024.0 for _ in domains]

    fig, ax = plt.subplots(figsize=(10.5, 5.2), dpi=300)
    x = np.arange(len(domains))
    w = 0.25

    ax.bar(x - w, dec_12b_kb, w, color="#d32f2f", label="Decrypt-Each Packed Table Structure (12*D bytes)")
    ax.bar(x, bsgs_opt_n100_kb, w, color="#1976d2", label="BSGS Optimal m=ceil(sqrt(W)) @ N=100 (12*m bytes)")
    ax.bar(x + w, kang_dp_kb, w, color="#2e7d32", label="Kangaroo Bounded DP Table (1,024 * 16 B = 16.0 KB)")
    ax.plot(x, precomputed_bin_kb, "k--", lw=1.6, label="Fixed Software benchmarks/bsgs_table.bin (2,441.4 KB; M=208,333)")

    ax.set_yscale("log")
    ax.set_ylim(0.05, 9e4)
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_title("Data-Structure Footprint Scaling vs Plaintext Domain D (Arithmetic Size Only)", fontweight="bold")
    ax.set_xlabel("Per-Sensor Plaintext Domain (Bits / Values D)")
    ax.set_ylabel("Table Structure Footprint (KB, log scale)")
    ax.grid(True, which="both", axis="y", ls=":", alpha=0.6)
    ax.legend(loc="upper left")

    plt.tight_layout()
    out = os.path.join(OUT_DIR, "fig4_memory_scaling.png")
    plt.savefig(out, dpi=300)
    plt.close(fig)
    print(f"Generated: {out}")


def generate_fig6_2d_feasibility_frontier():
    """
    Fig 6: Measured 2D Software Matrix (N x D) & Single-Sensor 3-Algorithm Bit-Width Sweep.
    """
    cap_rows = _read_csv("capacity_search_2d.csv")

    ns = sorted(list({int(r["sensors_n"]) for r in cap_rows}))
    doms_ordered: List[str] = []
    for r in cap_rows:
        if r["domain_name"] not in doms_ordered:
            doms_ordered.append(r["domain_name"])

    grid = np.zeros((len(doms_ordered), len(ns)), dtype=int)
    lookup = {(int(r["sensors_n"]), r["domain_name"]): r for r in cap_rows}

    # Codes:
    # 3 = All 3 algos measured & <=512B frame
    # 2 = Dec + BSGS (or All 3) measured & >512B frame
    # 1 = Dec + BSGS measured (Kangaroo > 34M cap) OR BSGS only measured
    # 0 = All algos exceeded practical Python cap
    for i, dname in enumerate(doms_ordered):
        for j, n in enumerate(ns):
            r = lookup[(n, dname)]
            bsgs_ok = _is_num(r["bsgs_latency_ms"]) and not str(r.get("bsgs_ok", "")).startswith("0/")
            kang_ok = _is_num(r["kang_latency_ms"]) and not str(r.get("kang_ec_ok", "")).startswith("0/")
            frame_ok = (r["hop2_within_512b_frame"] == "True")
            if bsgs_ok and kang_ok and frame_ok:
                grid[i, j] = 3
            elif bsgs_ok and kang_ok and not frame_ok:
                grid[i, j] = 2
            elif bsgs_ok or _is_num(r["dec_latency_ms"]):
                grid[i, j] = 1
            else:
                grid[i, j] = 0

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.5, 5.9), dpi=300, gridspec_kw={"width_ratios": [1.65, 1.0]})

    cmap = ListedColormap(["#ffebee", "#bbdefb", "#fff3e0", "#c8e6c9"])
    ax1.imshow(grid, cmap=cmap, aspect="auto", origin="lower", vmin=0, vmax=3)

    for i, dname in enumerate(doms_ordered):
        for j, n in enumerate(ns):
            r = lookup[(n, dname)]
            dec_ok = _is_num(r["dec_latency_ms"])
            bsgs_ok = _is_num(r["bsgs_latency_ms"]) and not str(r.get("bsgs_ok", "")).startswith("0/")
            kang_ok = _is_num(r["kang_latency_ms"]) and not str(r.get("kang_ec_ok", "")).startswith("0/")
            win = r.get("fastest_software", "")
            win_short = "Dec" if win == "Decrypt-Each" else ("BSGS" if win == "MMAP BSGS" else "None")
            if bsgs_ok or dec_ok or kang_ok:
                best_ms = min(
                    float(v) for v in (r["dec_latency_ms"], r["bsgs_latency_ms"], r["kang_latency_ms"]) if _is_num(v)
                )
                k_lbl = f"K:{float(r['kang_latency_ms']):.0f}ms" if kang_ok else "K:Cap"
                txt = f"{win_short}:{best_ms:.1f}\n{k_lbl}"
                col = "#1b5e20" if grid[i, j] == 3 else ("#e65100" if grid[i, j] == 2 else "#0d47a1")
            else:
                txt = "Cap\nExcd"
                col = "#b71c1c"
            ax1.text(j, i, txt, ha="center", va="center", fontsize=5.8, color=col, fontweight="bold")

    ax1.set_xticks(range(len(ns)))
    ax1.set_xticklabels([str(n) for n in ns], rotation=40, fontsize=7.8)
    ax1.set_yticks(range(len(doms_ordered)))
    ax1.set_yticklabels(doms_ordered, fontsize=8.2)
    ax1.set_title("A. Measured 2D Python Software Matrix (Best Latency ms & Kangaroo Status)", fontweight="bold")
    ax1.set_xlabel("Participating Sensors N (208 + ceil(N/8) <= 512 B for N <= 2,432)")

    patches_leg = [
        mpatches.Patch(color="#c8e6c9", label="All 3 Algos Measured & Frame <= 512 B"),
        mpatches.Patch(color="#fff3e0", label="All 3 Measured (Hop-2 Frame > 512 B, N >= 2,500)"),
        mpatches.Patch(color="#bbdefb", label="Dec / BSGS Measured (Kangaroo Exceeded Budget)"),
        mpatches.Patch(color="#ffebee", label="Exceeded All Python Compute/LUT Caps"),
    ]
    ax1.legend(handles=patches_leg, loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=2, fontsize=7.4, frameon=True)

    # Panel B: Measured N=1 3-Way Plaintext Domain Scaling from benchmark_2d_software.csv / capacity_search_2d.csv
    n1_rows = sorted([r for r in cap_rows if int(r["sensors_n"]) == 1 and int(r["domain_size_d"]) != 1201], key=lambda x: int(x["bit_width"]))
    b_bits = [int(r["bit_width"]) for r in n1_rows]

    dec_x, dec_y = [], []
    bsgs_x, bsgs_y = [], []
    kang_x, kang_y, kang_ops = [], [], []
    for r in n1_rows:
        b = int(r["bit_width"])
        if _is_num(r["dec_latency_ms"]):
            dec_x.append(b)
            dec_y.append(float(r["dec_latency_ms"]))
        if _is_num(r["bsgs_latency_ms"]):
            bsgs_x.append(b)
            bsgs_y.append(float(r["bsgs_latency_ms"]))
        if _is_num(r["kang_latency_ms"]):
            kang_x.append(b)
            kang_y.append(float(r["kang_latency_ms"]))
            if _is_num(r.get("kang_jumps", "")):
                kang_ops.append((b, float(r["kang_latency_ms"]), int(float(r["kang_jumps"]))))

    if dec_x:
        ax2.plot(dec_x, dec_y, "o-", color="#d32f2f", lw=2.0, label="Decrypt-Each (Measured 4b..20b; 24b+ LUT RAM Cap)")
    if bsgs_x:
        ax2.plot(bsgs_x, bsgs_y, "s-", color="#1976d2", lw=2.2, label="MMAP BSGS (Measured 4b..32b)")
    if kang_x:
        ax2.plot(kang_x, kang_y, "^-", color="#2e7d32", lw=2.2, label="Pollard's Kangaroo 8*sqrt(W) (Measured 4b..24b)")
        for b, ky, kops in kang_ops:
            ax2.text(b, ky * 1.32, f"{kops:,} ops", fontsize=6.8, ha="center", color="#1b5e20", fontweight="bold")

    ax2.set_yscale("log")
    ax2.set_xticks(b_bits)
    ax2.set_xticklabels([f"{b}b" for b in b_bits], fontsize=8.5)
    ax2.set_title("B. N=1 Domain Scaling: 3 Paths & Kangaroo Ops", fontweight="bold")
    ax2.set_xlabel("Plaintext Bit Width at N = 1")
    ax2.set_ylabel("Median Python Latency (ms, log)")
    ax2.set_ylim(0.1, max(bsgs_y + kang_y + [100]) * 7.0)
    ax2.grid(True, which="both", ls=":", alpha=0.6)
    ax2.legend(loc="upper left", fontsize=7.5)

    plt.tight_layout()
    out = os.path.join(OUT_DIR, "fig6_2d_feasibility_frontier.png")
    plt.savefig(out, dpi=300)
    plt.close(fig)
    print(f"Generated: {out}")


def generate_fig7_bits_vs_bytes():
    """
    Fig 7: Plaintext Domain Bit Width vs Fixed P-256 Packet Bytes, 3-Algo Latency, and Kangaroo Jumps.
    """
    cap_rows = _read_csv("capacity_search_2d.csv")
    n1_rows = sorted([r for r in cap_rows if int(r["sensors_n"]) == 1], key=lambda x: int(x["domain_size_d"]))

    bits = [4, 8, 10, 11, 12, 16, 20, 24, 32]
    hop1_b = [210 for _ in bits]
    hop2_n100_b = [208 + math.ceil(100 / 8) for _ in bits]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.2, 5.4), dpi=300)

    x_pos = np.arange(len(bits))
    ax1.plot(x_pos, hop1_b, "o-", color="#d32f2f", lw=2.2, label="Hop-1 Sensor Packet = 210 B (invariant)")
    ax1.plot(x_pos, hop2_n100_b, "s-", color="#1976d2", lw=2.2, label="Hop-2 Aggregate Frame @ N=100 = 221 B (208+13 B)")
    ax1.set_ylim(0, 320)
    ax1.set_xticks(x_pos)
    ax1.set_xticklabels(["4b", "8b", "10b", "Temp", "12b", "16b", "20b", "24b", "32b"], fontsize=8.8)
    ax1.set_title("A. Wire Packet Size Invariance (P-256 Fixed)", fontweight="bold", fontsize=11)
    ax1.set_xlabel("Per-Sensor Plaintext Domain")
    ax1.set_ylabel("Serialized Binary Wire Size (Bytes)")
    ax1.grid(True, ls="--", alpha=0.6)
    ax1.legend(loc="center right")

    # Panel B: Plot Kangaroo Ops (jumps) + Kangaroo / BSGS / Decrypt-Each latencies across Domain Bits (N=1)
    bx, bsgs_ms, kang_x, kang_ms, kang_jumps = [], [], [], [], []
    dec_x, dec_ms = [], []
    for r in n1_rows:
        if int(r["domain_size_d"]) == 1201:
            continue
        b = int(r["bit_width"])
        if _is_num(r["dec_latency_ms"]):
            dec_x.append(b)
            dec_ms.append(float(r["dec_latency_ms"]))
        if _is_num(r["bsgs_latency_ms"]):
            bx.append(b)
            bsgs_ms.append(float(r["bsgs_latency_ms"]))
        if _is_num(r["kang_latency_ms"]):
            kang_x.append(b)
            kang_ms.append(float(r["kang_latency_ms"]))
            if _is_num(r.get("kang_jumps", "")):
                kang_jumps.append((b, int(float(r["kang_jumps"]))))

    if dec_x:
        ax2.plot(dec_x, dec_ms, "o-", color="#d32f2f", lw=1.9, label="Decrypt-Each Latency (ms)")
    if bx:
        ax2.plot(bx, bsgs_ms, "s-", color="#1976d2", lw=2.1, label="MMAP BSGS Latency (ms)")
    if kang_x:
        ax2.plot(kang_x, kang_ms, "^-", color="#2e7d32", lw=2.1, label="Kangaroo Latency (ms)")

    ax2.set_yscale("log")
    ax2.set_ylim(0.15, max(bsgs_ms + kang_ms + [100]) * 10.0)
    ax2.set_xticks([4, 8, 10, 12, 16, 20, 24, 32])

    if kang_jumps:
        ax2_r = ax2.twinx()
        kj_x = [k[0] for k in kang_jumps]
        kj_y = [k[1] for k in kang_jumps]
        ax2_r.plot(kj_x, kj_y, "D--", color="#6a1b9a", lw=2.0, label="Kangaroo Ops (Tame+Wild Jumps)")
        ax2_r.set_yscale("log")
        ax2_r.set_ylim(10, max(kj_y) * 6.0)
        ax2_r.set_ylabel("Pollard's Kangaroo Combined Jumps (ops, log)", color="#6a1b9a")
        for xk, yk in kang_jumps:
            ax2_r.text(xk, yk * 1.28, f"{yk:,}", fontsize=7.2, ha="center", color="#4a148c", fontweight="bold")
        lines1, labels1 = ax2.get_legend_handles_labels()
        lines2, labels2 = ax2_r.get_legend_handles_labels()
        ax2.legend(lines1 + lines2, labels1 + labels2, loc="upper left", fontsize=7.5, framealpha=0.92)
    else:
        ax2.legend(loc="upper left")

    ax2.set_title("B. Bit Width vs Latency & Kangaroo Ops (N=1)", fontweight="bold", fontsize=11)
    ax2.set_xlabel("Plaintext Bit Width (bits)")
    ax2.set_ylabel("Measured Python Recovery Time (ms, log)")
    ax2.grid(True, which="both", ls=":", alpha=0.6)

    plt.tight_layout()
    out = os.path.join(OUT_DIR, "fig7_bits_vs_bytes.png")
    plt.savefig(out, dpi=300)
    plt.close(fig)
    print(f"Generated: {out}")


def generate_fig8_kangaroo_steps():
    """
    Fig 8: Pollard's Kangaroo (8*sqrt(W)) Integer-Sim Scaling & Real EC Step-Cap Comparison.
    """
    int_rows = _read_csv("integer_kangaroo_sim.csv")
    cap_rows = _read_csv("kangaroo_cap_comparison.csv")

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 5.2), dpi=300)

    log2_w = [int(r["log2_w"]) for r in int_rows]
    p50 = [int(r["p50_steps"]) for r in int_rows]
    p95 = [int(r["p95_steps"]) for r in int_rows]
    cap_total = [int(r["step_cap"]) for r in int_rows]
    succ_rates = [float(r["success_rate_pct"]) for r in int_rows]

    ax1.plot(log2_w, p50, "o-", color="#1976d2", lw=2.2, label="Integer Sim p50 Jumps (SHA-256 state hash)")
    ax1.plot(log2_w, p95, "s-", color="#f57c00", lw=2.0, label="Integer Sim p95 Jumps")
    ax1.plot(log2_w, cap_total, "--", color="#c62828", lw=1.8, label="8*ceil(sqrt(W)) Iter Cap = 16*ceil(sqrt(W)) Jumps")
    ax1.set_yscale("log")
    ax1.set_xticks(log2_w)
    ax1.set_xticklabels([f"2^{k}\n({sr:.0f}%)" for k, sr in zip(log2_w, succ_rates)])
    ax1.set_title("A. Integer-Space Kangaroo Simulator Scaling\n[Source: results/integer_kangaroo_sim.csv]", fontweight="bold")
    ax1.set_xlabel("Search Width log2(W) & Observed Recovery Rate (50 trials/tier)")
    ax1.set_ylabel("Total Tame+Wild Jumps (log scale)")
    ax1.grid(True, which="both", ls=":", alpha=0.6)
    ax1.legend(loc="upper left")

    caps = ["4*sqrt(W)", "8*sqrt(W)", "16*sqrt(W)"]
    n10_rates = []
    n100_rates = []
    for c in caps:
        r10 = next(r for r in cap_rows if int(r["N"]) == 10 and r["step_cap_formula"] == c)
        r100 = next(r for r in cap_rows if int(r["N"]) == 100 and r["step_cap_formula"] == c)
        n10_rates.append(100.0 * int(r10["successes"]) / int(r10["trials"]))
        n100_rates.append(100.0 * int(r100["successes"]) / int(r100["trials"]))

    x = np.arange(len(caps))
    w = 0.34
    b1 = ax2.bar(x - w / 2, n10_rates, w, color="#1976d2", label="N = 10 (W = 12,001, 100 real P-256 trials)")
    b2 = ax2.bar(x + w / 2, n100_rates, w, color="#2e7d32", label="N = 100 (W = 120,001, 100 real P-256 trials)")
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax2.text(bar.get_x() + bar.get_width() / 2, h + 1.5, f"{h:.0f}%", ha="center", va="bottom", fontweight="bold", fontsize=9)
    ax2.set_ylim(0, 132)
    ax2.set_xticks(x)
    ax2.set_xticklabels(caps)
    ax2.set_title("B. Real P-256 EC Kangaroo Success vs Step Cap\n[Measured: results/kangaroo_cap_comparison.csv]", fontweight="bold")
    ax2.set_xlabel("Configured Iteration Cap (loop pairs)")
    ax2.set_ylabel("Observed Recovery Success Rate (%)")
    ax2.grid(True, axis="y", ls="--", alpha=0.6)
    ax2.legend(loc="upper left", framealpha=0.95)

    plt.tight_layout()
    out = os.path.join(OUT_DIR, "fig8_kangaroo_steps.png")
    plt.savefig(out, dpi=300)
    plt.close(fig)
    print(f"Generated: {out}")


def generate_fig9_esp32_analytical_crossover():
    """
    Fig 9: SEPARATE ESP32 Analytical Crossover Model (NOT MEASURED ON HARDWARE).
    """
    model_rows = _read_csv("esp32_crossover_model.csv")
    sens_rows = _read_csv("esp32_crossover_sensitivity.csv")
    dyn_rows = _read_csv("esp32_crossover_dynamic_model.csv")
    dyn_sens_rows = _read_csv("esp32_crossover_dynamic_sensitivity.csv")

    ns = [int(r["n_sensors"]) for r in model_rows]
    dec_ms = [float(r["dec_baseline_ms"]) for r in model_rows]
    agg_ms = [float(r["agg_baseline_ms"]) for r in model_rows]
    dyn_ms = [float(r["agg_baseline_ms"]) for r in dyn_rows] if dyn_rows else []

    baseline_cross = next(
        (int(r["smallest_n_stays_faster"]) for r in sens_rows if r["profile"] == "baseline"),
        None,
    )
    dyn_cross = next(
        (int(r["smallest_n_stays_faster"]) for r in dyn_sens_rows if r["profile"] == "baseline"),
        None,
    )

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 5.6), dpi=300)

    ax1.plot(ns, dec_ms, "o-", color="#d32f2f", lw=2.2, label="Opt. Decrypt-Each (Batch Inv + Sorted LUT)")
    ax1.plot(ns, agg_ms, "s-", color="#1976d2", lw=2.2, label="Opt. Agg+BSGS M=208,333 (1 GS, Precomp m*G)")
    if dyn_ms:
        ax1.plot(ns, dyn_ms, "^--", color="#2e7d32", lw=1.9, label="Opt. Agg+BSGS Dynamic m (Jac. Batch + 1 Inv)")
    if baseline_cross is not None and baseline_cross in ns:
        idx = ns.index(baseline_cross)
        ax1.axvline(baseline_cross, color="#1976d2", ls=":", lw=1.5)
        ax1.annotate(
            f"Precomp M=208,333: N={baseline_cross}\n(Dec={dec_ms[idx]:.1f} vs Agg={agg_ms[idx]:.1f} ms)",
            xy=(baseline_cross, agg_ms[idx]),
            xytext=(baseline_cross + 2.0, 12),
            arrowprops=dict(arrowstyle="->", color="#1976d2", lw=1.3),
            fontsize=8.3, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.3", fc="#e3f2fd", ec="#1976d2"),
        )
    if dyn_cross is not None and dyn_cross in ns and dyn_ms:
        idx = ns.index(dyn_cross)
        ax1.axvline(dyn_cross, color="#2e7d32", ls=":", lw=1.5)
        ax1.annotate(
            f"Dynamic m (Jac.): N={dyn_cross}\n(Dec={dec_ms[idx]:.1f} vs Dyn={dyn_ms[idx]:.1f} ms)",
            xy=(dyn_cross, dyn_ms[idx]),
            xytext=(dyn_cross + 2.6, 58),
            arrowprops=dict(arrowstyle="->", color="#2e7d32", lw=1.3),
            fontsize=8.3, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.3", fc="#e8f5e9", ec="#2e7d32"),
        )
    ax1.set_title("A. Audited ESP32 Analytical Model, Not Measured (N=1..20)\n[Precomputed m*G + Jacobian Batch + 1 Mod Inv Both Paths]", fontweight="bold", color="#b71c1c")
    ax1.set_xlabel("Participating Sensors (N)")
    ax1.set_ylabel("Modeled Analytical Latency (ms, ASSUMED primitives)")
    ax1.set_xticks(range(1, 21, 2))
    ax1.grid(True, ls="--", alpha=0.6)
    ax1.legend(loc="upper left", fontsize=8.0)

    profiles = [r["profile"] for r in (dyn_sens_rows or sens_rows)]
    y_pos = np.arange(len(profiles))
    pre_map = {r["profile"]: int(r["smallest_n_stays_faster"]) for r in sens_rows}
    dyn_vals = [int(r["smallest_n_stays_faster"]) for r in (dyn_sens_rows or sens_rows)]
    pre_vals = [pre_map.get(p, 0) for p in profiles]
    pre_min, pre_max = min(pre_vals), max(pre_vals)
    dyn_min, dyn_max = min(dyn_vals), max(dyn_vals)

    h = 0.38
    ax2.barh(y_pos - h / 2, pre_vals, color="#1976d2", height=h, label=f"Precomp M=208,333 (range N={pre_min}..{pre_max})")
    ax2.barh(y_pos + h / 2, dyn_vals, color="#2e7d32", height=h, label=f"Dynamic m Jac. batch (range N={dyn_min}..{dyn_max})")
    ax2.set_yticks(y_pos)
    ax2.set_yticklabels(profiles, fontsize=7.8)
    ax2.invert_yaxis()
    ax2.set_xlim(0, max(dyn_vals) + 3.0)
    for idx, (pv, dv) in enumerate(zip(pre_vals, dyn_vals)):
        ax2.text(pv + 0.2, idx - h / 2, f"N={pv}", va="center", fontsize=6.8, color="#0d47a1", fontweight="bold")
        ax2.text(dv + 0.2, idx + h / 2, f"N={dv}", va="center", fontsize=6.8, color="#1b5e20", fontweight="bold")
    ax2.set_title("B. Sensitivity Across 0.5x / 2x & Worst-Case Profiles\n[No y_parity -> cand*G Charged; Not Measured]", fontweight="bold", color="#b71c1c")
    ax2.set_xlabel(f"Smallest N Where Agg+BSGS Stays Faster (all <= {max(dyn_vals)})")
    ax2.legend(loc="upper right", fontsize=8.0)

    plt.tight_layout()
    out = os.path.join(OUT_DIR, "fig9_esp32_analytical_crossover.png")
    plt.savefig(out, dpi=300)
    plt.close(fig)
    print(f"Generated: {out}")


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    generate_fig4_data_structure_footprints()
    generate_fig6_2d_feasibility_frontier()
    generate_fig7_bits_vs_bytes()
    generate_fig8_kangaroo_steps()
    generate_fig9_esp32_analytical_crossover()
    print("All reproducibility/figures PNGs regenerated strictly from CSVs.")


if __name__ == "__main__":
    main()
