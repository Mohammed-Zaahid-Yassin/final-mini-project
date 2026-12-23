"""
Real Python Two-Dimensional Scalability Benchmark (Sensors N x Plaintext Domain D).

Executes genuine NIST P-256 operations across (N, D) combinations using the unmodified
project modules (`src/elgamal.py`, `src/bsgs.py`, `src/kangaroo.py`) to measure:
  - Decrypt-Each baseline latency, real Python LUT build time, and LUT capacity bounds.
  - Precomputed Memory-Mapped BSGS (`benchmarks/bsgs_table.bin`, M=208,333) latency & giant steps.
  - Pollard's Kangaroo (`8*ceil(sqrt(W))` cap, d_bits=4, max_dp=1024) latency, combined jumps,
    distinguished-point occupancy, and recovery success rate.
  - Exact observed Python software crossover N* per domain D.

Outputs:
  - results/benchmark_2d_software.csv
  - results/logs/benchmark_2d_software.raw.log
"""

import csv
import datetime
import math
import os
import random
import statistics
import sys
import time
import tracemalloc
from typing import Any, Dict, List, Optional, Tuple

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_DIR)

from src.config import G
from src.elgamal import (
    Ciphertext,
    decrypt_point,
    encrypt,
    generate_keypair,
    get_infinity_point,
    is_infinity,
)
from src.bsgs import solve_bsgs_mmap
from src.kangaroo import solve_kangaroo

RESULTS_DIR = os.path.join(WORKSPACE_DIR, "results")
LOGS_DIR = os.path.join(RESULTS_DIR, "logs")
TABLE_PATH = os.path.join(WORKSPACE_DIR, "benchmarks", "bsgs_table.bin")
PRECOMPUTED_M = 208333

# Practical execution budgets to keep the 135-cell software benchmark finite while testing limits
MAX_DEC_LUT_ENTRIES = 1_048_576   # Up through 20-bit (1,048,576 points); 24-bit+ exceeds practical dict RAM/init
MAX_BSGS_GIANT_STEPS = 45_000     # > 45,000 giant steps exceeds ~5s single-trial Python cap
MAX_KANGAROO_W = 34_000_000       # > 34M search width (sqrt(W) > 5,830) exceeds ~5s Python budget / saturates 1024 DPs

SENSOR_GRID = [1, 2, 5, 6, 10, 25, 50, 100, 250, 500, 1000, 2432, 2500, 5000, 10000]

DOMAIN_GRID: List[Tuple[str, int, int, int, int]] = [
    ("4-bit (Flags)", 16, 4, 0, 15),
    ("8-bit (Byte)", 256, 8, 0, 255),
    ("10-bit (ADC10)", 1024, 10, 0, 1023),
    ("Temperature (Reference)", 1201, 11, 100, 1300),
    ("12-bit (ADC12)", 4096, 12, 0, 4095),
    ("16-bit (Unsigned16)", 65536, 16, 0, 65535),
    ("20-bit (Large Fixed)", 1048576, 20, 0, 1048575),
    ("24-bit (ADC24)", 16777216, 24, 0, 16777215),
    ("32-bit (Unsigned32)", 4294967296, 32, 0, 4294967295),
]


def _point_x_key(pt: Any) -> int:
    return 0 if is_infinity(pt) else int(pt.x)


def build_domain_lut(m_min: int, m_max: int) -> Tuple[Dict[int, int], float, float]:
    """
    Constructs an exact X-coordinate lookup table {(m*G).x: m} for m in [m_min, m_max].
    Returns (lut_dict, build_ms, peak_tracemalloc_mb).
    """
    tracemalloc.start()
    t0 = time.perf_counter()
    lut: Dict[int, int] = {}
    if m_min == 0:
        cur = get_infinity_point()
        lut[0] = 0
        for m in range(1, m_max + 1):
            cur = cur + G
            lut[int(cur.x)] = m
    else:
        cur = m_min * G
        lut[_point_x_key(cur)] = m_min
        for m in range(m_min + 1, m_max + 1):
            cur = cur + G
            lut[_point_x_key(cur)] = m
    build_ms = (time.perf_counter() - t0) * 1000.0
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return lut, build_ms, peak_bytes / (1024.0 * 1024.0)


def _dec_trials_for_n(n: int) -> int:
    if n <= 10:
        return 10
    if n <= 100:
        return 5
    if n <= 1000:
        return 3
    if n <= 2500:
        return 2
    return 1


def _bsgs_trials_for_gs(gs: int) -> int:
    if gs <= 10:
        return 10
    if gs <= 200:
        return 5
    if gs <= 2000:
        return 3
    if gs <= 12000:
        return 2
    return 1


def _kang_trials_for_w(w: int) -> int:
    if w <= 20_000:
        return 5
    if w <= 300_000:
        return 3
    if w <= 3_500_000:
        return 2
    return 1


def run_2d_software_benchmark() -> List[Dict[str, Any]]:
    os.makedirs(RESULTS_DIR, exist_ok=True)
    os.makedirs(LOGS_DIR, exist_ok=True)

    rng = random.Random(20261223)
    priv_x, pub_y = generate_keypair()

    # Precompute a bank of 256 reusable random ciphertexts with known m=0 points shifted per scalar
    # so per-trial Decrypt-Each spends full real decrypt_point work on valid P-256 ciphertexts without
    # adding redundant setup latency outside timing.
    base_blinds = [rng.randrange(1, 2**64) for _ in range(256)]
    base_c1 = [r * G for r in base_blinds]
    base_ry = [r * pub_y for r in base_blinds]

    raw_lines: List[str] = []
    start_iso = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    header = f"2D Software Benchmark Started: {start_iso} (seed=20261223, M={PRECOMPUTED_M})"
    print(header, flush=True)
    raw_lines.append(header)

    results: List[Dict[str, Any]] = []
    t_suite0 = time.perf_counter()

    for dom_name, d_size, bit_width, m_min, m_max in DOMAIN_GRID:
        # 1. Domain LUT Check / Build for Decrypt-Each
        lut: Optional[Dict[int, int]] = None
        lut_build_ms: Optional[float] = None
        lut_peak_mb: Optional[float] = None
        lut_note = ""

        if d_size <= MAX_DEC_LUT_ENTRIES:
            print(f"\n[Domain {dom_name}, D={d_size:,}] Building real Python LUT [{m_min}..{m_max}]...", flush=True)
            lut, lut_build_ms, lut_peak_mb = build_domain_lut(m_min, m_max)
            # Pre-generate a bank of ciphertexts encoding valid values in [m_min, m_max]
            sample_ms = [rng.randint(m_min, m_max) for _ in range(256)]
            sample_cts = [
                Ciphertext(c1=base_c1[idx], c2=(sample_ms[idx] * G + base_ry[idx]) if sample_ms[idx] > 0 else base_ry[idx])
                for idx in range(256)
            ]
            msg = f"  -> LUT built: {len(lut):,} entries in {lut_build_ms:.1f} ms (~{lut_peak_mb:.2f} MB Python dict peak)"
            print(msg, flush=True)
            raw_lines.append(msg)
        else:
            lut_note = f"Infeasible LUT ({d_size:,} entries > {MAX_DEC_LUT_ENTRIES:,} practical Python RAM/init limit)"
            sample_cts = []
            msg = f"\n[Domain {dom_name}, D={d_size:,}] {lut_note}"
            print(msg, flush=True)
            raw_lines.append(msg)

        for n in SENSOR_GRID:
            w = n * (d_size - 1) + 1

            # --- A. Decrypt-Each ---
            dec_ms: Any = "Infeasible"
            dec_trials = 0
            dec_ok = "0/0"
            dec_note = lut_note
            if lut is not None:
                dec_trials = _dec_trials_for_n(n)
                cts_n = [sample_cts[i & 255] for i in range(n)]
                expected_sum = sum(sample_ms[i & 255] for i in range(n))
                t_runs: List[float] = []
                passes = 0
                for _ in range(dec_trials):
                    t0 = time.perf_counter()
                    rec_sum = 0
                    for ct in cts_n:
                        pt = decrypt_point(ct, priv_x)
                        rec_sum += lut[_point_x_key(pt)]
                    dt = (time.perf_counter() - t0) * 1000.0
                    t_runs.append(dt)
                    if rec_sum == expected_sum:
                        passes += 1
                dec_ms = round(statistics.median(t_runs), 4)
                dec_ok = f"{passes}/{dec_trials}"
                dec_note = "Measured Python"

            # --- B. MMAP BSGS ---
            giant_steps_bound = math.ceil(w / PRECOMPUTED_M)
            bsgs_ms: Any = "Cap exceeded"
            bsgs_trials = 0
            bsgs_ok = "0/0"
            bsgs_note = ""
            if giant_steps_bound <= MAX_BSGS_GIANT_STEPS:
                bsgs_trials = _bsgs_trials_for_gs(giant_steps_bound)
                b_runs: List[float] = []
                b_passes = 0
                for _ in range(bsgs_trials):
                    # Draw realistic aggregate shifted scalar in [0, W-1]
                    k_sample = sum(rng.randint(0, d_size - 1) for _ in range(min(n, 32)))
                    if n > 32:
                        k_sample = rng.randint(0, w - 1)
                    target_pt = get_infinity_point() if k_sample == 0 else (k_sample * G)
                    t0 = time.perf_counter()
                    rec_k = solve_bsgs_mmap(target_pt, w, table_path=TABLE_PATH, entries_count=PRECOMPUTED_M)
                    dt = (time.perf_counter() - t0) * 1000.0
                    b_runs.append(dt)
                    if rec_k == k_sample:
                        b_passes += 1
                bsgs_ms = round(statistics.median(b_runs), 4)
                bsgs_ok = f"{b_passes}/{bsgs_trials}"
                bsgs_note = "Measured Python"
            else:
                bsgs_note = f"Compute cap exceeded ({giant_steps_bound:,} max GS > {MAX_BSGS_GIANT_STEPS:,} limit)"

            # --- C. Pollard's Kangaroo ---
            kang_ms: Any = "Cap exceeded"
            kang_trials = 0
            kang_ok = "0/0"
            kang_median_jumps: Any = "N/A"
            kang_median_dp: Any = "N/A"
            kang_note = ""
            kang_cap_iter = 8 * math.ceil(math.sqrt(w))
            if w <= MAX_KANGAROO_W:
                kang_trials = _kang_trials_for_w(w)
                k_runs: List[float] = []
                k_jumps_list: List[int] = []
                k_dp_list: List[int] = []
                k_passes = 0
                for _ in range(kang_trials):
                    k_sample = rng.randint(0, w - 1)
                    target_pt = get_infinity_point() if k_sample == 0 else (k_sample * G)
                    t0 = time.perf_counter()
                    rec_k, met = solve_kangaroo(
                        target_pt,
                        search_width=w,
                        d_bits=4,
                        k_jumps=20,
                        max_steps=None,
                        max_dp_records=1024,
                    )
                    dt = (time.perf_counter() - t0) * 1000.0
                    k_runs.append(dt)
                    k_jumps_list.append(int(met["steps_tame"]) + int(met["steps_wild"]))
                    k_dp_list.append(int(met["dp_count"]))
                    if rec_k == k_sample:
                        k_passes += 1
                kang_ms = round(statistics.median(k_runs), 4)
                kang_median_jumps = int(round(statistics.median(k_jumps_list)))
                kang_median_dp = int(round(statistics.median(k_dp_list)))
                kang_ok = f"{k_passes}/{kang_trials}"
                kang_note = "Measured Python"
            else:
                kang_note = f"Step/Time budget exceeded (W={w:,} > {MAX_KANGAROO_W:,}; expected >5s / DP saturation)"

            # Determine fastest MEASURED software path
            candidates: List[Tuple[float, str]] = []
            if isinstance(dec_ms, float):
                candidates.append((dec_ms, "Decrypt-Each"))
            if isinstance(bsgs_ms, float):
                candidates.append((bsgs_ms, "MMAP BSGS"))
            if isinstance(kang_ms, float):
                candidates.append((kang_ms, "Kangaroo"))
            fastest = min(candidates, key=lambda x: x[0])[1] if candidates else "None feasible in cap"

            row = {
                "domain_name": dom_name,
                "domain_size_d": d_size,
                "bit_width": bit_width,
                "sensors_n": n,
                "search_width_w": w,
                "dec_lut_build_ms": round(lut_build_ms, 2) if lut_build_ms is not None else "Infeasible",
                "dec_lut_peak_mb": round(lut_peak_mb, 3) if lut_peak_mb is not None else "Infeasible",
                "dec_ms": dec_ms,
                "dec_trials": dec_trials,
                "dec_ok": dec_ok,
                "dec_status": dec_note,
                "bsgs_max_gs": giant_steps_bound,
                "bsgs_ms": bsgs_ms,
                "bsgs_trials": bsgs_trials,
                "bsgs_ok": bsgs_ok,
                "bsgs_status": bsgs_note,
                "kang_cap_iter": kang_cap_iter,
                "kang_ms": kang_ms,
                "kang_jumps": kang_median_jumps,
                "kang_dp_count": kang_median_dp,
                "kang_trials": kang_trials,
                "kang_ok": kang_ok,
                "kang_status": kang_note,
                "fastest_software": fastest,
            }
            results.append(row)
            line = (
                f"  N={n:<5} W={w:<14,} | Dec={str(dec_ms):<9} ({dec_ok}) | "
                f"BSGS={str(bsgs_ms):<9} ({bsgs_ok}, GS={giant_steps_bound}) | "
                f"Kang={str(kang_ms):<9} ({kang_ok}, jumps={kang_median_jumps}, dp={kang_median_dp}) -> Fastest: {fastest}"
            )
            raw_lines.append(line)
            if n in (1, 2, 5, 6, 10, 100, 1000, 2432, 10000):
                print(line, flush=True)

        # Free large LUT memory immediately before next domain
        lut = None
        sample_cts = []

    elapsed_s = time.perf_counter() - t_suite0
    footer = f"\nCompleted {len(results)} 2D cells in {elapsed_s:.2f}s."
    print(footer, flush=True)
    raw_lines.append(footer)

    csv_path = os.path.join(RESULTS_DIR, "benchmark_2d_software.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        wtr = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        wtr.writeheader()
        wtr.writerows(results)

    log_path = os.path.join(LOGS_DIR, "benchmark_2d_software.raw.log")
    with open(log_path, "w", encoding="utf-8") as f:
        f.write("\n".join(raw_lines) + "\n")

    print(f"Saved: {csv_path}")
    print(f"Saved: {log_path}")
    return results


if __name__ == "__main__":
    run_2d_software_benchmark()
