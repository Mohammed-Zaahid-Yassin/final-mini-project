"""
Software-Only Two-Dimensional Workload & Framing Analysis (N Sensors vs Plaintext Domain D).

Strictly merges ONLY:
  1. Real observed Python software benchmarks from:
       - results/software_benchmark.csv
       - results/crossover_sweep.csv
       - results/domain_sweep.csv
       - results/kangaroo_cap_comparison.csv
       - results/integer_kangaroo_sim.csv
  2. Exact deterministic protocol / structure arithmetic:
       - Search width: W = N * (D - 1) + 1
       - Hop-1 packet size: 210 bytes (C1[65] + C2[65] + Seq[8] + Epoch[8] + ZT_tag[32] + MAC1[32])
       - Hop-2 aggregate frame size: 208 + ceil(N / 8) bytes (excluding MQTT topic/header)
       - 512-byte Hop-2 payload ceiling -> max 2,432 sensor identities
       - BSGS optimal baby steps: m_opt = ceil(sqrt(W)); 12-byte entry size = 12 * m_opt bytes
       - Precomputed table (`benchmarks/bsgs_table.bin`): M = 208,333 entries (2,499,996 B) -> ceil(W / M) giant steps
       - Kangaroo (src/kangaroo.py): step_cap_iter = 8 * ceil(sqrt(W)), DP table cap = 1,024 * 16 = 16,384 B

Zero fabricated timings and zero ESP32 silicon / RAM / Flash / TWDT claims.
Any (N, D) cell without a saved software benchmark is explicitly marked "Not measured".
"""

import csv
import json
import math
import os
from typing import Dict, List, Any, Optional, Tuple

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

SENSOR_GRID = [1, 2, 5, 10, 25, 50, 100, 250, 500, 1000, 2432, 2500, 5000, 10000]

DOMAIN_GRID: List[Tuple[str, int, int]] = [
    ("4-bit (Flags)", 16, 4),
    ("8-bit (Byte)", 256, 8),
    ("10-bit (ADC10)", 1024, 10),
    ("Temperature (Reference)", 1201, 11),
    ("12-bit (ADC12)", 4096, 12),
    ("16-bit (Unsigned16)", 65536, 16),
    ("20-bit (Large Fixed)", 1048576, 20),
    ("32-bit (Unsigned32)", 4294967296, 32),
]


def _load_csv_dict(filename: str) -> List[Dict[str, str]]:
    path = os.path.join(RESULTS_DIR, filename)
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_observed_measurements() -> Dict[str, Any]:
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
        "sw_by_n": sw_by_n,
        "cross_by_n": cross_by_n,
        "domain_by_bits": domain_by_bits,
        "kang_cap_8x": kang_cap_8x,
        "int_sim_by_w": int_sim_by_w,
    }


def evaluate_2d_workload(n_sensors: int, domain_name: str, d_size: int, bit_width: int, obs: Dict[str, Any]) -> Dict[str, Any]:
    search_width = n_sensors * (d_size - 1) + 1
    hop1_bytes = HOP1_FIXED_BYTES
    hop2_bytes = HOP2_FIXED_BYTES + math.ceil(n_sensors / 8)
    frame_ok_512b = hop2_bytes <= HOP2_BUDGET_BYTES

    bsgs_opt_m = math.ceil(math.sqrt(search_width))
    bsgs_opt_table_bytes = bsgs_opt_m * BSGS_ENTRY_BYTES
    bsgs_giant_steps_precomputed = math.ceil(search_width / PRECOMPUTED_BSGS_M)
    kang_step_cap_iter = 8 * bsgs_opt_m

    # Lookup actual measured software timings only if exact workload exists in CSVs
    dec_latency_ms: Optional[float] = None
    bsgs_latency_ms: Optional[float] = None
    kang_latency_ms: Optional[float] = None
    bsgs_ok_str = "Not measured"
    kang_ok_str = "Not measured"
    dec_provenance = "Not measured (software timing omitted)"
    bsgs_provenance = "Not measured (software timing omitted)"
    kang_provenance = "Not measured (software timing omitted)"

    if d_size == 1201:
        if n_sensors in obs["sw_by_n"]:
            r = obs["sw_by_n"][n_sensors]
            dec_latency_ms = float(r["decrypt_each_ms"])
            bsgs_latency_ms = float(r["bsgs_ms"])
            kang_latency_ms = float(r["kangaroo_ms"])
            bsgs_ok_str = r["bsgs_ok"]
            kang_ok_str = r["kangaroo_ok"]
            src = f"results/software_benchmark.csv (N={n_sensors}, trials={r['trials']})"
            dec_provenance = f"Measured Python ({src})"
            bsgs_provenance = f"Measured Python ({src})"
            kang_provenance = f"Measured Python ({src})"
        elif n_sensors in obs["cross_by_n"]:
            r = obs["cross_by_n"][n_sensors]
            dec_latency_ms = float(r["decrypt_each_ms"])
            bsgs_latency_ms = float(r["bsgs_ms"])
            src = f"results/crossover_sweep.csv (N={n_sensors}, trials={r['trials']})"
            dec_provenance = f"Measured Python ({src})"
            bsgs_provenance = f"Measured Python ({src})"
    elif n_sensors == 1 and d_size == (1 << bit_width) and bit_width in obs["domain_by_bits"]:
        # domain_sweep.csv tests W = 2^bits for 15 random scalars in [1, 2^bits - 1]
        r = obs["domain_by_bits"][bit_width]
        bsgs_latency_ms = float(r["bsgs_ms"])
        bsgs_ok_str = r["ok"]
        bsgs_provenance = f"Measured Python Domain Sweep (results/domain_sweep.csv, W=2^{bit_width}, trials=15)"

    if d_size == 1201 and n_sensors in obs["kang_cap_8x"] and kang_ok_str == "Not measured":
        r = obs["kang_cap_8x"][n_sensors]
        kang_ok_str = r["rate_str"]
        kang_provenance = f"Measured Python Reliability (results/kangaroo_cap_comparison.csv, cap=8*sqrt(W), trials={r['trials']})"

    # Note integer-space simulation when W matches W = 2^k
    int_sim_ok_str = "Not measured"
    if search_width in obs["int_sim_by_w"]:
        r = obs["int_sim_by_w"][search_width]
        int_sim_ok_str = f"{r['successes']}/{r['trials']} ({r['success_rate_pct']}%)"

    # Structural / software-only status (never ESP32 hardware claims)
    dec_lookup_table_bytes_12b = d_size * BSGS_ENTRY_BYTES
    dec_status = "Measured (Python CSV)" if dec_latency_ms is not None else "Not measured (arithmetic structure only)"
    bsgs_status = "Measured (Python CSV)" if bsgs_latency_ms is not None else "Not measured (arithmetic structure only)"
    kang_status = (
        "Measured (Python CSV)" if kang_latency_ms is not None
        else ("Integer-Sim Only" if int_sim_ok_str != "Not measured" else "Not measured (arithmetic structure only)")
    )

    frame_note = "OK (<=512B)" if frame_ok_512b else f"Exceeds 512B Hop-2 frame budget ({hop2_bytes} B > 512 B, excl. MQTT headers)"

    return {
        "sensors_n": n_sensors,
        "domain_name": domain_name,
        "domain_size_d": d_size,
        "bit_width": bit_width,
        "search_width_w": search_width,
        "hop1_bytes": hop1_bytes,
        "hop2_bytes": hop2_bytes,
        "hop2_within_512b_frame": frame_ok_512b,
        "hop2_frame_note": frame_note,
        "dec_status": dec_status,
        "dec_latency_ms": dec_latency_ms if dec_latency_ms is not None else "Not measured",
        "dec_lookup_entries": d_size,
        "dec_lookup_table_bytes_est": dec_lookup_table_bytes_12b,
        "dec_provenance": dec_provenance,
        "bsgs_status": bsgs_status,
        "bsgs_latency_ms": bsgs_latency_ms if bsgs_latency_ms is not None else "Not measured",
        "bsgs_ok": bsgs_ok_str,
        "bsgs_opt_m": bsgs_opt_m,
        "bsgs_opt_table_bytes": bsgs_opt_table_bytes,
        "bsgs_precomputed_table_bytes": BSGS_BIN_BYTES,
        "bsgs_giant_steps_precomputed": bsgs_giant_steps_precomputed,
        "bsgs_provenance": bsgs_provenance,
        "kang_status": kang_status,
        "kang_latency_ms": kang_latency_ms if kang_latency_ms is not None else "Not measured",
        "kang_ec_ok": kang_ok_str,
        "kang_int_sim_ok": int_sim_ok_str,
        "kang_step_cap_iter": kang_step_cap_iter,
        "kang_dp_table_cap_bytes": KANGAROO_DP_BYTES,
        "kang_provenance": kang_provenance,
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

    measured_sw_ns = sorted(obs["sw_by_n"].keys())
    measured_cross_ns = sorted(obs["cross_by_n"].keys())
    measured_domain_bits = sorted(obs["domain_by_bits"].keys())

    summary = {
        "provenance_policy": "SOFTWARE-ONLY (strictly CSV-driven; unmeasured cells marked 'Not measured'; zero ESP32 hardware claims)",
        "packet_framing_arithmetic": {
            "hop1_bytes": HOP1_FIXED_BYTES,
            "hop2_fixed_bytes": HOP2_FIXED_BYTES,
            "hop2_formula": "208 + ceil(N / 8) bytes (excluding MQTT topic and MQTT fixed/variable headers)",
            "hop2_max_identities_at_512b": HOP2_MAX_IDENTITIES,
        },
        "measured_workloads_present": {
            "software_benchmark_temp_d1201_N": measured_sw_ns,
            "crossover_sweep_temp_d1201_N": measured_cross_ns,
            "domain_sweep_bsgs_W_2pow_bits": measured_domain_bits,
            "integer_kangaroo_sim_W_2pow": sorted(obs["int_sim_by_w"].keys()),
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

    print("=" * 80)
    print("  SOFTWARE-ONLY 2D WORKLOAD & FRAMING ANALYSIS SUMMARY")
    print("=" * 80)
    print(f"Total Grid Rows Generated: {len(rows)} ({len(SENSOR_GRID)} N x {len(DOMAIN_GRID)} domains)")
    print(f"Hop-1 Frame: {HOP1_FIXED_BYTES} bytes | Hop-2 Frame: 208 + ceil(N/8) bytes")
    print(f"Hop-2 512-byte Frame Ceiling: N <= {HOP2_MAX_IDENTITIES:,} identities (excluding MQTT header/topic)")
    print(f"Measured Temp (D=1201) N sets: {measured_sw_ns}")
    print(f"Measured Crossover Sweep N sets: {measured_cross_ns}")
    print(f"Measured Domain Sweep BSGS bits: {measured_domain_bits} (precomputed M={PRECOMPUTED_BSGS_M:,}, {BSGS_BIN_BYTES:,} B)")
    print(f"Saved: {csv_path} and {json_path}")
    return summary


if __name__ == "__main__":
    run_2d_analysis()
