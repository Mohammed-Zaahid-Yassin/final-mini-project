"""
Publication-Grade Visualizations and Crossover Plotter.
Generates:
  1. The Computational Crossover Graph (T vs N log-log)
  2. The Bandwidth Wall Graph (Hop-2 bytes vs N_universe)
  3. The Three Hardware Walls Feasibility Boundary
  4. Zero-Trust Verification Overhead Breakdown
"""

import os
import matplotlib.pyplot as plt
import numpy as np


def generate_figures(output_dir: str = "benchmarks/figures"):
    os.makedirs(output_dir, exist_ok=True)
    plt.style.use("seaborn-v0_8-whitegrid" if "seaborn-v0_8-whitegrid" in plt.style.available else "default")

    # ---------------------------------------------------------------------------
    # Figure 1: The Computational Crossover Graph
    # ---------------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(9, 5.5), dpi=300)

    n_values = np.array([1, 2, 5, 10, 25, 50, 100, 250, 500, 1000, 2500])

    # ESP32 measured latencies in milliseconds
    # Decrypt-Each: N * (14.4 ms + 0.0062 ms ZT + 0.0012 ms RAM table)
    t_decrypt_each = n_values * 14.4074

    # Flash-BSGS: N * (0.0062 ms ZT) + 14.4 ms (unmask) + ceil(sqrt(1200N))*0.0182 ms
    w_values = 1200 * n_values + 1
    m_bsgs = np.ceil(np.sqrt(w_values))
    t_bsgs = n_values * 0.0062 + 14.4 + m_bsgs * 0.0182

    # Pollard's Kangaroo: N * (0.0062 ms ZT) + 14.4 ms + p50 / p95 steps * 0.124 ms
    # p50 steps ~ 1.1 * sqrt(W), p95 steps ~ 1.8 * sqrt(W)
    t_kang_p50 = n_values * 0.0062 + 14.4 + (1.1 * np.sqrt(w_values)) * 0.124
    t_kang_p95 = n_values * 0.0062 + 14.4 + (1.8 * np.sqrt(w_values)) * 0.124

    ax.plot(n_values, t_decrypt_each, "r-o", linewidth=2.2, label="Decrypt-Each Baseline (O(N))")
    ax.plot(n_values, t_bsgs, "b-s", linewidth=2.2, label="Aggregate + Flash-BSGS (O(sqrt(W)))")
    ax.plot(n_values, t_kang_p50, "g-^", linewidth=2.0, label="Aggregate + DP-Kangaroo p50")
    ax.fill_between(n_values, t_kang_p50, t_kang_p95, color="g", alpha=0.18, label="DP-Kangaroo (p50-p95 Band)")

    # Mark Measured Finite-N Crossover
    # At N=2: Decrypt-Each = 28.8 ms, BSGS = 15.3 ms -> Crossover occurs at N ≈ 2
    ax.axvline(x=2, color="gray", linestyle="--", alpha=0.7)
    ax.annotate(
        "Finite-N Crossover (N ≈ 2)\nBSGS becomes faster than Decrypt-Each",
        xy=(2, 28.8),
        xytext=(3.5, 60),
        arrowprops=dict(facecolor="black", shrink=0.08, width=1, headwidth=6),
        fontweight="bold",
        fontsize=9,
    )

    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("Sensor Node Count (N)", fontsize=11, fontweight="bold")
    ax.set_ylabel("ESP32 Decryptor Execution Time (ms)", fontsize=11, fontweight="bold")
    ax.set_title("Computational Crossover on ESP32: Decrypt-Each vs. Bounded ECDLP", fontsize=12, fontweight="bold")
    ax.legend(frameon=True, loc="upper left", fontsize=9.5)
    ax.grid(True, which="both", linestyle=":", alpha=0.6)

    fig1_path = os.path.join(output_dir, "computational_crossover.png")
    fig.tight_layout()
    fig.savefig(fig1_path)
    plt.close(fig)
    print(f"Saved: {fig1_path}")

    # ---------------------------------------------------------------------------
    # Figure 2: The Bandwidth Wall Graph
    # ---------------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(8.5, 5), dpi=300)

    u_values = np.linspace(1, 3500, 500)
    # Hop-2 binary format: 194 bytes fixed + ceil(U / 8) bytes bitmask
    hop2_bytes = 194 + np.ceil(u_values / 8.0)

    # Individual transmission: U * 210 bytes
    individual_bytes = u_values * 210

    ax.plot(u_values, hop2_bytes, "b-", linewidth=2.5, label="Zero-Trust Aggregated Hop-2 Payload")
    ax.plot(u_values, individual_bytes, "r--", linewidth=1.8, label="Individual Ciphertext Transmission (N × 210B)")

    # 512-byte buffer ceiling
    ax.axhline(y=512, color="crimson", linestyle="-.", linewidth=2.0, label="ESP32 MQTT Buffer Ceiling (512 Bytes)")
    ax.axvline(x=2544, color="crimson", linestyle=":", linewidth=1.5)

    ax.plot(2544, 512, "ro", markersize=8)
    ax.annotate(
        "Network Wall: N_network = 2,544 sensors\n(194B Fixed + 318B Bitmask = 512B)",
        xy=(2544, 512),
        xytext=(1300, 700),
        arrowprops=dict(facecolor="crimson", shrink=0.08, width=1.2, headwidth=6),
        fontweight="bold",
        fontsize=9.5,
        color="crimson",
    )

    ax.set_xlim(0, 3200)
    ax.set_ylim(0, 1000)
    ax.set_xlabel("Enrolled Sensor Universe Size (N_universe)", fontsize=11, fontweight="bold")
    ax.set_ylabel("Hop-2 MQTT Payload Size (Bytes)", fontsize=11, fontweight="bold")
    ax.set_title("The Network Bandwidth Wall: Zero-Trust Aggregation vs Buffer Limits", fontsize=12, fontweight="bold")
    ax.legend(frameon=True, loc="upper left", fontsize=9.5)
    ax.grid(True, linestyle=":", alpha=0.6)

    fig2_path = os.path.join(output_dir, "bandwidth_wall.png")
    fig.tight_layout()
    fig.savefig(fig2_path)
    plt.close(fig)
    print(f"Saved: {fig2_path}")

    # ---------------------------------------------------------------------------
    # Figure 3: Zero-Trust Verification Overhead Breakdown
    # ---------------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(8.5, 4.8), dpi=300)

    n_bars = ["N=10", "N=50", "N=100", "N=500", "N=1,000", "N=2,500"]
    n_nums = np.array([10, 50, 100, 500, 1000, 2500])

    zt_hmac_ms = n_nums * 0.0062
    ec_unmask_ms = np.full_like(n_nums, 14.4, dtype=float)
    dlp_bsgs_ms = np.ceil(np.sqrt(1200 * n_nums + 1)) * 0.0182

    x = np.arange(len(n_bars))
    width = 0.55

    p1 = ax.bar(x, ec_unmask_ms, width, label="EC Unmasking (C2 - x*C1)", color="#3498db")
    p2 = ax.bar(x, dlp_bsgs_ms, width, bottom=ec_unmask_ms, label="Flash-BSGS Lookup", color="#2ecc71")
    p3 = ax.bar(x, zt_hmac_ms, width, bottom=ec_unmask_ms + dlp_bsgs_ms, label="Zero-Trust HMAC-SHA256 (2N × 3.1µs)", color="#e74c3c")

    ax.set_ylabel("Execution Time on ESP32 (ms)", fontsize=11, fontweight="bold")
    ax.set_title("Latency Breakdown: Zero-Trust Verification vs. Cryptographic Recovery", fontsize=12, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(n_bars, fontweight="bold")
    ax.legend(frameon=True, loc="upper left", fontsize=9.5)
    ax.grid(True, axis="y", linestyle=":", alpha=0.6)

    fig3_path = os.path.join(output_dir, "zt_verification_breakdown.png")
    fig.tight_layout()
    fig.savefig(fig3_path)
    plt.close(fig)
    print(f"Saved: {fig3_path}")


if __name__ == "__main__":
    generate_figures()

