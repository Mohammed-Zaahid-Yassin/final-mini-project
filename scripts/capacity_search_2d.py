"""
Software-Only Two-Dimensional Workload & Framing Analysis (N Sensors vs Plaintext Domain D).

Merges real observed Python software benchmarks from:
  - results/benchmark_2d_software.csv      (Primary 15 N x 9 D real Python P-256 measurements)
  - results/software_benchmark.csv         (30-trial / 10-trial Temperature D=1,201 suite)
  - results/crossover_sweep.csv            (200-trial Temperature N=1..15 crossover sweep)
  - results/domain_sweep.csv               (15-trial wide-domain BSGS sweep 16b..32b)
  - results/kangaroo_cap_comparison.csv    (100-trial P-256 Kangaroo 4x/8x/16x step cap study)
  - results/integer_kangaroo_sim.csv       (SHA-256 integer-space Kangaroo sweep W=2^12..2^24)

Alongside exact deterministic protocol / structure arithmetic:
  - Search width: W = N * (D - 1) + 1
  - Hop-1 packet size: 210 bytes (C1[65] + C2[65] + Seq[8] + Epoch[8] + ZT_tag[32] + MAC1[32])
  - Hop-2 aggregate frame size: 208 + ceil(N / 8) bytes (excluding MQTT topic/header)
  - 512-byte Hop-2 payload ceiling -> max 2,432 sensor identities
  - BSGS optimal baby steps: m_opt = ceil(sqrt(W)); 12-byte entry size = 12 * m_opt bytes
  - Precomputed table (`benchmarks/bsgs_table.bin`): M = 208,333 entries (2,499,996 B) -> ceil(W / M) giant steps
  - Kangaroo (src/kangaroo.py): step_cap_iter = 8 * ceil(sqrt(W)), DP table cap = 1,024 * 16 = 16,384 B

Zero ESP32 silicon / RAM / Flash / TWDT claims.
"""

import csv
import json
import math
import os
from typing import Any, Dict, List, Optional, Tuple

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS_DIR = os.path.join(WORKSPACE_DIR, "results")

PRECOMPUTED_BSGS_M = 208333
BSGS_ENTRY_BYTES = 12
BSGS_BIN_BYTES = PRECOMPUTED_BSGS_M * BSGS_ENTRY_BYTES  # 2,499,996 bytes
KANGAROO_MAX_DP_RECORDS = 1024
KANGAROO_DP_RECORD_BYTES = 16
KANGAROO_DP_BYTES = KANGAROO_MAX_DP_RECORDS * KANGAROO_DP_RECORD_BYTES  # 16,384 bytes
HOP1_FIXED_BYTES = 210
HOP2_FIXED_BYTES = 208
HOP2_BUDGET_BYTES = 512
HOP2_MAX_IDENTITIES = (HOP2_BUDGET_BYTES - HOP2_FIXED_BYTES) * 8  # 2,432

SENSOR_GRID = [1, 2, 5, 6, 10, 25, 50, 100, 250, 500, 1000, 2432, 2500, 5000, 10000]

DOMAIN_GRID: List[Tuple[str, int, int]] = [
    ("4-bit (Flags)", 16, 4),
    ("8-bit (Byte)", 256, 8),
    ("10-bit (ADC10)", 1024, 10),
    ("Temperature (Reference)", 1201, 11),
    ("12-bit (ADC12)", 4096, 12),
    ("16-bit (Unsigned16)", 65536, 16),
    ("20-bit (Large Fixed)", 1048576, 20),
    ("24-bit (ADC24)", 16777216, 24),
    ("32-bit (Unsigned32)", 4294967296, 32),
]


def _load_csv_dict(filename: str) -> List[Dict[str, str]]:
    path = os.path.join(RESULTS_DIR, filename)
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _is_float(val: Any) -> bool:
    try:
        float(val)
        return True
    except (TypeError, ValueError):
        return False


def load_observed_measurements() -> Dict[str, Any]:
    grid_by_nd: Dict[Tuple[int, int], Dict[str, str]] = {}
    for row in _load_csv_dict("benchmark_2d_software.csv"):
        grid_by_nd[(int(row["sensors_n"]), int(row["domain_size_d"]))] = row

    sw_by_n: Dict[int, Dict[str, str]] = {}
    for row in _load_csv_dict("software_benchmark.csv"):
        sw_by_n[int(row["N"])] = row

    cross_by_n: Dict[int, Dict[str, str]] = {}
    for row in _load_csv_dict("crossover_sweep.csv"):
        cross_by_n[int(row["N"])] = row

    domain_by_bits: Dict[int, Dict[str, str]] = {}
    for row in _load_csv_dict("domain_sweep.csv"):
        domain_by_bits[int(row["bits"])] = row

    kang_cap_8x: Dict[int, Dict[str, str]] = {}
    for row in _load_csv_dict("kangaroo_cap_comparison.csv"):
        if row.get("step_cap_formula") == "8*sqrt(W)":
            kang_cap_8x[int(row["N"])] = row

    int_sim_by_w: Dict[int, Dict[str, str]] = {}
    for row in _load_csv_dict("integer_kangaroo_sim.csv"):
        int_sim_by_w[int(row["search_width"])] = row

    return {
        "grid_by_nd": grid_by_nd,
        "sw_by_n": sw_by_n,
        "cross_by_n": cross_by_n,
        "domain_by_bits": domain_by_bits,
        "kang_cap_8x": kang_cap_8x,
        "int_sim_by_w": int_sim_by_w,
    }


def evaluate_2d_workload(
    n_sensors: int,
    domain_name: str,
    d_size: int,
    bit_width: int,
    obs: Dict[str, Any],
) -> Dict[str, Any]:
    search_width = n_sensors * (d_size - 1) + 1
    hop1_bytes = HOP1_FIXED_BYTES
    hop1_cum_bytes = HOP1_FIXED_BYTES * n_sensors
    hop2_bytes = HOP2_FIXED_BYTES + math.ceil(n_sensors / 8)
    frame_ok_512b = hop2_bytes <= HOP2_BUDGET_BYTES

    bsgs_opt_m = math.ceil(math.sqrt(search_width))
    bsgs_opt_table_bytes = bsgs_opt_m * BSGS_ENTRY_BYTES
    bsgs_giant_steps_precomputed = math.ceil(search_width / PRECOMPUTED_BSGS_M)
    kang_step_cap_iter = 8 * bsgs_opt_m

    dec_latency_ms: Any = "Not measured"
    dec_status = "Not measured"
    dec_lut_build_ms: Any = "Not measured"
    dec_lut_peak_mb: Any = "Not measured"
    dec_provenance = "Not measured"

    bsgs_latency_ms: Any = "Not measured"
    bsgs_ok_str = "Not measured"
    bsgs_status = "Not measured"
    bsgs_provenance = "Not measured"

    kang_latency_ms: Any = "Not measured"
    kang_ok_str = "Not measured"
    kang_jumps: Any = "N/A"
    kang_dp_count: Any = "N/A"
    kang_status = "Not measured"
    kang_provenance = "Not measured"

    grid_row = obs["grid_by_nd"].get((n_sensors, d_size))
    if grid_row is not None:
        dec_lut_build_ms = grid_row.get("dec_lut_build_ms", "Not measured")
        dec_lut_peak_mb = grid_row.get("dec_lut_peak_mb", "Not measured")
        if _is_float(grid_row.get("dec_ms")):
            dec_latency_ms = float(grid_row["dec_ms"])
            dec_status = f"Measured ({grid_row['dec_ok']})"
            dec_provenance = f"Measured Python benchmark_2d_software.csv (trials={grid_row['dec_trials']})"
        else:
            dec_latency_ms = grid_row.get("dec_ms", "Infeasible")
            dec_status = grid_row.get("dec_status", "Infeasible LUT")
            dec_provenance = dec_status

        if _is_float(grid_row.get("bsgs_ms")):
            bsgs_latency_ms = float(grid_row["bsgs_ms"])
            bsgs_ok_str = grid_row["bsgs_ok"]
            bsgs_status = f"Measured ({bsgs_ok_str})"
            bsgs_provenance = f"Measured Python benchmark_2d_software.csv (trials={grid_row['bsgs_trials']})"
        else:
            bsgs_latency_ms = grid_row.get("bsgs_ms", "Cap exceeded")
            bsgs_status = grid_row.get("bsgs_status", "Cap exceeded")
            bsgs_provenance = bsgs_status

        if _is_float(grid_row.get("kang_ms")):
            kang_latency_ms = float(grid_row["kang_ms"])
            kang_ok_str = grid_row["kang_ok"]
            kang_jumps = grid_row.get("kang_jumps", "N/A")
            kang_dp_count = grid_row.get("kang_dp_count", "N/A")
            if kang_ok_str.startswith("0/"):
                kang_status = f"Timeout / DP Full ({kang_ok_str}, dp={kang_dp_count}/1024)"
            else:
                kang_status = f"Measured ({kang_ok_str})"
            kang_provenance = f"Measured Python benchmark_2d_software.csv (trials={grid_row['kang_trials']})"
        else:
            kang_latency_ms = grid_row.get("kang_ms", "Cap exceeded")
            kang_status = grid_row.get("kang_status", "Step/Time budget exceeded")
            kang_provenance = kang_status

    # Overlay higher-trial authoritative Temperature CSV measurements where available
    if d_size == 1201:
        if n_sensors in obs["cross_by_n"]:
            r = obs["cross_by_n"][n_sensors]
            dec_latency_ms = float(r["decrypt_each_ms"])
            bsgs_latency_ms = float(r["bsgs_ms"])
            dec_status = f"Measured ({r['trials']}t)"
            bsgs_status = f"Measured ({r['trials']}t)"
            bsgs_ok_str = f"{r['trials']}/{r['trials']}"
            dec_provenance = f"Measured Python crossover_sweep.csv (trials={r['trials']})"
            bsgs_provenance = f"Measured Python crossover_sweep.csv (trials={r['trials']})"
        if n_sensors in obs["sw_by_n"]:
            r = obs["sw_by_n"][n_sensors]
            if n_sensors not in obs["cross_by_n"]:
                dec_latency_ms = float(r["decrypt_each_ms"])
                bsgs_latency_ms = float(r["bsgs_ms"])
                dec_status = f"Measured ({r['trials']}t)"
                bsgs_status = f"Measured ({r['bsgs_ok']})"
                bsgs_ok_str = r["bsgs_ok"]
                dec_provenance = f"Measured Python software_benchmark.csv (trials={r['trials']})"
                bsgs_provenance = f"Measured Python software_benchmark.csv (trials={r['trials']})"
            kang_latency_ms = float(r["kangaroo_ms"])
            kang_ok_str = r["kangaroo_ok"]
            kang_status = f"Measured ({kang_ok_str})"
            kang_provenance = f"Measured Python software_benchmark.csv (trials={r['trials']})"

    # Determine fastest MEASURED software path across all valid float measurements
    candidates: List[Tuple[float, str]] = []
    if isinstance(dec_latency_ms, (int, float)):
        candidates.append((float(dec_latency_ms), "Decrypt-Each"))
    if isinstance(bsgs_latency_ms, (int, float)):
        candidates.append((float(bsgs_latency_ms), "MMAP BSGS"))
    if isinstance(kang_latency_ms, (int, float)) and not str(kang_ok_str).startswith("0/"):
        candidates.append((float(kang_latency_ms), "Pollard's Kangaroo"))
    fastest_software = min(candidates, key=lambda x: x[0])[1] if candidates else "None feasible in cap"

    int_sim_ok_str = "Not run"
    if search_width in obs["int_sim_by_w"]:
        r = obs["int_sim_by_w"][search_width]
        int_sim_ok_str = f"{r['successes']}/{r['trials']} ({r['success_rate_pct']}%)"

    dec_lookup_table_bytes_12b = d_size * BSGS_ENTRY_BYTES
    frame_note = "OK (<=512B)" if frame_ok_512b else f"Exceeds 512B Hop-2 frame budget ({hop2_bytes} B > 512 B, excl. MQTT headers)"

    return {
        "sensors_n": n_sensors,
        "domain_name": domain_name,
        "domain_size_d": d_size,
        "bit_width": bit_width,
        "search_width_w": search_width,
        "hop1_bytes": hop1_bytes,
        "hop1_cum_bytes": hop1_cum_bytes,
        "hop2_bytes": hop2_bytes,
        "hop2_within_512b_frame": frame_ok_512b,
        "hop2_frame_note": frame_note,
        "dec_status": dec_status,
        "dec_latency_ms": dec_latency_ms,
        "dec_lut_build_ms": dec_lut_build_ms,
        "dec_lut_peak_mb": dec_lut_peak_mb,
        "dec_lookup_entries": d_size,
        "dec_lookup_table_bytes_est": dec_lookup_table_bytes_12b,
        "dec_provenance": dec_provenance,
        "bsgs_status": bsgs_status,
        "bsgs_latency_ms": bsgs_latency_ms,
        "bsgs_ok": bsgs_ok_str,
        "bsgs_opt_m": bsgs_opt_m,
        "bsgs_opt_table_bytes": bsgs_opt_table_bytes,
        "bsgs_precomputed_table_bytes": BSGS_BIN_BYTES,
        "bsgs_giant_steps_precomputed": bsgs_giant_steps_precomputed,
        "bsgs_provenance": bsgs_provenance,
        "kang_status": kang_status,
        "kang_latency_ms": kang_latency_ms,
        "kang_jumps": kang_jumps,
        "kang_dp_count": kang_dp_count,
        "kang_ec_ok": kang_ok_str,
        "kang_int_sim_ok": int_sim_ok_str,
        "kang_step_cap_iter": kang_step_cap_iter,
        "kang_dp_table_cap_bytes": KANGAROO_DP_BYTES,
        "kang_provenance": kang_provenance,
        "fastest_software": fastest_software,
    }


def run_2d_analysis() -> Dict[str, Any]:
    obs = load_observed_measurements()
    rows: List[Dict[str, Any]] = []

    for domain_name, d_size, bit_width in DOMAIN_GRID:
        for n in SENSOR_GRID:
            rows.append(evaluate_2d_workload(n, domain_name, d_size, bit_width, obs))

    csv_path = os.path.join(RESULTS_DIR, "capacity_search_2d.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        wtr = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        wtr.writeheader()
        wtr.writerows(rows)

    summary = {
        "provenance_policy": "SOFTWARE-ONLY (real Python P-256 measurements + exact framing arithmetic; zero ESP32 silicon claims)",
        "packet_framing_arithmetic": {
            "hop1_bytes": HOP1_FIXED_BYTES,
            "hop2_fixed_bytes": HOP2_FIXED_BYTES,
            "hop2_formula": "208 + ceil(N / 8) bytes (excluding MQTT topic and MQTT fixed/variable headers)",
            "hop2_max_identities_at_512b": HOP2_MAX_IDENTITIES,
        },
        "grid_dimensions": {
            "sensors": SENSOR_GRID,
            "domains": [d[0] for d in DOMAIN_GRID],
            "total_rows": len(rows),
        },
        "rows": rows,
    }

    json_path = os.path.join(RESULTS_DIR, "capacity_search_2d.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print(f"Saved {len(rows)} unified 2D workload rows to {csv_path} & {json_path}")
    return summary


if __name__ == "__main__":
    run_2d_analysis()
