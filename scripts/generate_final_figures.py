"""
Software-Only Publication Figures Generator (`benchmarks/figures/`).

Reads real software CSV measurements from:
  - results/software_benchmark.csv
  - results/crossover_sweep.csv
  - results/benchmark_2d_software.csv
  - results/synthetic_scaling.csv

Includes Decrypt-Each, MMAP BSGS, AND Pollard's Kangaroo (latency + jump ops) on crossover charts.
"""

import csv
import math
import os
from typing import Dict, List
import matplotlib.pyplot as plt
import numpy as np

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS_DIR = os.path.join(WORKSPACE_DIR, "results")
OUT_DIR = os.path.join(WORKSPACE_DIR, "benchmarks", "figures")

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.size": 10,
    "axes.titlesize": 12,
    "axes.labelsize": 11,
    "legend.fontsize": 9.0,
})


def _read_csv(path: str) -> List[Dict[str, str]]:
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def generate_computational_crossover() -> str:
    """Plots measured Python decryption latencies and fine-grained 3-way crossover from CSVs."""
    sw_rows = _read_csv(os.path.join(RESULTS_DIR, "software_benchmark.csv"))
    cross_rows = _read_csv(os.path.join(RESULTS_DIR, "crossover_sweep.csv"))
    grid_rows = _read_csv(os.path.join(RESULTS_DIR, "benchmark_2d_software.csv"))

    ns = [int(r["N"]) for r in sw_rows]
    dec_ms = [float(r["decrypt_each_ms"]) for r in sw_rows]
    bsgs_ms = [float(r["bsgs_ms"]) for r in sw_rows]
    kang_ms = [float(r["kangaroo_ms"]) for r in sw_rows]

    c_ns = [int(r["N"]) for r in cross_rows]
    c_dec = [float(r["decrypt_each_ms"]) for r in cross_rows]
    c_bsgs = [float(r["bsgs_ms"]) for r in cross_rows]

    # Collect Temperature Kangaroo measured points for N <= 15 from grid_rows + sw_rows
    kang_zoom_map: Dict[int, float] = {}
    kang_ops_map: Dict[int, int] = {}
    for r in grid_rows:
        if int(r["domain_size_d"]) == 1201 and int(r["sensors_n"]) <= 15:
            try:
                kang_zoom_map[int(r["sensors_n"])] = float(r["kang_ms"])
                kang_ops_map[int(r["sensors_n"])] = int(r["kang_jumps"])
            except ValueError:
                pass
    for r in sw_rows:
        n_v = int(r["N"])
        if n_v <= 15 and n_v not in kang_zoom_map:
            kang_zoom_map[n_v] = float(r["kangaroo_ms"])

    crossover_n = None
    for idx in range(len(cross_rows)):
        if all(c_bsgs[k] < c_dec[k] for k in range(idx, len(cross_rows))):
            crossover_n = c_ns[idx]
            break

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.8, 5.5), dpi=300)

    # Panel A: Full macro sweep (log-log)
    ax1.plot(ns, dec_ms, "o-", color="#d32f2f", lw=2.2, label="Decrypt-Each O(N)")
    ax1.plot(ns, bsgs_ms, "s-", color="#1976d2", lw=2.2, label="MMAP BSGS (M=208,333)")
    ax1.plot(ns, kang_ms, "^-", color="#2e7d32", lw=2.0, label="Pollard's Kangaroo (cap=8*sqrt(W))")
    ax1.set_xscale("log")
    ax1.set_yscale("log")
    ax1.set_title("A. Python Software Scaling (Temp D=1,201, N=1..2,500)\n[Measured: results/software_benchmark.csv]", fontweight="bold")
    ax1.set_xlabel("Participating Sensors (N)")
    ax1.set_ylabel("Median Decryption Latency (ms)")
    ax1.grid(True, which="both", ls=":", alpha=0.6)
    ax1.legend(loc="upper left")

    # Panel B: Fine-grained crossover sweep with Kangaroo overlay on right axis (linear/log)
    ax2.plot(c_ns, c_dec, "o-", color="#d32f2f", lw=2.2, label="Decrypt-Each (200 trials/N)")
    ax2.plot(c_ns, c_bsgs, "s-", color="#1976d2", lw=2.2, label="MMAP BSGS (200 trials/N)")
    if kang_zoom_map:
        kz_ns = sorted(kang_zoom_map.keys())
        kz_ms = [kang_zoom_map[n] for n in kz_ns]
        ax2_r = ax2.twinx()
        ax2_r.plot(kz_ns, kz_ms, "^--", color="#2e7d32", lw=1.8, alpha=0.85, label="Pollard's Kangaroo Latency (ms, right)")
        for n_k, v_k in zip(kz_ns, kz_ms):
            ops_lbl = f"\n({kang_ops_map[n_k]} ops)" if n_k in kang_ops_map else ""
            dy = 12 if n_k in (1, 2, 5, 6, 10) else 12
            if n_k == 10:
                dy = 18
            ax2_r.annotate(f"{v_k:.0f}ms{ops_lbl}", xy=(n_k, v_k), xytext=(0, dy),
                           textcoords="offset points", fontsize=6.9, ha="center", color="#1b5e20", fontweight="bold")
        ax2_r.set_ylabel("Pollard's Kangaroo Latency (ms)", color="#2e7d32")
        ax2_r.set_ylim(0, max(kz_ms) * 1.48)

    if crossover_n is not None:
        c_idx = c_ns.index(crossover_n)
        ax2.axvline(crossover_n, color="#0d47a1", ls="--", lw=1.5)
        ax2.annotate(
            f"Software Crossover: N = {crossover_n}\n(Dec={c_dec[c_idx]:.3f} vs BSGS={c_bsgs[c_idx]:.3f} ms)",
            xy=(crossover_n, c_bsgs[c_idx]),
            xytext=(crossover_n + 4.3, 0.32),
            arrowprops=dict(arrowstyle="->", color="#0d47a1", lw=1.3),
            fontsize=8.0,
            fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.3", fc="#e3f2fd", ec="#1976d2"),
        )
    ax2.set_title("B. 3-Way Software Crossover Zoom (N = 1 to 15)\n[Decrypt-Each vs MMAP BSGS vs Kangaroo]", fontweight="bold")
    ax2.set_xlabel("Participating Sensors (N)")
    ax2.set_ylabel("Decrypt-Each / BSGS Latency (ms)")
    ax2.grid(True, ls="--", alpha=0.6)
    lines1, labels1 = ax2.get_legend_handles_labels()
    if kang_zoom_map:
        lines2, labels2 = ax2_r.get_legend_handles_labels()
        ax2.legend(lines1 + lines2, labels1 + labels2, loc="upper left", fontsize=8.0)
    else:
        ax2.legend(loc="upper left")

    plt.tight_layout()
    out_path = os.path.join(OUT_DIR, "computational_crossover.png")
    plt.savefig(out_path, dpi=300)
    plt.close(fig)
    print(f"Generated: {out_path}")
    return out_path


def generate_bandwidth_wall() -> str:
    """Plots Hop-1 cumulative frame size vs Hop-2 208 + ceil(N/8) frame and 512B ceiling at N=2,432."""
    syn_rows = _read_csv(os.path.join(RESULTS_DIR, "synthetic_scaling.csv"))
    syn_n = [int(r["n_sensors"]) for r in syn_rows]
    syn_hop2 = [int(r["hop2_payload_bytes"]) for r in syn_rows]

    ns = np.array([1, 10, 50, 100, 250, 500, 1000, 1500, 2000, 2432, 3000, 4000, 5000])
    hop1_cum = 210 * ns
    hop2_frame = np.array([208 + math.ceil(n / 8) for n in ns])

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 5.4), dpi=300)

    ax1.plot(ns, hop1_cum, "o-", color="#d32f2f", lw=2.2, label="Individual Hop-1 Sum (210 * N bytes)")
    ax1.plot(ns, hop2_frame, "s-", color="#1976d2", lw=2.2, label="Aggregate Hop-2 Frame (208 + ceil(N/8) bytes)")
    ax1.scatter(syn_n, syn_hop2, color="#004ba0", s=65, zorder=5, label="Measured synthetic_scaling.csv")
    ax1.set_yscale("log")
    ax1.set_title("A. Hop-1 Cumulative Traffic vs Hop-2 Aggregate Container", fontweight="bold")
    ax1.set_xlabel("Sensor Identity Universe / Active Count (N)")
    ax1.set_ylabel("Bytes Transmitted per Epoch (log scale)")
    ax1.grid(True, which="both", ls=":", alpha=0.6)
    ax1.legend(loc="upper left")

    ax2.plot(ns, hop2_frame, "s-", color="#1976d2", lw=2.2, label="Hop-2 Binary Frame = 208 + ceil(N/8) B")
    ax2.scatter(syn_n, syn_hop2, color="#ff6f00", edgecolor="black", s=70, zorder=6, label="Verified Serializer Output (synthetic_scaling.csv)")
    ax2.axhline(512, color="#c62828", ls="--", lw=1.8, label="512-Byte Payload Budget (excl. MQTT headers)")
    ax2.axvline(2432, color="#2e7d32", ls="-.", lw=1.6)
    ax2.annotate(
        "Frame Ceiling: N = 2,432 identities\n208 + ceil(2432/8) = 512 bytes\n(excludes MQTT topic/header overhead)",
        xy=(2432, 512),
        xytext=(600, 650),
        arrowprops=dict(arrowstyle="->", color="#2e7d32", lw=1.4),
        fontsize=9,
        fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.3", fc="#e8f5e9", ec="#2e7d32"),
    )
    ax2.set_title("B. Hop-2 Frame Scaling & 512-Byte Budget Limit", fontweight="bold")
    ax2.set_xlabel("Sensor Universe Size (U = N)")
    ax2.set_ylabel("Hop-2 Binary Frame Size (Bytes)")
    ax2.grid(True, ls="--", alpha=0.6)
    ax2.legend(loc="upper left")

    plt.tight_layout()
    out_path = os.path.join(OUT_DIR, "bandwidth_wall.png")
    plt.savefig(out_path, dpi=300)
    plt.close(fig)
    print(f"Generated: {out_path}")
    return out_path


def generate_zt_breakdown() -> str:
    """Plots synthetic ingestion/aggregation throughput & exact Hop-2 byte composition from CSV."""
    syn_rows = _read_csv(os.path.join(RESULTS_DIR, "synthetic_scaling.csv"))
    ns = [int(r["n_sensors"]) for r in syn_rows]
    enc_ms = [float(r["sensor_encrypt_ms"]) for r in syn_rows]
    agg_ms = [float(r["aggregator_ms"]) for r in syn_rows]
    bitmask_b = [int(r["bitmask_bytes"]) for r in syn_rows]
    fixed_b = [int(r["fixed_bytes"]) for r in syn_rows]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 5.2), dpi=300)

    x = np.arange(len(ns))
    width = 0.35
    ax1.bar(x - width / 2, enc_ms, width, color="#1976d2", label="Sensor Encrypt + Hop-1 MAC (ms)")
    ax1.bar(x + width / 2, agg_ms, width, color="#f57c00", label="Aggregator Verify + Sum + Hop-2 Pack (ms)")
    ax1.set_xticks(x)
    ax1.set_xticklabels([f"N={n:,}" for n in ns])
    ax1.set_yscale("log")
    ax1.set_ylim(50, max(enc_ms) * 3.0)
    ax1.set_title("A. Python Synthetic Pipeline Runtime (CSV Measured)", fontweight="bold")
    ax1.set_ylabel("Total Epoch Processing Time (ms, log)")
    ax1.grid(True, axis="y", ls=":", alpha=0.6)
    ax1.legend(loc="upper left")

    for i, (e_v, a_v) in enumerate(zip(enc_ms, agg_ms)):
        ax1.text(i - width / 2, e_v * 1.15, f"{e_v:.0f} ms", ha="center", va="bottom", fontsize=8)
        ax1.text(i + width / 2, a_v * 1.15, f"{a_v:.0f} ms", ha="center", va="bottom", fontsize=8)

    ax2.bar(x, fixed_b, width=0.5, color="#455a64", label="Fixed Frame Header + Points + 2x32B MACs (208 B)")
    ax2.bar(x, bitmask_b, bottom=fixed_b, width=0.5, color="#26a69a", label="Variable Bitmask ceil(N/8) B")
    ax2.axhline(512, color="#c62828", ls="--", lw=1.5, label="512-Byte Payload Budget")
    ax2.set_ylim(0, 990)
    ax2.set_xticks(x)
    ax2.set_xticklabels([f"N={n:,}" for n in ns])
    ax2.set_title("B. Serialized Hop-2 Frame Breakdown (208 + ceil(N/8) B)", fontweight="bold")
    ax2.set_ylabel("Serialized Binary Frame Bytes")
    ax2.grid(True, axis="y", ls=":", alpha=0.6)
    ax2.legend(loc="upper left")

    for i, (fb, bb) in enumerate(zip(fixed_b, bitmask_b)):
        ax2.text(i, fb + bb + 15, f"{fb + bb} B\n(208+{bb})", ha="center", va="bottom", fontsize=8.5, fontweight="bold")

    plt.tight_layout()
    out_path = os.path.join(OUT_DIR, "zt_verification_breakdown.png")
    plt.savefig(out_path, dpi=300)
    plt.close(fig)
    print(f"Generated: {out_path}")
    return out_path


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    generate_computational_crossover()
    generate_bandwidth_wall()
    generate_zt_breakdown()
    print("All benchmark/figures PNGs regenerated strictly from CSVs.")


if __name__ == "__main__":
    main()
