"""
Shared Software-Only Report Data Loader & Mathematical Derivation Builder.

Single source of truth for BOTH `build_full_report_pdf.py` and `build_full_report_docx.py`,
guaranteeing identical numbers, CSV provenance, equations, figures, tables, and
strict separation between Python software results and the ESP32 analytical model.
"""

import csv
import datetime
import math
import os
import statistics
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Tuple

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS_DIR = os.path.join(WORKSPACE_DIR, "results")
LOGS_DIR = os.path.join(RESULTS_DIR, "logs")
TABLES_DIR = os.path.join(WORKSPACE_DIR, "docs", "tables")
DOCS_FIGS_DIR = os.path.join(WORKSPACE_DIR, "docs", "figures")
BENCH_FIGS_DIR = os.path.join(WORKSPACE_DIR, "benchmarks", "figures")
REPRO_FIGS_DIR = os.path.join(WORKSPACE_DIR, "reproducibility", "figures")
EQ_DIR = os.path.join(WORKSPACE_DIR, "reproducibility", "equations")
ARCHIVE_DIR = os.path.join(WORKSPACE_DIR, "Historical_Results_Archive")

import sys
sys.path.insert(0, WORKSPACE_DIR)
from src.esp32_model_config import MODEL_LABEL, ESP32_OPERATION_TIMINGS_MS
from src.kangaroo import build_jump_table
from scripts.recover_historical_data import DELETED_CLAIMS_AUDIT


def _read_csv_dicts(path: str) -> List[Dict[str, str]]:
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _read_csv_table(path: str) -> Tuple[List[str], List[List[str]]]:
    if not os.path.exists(path):
        return [], []
    with open(path, "r", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    if not rows:
        return [], []
    return rows[0], rows[1:]


def _read_text(path: str) -> str:
    if not os.path.exists(path):
        return ""
    with open(path, "rb") as f:
        raw = f.read()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16").strip()
    return raw.decode("utf-8-sig", errors="replace").strip()


def _parse_pytest_xml() -> Dict[str, Any]:
    xml_path = os.path.join(RESULTS_DIR, "test_results.xml")
    if not os.path.exists(xml_path):
        return {"tests": 0, "passed": 0, "failures": 0, "errors": 0, "skipped": 0, "time_s": "0"}
    root = ET.parse(xml_path).getroot()
    ts = root.find("testsuite") if root.tag == "testsuites" else root
    tests = int(ts.attrib.get("tests", 0))
    errs = int(ts.attrib.get("errors", 0))
    fails = int(ts.attrib.get("failures", 0))
    skips = int(ts.attrib.get("skipped", 0))
    return {
        "tests": tests,
        "passed": tests - errs - fails - skips,
        "failures": fails,
        "errors": errs,
        "skipped": skips,
        "time_s": ts.attrib.get("time", "0"),
    }


def _compute_bsgs_verify_stats() -> Dict[str, Any]:
    """Reads live metadata about benchmarks/bsgs_table.bin if present."""
    bin_path = os.path.join(WORKSPACE_DIR, "benchmarks", "bsgs_table.bin")
    if not os.path.exists(bin_path):
        return {"exists": False, "bytes": 2499996, "entries": 208333, "sort_order": "<Q (little-endian uint64)"}
    sz = os.path.getsize(bin_path)
    return {
        "exists": True,
        "bytes": sz,
        "entries": sz // 12,
        "sort_order": "<Q (little-endian uint64)",
    }


def load_full_report_context() -> Dict[str, Any]:
    sw_rows = _read_csv_dicts(os.path.join(RESULTS_DIR, "software_benchmark.csv"))
    cross_rows = _read_csv_dicts(os.path.join(RESULTS_DIR, "crossover_sweep.csv"))
    dom_rows = _read_csv_dicts(os.path.join(RESULTS_DIR, "domain_sweep.csv"))
    kcap_rows = _read_csv_dicts(os.path.join(RESULTS_DIR, "kangaroo_cap_comparison.csv"))
    int_rows = _read_csv_dicts(os.path.join(RESULTS_DIR, "integer_kangaroo_sim.csv"))
    syn_rows = _read_csv_dicts(os.path.join(RESULTS_DIR, "synthetic_scaling.csv"))
    cap2d_rows = _read_csv_dicts(os.path.join(RESULTS_DIR, "capacity_search_2d.csv"))
    bench2d_rows = _read_csv_dicts(os.path.join(RESULTS_DIR, "benchmark_2d_software.csv"))
    g2_rows = _read_csv_dicts(os.path.join(RESULTS_DIR, "graph2_quantization_error.csv"))
    g3_rows = _read_csv_dicts(os.path.join(RESULTS_DIR, "graph3_aggregation_correctness.csv"))
    g4_rows = _read_csv_dicts(os.path.join(RESULTS_DIR, "graph4_edge_case_boundaries.csv"))
    sec_rows = _read_csv_dicts(os.path.join(RESULTS_DIR, "graph5_protocol_validation.csv"))
    model_rows = _read_csv_dicts(os.path.join(RESULTS_DIR, "esp32_crossover_model.csv"))
    sens_rows = _read_csv_dicts(os.path.join(RESULTS_DIR, "esp32_crossover_sensitivity.csv"))

    # Quantization error empirical stats from graph2_quantization_error.csv
    q_errs = [abs(float(r["quantization_error_celsius"])) for r in g2_rows] if g2_rows else [0.0]
    max_q_err = max(q_errs)
    mean_q_err = statistics.mean(q_errs)

    # Determine observed Python crossover N from cross.py CSV
    py_cross_n = None
    py_cross_dec_ms = None
    py_cross_bsgs_ms = None
    for idx in range(len(cross_rows)):
        if all(float(cross_rows[k]["bsgs_ms"]) < float(cross_rows[k]["decrypt_each_ms"]) for k in range(idx, len(cross_rows))):
            py_cross_n = int(cross_rows[idx]["N"])
            py_cross_dec_ms = float(cross_rows[idx]["decrypt_each_ms"])
            py_cross_bsgs_ms = float(cross_rows[idx]["bsgs_ms"])
            break

    # Speedups & Latency stats from software_benchmark.csv
    sw_derived = []
    for r in sw_rows:
        n = int(r["N"])
        dec = float(r["decrypt_each_ms"])
        bsgs = float(r["bsgs_ms"])
        kang = float(r["kangaroo_ms"])
        sp_bsgs = round(dec / bsgs, 2) if bsgs > 0 else 0.0
        sp_kang = round(dec / kang, 2) if kang > 0 else 0.0
        sw_derived.append({
            **r,
            "speedup_bsgs_vs_dec": f"{sp_bsgs:.2f}x",
            "speedup_kang_vs_dec": f"{sp_kang:.2f}x",
            "hop1_cum_bytes": f"{210 * n:,}",
            "hop2_bytes": str(208 + (n + 7) // 8),
        })

    # ESP32 analytical model summary
    model_baseline_n = next((r["smallest_n_stays_faster"] for r in sens_rows if r["profile"] == "baseline"), "?")
    sens_vals = [r["smallest_n_stays_faster"] for r in sens_rows]
    sens_numeric = [int(v) for v in sens_vals if not v.startswith(">")]
    sens_exceeded = [r["profile"] for r in sens_rows if r["smallest_n_stays_faster"].startswith(">")]
    model_range_str = (
        f"N = {min(sens_numeric)} to >20 (numeric within N<=20: {min(sens_numeric)}..{max(sens_numeric)}; exceeded N=20: {', '.join(sens_exceeded)})"
        if sens_exceeded else
        f"N = {min(sens_numeric)} to N = {max(sens_numeric)}"
    )

    # Exact Pollard Kangaroo jump-table derivations
    kang_derivations = []
    for label, w_val, d_bits in [
        ("Temp N=1 (D=1,201)", 1201, 2),
        ("Temp N=10 (D=1,201)", 12001, 3),
        ("Temp N=100 (D=1,201)", 120001, 4),
        ("W = 2^12", 4096, 2),
        ("W = 2^16", 65536, 4),
        ("W = 2^20", 1048576, 6),
        ("W = 2^24", 16777216, 8),
    ]:
        jumps, _ = build_jump_table(k_jumps=20, w=w_val)
        mean_j = sum(jumps) / len(jumps)
        sqrt_w = math.ceil(math.sqrt(w_val))
        iter_cap = 8 * sqrt_w
        tot_jump_cap = 2 * iter_cap
        dp_prob = 1.0 / (1 << d_bits)
        expected_step_gap = 1 << d_bits
        kang_derivations.append({
            "label": label,
            "w": w_val,
            "sqrt_w": sqrt_w,
            "k_jumps": len(jumps),
            "min_jump": min(jumps),
            "max_jump": max(jumps),
            "mean_jump": round(mean_j, 2),
            "target_half_sqrt_w": round(0.5 * math.sqrt(w_val), 2),
            "d_bits": d_bits,
            "dp_prob": f"2^(-{d_bits}) = {dp_prob:.5f}",
            "expected_dp_spacing": expected_step_gap,
            "iter_cap": iter_cap,
            "total_jump_cap": tot_jump_cap,
            "sample_jumps": ", ".join(str(x) for x in jumps[:6]) + ", ..., " + ", ".join(str(x) for x in jumps[-2:]),
        })

    # Load docs/tables/table_a..f
    docs_tables = {}
    for key, fname in [
        ("table_a", "table_a_function_reference.csv"),
        ("table_b", "table_b_cryptographic_variables.csv"),
        ("table_c", "table_c_implementation_status.csv"),
        ("table_d", "table_d_edge_case_matrix.csv"),
        ("table_e", "table_e_authentication_attack_matrix.csv"),
        ("table_f", "table_f_security_assumptions.csv"),
    ]:
        hdr, rws = _read_csv_table(os.path.join(TABLES_DIR, fname))
        docs_tables[key] = {"headers": hdr, "rows": rws, "file": f"docs/tables/{fname}"}

    # Equations list with metadata
    eq_catalog = [
        ("Eq. 1", "eq_p256_curve.png", "NIST P-256 Weierstrass curve over GF(p)."),
        ("Eq. 2", "eq_p256_generator.png", "Base point G of prime order q."),
        ("Eq. 3", "eq_public_key.png", "ElGamal keypair relation Y = x * G."),
        ("Eq. 4", "eq_elgamal_enc.png", "Per-sensor Lifted ElGamal encryption with CSPRNG nonce r_i."),
        ("Eq. 5", "eq_elgamal_unmask.png", "Point unmasking C2_i - x*C1_i = M_i*G."),
        ("Eq. 6", "eq_encoding_c99.png", "Temperature fixed-point encoding into M_i in [100, 1300]."),
        ("Eq. 7", "eq_round_parity.png", "C99 lroundf round-away-from-zero rule."),
        ("Eq. 8", "eq_decoding_single.png", "Single-sensor temperature decoding."),
        ("Eq. 9", "eq_decoding_aggregate.png", "Aggregate mean temperature recovery from M_sum or shifted k."),
        ("Eq. 10", "eq_homomorphic_sum.png", "Untrusted homomorphic ciphertext addition across N active sensors."),
        ("Eq. 11", "eq_aggregate_unmask.png", "Decryptor unmasking yielding aggregate point P = M_sum * G."),
        ("Eq. 12", "eq_interval_shift.png", "Baseline subtraction shifting interval to [0, 1200*N] (Infinity if 0)."),
        ("Eq. 13", "eq_search_width.png", "General bounded ECDLP search width W = N*(D - 1) + 1."),
        ("Eq. 14", "eq_key_derivation.png", "HMAC-SHA256 stateless per-sensor key derivation."),
        ("Eq. 15", "eq_zt_tag.png", "Zero-Trust participation tag T_i over (sensor_id, epoch) ONLY."),
        ("Eq. 16", "eq_xor_mac.png", "256-bit XOR accumulation of active participation tags."),
        ("Eq. 17", "eq_hop1_mac.png", "Domain-1 HMAC authenticating Hop-1 packet (210 bytes)."),
        ("Eq. 18", "eq_hop2_mac.png", "Domain-2 HMAC authenticating Hop-2 frame (208 + ceil(N/8) bytes)."),
        ("Eq. 19", "eq_bsgs_m.png", "Optimal balanced BSGS baby-step count ceil(sqrt(W))."),
        ("Eq. 20", "eq_bsgs_giant.png", "BSGS giant-step iteration matching j*G = P' - i*(m*G)."),
        ("Eq. 21", "eq_bsgs_table_size.png", "12-byte sorted entry format; 208,333-entry .bin = 2,499,996 B."),
        ("Eq. 22", "eq_kangaroo_jump.png", "20-entry geometric jump-distance table around 0.5*sqrt(W)."),
        ("Eq. 23", "eq_kangaroo_avg_jump.png", "Arithmetic mean jump distance across J = 20 entries."),
        ("Eq. 24", "eq_kangaroo_selector.png", "Pseudorandom jump index selection (X mod 20 in EC vs SHA-256 in IntSim)."),
        ("Eq. 25", "eq_kangaroo_dp.png", "Distinguished-point predicate LSB_d(Trunc_32(SHA256(X_P))) == 0."),
        ("Eq. 26", "eq_kangaroo_collision.png", "Scalar recovery when tame and wild walks hit a shared DP."),
        ("Eq. 27", "eq_kangaroo_expected_steps.png", "Default Kangaroo loop iteration cap 8*ceil(sqrt(W)) (16*ceil(sqrt(W)) total jumps)."),
        ("Eq. 28", "eq_net_hop1.png", "Linear Hop-1 cumulative bandwidth across N sensor messages (210*N B)."),
        ("Eq. 29", "eq_net_hop2.png", "Hop-2 aggregate binary frame size 208 + ceil(N/8) B (excl. MQTT header)."),
        ("Eq. 30", "eq_net_wall.png", "512-byte Hop-2 payload frame limit yielding max N = 2,432 identities."),
        ("Eq. 31", "eq_crossover_rule.png", "Empirical crossover definition where aggregate stays strictly faster than Decrypt-Each."),
    ]
    for e in eq_catalog:
        pass  # paths built as os.path.join(EQ_DIR, e[1])

    # Figures catalog
    figures_catalog = [
        ("Figure 1", os.path.join(DOCS_FIGS_DIR, "diagram_a_architecture.png"), "Three-Tier Software System Architecture (Sensors, Untrusted Aggregator, Decryptor)."),
        ("Figure 2", os.path.join(DOCS_FIGS_DIR, "diagram_b_mathematics.png"), "Mathematical Pipeline from Temperature Encoding to Shifted Decrypted Point."),
        ("Figure 3", os.path.join(DOCS_FIGS_DIR, "diagram_c_authentication.png"), "Two-Hop Authentication Message Sequence & Replay Mitigation."),
        ("Figure 4", os.path.join(DOCS_FIGS_DIR, "diagram_d_infinity_edge_case.png"), "Point at Infinity (O) Edge-Case Short-Circuit Flow."),
        ("Figure 5", os.path.join(DOCS_FIGS_DIR, "graph1_fixed_point_encoding.png"), "Graph 1: Temperature Fixed-Point Encoding Linearity T vs M in [100, 1300]."),
        ("Figure 6", os.path.join(DOCS_FIGS_DIR, "graph2_quantization_error.png"), "Graph 2: Quantization Error Distribution Bounded by +-0.05 deg C."),
        ("Figure 7", os.path.join(DOCS_FIGS_DIR, "graph3_aggregation_correctness.png"), "Graph 3: Homomorphic Aggregation Correctness Across N = 1 to 100."),
        ("Figure 8", os.path.join(DOCS_FIGS_DIR, "graph4_edge_case_boundaries.png"), "Graph 4: Edge-Case Boundary Points Including Infinity (N=10, -40 deg C)."),
        ("Figure 9", os.path.join(DOCS_FIGS_DIR, "graph5_protocol_validation.png"), "Graph 5: Protocol Security Enforcement Across All 12 Scenarios (240 Executed Trials)."),
        ("Figure 10", os.path.join(BENCH_FIGS_DIR, "computational_crossover.png"), "Benchmark Figure: Python Software Latency Scaling & Fine-Grained N=1..15 Crossover."),
        ("Figure 11", os.path.join(BENCH_FIGS_DIR, "bandwidth_wall.png"), "Network Figure: Hop-1 Cumulative Traffic vs Hop-2 Frame (208 + ceil(N/8) B) and 512B Limit at N=2,432."),
        ("Figure 12", os.path.join(BENCH_FIGS_DIR, "zt_verification_breakdown.png"), "Pipeline Figure: Synthetic Software Scaling & Hop-2 Binary Composition (synthetic_scaling.csv)."),
        ("Figure 13", os.path.join(REPRO_FIGS_DIR, "fig4_memory_scaling.png"), "Data-Structure Figure: 12-Byte Table Footprints vs Plaintext Domain D (Arithmetic Size Only)."),
        ("Figure 14", os.path.join(REPRO_FIGS_DIR, "fig6_2d_feasibility_frontier.png"), "2D Frontier Figure: Empirical Python Software Measurement Coverage & Wide-Domain BSGS Sweep."),
        ("Figure 15", os.path.join(REPRO_FIGS_DIR, "fig7_bits_vs_bytes.png"), "Domain vs Wire Figure: Plaintext Bit-Width Exponential W Growth vs Fixed P-256 Packet Bytes."),
        ("Figure 16", os.path.join(REPRO_FIGS_DIR, "fig8_kangaroo_steps.png"), "Kangaroo Calibration Figure: Integer Simulator Scaling & Real P-256 EC Step-Cap Success Comparison."),
        ("Figure 17", os.path.join(REPRO_FIGS_DIR, "fig9_esp32_analytical_crossover.png"), "Separate ESP32 Analytical Model (NOT MEASURED): N=1..20 Crossover & 16-Profile Sensitivity Range."),
    ]

    # Raw log snippets
    raw_logs = {
        "machine_env": _read_text(os.path.join(LOGS_DIR, "machine_env.txt")),
        "pytest_all": _read_text(os.path.join(LOGS_DIR, "pytest_all.log")),
        "benchmark_software": _read_text(os.path.join(LOGS_DIR, "benchmark_software.raw.log")),
        "benchmark_2d_software": _read_text(os.path.join(LOGS_DIR, "benchmark_2d_software.raw.log")),
        "sweep": _read_text(os.path.join(LOGS_DIR, "sweep.raw.log")),
        "cross": _read_text(os.path.join(LOGS_DIR, "cross.raw.log")),
        "esp32_model": _read_text(os.path.join(LOGS_DIR, "esp32_crossover_model.log")),
    }

    # Summarize max measured software domain & aggregate range by participating nodes N + transmitted bytes
    def _is_f(val: str) -> bool:
        try:
            float(val)
            return True
        except (TypeError, ValueError):
            return False

    node_capacity_summary = []
    seen_ns = sorted({int(r["sensors_n"]) for r in cap2d_rows})
    for n_val in seen_ns:
        rows_n = [r for r in cap2d_rows if int(r["sensors_n"]) == n_val]
        dec_ok_rows = [r for r in rows_n if _is_f(r.get("dec_latency_ms", "")) and not str(r.get("dec_status", "")).startswith("0/")]
        bsgs_ok_rows = [r for r in rows_n if _is_f(r.get("bsgs_latency_ms", "")) and not str(r.get("bsgs_ok", "")).startswith("0/")]
        kang_ok_rows = [r for r in rows_n if _is_f(r.get("kang_latency_ms", "")) and not str(r.get("kang_ec_ok", "")).startswith("0/")]
        max_dec = max(dec_ok_rows, key=lambda x: int(x["domain_size_d"])) if dec_ok_rows else None
        max_bsgs = max(bsgs_ok_rows, key=lambda x: int(x["domain_size_d"])) if bsgs_ok_rows else None
        max_kang = max(kang_ok_rows, key=lambda x: int(x["domain_size_d"])) if kang_ok_rows else None
        hop2_b = 208 + math.ceil(n_val / 8)
        node_capacity_summary.append({
            "n": n_val,
            "hop1_cum_bytes": 210 * n_val,
            "hop2_bytes": hop2_b,
            "within_512b": "Yes (<=512B)" if hop2_b <= 512 else f"Over ({hop2_b}B>512B)",
            "temp_w": n_val * 1200 + 1,
            "dec_max": f"{max_dec['bit_width']}b (W={int(max_dec['search_width_w']):,})" if max_dec else "LUT RAM Cap",
            "bsgs_max": f"{max_bsgs['bit_width']}b (W={int(max_bsgs['search_width_w']):,})" if max_bsgs else "GS Cap",
            "kang_max": f"{max_kang['bit_width']}b (W={int(max_kang['search_width_w']):,}, {max_kang.get('kang_jumps','?')} ops)" if max_kang else "Step/Budget Cap",
        })

    return {
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "pytest": _parse_pytest_xml(),
        "bsgs_bin": _compute_bsgs_verify_stats(),
        "deleted_claims": DELETED_CLAIMS_AUDIT,
        "sw_rows": sw_derived,
        "cross_rows": cross_rows,
        "py_cross_n": py_cross_n,
        "py_cross_dec_ms": py_cross_dec_ms,
        "py_cross_bsgs_ms": py_cross_bsgs_ms,
        "dom_rows": dom_rows,
        "kcap_rows": kcap_rows,
        "int_rows": int_rows,
        "syn_rows": syn_rows,
        "cap2d_rows": cap2d_rows,
        "bench2d_rows": bench2d_rows,
        "node_capacity_summary": node_capacity_summary,
        "g3_rows": g3_rows,
        "g4_rows": g4_rows,
        "sec_rows": sec_rows,
        "max_q_err": max_q_err,
        "mean_q_err": mean_q_err,
        "model_label": MODEL_LABEL,
        "model_timings": ESP32_OPERATION_TIMINGS_MS,
        "model_rows": model_rows,
        "sens_rows": sens_rows,
        "model_baseline_n": model_baseline_n,
        "model_range_str": model_range_str,
        "kang_derivations": kang_derivations,
        "docs_tables": docs_tables,
        "eq_catalog": eq_catalog,
        "eq_dir": EQ_DIR,
        "figures_catalog": figures_catalog,
        "raw_logs": raw_logs,
    }
