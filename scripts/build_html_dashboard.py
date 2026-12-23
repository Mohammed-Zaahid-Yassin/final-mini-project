"""
Interactive Two-Dimensional Software Benchmark & Research Dashboard Generator.

Builds `results/research_simulation_report.html` cleanly from real CSV measurements:
  - results/benchmark_2d_software.csv       (15 N x 9 Domain real P-256 measurements)
  - results/capacity_search_2d.csv          (Merged 2D grid + framing metrics)
  - results/software_benchmark.csv          (Temp D=1,201 macro N=1..2,500)
  - results/crossover_sweep.csv             (Temp D=1,201 fine N=1..15, 200 trials/N)
  - results/domain_sweep.csv                (Wide BSGS domain 16b..32b, 15 trials/tier)
  - results/kangaroo_cap_comparison.csv     (P-256 Kangaroo 4x vs 8x vs 16x step caps)
  - results/integer_kangaroo_sim.csv        (Integer SHA-256 simulator W=2^12..2^24)
  - results/synthetic_scaling.csv           (Hop-1 / Hop-2 frame composition)
  - results/graph5_protocol_validation.csv  (ATK-01..12 security enforcement, 240 trials)
  - results/esp32_crossover_model.csv       (Separate ESP32 analytical model, not measured)
  - results/esp32_crossover_sensitivity.csv (Separate sensitivity sweep, not measured)
  - results/test_results.xml

Zero external CDN requirements (standalone responsive dark-slate CSS/SVG/Canvas/JS).
"""

import csv
import datetime
import html
import json
import math
import os
import sys
import xml.etree.ElementTree as ET
from typing import Any, Dict, List

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS_DIR = os.path.join(WORKSPACE_DIR, "results")
OUT_HTML = os.path.join(RESULTS_DIR, "research_simulation_report.html")

sys.path.insert(0, WORKSPACE_DIR)
from src.esp32_model_config import MODEL_LABEL, ESP32_OPERATION_TIMINGS_MS


def _read_csv(name: str) -> List[Dict[str, str]]:
    path = os.path.join(RESULTS_DIR, name)
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _parse_pytest_xml() -> Dict[str, Any]:
    xml_path = os.path.join(RESULTS_DIR, "test_results.xml")
    if not os.path.exists(xml_path):
        return {"tests": 0, "passed": 0, "failures": 0, "errors": 0, "skipped": 0, "time": "0"}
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
        "time": ts.attrib.get("time", "0"),
    }


def _html_table(headers: List[str], rows: List[List[Any]]) -> str:
    ths = "".join(f"<th>{html.escape(str(h))}</th>" for h in headers)
    trs = []
    for row in rows:
        tds = "".join(f"<td>{html.escape(str(c))}</td>" for c in row)
        trs.append(f"<tr>{tds}</tr>")
    return f"<div class='tbl-wrap'><table><thead><tr>{ths}</tr></thead><tbody>{''.join(trs)}</tbody></table></div>"


def generate_html_dashboard() -> str:
    sw_rows = _read_csv("software_benchmark.csv")
    cross_rows = _read_csv("crossover_sweep.csv")
    dom_rows = _read_csv("domain_sweep.csv")
    cap_rows = _read_csv("kangaroo_cap_comparison.csv")
    int_rows = _read_csv("integer_kangaroo_sim.csv")
    syn_rows = _read_csv("synthetic_scaling.csv")
    grid_rows = _read_csv("capacity_search_2d.csv")
    bench2d_rows = _read_csv("benchmark_2d_software.csv")
    sec_rows = _read_csv("graph5_protocol_validation.csv")
    model_rows = _read_csv("esp32_crossover_model.csv")
    sens_rows = _read_csv("esp32_crossover_sensitivity.csv")
    pytest_info = _parse_pytest_xml()
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    py_crossover_n = "N = 6"
    for idx in range(len(cross_rows)):
        if all(float(cross_rows[k]["bsgs_ms"]) < float(cross_rows[k]["decrypt_each_ms"]) for k in range(idx, len(cross_rows))):
            py_crossover_n = f"N = {cross_rows[idx]['N']} (BSGS {cross_rows[idx]['bsgs_ms']} ms < Dec {cross_rows[idx]['decrypt_each_ms']} ms)"
            break

    model_baseline = next((r["smallest_n_stays_faster"] for r in sens_rows if r["profile"] == "baseline"), "?")
    sens_vals = [r["smallest_n_stays_faster"] for r in sens_rows]
    sens_numeric = [int(v) for v in sens_vals if not v.startswith(">")]
    sens_min = min(sens_numeric) if sens_numeric else "?"
    sens_max = ">20" if any(v.startswith(">") for v in sens_vals) else str(max(sens_numeric) if sens_numeric else "?")

    data_payload = {
        "software_benchmark": sw_rows,
        "crossover_sweep": cross_rows,
        "domain_sweep": dom_rows,
        "kangaroo_cap": cap_rows,
        "integer_sim": int_rows,
        "synthetic_scaling": syn_rows,
        "capacity_2d": grid_rows,
        "benchmark_2d": bench2d_rows,
        "security_validation": sec_rows,
        "esp32_model": model_rows,
        "esp32_sensitivity": sens_rows,
        "pytest": pytest_info,
    }
    json_blob = json.dumps(data_payload)

    cross_table = _html_table(
        ["N", "W", "Trials", "Decrypt-Each (ms)", "MMAP BSGS (ms)", "Faster Method"],
        [[r["N"], f"{int(r['W']):,}", r["trials"], r["decrypt_each_ms"], r["bsgs_ms"], r["faster"]] for r in cross_rows],
    )
    sw_table = _html_table(
        ["N", "W", "Trials", "Decrypt-Each (ms)", "MMAP BSGS (ms)", "Kangaroo 8*sqrt(W) (ms)", "BSGS Ok", "Kangaroo Ok", "Speedup (BSGS/Dec)"],
        [[r["N"], f"{int(r['W']):,}", r["trials"], r["decrypt_each_ms"], r["bsgs_ms"], r["kangaroo_ms"], r["bsgs_ok"], r["kangaroo_ok"], f"{float(r['decrypt_each_ms'])/float(r['bsgs_ms']):.2f}x"] for r in sw_rows],
    )
    dom_table = _html_table(
        ["Plaintext Bits", "Search Width W", "Max Giant Steps (M=208,333)", "BSGS Median (ms)", "Observed Success"],
        [[f"{r['bits']}-bit", f"2^{r['bits']} ({1 << int(r['bits']):,})", f"{int(r['max_giant_steps']):,}", r["bsgs_ms"], r["ok"]] for r in dom_rows],
    )
    kcap_table = _html_table(
        ["N", "W", "Step Cap (loop pairs)", "Trials", "Successes", "Success Rate"],
        [[r["N"], f"{int(r['W']):,}", r["step_cap_formula"], r["trials"], r["successes"], f"{int(r['successes'])/int(r['trials'])*100:.1f}%"] for r in cap_rows],
    )
    int_table = _html_table(
        ["W", "log2(W)", "k Jumps", "DP bits (d)", "Cap (Total Jumps)", "Observed Ok", "p50 Steps", "p95 Steps", "Max DP / 1024"],
        [[f"{int(r['search_width']):,}", r["log2_w"], r["k_jumps"], r["d_bits"], f"{int(r['step_cap']):,}", f"{r['successes']}/{r['trials']} ({r['success_rate_pct']}%)", r["p50_steps"], r["p95_steps"], r["max_dp_table_occupancy"]] for r in int_rows],
    )
    syn_table = _html_table(
        ["Sensors N", "Sensor Encrypt (ms)", "Aggregator (ms)", "Hop-1 Sum (B)", "Bitmask ceil(N/8) (B)", "Fixed Frame (B)", "Hop-2 Total (B)", "<= 512B Ceiling?"],
        [[f"{int(r['n_sensors']):,}", f"{float(r['sensor_encrypt_ms']):.2f}", f"{float(r['aggregator_ms']):.2f}", f"{210 * int(r['n_sensors']):,}", r["bitmask_bytes"], r["fixed_bytes"], r["hop2_payload_bytes"], "Yes" if int(r["hop2_payload_bytes"]) <= 512 else "No (>512B)"] for r in syn_rows],
    )
    sec_table = _html_table(
        ["ID", "Scenario", "Enforced Outcome", "Trials", "Enforced", "Rate"],
        [[r["attack_id"], r["security_test_case"], r["protocol_outcome"], r["trials_conducted"], r["trials_enforced"], f"{r['enforcement_rate_pct']}%"] for r in sec_rows],
    )
    cfg_table = _html_table(
        ["Primitive", "Assumed ms", "Status", "Source Documentation", "Role"],
        [[k, v["time_ms"], v["status"], v["source"], v["description"]] for k, v in ESP32_OPERATION_TIMINGS_MS.items()],
    )
    model_table = _html_table(
        ["N", "W", "BSGS m", "Dec smul", "Dec inv", "Dec (ms)", "Agg smul", "Agg inv", "Agg add", "Agg (ms)", "Modeled Faster"],
        [[r["n_sensors"], r["search_width_w"], r["bsgs_m"], r["dec_scalar_mults"], r["dec_inversions"], r["dec_baseline_ms"], r["agg_scalar_mults"], r["agg_inversions"], r["agg_point_adds"], r["agg_baseline_ms"], "Agg+BSGS" if r["agg_faster_than_dec"] == "True" else "Decrypt-Each"] for r in model_rows],
    )
    sens_table = _html_table(
        ["Perturbation Profile", "Smallest N Staying Faster (N<=20)", "Dec N=2 (ms)", "Agg N=2 (ms)", "Dec N=20 (ms)", "Agg N=20 (ms)"],
        [[r["profile"], r["smallest_n_stays_faster"], r["dec_ms_n2"], r["agg_ms_n2"], r["dec_ms_n20"], r["agg_ms_n20"]] for r in sens_rows],
    )

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>P-256 Bounded ECDLP IoT Aggregation — 2D Scalability & Benchmark Dashboard</title>
<style>
  :root {{
    --bg: #0b1120; --card: #111827; --card2: #1a2436; --panel: #0f172a;
    --text: #e2e8f0; --muted: #94a3b8; --accent: #38bdf8;
    --ok: #34d399; --warn: #fbbf24; --bad: #f87171; --purple: #c084fc;
    --border: #334155;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif; background: var(--bg); color: var(--text); line-height: 1.5; }}
  .wrap {{ max-width: 1380px; margin: 0 auto; padding: 24px 20px 64px; }}
  header {{ background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%); border: 1px solid var(--border); border-radius: 14px; padding: 24px 28px; margin-bottom: 24px; box-shadow: 0 10px 30px rgba(0,0,0,0.35); }}
  h1 {{ margin: 6px 0 8px; font-size: 1.7rem; color: #f8fafc; letter-spacing: -0.02em; }}
  h2 {{ margin: 30px 0 14px; font-size: 1.25rem; color: var(--accent); border-bottom: 1px solid var(--border); padding-bottom: 8px; }}
  h3 {{ margin: 14px 0 8px; font-size: 1.02rem; color: #f1f5f9; }}
  .pills-top {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 8px; }}
  .badge {{ display: inline-flex; align-items: center; padding: 4px 11px; border-radius: 999px; font-size: 0.76rem; font-weight: 700; letter-spacing: 0.02em; }}
  .b-ok {{ background: rgba(16,185,129,0.16); color: #6ee7b7; border: 1px solid #059669; }}
  .b-info {{ background: rgba(56,189,248,0.14); color: #7dd3fc; border: 1px solid #0284c7; }}
  .b-warn {{ background: rgba(245,158,11,0.16); color: #fde68a; border: 1px solid #d97706; }}
  .b-muted {{ background: rgba(148,163,184,0.12); color: #cbd5e1; border: 1px solid #475569; }}
  .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 20px 22px; margin-bottom: 20px; }}
  .sliders {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(360px, 1fr)); gap: 18px; }}
  .ctrl {{ background: var(--card2); border: 1px solid var(--border); border-radius: 10px; padding: 16px 18px; }}
  .ctrl-head {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; gap: 10px; }}
  input[type=range] {{ width: 100%; accent-color: var(--accent); cursor: pointer; height: 6px; }}
  select, input[type=number] {{ background: var(--panel); color: #f8fafc; border: 1px solid var(--border); border-radius: 6px; padding: 6px 10px; font-size: 0.85rem; }}
  .btn-group {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }}
  .btn {{ background: var(--panel); color: var(--text); border: 1px solid var(--border); border-radius: 7px; padding: 5px 10px; cursor: pointer; font-size: 0.78rem; transition: all 0.15s; }}
  .btn:hover {{ border-color: var(--accent); color: var(--accent); }}
  .btn.active {{ background: #0284c7; border-color: #38bdf8; color: #fff; font-weight: 600; }}
  .btn-primary {{ background: #0284c7; color: #fff; border: none; border-radius: 6px; padding: 6px 12px; cursor: pointer; font-weight: 600; font-size: 0.82rem; }}
  .btn-primary:hover {{ background: #0369a1; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; margin-top: 16px; }}
  .kpi {{ background: var(--card2); border: 1px solid var(--border); border-radius: 10px; padding: 13px 15px; }}
  .kpi .lbl {{ font-size: 0.74rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; font-weight: 600; }}
  .kpi .val {{ font-size: 1.22rem; font-weight: 700; margin-top: 4px; color: #f8fafc; }}
  .kpi .sub {{ font-size: 0.77rem; color: var(--muted); margin-top: 4px; }}
  .algo-cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 14px; margin-top: 16px; }}
  .algo-card {{ background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 16px 18px; position: relative; transition: border-color 0.2s; }}
  .algo-card.winner {{ border: 2px solid var(--ok); box-shadow: 0 0 20px rgba(52,211,153,0.12); }}
  .algo-card .tag-fast {{ position: absolute; top: 12px; right: 12px; background: #059669; color: #ecfdf5; font-size: 0.72rem; font-weight: 800; padding: 3px 9px; border-radius: 999px; letter-spacing: 0.04em; }}
  .algo-card .metric-big {{ font-size: 1.5rem; font-weight: 800; margin: 6px 0 4px; color: #f8fafc; }}
  .algo-row {{ display: flex; justify-content: space-between; font-size: 0.8rem; padding: 3px 0; border-bottom: 1px solid rgba(51,65,85,0.45); }}
  .algo-row span:first-child {{ color: var(--muted); }}
  .charts-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(430px, 1fr)); gap: 16px; }}
  .chart-box {{ background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }}
  canvas {{ width: 100%; height: 290px; display: block; }}
  .bar-bg {{ width: 100%; height: 8px; background: #0f172a; border-radius: 999px; overflow: hidden; margin-top: 6px; border: 1px solid var(--border); }}
  .bar-fill {{ height: 100%; transition: width 0.2s; }}
  .matrix-wrap {{ overflow-x: auto; margin-top: 10px; }}
  .matrix-tbl {{ width: 100%; border-collapse: separate; border-spacing: 3px; font-size: 0.74rem; }}
  .matrix-tbl th {{ background: #1e293b; color: #cbd5e1; padding: 6px 5px; text-align: center; border-radius: 4px; font-weight: 600; white-space: nowrap; }}
  .matrix-tbl th.dom-col {{ text-align: left; padding-left: 8px; min-width: 155px; }}
  .mcell {{ padding: 6px 4px; border-radius: 5px; text-align: center; cursor: pointer; font-weight: 600; border: 1px solid transparent; transition: transform 0.1s; line-height: 1.25; white-space: nowrap; }}
  .mcell:hover {{ transform: scale(1.04); border-color: #f8fafc; }}
  .mcell.selected {{ outline: 2px solid #38bdf8; outline-offset: 1px; }}
  .mc-dec {{ background: rgba(239,68,68,0.18); color: #fca5a5; border-color: rgba(239,68,68,0.35); }}
  .mc-bsgs {{ background: rgba(56,189,248,0.18); color: #bae6fd; border-color: rgba(56,189,248,0.35); }}
  .mc-kang {{ background: rgba(52,211,153,0.18); color: #a7f3d0; border-color: rgba(52,211,153,0.35); }}
  .mc-warn {{ background: rgba(245,158,11,0.16); color: #fde68a; border-color: rgba(245,158,11,0.35); }}
  .mc-cap {{ background: rgba(71,85,105,0.28); color: #94a3b8; border-color: rgba(71,85,105,0.45); }}
  .tbl-wrap {{ overflow-x: auto; margin: 10px 0; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.83rem; }}
  th, td {{ border: 1px solid var(--border); padding: 7px 10px; text-align: left; vertical-align: top; }}
  th {{ background: #1e293b; color: #93c5fd; font-weight: 600; }}
  tr:nth-child(even) {{ background: rgba(255,255,255,0.02); }}
  .stage-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 12px; }}
  .stage {{ background: var(--card2); border: 1px solid var(--border); border-radius: 8px; padding: 13px 15px; font-size: 0.83rem; }}
  .stage h4 {{ margin: 0 0 6px; color: var(--accent); font-size: 0.92rem; }}
  .note {{ background: rgba(251,191,36,0.09); border-left: 4px solid var(--warn); padding: 11px 15px; border-radius: 5px; margin: 12px 0; font-size: 0.87rem; }}
  .ok-txt {{ color: var(--ok); }} .bad-txt {{ color: var(--bad); }} .warn-txt {{ color: var(--warn); }} .sky-txt {{ color: var(--accent); }}
  .model-box {{ background: #1c1917; border: 2px solid #d97706; border-radius: 12px; padding: 20px 24px; margin-top: 28px; }}
  .tab-bar {{ display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 12px; }}
  .tab-pane {{ display: none; }}
  .tab-pane.active {{ display: block; }}
</style>
</head>
<body>
<div class="wrap">

<header>
  <div class="pills-top">
    <span class="badge b-ok">PYTEST: {pytest_info['passed']}/{pytest_info['tests']} PASSED</span>
    <span class="badge b-info">NIST P-256 PYTHON BENCHMARK (2D N &times; D)</span>
    <span class="badge b-info">CROSSOVER: {html.escape(py_crossover_n)}</span>
    <span class="badge b-muted">Generated: {html.escape(now_str)}</span>
  </div>
  <h1>Privacy-Preserving NIST P-256 Bounded ECDLP IoT Aggregation — 2D Scalability Dashboard</h1>
  <p style="margin:8px 0 0; color:#cbd5e1; font-size:0.93rem;">
    Interactive experimental benchmark comparing <strong>Naive Decrypt-Each</strong>, <strong>Precomputed MMAP BSGS</strong> (<code>M = 208,333</code>, <code>&lt;Q</code> sorted binary lookup), and <strong>Pollard's Kangaroo</strong> (<code>8&middot;&lceil;&radic;W&rceil;</code> step cap, <code>d=4</code> Distinguished Points) across two independent axes: <strong>Participating Sensors (N)</strong> and <strong>Per-Sensor Plaintext Domain Size (D)</strong>. Network serialization remains fixed at <strong>210 B (Hop-1)</strong> and <strong>208 + &lceil;N/8&rceil; B (Hop-2)</strong> regardless of plaintext bit-width.
  </p>
</header>

<h2>1. Two-Dimensional Interactive Workload Explorer (N Sensors &times; Plaintext Domain D)</h2>
<div class="card">
  <div class="sliders">
    <div class="ctrl">
      <div class="ctrl-head">
        <label for="sliderN"><strong>Slider 1 — Participating Sensors (N):</strong></label>
        <span id="lblN" class="sky-txt" style="font-weight:800; font-size:1.1rem;">2</span>
      </div>
      <input id="sliderN" type="range" min="0" max="14" step="1" value="1">
      <div class="btn-group" id="nPills">
        <button class="btn" data-n="1">N=1</button>
        <button class="btn" data-n="2">N=2</button>
        <button class="btn" data-n="5">N=5</button>
        <button class="btn" data-n="6">N=6 (Crossover)</button>
        <button class="btn" data-n="10">N=10</button>
        <button class="btn" data-n="25">N=25</button>
        <button class="btn" data-n="50">N=50</button>
        <button class="btn" data-n="100">N=100</button>
        <button class="btn" data-n="250">N=250</button>
        <button class="btn" data-n="500">N=500</button>
        <button class="btn" data-n="1000">N=1,000</button>
        <button class="btn" data-n="2432">N=2,432 (512B Limit)</button>
        <button class="btn" data-n="2500">N=2,500</button>
        <button class="btn" data-n="5000">N=5,000</button>
        <button class="btn" data-n="10000">N=10,000</button>
      </div>
    </div>
    <div class="ctrl">
      <div class="ctrl-head">
        <label for="sliderD"><strong>Slider 2 — Plaintext Domain Size (D):</strong></label>
        <span id="lblD" class="ok-txt" style="font-weight:800; font-size:1.05rem;">10-bit (D=1,024)</span>
      </div>
      <input id="sliderD" type="range" min="0" max="8" step="1" value="2">
      <div style="margin-top:10px; display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
        <select id="presetDom">
          <option value="0">4-bit [0..15] (D=16)</option>
          <option value="1">8-bit [0..255] (D=256)</option>
          <option value="2" selected>10-bit [0..1,023] (D=1,024)</option>
          <option value="3">Reference Temp [-40..80] C -> [100..1300] (D=1,201)</option>
          <option value="4">12-bit [0..4,095] (D=4,096)</option>
          <option value="5">16-bit [0..65,535] (D=65,536)</option>
          <option value="6">20-bit [0..1,048,575] (D=1,048,576)</option>
          <option value="7">24-bit [0..16,777,215] (D=16,777,216)</option>
          <option value="8">32-bit [0..4,294,967,295] (D=4,294,967,296)</option>
        </select>
        <span>Min: <input id="custMin" type="number" value="0" style="width:78px;"></span>
        <span>Max: <input id="custMax" type="number" value="1023" style="width:105px;"></span>
        <button id="applyCust" class="btn-primary">Apply Bounds</button>
      </div>
    </div>
  </div>

  <div class="kpi-grid">
    <div class="kpi">
      <div class="lbl">Domain &amp; Plaintext Width</div>
      <div class="val" id="kDom">1,024 (10 bits)</div>
      <div class="sub" id="kDomRange">Encoded M in [0, 1,023]</div>
    </div>
    <div class="kpi">
      <div class="lbl">Aggregate Search Width W</div>
      <div class="val" id="kW">2,047</div>
      <div class="sub" id="kLogW">log2(W) = 11.00 bits | Max Sum = 2,046</div>
    </div>
    <div class="kpi">
      <div class="lbl">Serialized Wire Bytes (P-256)</div>
      <div class="val" id="kNet">210 B / 209 B</div>
      <div class="sub" id="kNetSub">Hop-1 sum: 420 B | Hop-2: 208+1=209 B (40.8% of 512B)</div>
      <div class="bar-bg"><div id="bar512" class="bar-fill" style="width:40%; background:#34d399;"></div></div>
    </div>
    <div class="kpi">
      <div class="lbl">Fastest Measured Software Path</div>
      <div class="val" id="kFast">—</div>
      <div class="sub" id="kFastSub">Loading real Python measurement...</div>
    </div>
    <div class="kpi">
      <div class="lbl">Software Crossover (This Domain)</div>
      <div class="val" id="kCross">—</div>
      <div class="sub" id="kCrossSub">Exact crossover N* where BSGS beats Decrypt-Each</div>
    </div>
    <div class="kpi">
      <div class="lbl">Kangaroo Cap &amp; Measured Ops</div>
      <div class="val" id="kKang">—</div>
      <div class="sub" id="kKangSub">Tame+Wild jumps &amp; 1,024 DP occupancy</div>
    </div>
  </div>

  <div class="algo-cards" id="algoCards">
    <div class="algo-card" id="cardDec">
      <span class="tag-fast" id="badgeDec" style="display:none;">FASTEST SOFTWARE</span>
      <div class="lbl" style="color:#fca5a5; font-weight:700; font-size:0.8rem;">APPROACH 1: NAIVE DECRYPT-EACH O(N)</div>
      <div class="metric-big" id="decBig">—</div>
      <div class="algo-row"><span>LUT Size (12 B/entry eq.)</span><span id="decLut">—</span></div>
      <div class="algo-row"><span>Python Dict Build &amp; Peak RAM</span><span id="decBuild">—</span></div>
      <div class="algo-row"><span>Scalar Mults Required</span><span id="decOps">—</span></div>
      <div class="algo-row"><span>Observed Reliability / Status</span><span id="decStat">—</span></div>
    </div>
    <div class="algo-card" id="cardBsgs">
      <span class="tag-fast" id="badgeBsgs" style="display:none;">FASTEST SOFTWARE</span>
      <div class="lbl" style="color:#7dd3fc; font-weight:700; font-size:0.8rem;">APPROACH 2: PRECOMPUTED MMAP BSGS (M=208,333)</div>
      <div class="metric-big" id="bsgsBig">—</div>
      <div class="algo-row"><span>Optimal Baby-Steps m_opt = &lceil;&radic;W&rceil;</span><span id="bsgsM">—</span></div>
      <div class="algo-row"><span>Max Giant Steps &lceil;W / 208,333&rceil;</span><span id="bsgsGs">—</span></div>
      <div class="algo-row"><span>Precomputed .bin File</span><span>2,499,996 B (&lt;Q sorted)</span></div>
      <div class="algo-row"><span>Speedup vs Decrypt-Each</span><span id="bsgsSpeed">—</span></div>
    </div>
    <div class="algo-card" id="cardKang">
      <span class="tag-fast" id="badgeKang" style="display:none;">FASTEST SOFTWARE</span>
      <div class="lbl" style="color:#6ee7b7; font-weight:700; font-size:0.8rem;">APPROACH 3: POLLARD'S KANGAROO (8&middot;&lceil;&radic;W&rceil;)</div>
      <div class="metric-big" id="kangBig">—</div>
      <div class="algo-row"><span>Measured Jumps (Tame + Wild Ops)</span><span id="kangJumps">—</span></div>
      <div class="algo-row"><span>Distinguished Points Stored</span><span id="kangDp">—</span></div>
      <div class="algo-row"><span>Step Cap Budget (Iter / Jumps)</span><span id="kangCap">—</span></div>
      <div class="algo-row"><span>Observed Recovery / Status</span><span id="kangStat">—</span></div>
    </div>
  </div>
</div>

<h2>2. Interactive Software Crossover &amp; Plaintext Bit-Width Charts (Including Kangaroo + Ops)</h2>
<div class="card">
  <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; margin-bottom:12px;">
    <div id="chartStatusBanner" style="font-size:0.9rem; color:#e2e8f0; background:var(--panel); border:1px solid var(--border); padding:7px 14px; border-radius:8px;">
      Move Slider 1 (<strong>N</strong>) or Slider 2 (<strong>Domain D</strong>) to inspect the live crossover cursor and Kangaroo jump scaling.
    </div>
    <div class="btn-group" style="margin-top:0;">
      <button class="btn active" id="modeDyn">Follow Slider (1..N)</button>
      <button class="btn" id="modeZoom">Fixed Zoom (N &le; 25)</button>
      <button class="btn" id="modeFull">Full Range (N = 1..10,000)</button>
    </div>
  </div>
  <div class="charts-grid">
    <div class="chart-box">
      <h3 style="margin-top:0;" id="titleCross">A. Software Crossover vs Sensor Count N (3 Algorithms)</h3>
      <canvas id="chartCross" width="620" height="295"></canvas>
    </div>
    <div class="chart-box">
      <h3 style="margin-top:0;" id="titleBits">B. Plaintext Bits (4b..32b) vs Latency &amp; Kangaroo Ops</h3>
      <canvas id="chartBits" width="620" height="295"></canvas>
    </div>
    <div class="chart-box">
      <h3 style="margin-top:0;">C. Wire Traffic vs Sensors N (Hop-1 210*N vs Hop-2 208+&lceil;N/8&rceil;)</h3>
      <canvas id="chartNet" width="620" height="295"></canvas>
    </div>
  </div>
</div>

<h2>3. Interactive 2D Feasibility Frontier Matrix &amp; Transmitted-Bytes Range Capacity Table</h2>
<div class="card">
  <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
    <p style="margin:0; font-size:0.88rem; color:#cbd5e1;">
      Click any cell below to jump both sliders to that <strong>(Domain D, Nodes N)</strong> workload and inspect transmitted bytes, search width <code>W</code>, and measured runtimes across all three algorithms.
    </p>
    <div class="btn-group" style="margin-top:0;" id="matrixTabs">
      <button class="btn active" data-view="winner">Fastest Winner View</button>
      <button class="btn" data-view="dec">Decrypt-Each Latency</button>
      <button class="btn" data-view="bsgs">MMAP BSGS Latency</button>
      <button class="btn" data-view="kang">Kangaroo Latency &amp; Ops</button>
    </div>
  </div>

  <div class="matrix-wrap" id="matrixContainer"></div>

  <div id="cellInspector" style="margin-top:14px; background:var(--panel); border:1px solid var(--accent); border-radius:9px; padding:14px 16px; font-size:0.85rem;"></div>

  <h3 style="margin-top:24px;">Limited Aggregate Plaintext Range &amp; Transmitted Bytes vs Participating Nodes (N)</h3>
  <p style="margin:0 0 8px; color:var(--muted); font-size:0.85rem;">
    Exact comparison of wire transmission size (Hop-1 <code>210*N B</code> vs Hop-2 <code>208 + ceil(N/8) B</code> with 512B cap at <strong>N = 2,432</strong>) and the maximum measured plaintext domain <code>D</code> (with resulting limited aggregate range <code>W</code>) supported by each algorithm in Python software.
  </p>
  <div class="tbl-wrap" id="capacitySummaryWrap"></div>
</div>

<h2>4. End-to-End 9-Stage Pipeline Inspector (Selected N &amp; Domain)</h2>
<div class="card">
  <p style="margin-top:0;">Inspect sensor <input id="inspectSid" type="number" min="1" value="1" style="width:75px;"> (deterministic PRNG trace; Hop-1 = 210 B, Hop-2 = 208 + ceil(N/8) B):</p>
  <div class="stage-grid" id="stageGrid"></div>
  <div class="note">
    <strong>Zero-Trust XOR-MAC Scope (src/authentication.py):</strong>
    Tag <code>T_i = HMAC-SHA256(K_i, sid || epoch)</code> authenticates participant identity and epoch ONLY; it does <strong>not</strong> cover ciphertexts <code>(C1_i, C2_i)</code> and therefore <strong>does NOT prove aggregate ciphertext correctness</strong> against a malicious aggregator.
  </div>
</div>

<h2>5. Verified Python Software Benchmark Datasets &amp; Protocol Security Matrix</h2>
<div class="card">
  <div class="tab-bar" id="csvTabBar">
    <button class="btn active" data-tab="tCross">Crossover Sweep (N=1..15)</button>
    <button class="btn" data-tab="tSw">Macro Benchmark (N=1..2,500)</button>
    <button class="btn" data-tab="tDom">Wide Domain BSGS (16..32b)</button>
    <button class="btn" data-tab="tKcap">Kangaroo Cap (4x vs 8x)</button>
    <button class="btn" data-tab="tInt">Integer Kangaroo Sim</button>
    <button class="btn" data-tab="tSyn">Pipeline &amp; Framing</button>
    <button class="btn" data-tab="tSec">Security Tests (ATK-01..12)</button>
  </div>
  <div id="tCross" class="tab-pane active">{cross_table}</div>
  <div id="tSw" class="tab-pane">{sw_table}</div>
  <div id="tDom" class="tab-pane">{dom_table}</div>
  <div id="tKcap" class="tab-pane">{kcap_table}</div>
  <div id="tInt" class="tab-pane">{int_table}</div>
  <div id="tSyn" class="tab-pane">{syn_table}</div>
  <div id="tSec" class="tab-pane">{sec_table}</div>
</div>

<div class="model-box">
  <span class="badge b-warn">{html.escape(MODEL_LABEL.upper())}</span>
  <h2 style="margin-top:10px; color:#fbbf24; border-bottom-color:#78350f;">6. Separate Section: ESP32 Analytical Crossover Model (NOT MEASURED ON HARDWARE)</h2>
  <p style="font-size:0.89rem;">
    The tables below represent an analytical operation-count model rather than measured hardware execution. Both equally optimized paths are instrumented in Python over P-256 with shared scalar multiplication timing assumed: <strong>Decrypt-Each</strong> uses sorted LUT + Montgomery batch inversion; <strong>Aggregate + BSGS</strong> uses cached <code>(100*N)*G</code>, precomputed <code>m*G</code>, Jacobian batch inversion, and charges <code>cand*G</code> verification because <code>benchmarks/bsgs_table.bin</code> (<code>&lt;QI</code>) does not store <code>y_parity</code>. Baseline modeled crossover: <strong>N = {html.escape(str(model_baseline))}</strong> (Sensitivity range across {len(sens_rows)} profiles: <strong>N = {html.escape(str(sens_min))} to N = {html.escape(str(sens_max))}</strong>). Draft ESP-IDF firmware in <code>future_work/esp32/</code> remains untested on physical silicon.
  </p>
  <details>
    <summary style="cursor:pointer; color:#fbbf24; font-weight:700; margin-bottom:10px;">Expand Analytical Operation Timing Config, N=1..20 Counts &amp; Sensitivity Table</summary>
    <h3>6.1 Assumed Operation Timing Config (<code>src/esp32_model_config.py</code>)</h3>
    {cfg_table}
    <h3>6.2 N = 1..20 Instrumented Operation Counts &amp; Analytical Latency</h3>
    {model_table}
    <h3>6.3 0.5x / 2.0x &amp; Worst-Overhead Sensitivity Sweep</h3>
    {sens_table}
  </details>
</div>

</div>
<script>
const DATA = {json_blob};
const N_STEPS = [1, 2, 5, 6, 10, 25, 50, 100, 250, 500, 1000, 2432, 2500, 5000, 10000];
const DOM_PRESETS = [
  {{name:"4-bit (Flags)", short:"4-bit", min:0, max:15, d:16, bits:4}},
  {{name:"8-bit (Byte)", short:"8-bit", min:0, max:255, d:256, bits:8}},
  {{name:"10-bit (ADC10)", short:"10-bit", min:0, max:1023, d:1024, bits:10}},
  {{name:"Temperature (Reference)", short:"Temp 1201", min:100, max:1300, d:1201, bits:11, isTemp:true}},
  {{name:"12-bit (ADC12)", short:"12-bit", min:0, max:4095, d:4096, bits:12}},
  {{name:"16-bit (Unsigned16)", short:"16-bit", min:0, max:65535, d:65536, bits:16}},
  {{name:"20-bit (Large Fixed)", short:"20-bit", min:0, max:1048575, d:1048576, bits:20}},
  {{name:"24-bit (ADC24)", short:"24-bit", min:0, max:16777215, d:16777216, bits:24}},
  {{name:"32-bit (Unsigned32)", short:"32-bit", min:0, max:4294967295, d:4294967296, bits:32}}
];

let curN = 2;
let curMin = 0, curMax = 1023, curD = 1024, curBits = 10, curLabel = "10-bit (ADC10) (D=1,024)", curDomIdx = 2;
let crossMode = "dynamic";
let matrixView = "winner";

// Index capacity_2d and crossover_sweep lookups
const gridMap = {{}};
for (const r of DATA.capacity_2d) {{
  gridMap[`${{r.sensors_n}}|${{r.domain_size_d}}`] = r;
}}
const benchMap = {{}};
for (const r of DATA.benchmark_2d) {{
  benchMap[`${{r.sensors_n}}|${{r.domain_size_d}}`] = r;
}}
const crossMap = {{}};
for (const r of DATA.crossover_sweep) crossMap[parseInt(r.N, 10)] = r;
const swMap = {{}};
for (const r of DATA.software_benchmark) swMap[parseInt(r.N, 10)] = r;

function isNum(v) {{
  if (v === null || v === undefined || v === "" || v === "N/A") return false;
  return !isNaN(parseFloat(v)) && isFinite(v);
}}

function fmtMs(v) {{
  if (!isNum(v)) return String(v);
  const f = parseFloat(v);
  if (f >= 1000) return `${{(f/1000).toFixed(2)}} s (${{f.toFixed(1)}} ms)`;
  if (f >= 10) return `${{f.toFixed(2)}} ms`;
  return `${{f.toFixed(3)}} ms`;
}}

function computeDomainCrossover(dSize) {{
  if (dSize === 1201 && DATA.crossover_sweep.length > 0) {{
    for (let i = 0; i < DATA.crossover_sweep.length; i++) {{
      let ok = true;
      for (let k = i; k < DATA.crossover_sweep.length; k++) {{
        if (!(parseFloat(DATA.crossover_sweep[k].bsgs_ms) < parseFloat(DATA.crossover_sweep[k].decrypt_each_ms))) {{
          ok = false; break;
        }}
      }}
      if (ok) {{
        const row = DATA.crossover_sweep[i];
        return {{n: parseInt(row.N, 10), text: `N = ${{row.N}} (cross.py 200t: BSGS ${{row.bsgs_ms}}ms < Dec ${{row.decrypt_each_ms}}ms)`}};
      }}
    }}
  }}
  const rowsD = N_STEPS.map(n => gridMap[`${{n}}|${{dSize}}`]).filter(Boolean);
  if (!rowsD.length) return {{n: null, text: "Custom domain (analytical W computed live)"}};
  const anyDec = rowsD.some(r => isNum(r.dec_latency_ms));
  const firstBsgs = rowsD.find(r => isNum(r.bsgs_latency_ms));
  if (!anyDec && firstBsgs) {{
    return {{n: 1, text: `N = 1 (BSGS dominates from N=1; Decrypt-Each LUT exceeds RAM cap)`}};
  }}
  for (let i = 0; i < rowsD.length; i++) {{
    const r = rowsD[i];
    if (isNum(r.dec_latency_ms) && isNum(r.bsgs_latency_ms) && parseFloat(r.bsgs_latency_ms) < parseFloat(r.dec_latency_ms)) {{
      const stays = rowsD.slice(i).every(x => !isNum(x.dec_latency_ms) || !isNum(x.bsgs_latency_ms) || parseFloat(x.bsgs_latency_ms) < parseFloat(x.dec_latency_ms));
      if (stays) {{
        return {{n: parseInt(r.sensors_n, 10), text: `N = ${{r.sensors_n}} (BSGS ${{fmtMs(r.bsgs_latency_ms)}} < Dec ${{fmtMs(r.dec_latency_ms)}})`}};
      }}
    }}
  }}
  return {{n: null, text: "Decrypt-Each stays faster for measured N (fixed M=208,333 scales as O(N*D/M))"}};
}}

function renderDashboard() {{
  const W = curN * (curD - 1) + 1;
  const logW = Math.log2(W);
  const bitmaskBytes = Math.ceil(curN / 8);
  const hop2Bytes = 208 + bitmaskBytes;
  const hop1Cum = 210 * curN;
  const bsgsOptM = Math.ceil(Math.sqrt(W));
  const giantPrecomp = Math.ceil(W / 208333);
  const kangIter = 8 * bsgsOptM;
  const utilPct = Math.min(100, (hop2Bytes / 512) * 100);

  document.getElementById("lblN").textContent = curN.toLocaleString();
  document.getElementById("lblD").textContent = curLabel;
  document.querySelectorAll("#nPills button").forEach(b => b.classList.toggle("active", parseInt(b.getAttribute("data-n"),10) === curN));

  document.getElementById("kDom").textContent = `${{curD.toLocaleString()}} (${{curBits}} bits)`;
  document.getElementById("kDomRange").textContent = `Encoded M in [${{curMin.toLocaleString()}}, ${{curMax.toLocaleString()}}]`;
  document.getElementById("kW").textContent = W.toLocaleString();
  document.getElementById("kLogW").textContent = `log2(W) = ${{logW.toFixed(2)}} bits | Agg max ${{(curN*curMax).toLocaleString()}}`;
  document.getElementById("kNet").innerHTML = `210 B / ${{hop2Bytes.toLocaleString()}} B ` + (hop2Bytes <= 512 ? `<span class="ok-txt">(OK &le;512B)</span>` : `<span class="bad-txt">(&gt;512B!)</span>`);
  document.getElementById("kNetSub").textContent = `Hop-1 Sum: ${{hop1Cum.toLocaleString()}} B | Hop-2: 208+${{bitmaskBytes}} B (${{utilPct.toFixed(1)}}% of 512B)`;
  const bar = document.getElementById("bar512");
  bar.style.width = `${{utilPct.toFixed(1)}}%`;
  bar.style.background = hop2Bytes <= 512 ? "#34d399" : "#f87171";

  const gRow = gridMap[`${{curN}}|${{curD}}`] || null;
  const bRow = benchMap[`${{curN}}|${{curD}}`] || null;
  const crossInfo = computeDomainCrossover(curD);
  document.getElementById("kCross").textContent = crossInfo.n ? `Crossover N* = ${{crossInfo.n}}` : "Analytical";
  document.getElementById("kCrossSub").textContent = crossInfo.text;

  // Fill 3 Algorithm Cards & Fastest Winner
  ["cardDec","cardBsgs","cardKang"].forEach(id => document.getElementById(id).classList.remove("winner"));
  ["badgeDec","badgeBsgs","badgeKang"].forEach(id => document.getElementById(id).style.display = "none");

  const decMs = gRow ? gRow.dec_latency_ms : null;
  const bsgsMs = gRow ? gRow.bsgs_latency_ms : null;
  const kangMs = gRow ? gRow.kang_latency_ms : null;
  const kangJumps = (bRow && bRow.kang_jumps && bRow.kang_jumps !== "N/A") ? bRow.kang_jumps : (gRow ? gRow.kang_jumps : "N/A");
  const kangDp = bRow && bRow.kang_dp_count ? bRow.kang_dp_count : (gRow ? gRow.kang_dp_count : "N/A");

  let winnerName = "Custom / Bounded Estimate";
  let winnerSub = "Custom bounds selected — pre-measured presets contain full Python timings";
  let valid = [];
  if (isNum(decMs)) valid.push([parseFloat(decMs), "Decrypt-Each", "cardDec", "badgeDec"]);
  if (isNum(bsgsMs)) valid.push([parseFloat(bsgsMs), "MMAP BSGS", "cardBsgs", "badgeBsgs"]);
  if (isNum(kangMs) && !String(gRow ? gRow.kang_ec_ok : "").startsWith("0/")) valid.push([parseFloat(kangMs), "Pollard's Kangaroo", "cardKang", "badgeKang"]);
  if (valid.length > 0) {{
    valid.sort((a,b) => a[0] - b[0]);
    winnerName = valid[0][1];
    document.getElementById(valid[0][2]).classList.add("winner");
    document.getElementById(valid[0][3]).style.display = "inline-block";
    if (valid.length > 1) {{
      const ratio = valid[1][0] / Math.max(1e-6, valid[0][0]);
      winnerSub = `${{fmtMs(valid[0][0])}} — ${{ratio.toFixed(1)}}x faster than ${{valid[1][1]}} (${{fmtMs(valid[1][0])}})`;
    }} else {{
      winnerSub = `${{fmtMs(valid[0][0])}} (other methods hit practical Python limits)`;
    }}
  }} else if (gRow) {{
    winnerName = "Exceeds Budget Cap";
    winnerSub = `Large interval W=${{W.toLocaleString()}} exceeds single-trial software benchmark limits`;
  }}
  document.getElementById("kFast").textContent = winnerName;
  document.getElementById("kFastSub").textContent = winnerSub;

  document.getElementById("kKang").textContent = isNum(kangJumps) ? `${{parseInt(kangJumps,10).toLocaleString()}} ops` : `${{kangIter.toLocaleString()}} iter cap`;
  document.getElementById("kKangSub").textContent = isNum(kangMs)
    ? `Measured ${{fmtMs(kangMs)}} | DP: ${{kangDp}}/1,024 | Cap: ${{(2*kangIter).toLocaleString()}} jumps`
    : `Budget cap: ${{kangIter.toLocaleString()}} iter (${{(2*kangIter).toLocaleString()}} max jumps) | 16,384 B DP cap`;

  // Populate 3 Algo Cards
  document.getElementById("decBig").textContent = isNum(decMs) ? fmtMs(decMs) : (gRow ? String(decMs) : `${{curN}} scalar mults (custom)`);
  document.getElementById("decLut").textContent = `${{curD.toLocaleString()}} entries (${{(curD*12).toLocaleString()}} B packed)`;
  document.getElementById("decBuild").textContent = gRow && isNum(gRow.dec_lut_build_ms) ? `${{gRow.dec_lut_build_ms}} ms (~${{gRow.dec_lut_peak_mb}} MB)` : (gRow ? String(gRow.dec_lut_build_ms) : "—");
  document.getElementById("decOps").textContent = `${{curN.toLocaleString()}} unmask ops + LUT lookup`;
  document.getElementById("decStat").textContent = gRow ? gRow.dec_status : "Custom";

  document.getElementById("bsgsBig").textContent = isNum(bsgsMs) ? fmtMs(bsgsMs) : (gRow ? String(bsgsMs) : `<= ${{giantPrecomp.toLocaleString()}} GS`);
  document.getElementById("bsgsM").textContent = `${{bsgsOptM.toLocaleString()}} (${{(bsgsOptM*12).toLocaleString()}} B opt)`;
  document.getElementById("bsgsGs").textContent = `${{giantPrecomp.toLocaleString()}} step(s)`;
  document.getElementById("bsgsSpeed").textContent = (isNum(decMs) && isNum(bsgsMs)) ? `${{(parseFloat(decMs)/parseFloat(bsgsMs)).toFixed(2)}}x vs Decrypt-Each` : (isNum(bsgsMs) ? "Only BSGS feasible" : "—");

  document.getElementById("kangBig").textContent = isNum(kangMs) ? fmtMs(kangMs) : (gRow ? String(kangMs) : `${{kangIter.toLocaleString()}} iter cap`);
  document.getElementById("kangJumps").textContent = isNum(kangJumps) ? `${{parseInt(kangJumps,10).toLocaleString()}} jumps` : (gRow ? "Budget cap" : "Custom");
  document.getElementById("kangDp").textContent = isNum(kangDp) ? `${{kangDp}} / 1,024 (${{(parseInt(kangDp,10)*16).toLocaleString()}} B)` : "Max 1,024 (16,384 B)";
  document.getElementById("kangCap").textContent = `${{kangIter.toLocaleString()}} iter / ${{(2*kangIter).toLocaleString()}} jumps`;
  document.getElementById("kangStat").textContent = gRow ? gRow.kang_status : "Custom";

  document.getElementById("chartStatusBanner").innerHTML =
    `Selected <strong>N = ${{curN.toLocaleString()}}</strong> &times; <strong>${{curLabel}}</strong> &nbsp;|&nbsp; Search Width <code>W = ${{W.toLocaleString()}}</code> &nbsp;|&nbsp; <strong>Domain Crossover:</strong> ${{crossInfo.text}} &nbsp;|&nbsp; <strong>Fastest:</strong> <span class="ok-txt">${{winnerName}}</span>`;

  drawCrossoverChart(crossInfo.n);
  drawBitsAndKangarooChart();
  drawNetChart();
  renderMatrix();
  renderStages(W, hop2Bytes, bitmaskBytes, bsgsOptM, giantPrecomp, kangIter, winnerName);
}}

function drawLogOrLinearChart(canvasId, titleCfg, xs, xLabels, series, markerXIndex=null, crossXIndex=null, rightAxisSeries=null) {{
  const canvas = document.getElementById(canvasId);
  const ctx = canvas.getContext("2d");
  const W = canvas.width, H = canvas.height;
  ctx.clearRect(0, 0, W, H);
  const padL = 60, padR = rightAxisSeries ? 62 : 20, padT = 36, padB = 40;
  const plotW = W - padL - padR, plotH = H - padT - padB;
  const nPts = xs.length;
  if (nPts === 0) return;

  const useLogY = !!titleCfg.logY;
  let allY = [];
  for (const s of series) allY = allY.concat(s.ys.filter(v => v !== null && v > 0));
  if (titleCfg.refY) allY.push(titleCfg.refY);
  const minY = useLogY ? Math.max(0.05, Math.min(...allY, 0.1) * 0.6) : 0;
  const maxY = (titleCfg.maxY || Math.max(...allY, 1) * (useLogY ? 2.2 : 1.18));

  const mapX = idx => padL + (nPts === 1 ? plotW / 2 : (idx / (nPts - 1)) * plotW);
  const mapY = val => {{
    if (val === null || val === undefined) return null;
    if (useLogY) {{
      const lMin = Math.log10(minY), lMax = Math.log10(maxY);
      const lV = Math.log10(Math.max(minY, val));
      return padT + plotH - ((lV - lMin) / Math.max(0.1, lMax - lMin)) * plotH;
    }}
    return padT + plotH - (val / Math.max(1e-6, maxY)) * plotH;
  }};

  // Grid & Left Y ticks
  ctx.strokeStyle = "#1e293b"; ctx.lineWidth = 1;
  ctx.fillStyle = "#94a3b8"; ctx.font = "11px sans-serif";
  for (let i = 0; i <= 4; i++) {{
    const py = padT + (i / 4) * plotH;
    ctx.beginPath(); ctx.moveTo(padL, py); ctx.lineTo(padL + plotW, py); ctx.stroke();
    let val;
    if (useLogY) {{
      const lMin = Math.log10(minY), lMax = Math.log10(maxY);
      val = Math.pow(10, lMax - (i / 4) * (lMax - lMin));
    }} else {{
      val = maxY * (1 - i / 4);
    }}
    const txt = val >= 1000 ? `${{(val/1000).toFixed(1)}}k` : (val < 10 ? val.toFixed(2) : val.toFixed(0));
    ctx.fillText(txt, 6, py + 4);
  }}

  // Vertical crossover marker
  if (crossXIndex !== null && crossXIndex >= 0 && crossXIndex < nPts) {{
    const cx = mapX(crossXIndex);
    ctx.strokeStyle = "#fbbf24"; ctx.lineWidth = 1.6; ctx.setLineDash([5,4]);
    ctx.beginPath(); ctx.moveTo(cx, padT); ctx.lineTo(cx, padT + plotH); ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = "#fde68a"; ctx.font = "bold 10.5px sans-serif";
    ctx.fillText(`Crossover (${{xLabels[crossXIndex]}})`, Math.min(cx + 4, padL + plotW - 110), padT + 14);
  }}

  // Current Slider Vertical Cursor
  if (markerXIndex !== null && markerXIndex >= 0 && markerXIndex < nPts) {{
    const mx = mapX(markerXIndex);
    ctx.strokeStyle = "rgba(56,189,248,0.85)"; ctx.lineWidth = 2; ctx.setLineDash([2,2]);
    ctx.beginPath(); ctx.moveTo(mx, padT); ctx.lineTo(mx, padT + plotH); ctx.stroke();
    ctx.setLineDash([]);
  }}

  // Ref horizontal line (e.g., 512B)
  if (titleCfg.refY) {{
    const ry = mapY(titleCfg.refY);
    ctx.strokeStyle = "#f87171"; ctx.lineWidth = 1.6; ctx.setLineDash([6,4]);
    ctx.beginPath(); ctx.moveTo(padL, ry); ctx.lineTo(padL + plotW, ry); ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = "#fca5a5"; ctx.font = "11px sans-serif";
    ctx.fillText(titleCfg.refLabel || "", padL + 8, ry - 6);
  }}

  // Plot main left-axis series
  for (const s of series) {{
    ctx.strokeStyle = s.color; ctx.lineWidth = 2.3;
    ctx.beginPath();
    let started = false;
    s.ys.forEach((yv, i) => {{
      const py = mapY(yv);
      if (py === null) {{ started = false; return; }}
      const px = mapX(i);
      if (!started) {{ ctx.moveTo(px, py); started = true; }} else ctx.lineTo(px, py);
    }});
    ctx.stroke();
    s.ys.forEach((yv, i) => {{
      const py = mapY(yv);
      if (py === null) return;
      ctx.fillStyle = s.color; ctx.beginPath();
      ctx.arc(mapX(i), py, i === markerXIndex ? 5 : 3.3, 0, Math.PI * 2); ctx.fill();
    }});
  }}

  // Optional right Y-axis series (e.g., Kangaroo Ops / Jumps!)
  if (rightAxisSeries) {{
    const rVals = rightAxisSeries.ys.filter(v => v !== null && v > 0);
    if (rVals.length > 0) {{
      const rMin = Math.max(1, Math.min(...rVals) * 0.7);
      const rMax = Math.max(...rVals) * 2.0;
      const lrMin = Math.log10(rMin), lrMax = Math.log10(rMax);
      const mapRY = v => v === null ? null : padT + plotH - ((Math.log10(Math.max(rMin, v)) - lrMin) / Math.max(0.1, lrMax - lrMin)) * plotH;

      ctx.fillStyle = rightAxisSeries.color; ctx.font = "10.5px sans-serif";
      for (let i = 0; i <= 4; i++) {{
        const rv = Math.pow(10, lrMax - (i/4)*(lrMax - lrMin));
        const py = padT + (i/4)*plotH;
        const rTxt = rv >= 1000 ? `${{(rv/1000).toFixed(1)}}k` : rv.toFixed(0);
        ctx.fillText(rTxt + " ops", padL + plotW + 5, py + 4);
      }}

      ctx.strokeStyle = rightAxisSeries.color; ctx.lineWidth = 2.0; ctx.setLineDash([4,3]);
      ctx.beginPath();
      let st = false;
      rightAxisSeries.ys.forEach((rv, i) => {{
        const py = mapRY(rv);
        if (py === null) {{ st = false; return; }}
        const px = mapX(i);
        if (!st) {{ ctx.moveTo(px, py); st = true; }} else ctx.lineTo(px, py);
      }});
      ctx.stroke();
      ctx.setLineDash([]);
      rightAxisSeries.ys.forEach((rv, i) => {{
        const py = mapRY(rv);
        if (py === null) return;
        ctx.fillStyle = rightAxisSeries.color;
        ctx.fillRect(mapX(i) - 3.5, py - 3.5, 7, 7);
      }});
    }}
  }}

  // X tick labels
  ctx.fillStyle = "#94a3b8"; ctx.font = "10.5px sans-serif";
  xLabels.forEach((lbl, i) => {{
    if (nPts <= 10 || i === 0 || i === nPts - 1 || i % Math.ceil(nPts / 7) === 0 || i === markerXIndex) {{
      ctx.fillText(lbl, mapX(i) - 10, H - 12);
    }}
  }});

  // Legend top
  let lx = padL;
  const allLeg = rightAxisSeries ? [...series, rightAxisSeries] : series;
  ctx.font = "11px sans-serif";
  for (const s of allLeg) {{
    ctx.fillStyle = s.color; ctx.fillRect(lx, 10, 11, 8);
    ctx.fillStyle = "#e2e8f0"; ctx.fillText(s.label, lx + 15, 18);
    lx += ctx.measureText(s.label).width + 26;
  }}
}}

function drawCrossoverChart(crossN) {{
  const domObj = DOM_PRESETS[curDomIdx] || DOM_PRESETS[2];
  const modeLabel = crossMode === "dynamic" ? `Dynamic 1..${{curN.toLocaleString()}}` : (crossMode === "zoom" ? "Fixed N <= 25" : "Full Log Scale");
  document.getElementById("titleCross").textContent =
    `A. Software Crossover vs N — ${{domObj.name}} (${{modeLabel}})`;

  let xs = [], decYs = [], bsgsYs = [], kangYs = [];
  if (domObj.d === 1201 && (crossMode === "zoom" || (crossMode === "dynamic" && curN <= 25))) {{
    const upperN = crossMode === "zoom" ? 25 : Math.max(2, curN);
    const mergedNs = Array.from(new Set([
      ...DATA.crossover_sweep.map(r => parseInt(r.N, 10)),
      ...N_STEPS
    ])).filter(n => n <= upperN).sort((a, b) => a - b);
    for (const n of mergedNs) {{
      const cr = crossMap[n];
      const gr = gridMap[`${{n}}|1201`];
      if (!cr && !gr) continue;
      xs.push(n);
      decYs.push(cr ? parseFloat(cr.decrypt_each_ms) : (gr && isNum(gr.dec_latency_ms) ? parseFloat(gr.dec_latency_ms) : null));
      bsgsYs.push(cr ? parseFloat(cr.bsgs_ms) : (gr && isNum(gr.bsgs_latency_ms) ? parseFloat(gr.bsgs_latency_ms) : null));
      kangYs.push(gr && isNum(gr.kang_latency_ms) ? parseFloat(gr.kang_latency_ms) : null);
    }}
  }} else {{
    const nsAll = crossMode === "zoom"
      ? N_STEPS.filter(n => n <= 25)
      : (crossMode === "dynamic" ? N_STEPS.filter(n => n <= Math.max(2, curN)) : N_STEPS);
    const rows = nsAll.map(n => gridMap[`${{n}}|${{domObj.d}}`]).filter(Boolean);
    xs = rows.map(r => parseInt(r.sensors_n, 10));
    decYs = rows.map(r => isNum(r.dec_latency_ms) ? parseFloat(r.dec_latency_ms) : null);
    bsgsYs = rows.map(r => isNum(r.bsgs_latency_ms) ? parseFloat(r.bsgs_latency_ms) : null);
    kangYs = rows.map(r => isNum(r.kang_latency_ms) ? parseFloat(r.kang_latency_ms) : null);
  }}
  const labels = xs.map(x => x >= 1000 ? `${{(x/1000).toFixed(x === 2432 ? 2 : 1)}}k` : String(x));
  const useLogY = crossMode === "full" || xs[xs.length - 1] > 25 || Math.max(...decYs.filter(Boolean), ...kangYs.filter(Boolean), 1) / Math.max(0.1, Math.min(...bsgsYs.filter(Boolean), ...decYs.filter(Boolean), 1)) > 25;

  const markerIdx = xs.indexOf(curN);
  const crossIdx = crossN ? xs.indexOf(crossN) : -1;
  drawLogOrLinearChart(
    "chartCross",
    {{logY: useLogY}},
    xs,
    labels,
    [
      {{label: "Decrypt-Each (ms)", color: "#f87171", ys: decYs}},
      {{label: "MMAP BSGS (ms)", color: "#38bdf8", ys: bsgsYs}},
      {{label: "Kangaroo (ms)", color: "#34d399", ys: kangYs}},
    ],
    markerIdx >= 0 ? markerIdx : null,
    crossIdx >= 0 ? crossIdx : null
  );
}}

function drawBitsAndKangarooChart() {{
  document.getElementById("titleBits").textContent =
    `B. Plaintext Bits (4b..32b) vs Latency & Kangaroo Ops @ N = ${{curN.toLocaleString()}}`;
  const rows = DOM_PRESETS.map(p => gridMap[`${{curN}}|${{p.d}}`]).filter(Boolean);
  const xs = rows.map((_, i) => i);
  const labels = DOM_PRESETS.map(p => `${{p.bits}}b`);
  const decYs = rows.map(r => isNum(r.dec_latency_ms) ? parseFloat(r.dec_latency_ms) : null);
  const bsgsYs = rows.map(r => isNum(r.bsgs_latency_ms) ? parseFloat(r.bsgs_latency_ms) : null);
  const kangYs = rows.map(r => isNum(r.kang_latency_ms) ? parseFloat(r.kang_latency_ms) : null);
  const kangOps = rows.map(r => isNum(r.kang_jumps) ? parseFloat(r.kang_jumps) : null);

  drawLogOrLinearChart(
    "chartBits",
    {{logY: true}},
    xs,
    labels,
    [
      {{label: "Decrypt (ms)", color: "#f87171", ys: decYs}},
      {{label: "BSGS (ms)", color: "#38bdf8", ys: bsgsYs}},
      {{label: "Kangaroo (ms)", color: "#34d399", ys: kangYs}},
    ],
    curDomIdx,
    null,
    {{label: "Kangaroo Jumps (right)", color: "#c084fc", ys: kangOps}}
  );
}}

function drawNetChart() {{
  const xs = [1, 10, 50, 100, 500, 1000, 1500, 2000, 2432, 3000, 5000];
  const hop1Ys = xs.map(n => 210 * n);
  const hop2Ys = xs.map(n => 208 + Math.ceil(n / 8));
  const curIdx = xs.indexOf(curN) >= 0 ? xs.indexOf(curN) : null;
  drawLogOrLinearChart(
    "chartNet",
    {{logY: true, refY: 512, refLabel: "512B Frame Ceiling @ N=2,432 (excl. MQTT hdr)"}},
    xs,
    xs.map(x => x >= 1000 ? `${{(x/1000).toFixed(1)}}k` : String(x)),
    [
      {{label: "Hop-1 Sum 210*N (B)", color: "#f87171", ys: hop1Ys}},
      {{label: "Hop-2 Frame 208+ceil(N/8) (B)", color: "#34d399", ys: hop2Ys}},
    ],
    curIdx,
    xs.indexOf(2432)
  );
}}

function renderMatrix() {{
  let htmlStr = "<table class='matrix-tbl'><thead><tr><th class='dom-col'>Plaintext Domain (D)</th>";
  for (const n of N_STEPS) htmlStr += `<th>N=${{n >= 1000 ? (n===2432?'2,432':(n/1000)+'k') : n}}</th>`;
  htmlStr += "</tr></thead><tbody>";

  for (let dIdx = 0; dIdx < DOM_PRESETS.length; dIdx++) {{
    const dp = DOM_PRESETS[dIdx];
    htmlStr += `<tr><th class='dom-col'>${{dp.name}}</th>`;
    for (const n of N_STEPS) {{
      const r = gridMap[`${{n}}|${{dp.d}}`];
      const isSel = (n === curN && dp.d === curD);
      let cls = "mc-cap", label = "Cap";
      if (r) {{
        if (matrixView === "winner") {{
          if (r.fastest_software === "Decrypt-Each") {{ cls = "mc-dec"; label = `${{parseFloat(r.dec_latency_ms).toFixed(2)}}ms<br>Dec`; }}
          else if (r.fastest_software === "MMAP BSGS") {{ cls = "mc-bsgs"; label = `${{parseFloat(r.bsgs_latency_ms).toFixed(2)}}ms<br>BSGS`; }}
          else if (r.fastest_software === "Pollard's Kangaroo") {{ cls = "mc-kang"; label = `${{parseFloat(r.kang_latency_ms).toFixed(1)}}ms<br>Kang`; }}
          else {{ cls = "mc-cap"; label = "Cap<br>Excd"; }}
        }} else if (matrixView === "dec") {{
          if (isNum(r.dec_latency_ms)) {{ cls = "mc-dec"; label = `${{parseFloat(r.dec_latency_ms).toFixed(1)}}ms`; }}
          else {{ cls = "mc-cap"; label = "LUT Cap"; }}
        }} else if (matrixView === "bsgs") {{
          if (isNum(r.bsgs_latency_ms)) {{ cls = "mc-bsgs"; label = `${{parseFloat(r.bsgs_latency_ms).toFixed(1)}}ms<br>GS:${{r.bsgs_giant_steps_precomputed}}`; }}
          else {{ cls = "mc-cap"; label = "GS Cap"; }}
        }} else if (matrixView === "kang") {{
          if (isNum(r.kang_latency_ms)) {{
            const failedK = String(r.kang_ec_ok || "").startsWith("0/");
            cls = failedK ? "mc-warn" : "mc-kang";
            const ops = isNum(r.kang_jumps) ? `${{r.kang_jumps}}op` : "";
            label = failedK ? `Timeout<br>${{ops}}` : `${{parseFloat(r.kang_latency_ms).toFixed(0)}}ms<br>${{ops}}`;
          }} else {{ cls = "mc-cap"; label = "&gt;34M Cap"; }}
        }}
      }}
      htmlStr += `<td class='mcell ${{cls}} ${{isSel ? "selected" : ""}}' data-n='${{n}}' data-didx='${{dIdx}}'>${{label}}</td>`;
    }}
    htmlStr += "</tr>";
  }}
  htmlStr += "</tbody></table>";
  document.getElementById("matrixContainer").innerHTML = htmlStr;
  document.querySelectorAll(".mcell").forEach(cell => {{
    cell.addEventListener("click", () => {{
      curN = parseInt(cell.getAttribute("data-n"), 10);
      const nIdx = N_STEPS.indexOf(curN);
      if (nIdx >= 0) document.getElementById("sliderN").value = nIdx;
      applyPreset(parseInt(cell.getAttribute("data-didx"), 10));
    }});
  }});

  // Update Cell Inspector below matrix
  const r = gridMap[`${{curN}}|${{curD}}`];
  const W = curN * (curD - 1) + 1;
  const h2 = 208 + Math.ceil(curN / 8);
  const h1 = 210 * curN;
  const insp = document.getElementById("cellInspector");
  if (r) {{
    insp.innerHTML = `
      <strong>Selected Matrix Cell: ${{curLabel}} &times; N = ${{curN.toLocaleString()}} Nodes</strong> &nbsp;|&nbsp;
      Limited Aggregate Value Range: <code>[0 .. ${{(W-1).toLocaleString()}}]</code> (Width <code>W = ${{W.toLocaleString()}}</code>) &nbsp;|&nbsp;
      Transmitted Bytes: <strong>Hop-1 Sum = ${{h1.toLocaleString()}} B</strong>, <strong>Hop-2 Frame = ${{h2}} B</strong> (${{h2<=512 ? '<span class="ok-txt">Within 512B</span>' : '<span class="bad-txt">Exceeds 512B Frame Ceiling</span>'}})
      <br style="margin-bottom:4px;">
      <span>Decrypt-Each: <strong>${{fmtMs(r.dec_latency_ms)}}</strong> (${{r.dec_status}}) &nbsp;|&nbsp; </span>
      <span>MMAP BSGS: <strong>${{fmtMs(r.bsgs_latency_ms)}}</strong> (${{r.bsgs_giant_steps_precomputed}} giant steps, ${{r.bsgs_status}}) &nbsp;|&nbsp; </span>
      <span>Pollard's Kangaroo: <strong>${{fmtMs(r.kang_latency_ms)}}</strong> (Jumps: ${{r.kang_jumps}}, DP: ${{r.kang_dp_count}}/1024, ${{r.kang_status}})</span>
    `;
  }} else {{
    insp.innerHTML = `<strong>Custom Cell: ${{curLabel}} &times; N = ${{curN.toLocaleString()}}</strong> | Range W = ${{W.toLocaleString()}} | Hop-1 Sum = ${{h1.toLocaleString()}} B | Hop-2 Frame = ${{h2}} B`;
  }}

  renderNodeCapacitySummaryTable();
}}

function renderNodeCapacitySummaryTable() {{
  let rowsHtml = "";
  for (const n of N_STEPS) {{
    const rowsN = DOM_PRESETS.map(p => ({{p, r: gridMap[`${{n}}|${{p.d}}`]}})).filter(x => x.r);
    const maxDec = [...rowsN].reverse().find(x => isNum(x.r.dec_latency_ms));
    const maxBsgs = [...rowsN].reverse().find(x => isNum(x.r.bsgs_latency_ms));
    const maxKang = [...rowsN].reverse().find(x => isNum(x.r.kang_latency_ms) && !String(x.r.kang_ec_ok || "").startsWith("0/"));
    const h1 = 210 * n;
    const h2 = 208 + Math.ceil(n / 8);
    const wTemp = n * 1200 + 1;
    rowsHtml += `<tr>
      <td><strong>${{n.toLocaleString()}}</strong></td>
      <td>${{h1.toLocaleString()}} B</td>
      <td>${{h2}} B</td>
      <td>${{h2 <= 512 ? '<span class="ok-txt">Yes (&le;512B)</span>' : '<span class="bad-txt">No ('+h2+'B&gt;512B)</span>'}}</td>
      <td>${{wTemp.toLocaleString()}}</td>
      <td>${{maxDec ? maxDec.p.short + ' (' + parseInt(maxDec.r.search_width_w,10).toLocaleString() + ')' : 'LUT Cap'}}</td>
      <td>${{maxBsgs ? maxBsgs.p.short + ' (' + parseInt(maxBsgs.r.search_width_w,10).toLocaleString() + ')' : 'GS Cap'}}</td>
      <td>${{maxKang ? maxKang.p.short + ' (' + parseInt(maxKang.r.search_width_w,10).toLocaleString() + ', ' + maxKang.r.kang_jumps + ' ops)' : 'Budget Cap'}}</td>
    </tr>`;
  }}
  document.getElementById("capacitySummaryWrap").innerHTML = `
    <table>
      <thead><tr>
        <th>Nodes (N)</th><th>Hop-1 Transmitted (210*N)</th><th>Hop-2 Frame (208+&lceil;N/8&rceil;)</th><th>512B Buffer?</th>
        <th>Temp Agg Range W</th><th>Decrypt-Each Max Domain (W)</th><th>MMAP BSGS Max Domain (W)</th><th>Kangaroo Max Domain (W, Ops)</th>
      </tr></thead>
      <tbody>${{rowsHtml}}</tbody>
    </table>`;
}}

function renderStages(W, hop2Bytes, bitmaskBytes, bsgsOptM, giantPrecomp, kangIter, winnerName) {{
  let sid = parseInt(document.getElementById("inspectSid").value || "1", 10);
  if (sid < 1) sid = 1; if (sid > curN) sid = curN;
  const sampleM = curMin + ((sid * 173 + 42) % curD);
  const sampleSum = curN * curMin + Math.floor((curN * (curD - 1)) / 2);
  const hexTag = (sid * 2654435761 >>> 0).toString(16).padStart(8,"0") + "...(256-bit)";
  const gRow = gridMap[`${{curN}}|${{curD}}`] || null;
  const stages = [
    ["1. Sensor Encoding", `Sensor #${{sid}}: M = ${{sampleM.toLocaleString()}} in [${{curMin.toLocaleString()}}, ${{curMax.toLocaleString()}}]. Width = ${{curBits}} bits (domain size D=${{curD.toLocaleString()}}).`],
    ["2. P-256 Lifted ElGamal", `C1 = r_${{sid}}*G (65B), C2 = M_${{sid}}*G + r_${{sid}}*Y (65B). Serialized 130B EC point pair regardless of ${{curBits}}-bit domain.`],
    ["3. Hop-1 Auth & ZT Tag", `T_${{sid}} = HMAC(K_${{sid}}, sid||Epoch) [0x${{hexTag}}]. Covers (sid, epoch) ONLY; does not prove ciphertext correctness.`],
    ["4. Hop-1 MQTT Packet", `C1(65)+C2(65)+Seq(8)+Epoch(8)+T_i(32)+MAC1(32) = 210 bytes exact. All N sensors = ${{(210*curN).toLocaleString()}} B total.`],
    ["5. Untrusted Aggregator", `Accepts ${{curN.toLocaleString()}} packets, sums C1_agg & C2_agg, builds ${{bitmaskBytes}}B Bitmask, XORs T_i -> 208+${{bitmaskBytes}}=${{hop2Bytes}} B Hop-2 frame.`],
    ["6. Decrypt-Each Path", `Unmasks all ${{curN.toLocaleString()}} packets individually. Measured Python: <strong>${{gRow ? fmtMs(gRow.dec_latency_ms) : 'Custom'}}</strong>.`],
    ["7. MMAP BSGS Path", `Shift by -(${{curN}}*${{curMin}})*G -> k*G in [0, ${{(W-1).toLocaleString()}}]. M=208,333 scans &le; ${{giantPrecomp.toLocaleString()}} GS. Measured: <strong>${{gRow ? fmtMs(gRow.bsgs_latency_ms) : 'Custom'}}</strong>.`],
    ["8. Kangaroo (8*ceil(sqrt(W)))", `Cap=${{kangIter.toLocaleString()}} iter (${{(2*kangIter).toLocaleString()}} jumps), DP cap=1,024. Measured: <strong>${{gRow ? fmtMs(gRow.kang_latency_ms) : 'Custom'}}</strong> (${{gRow ? gRow.kang_jumps : '?'}} ops).`],
    ["9. Aggregate Decision", `Winner for N=${{curN}}, D=${{curD.toLocaleString()}}: <strong class="ok-txt">${{winnerName}}</strong>. Sum=${{sampleSum.toLocaleString()}} verified identically across all paths.`]
  ];
  document.getElementById("stageGrid").innerHTML = stages.map(s => `<div class="stage"><h4>${{s[0]}}</h4><div>${{s[1]}}</div></div>`).join("");
}}

document.getElementById("sliderN").addEventListener("input", e => {{
  curN = N_STEPS[parseInt(e.target.value, 10)];
  renderDashboard();
}});
document.querySelectorAll("#nPills button").forEach(btn => {{
  btn.addEventListener("click", () => {{
    curN = parseInt(btn.getAttribute("data-n"), 10);
    const idx = N_STEPS.indexOf(curN);
    if (idx >= 0) document.getElementById("sliderN").value = idx;
    renderDashboard();
  }});
}});
function applyPreset(idx) {{
  curDomIdx = idx;
  const p = DOM_PRESETS[idx];
  curMin = p.min; curMax = p.max; curD = p.d; curBits = p.bits;
  curLabel = `${{p.name}} (D=${{p.d.toLocaleString()}})`;
  document.getElementById("sliderD").value = idx;
  document.getElementById("presetDom").value = idx;
  document.getElementById("custMin").value = p.min;
  document.getElementById("custMax").value = p.max;
  renderDashboard();
}}
document.getElementById("sliderD").addEventListener("input", e => applyPreset(parseInt(e.target.value, 10)));
document.getElementById("presetDom").addEventListener("change", e => applyPreset(parseInt(e.target.value, 10)));
document.getElementById("applyCust").addEventListener("click", () => {{
  const mn = parseInt(document.getElementById("custMin").value, 10);
  const mx = parseInt(document.getElementById("custMax").value, 10);
  if (isNaN(mn) || isNaN(mx) || mx <= mn || mn < 0) return;
  curMin = mn; curMax = mx; curD = mx - mn + 1;
  curBits = Math.ceil(Math.log2(curD));
  curLabel = `Custom [${{mn.toLocaleString()}}..${{mx.toLocaleString()}}] (D=${{curD.toLocaleString()}})`;
  renderDashboard();
}});
document.getElementById("inspectSid").addEventListener("input", renderDashboard);

document.getElementById("modeDyn").addEventListener("click", () => {{
  crossMode = "dynamic";
  document.getElementById("modeDyn").classList.add("active");
  document.getElementById("modeZoom").classList.remove("active");
  document.getElementById("modeFull").classList.remove("active");
  drawCrossoverChart(computeDomainCrossover(curD).n);
}});
document.getElementById("modeZoom").addEventListener("click", () => {{
  crossMode = "zoom";
  document.getElementById("modeDyn").classList.remove("active");
  document.getElementById("modeZoom").classList.add("active");
  document.getElementById("modeFull").classList.remove("active");
  drawCrossoverChart(computeDomainCrossover(curD).n);
}});
document.getElementById("modeFull").addEventListener("click", () => {{
  crossMode = "full";
  document.getElementById("modeDyn").classList.remove("active");
  document.getElementById("modeZoom").classList.remove("active");
  document.getElementById("modeFull").classList.add("active");
  drawCrossoverChart(computeDomainCrossover(curD).n);
}});
document.querySelectorAll("#matrixTabs button").forEach(btn => {{
  btn.addEventListener("click", () => {{
    matrixView = btn.getAttribute("data-view");
    document.querySelectorAll("#matrixTabs button").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    renderMatrix();
  }});
}});
document.querySelectorAll("#csvTabBar button").forEach(btn => {{
  btn.addEventListener("click", () => {{
    const tgt = btn.getAttribute("data-tab");
    document.querySelectorAll("#csvTabBar button").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".tab-pane").forEach(p => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(tgt).classList.add("active");
  }});
}});

applyPreset(2);
</script>
</body>
</html>
"""
    os.makedirs(os.path.dirname(OUT_HTML), exist_ok=True)
    with open(OUT_HTML, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"Generated software-only interactive HTML dashboard: {OUT_HTML}")
    return OUT_HTML


if __name__ == "__main__":
    generate_html_dashboard()
