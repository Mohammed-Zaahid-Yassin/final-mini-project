"""
High-speed Integer Exponent-Space Simulator for Pollard's Kangaroo.
Preserves identical jump selection, distinguished-point detection,
and collision semantics as src/kangaroo.py by using SHA-256 state hashing
to emulate the algebraic pseudorandomness of Weierstrass curve coordinates.
"""

import hashlib
import json
import math
import random
import time
from typing import Dict, List, Tuple, Any


def jump_selector(pos: int, k_jumps: int) -> int:
    """Emulates elliptic curve X-coordinate pseudorandom jump selection via SHA-256."""
    digest = hashlib.sha256(pos.to_bytes(32, byteorder="big")).digest()[:4]
    return int.from_bytes(digest, byteorder="big") % k_jumps


def is_integer_dp(pos: int, d_bits: int) -> bool:
    """Checks if lowest d bits of truncated SHA256 of integer state are zero."""
    if d_bits <= 0:
        return True
    digest = hashlib.sha256(pos.to_bytes(32, byteorder="big")).digest()[:4]
    fp_int = int.from_bytes(digest, byteorder="little")
    mask = (1 << d_bits) - 1
    return (fp_int & mask) == 0


def build_sim_jump_table(w: int, k_jumps: int = 20) -> List[int]:
    """Builds jump distances matching build_jump_table in src/kangaroo.py."""
    mean_jump = max(1, int(0.5 * math.sqrt(w)))
    distances = []
    for r in range(k_jumps):
        step = max(1, int(mean_jump * (4 / 3) ** (r - k_jumps // 2)))
        distances.append(step)
    return distances


def simulate_single_trial(
    target_x: int,
    w: int,
    d_bits: int = 2,
    k_jumps: int = 20,
    max_steps: int = None,
    max_dp_records: int = 1024,
) -> Tuple[bool, int, int]:
    """
    Simulates a single Kangaroo trial in integer space.

    Returns:
        (success: bool, total_steps: int, dp_count: int)
    """
    if target_x == 0:
        return True, 0, 0

    sqrt_w = math.ceil(math.sqrt(w))
    step_cap = max_steps if max_steps is not None else 8 * sqrt_w
    jump_distances = build_sim_jump_table(w, k_jumps)

    x_tame_start = w // 2
    pos_tame = x_tame_start
    dist_tame = 0

    pos_wild = target_x
    dist_wild = 0

    # dp_table: key = pos -> (dist, walk_type)
    dp_table: Dict[int, Tuple[int, int]] = {}
    dp_count = 0

    for step in range(step_cap):
        total_steps = (step + 1) * 2

        # --- Tame Step ---
        r_t = jump_selector(pos_tame, k_jumps)
        pos_tame += jump_distances[r_t]
        dist_tame += jump_distances[r_t]

        if is_integer_dp(pos_tame, d_bits):
            if pos_tame in dp_table and dp_table[pos_tame][1] == 1:
                wild_dist = dp_table[pos_tame][0]
                cand = x_tame_start + dist_tame - wild_dist
                if cand == target_x:
                    return True, total_steps, dp_count
            if dp_count < max_dp_records:
                dp_table[pos_tame] = (dist_tame, 0)
                dp_count += 1

        # --- Wild Step ---
        r_w = jump_selector(pos_wild, k_jumps)
        pos_wild += jump_distances[r_w]
        dist_wild += jump_distances[r_w]

        if is_integer_dp(pos_wild, d_bits):
            if pos_wild in dp_table and dp_table[pos_wild][1] == 0:
                tame_dist = dp_table[pos_wild][0]
                cand = x_tame_start + tame_dist - dist_wild
                if cand == target_x:
                    return True, total_steps, dp_count
            if dp_count < max_dp_records:
                dp_table[pos_wild] = (dist_wild, 1)
                dp_count += 1

    return False, step_cap * 2, dp_count


def run_sweep(
    widths: List[int] = None,
    trials_per_width: int = 50,
    seed: int = 42,
) -> Dict[int, Dict[str, Any]]:
    """Runs Python integer-space simulation sweep across search widths."""
    if widths is None:
        widths = [2**12, 2**16, 2**20, 2**24]

    rng = random.Random(seed)
    results: Dict[int, Dict[str, Any]] = {}

    for w in widths:
        log2_w = int(math.log2(w))
        k_jumps = 20
        # Calibrate d_bits so expected DPs ~ (2 * 8 * sqrt(W)) / 2^d <= 1024
        d_bits = max(2, int(0.5 * log2_w - 4))
        step_cap = 8 * math.ceil(math.sqrt(w))

        step_counts = []
        dp_counts = []
        successes = 0

        for _ in range(trials_per_width):
            target_x = rng.randint(0, w - 1)
            succ, steps, dps = simulate_single_trial(target_x, w, d_bits, k_jumps, step_cap)
            if succ:
                successes += 1
                step_counts.append(steps)
            dp_counts.append(dps)

        step_counts.sort()
        dp_counts.sort()

        p50 = step_counts[int(0.50 * len(step_counts))] if step_counts else step_cap * 2
        p95 = step_counts[min(len(step_counts) - 1, int(0.95 * len(step_counts)))] if step_counts else step_cap * 2
        max_dp = max(dp_counts) if dp_counts else 0
        timeout_rate = (trials_per_width - successes) / trials_per_width * 100.0

        results[w] = {
            "search_width": w,
            "log2_w": log2_w,
            "k_jumps": k_jumps,
            "d_bits": d_bits,
            "step_cap_iterations": step_cap,
            "step_cap": step_cap * 2,
            "trials": trials_per_width,
            "successes": successes,
            "success_rate_pct": (successes / trials_per_width) * 100.0,
            "timeout_rate_pct": timeout_rate,
            "p50_steps": p50,
            "p95_steps": p95,
            "max_dp_table_occupancy": max_dp,
        }

    return results


def export_c_header(calibration_results: Dict[int, Dict[str, Any]], output_path: str = "future_work/common/include/kangaroo_params.h"):
    """Exports kangaroo parameter configuration to untested Future Work C header."""
    import os
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    header = """/*
 * Calibrated Pollard's Kangaroo Parameters (Python Integer Simulation Export)
 * Generated by simulations/integer_kangaroo_sim.py (NOT TESTED ON ESP32 HARDWARE)
 */

#ifndef KANGAROO_PARAMS_H
#define KANGAROO_PARAMS_H

#include <stdint.h>

#define KANGAROO_MAX_DP_RECORDS  1024
#define KANGAROO_RECORD_SIZE     16   /* 8B fingerprint + 4B dist + 1B type + 3B pad */
#define KANGAROO_DEFAULT_K_JUMPS 20

typedef struct {
    uint64_t max_search_width;
    uint32_t k_jumps;
    uint32_t d_bits;
    uint32_t step_cap;
    uint32_t p50_steps;
    uint32_t p95_steps;
} kangaroo_calibration_tier_t;

static const kangaroo_calibration_tier_t KANGAROO_CALIBRATION_TABLE[] = {
"""
    for w, data in sorted(calibration_results.items()):
        header += (
            f"    {{ {w}ULL, {data['k_jumps']}, {data['d_bits']}, "
            f"{data['step_cap']}, {data['p50_steps']}, {data['p95_steps']} }}, "
            f"/* log2(W)={data['log2_w']}, success={data['success_rate_pct']:.1f}% */\n"
        )

    header += """};

#define KANGAROO_CALIBRATION_TIERS_COUNT (sizeof(KANGAROO_CALIBRATION_TABLE) / sizeof(KANGAROO_CALIBRATION_TABLE[0]))

#endif /* KANGAROO_PARAMS_H */
"""
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(header)
    print(f"Exported kangaroo calibration header to {output_path}")


if __name__ == "__main__":
    import csv, os
    print("Running integer-space Kangaroo simulation sweep (default cap = 8*sqrt(W) iterations)...")
    res = run_sweep(widths=[2**12, 2**16, 2**20, 2**24], trials_per_width=50, seed=42)
    os.makedirs("results", exist_ok=True)
    csv_path = os.path.join("results", "integer_kangaroo_sim.csv")
    fieldnames = [
        "search_width", "log2_w", "k_jumps", "d_bits", "step_cap_iterations",
        "step_cap", "trials", "successes", "success_rate_pct", "timeout_rate_pct",
        "p50_steps", "p95_steps", "max_dp_table_occupancy",
    ]
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        wtr = csv.DictWriter(f, fieldnames=fieldnames)
        wtr.writeheader()
        for w_key in sorted(res.keys()):
            wtr.writerow(res[w_key])
    for w, r in res.items():
        print(
            f"W=2^{r['log2_w']:02d}: Success={r['successes']}/{r['trials']} ({r['success_rate_pct']:.1f}%), "
            f"p50={r['p50_steps']}, p95={r['p95_steps']}, MaxDP={r['max_dp_table_occupancy']}/1024, d={r['d_bits']}"
        )
    print(f"Saved CSV: {csv_path}")
    export_c_header(res)
