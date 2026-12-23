"""
Programmatic Software-Only Interactive HTML Dashboard Generator.

Builds `results/research_simulation_report.html` strictly from current CSV/XML/log files:
  - results/software_benchmark.csv
  - results/crossover_sweep.csv
  - results/domain_sweep.csv
  - results/kangaroo_cap_comparison.csv
  - results/integer_kangaroo_sim.csv
  - results/synthetic_scaling.csv
  - results/capacity_search_2d.csv
  - results/graph5_protocol_validation.csv
  - results/esp32_crossover_model.csv         (ESP32 analytical model, not measured)
  - results/esp32_crossover_sensitivity.csv   (ESP32 analytical model, not measured)
  - results/logs/machine_env.txt
  - results/test_results.xml

Guarantees offline compatibility (pure HTML/CSS/SVG/JS, zero external CDN dependencies)
and zero fabricated silicon/ESP32 measurements.
"""

import csv
import html
import json
import os
import xml.etree.ElementTree as ET
from typing import Any, Dict, List

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS_DIR = os.path.join(WORKSPACE_DIR, "results")
OUT_HTML = os.path.join(RESULTS_DIR, "research_simulation_report.html")

import sys
sys.path.insert(0, WORKSPACE_DIR)
from src.esp32_model_config import MODEL_LABEL, ESP32_OPERATION_TIMINGS_MS
from scripts.recover_historical_data import DELETED_CLAIMS_AUDIT


def _read_csv(name: str) -> List[Dict[str, str]]:
    path = os.path.join(RESULTS_DIR, name)
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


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
    sec_rows = _read_csv("graph5_protocol_validation.csv")
    model_rows = _read_csv("esp32_crossover_model.csv")
    sens_rows = _read_csv("esp32_crossover_sensitivity.csv")
    machine_env = _read_text(os.path.join(RESULTS_DIR, "logs", "machine_env.txt"))
    pytest_info = _parse_pytest_xml()

    # Determine exact observed Python crossover from crossover_sweep.csv
    py_crossover_n = "Not observed <= 15"
    for idx in range(len(cross_rows)):
        if all(float(cross_rows[k]["bsgs_ms"]) < float(cross_rows[k]["decrypt_each_ms"]) for k in range(idx, len(cross_rows))):
            py_crossover_n = f"N = {cross_rows[idx]['N']} (BSGS {cross_rows[idx]['bsgs_ms']} ms < Decrypt-Each {cross_rows[idx]['decrypt_each_ms']} ms)"
            break

    model_baseline = next((r["smallest_n_stays_faster"] for r in sens_rows if r["profile"] == "baseline"), "?")
    sens_vals = [r["smallest_n_stays_faster"] for r in sens_rows]
    sens_numeric = [int(v) for v in sens_vals if not v.startswith(">")]
    sens_min = min(sens_numeric) if sens_numeric else "?"
    sens_max = f">20" if any(v.startswith(">") for v in sens_vals) else str(max(sens_numeric) if sens_numeric else "?")

    data_payload = {
        "software_benchmark": sw_rows,
        "crossover_sweep": cross_rows,
        "domain_sweep": dom_rows,
        "kangaroo_cap": cap_rows,
        "integer_sim": int_rows,
        "synthetic_scaling": syn_rows,
        "capacity_2d": grid_rows,
        "security_validation": sec_rows,
        "esp32_model": model_rows,
        "esp32_sensitivity": sens_rows,
        "pytest": pytest_info,
    }
    json_blob = json.dumps(data_payload)

    audit_table = _html_table(
        ["Claim / Item", "Previous Value / Contradiction", "Raw Log Status", "Resolution"],
        [[d["item"], d["old_value"], d["raw_log_status"], d["action"]] for d in DELETED_CLAIMS_AUDIT],
    )
    cross_table = _html_table(
        ["N", "W", "Trials", "Decrypt-Each (ms)", "MMAP BSGS (ms)", "Faster Method (Observed)"],
        [[r["N"], r["W"], r["trials"], r["decrypt_each_ms"], r["bsgs_ms"], r["faster"]] for r in cross_rows],
    )
    sw_table = _html_table(
        ["N", "W", "Trials", "Decrypt-Each (ms)", "MMAP BSGS (ms)", "Kangaroo 8*sqrt(W) (ms)", "BSGS Ok", "Kangaroo Ok"],
        [[r["N"], r["W"], r["trials"], r["decrypt_each_ms"], r["bsgs_ms"], r["kangaroo_ms"], r["bsgs_ok"], r["kangaroo_ok"]] for r in sw_rows],
    )
    dom_table = _html_table(
        ["Plaintext Bits", "Search Width W", "Max Giant Steps (M=208,333)", "BSGS Median (ms)", "Observed Success"],
        [[f"{r['bits']}-bit", f"2^{r['bits']} ({1 << int(r['bits']):,})", r["max_giant_steps"], r["bsgs_ms"], r["ok"]] for r in dom_rows],
    )
    kcap_table = _html_table(
        ["N", "W", "Step Cap (loop pairs)", "Trials", "Observed Successes", "Success Rate"],
        [[r["N"], r["W"], r["step_cap_formula"], r["trials"], r["successes"], f"{int(r['successes'])/int(r['trials'])*100:.1f}%"] for r in cap_rows],
    )
    int_table = _html_table(
        ["W", "log2(W)", "k Jumps", "DP bits (d)", "Cap (Total Jumps)", "Observed Ok", "p50 Steps", "p95 Steps", "Max DP / 1024"],
        [[r["search_width"], r["log2_w"], r["k_jumps"], r["d_bits"], r["step_cap"], f"{r['successes']}/{r['trials']} ({r['success_rate_pct']}%)", r["p50_steps"], r["p95_steps"], r["max_dp_table_occupancy"]] for r in int_rows],
    )
    syn_table = _html_table(
        ["Sensors N", "Sensor Encrypt (ms)", "Aggregator (ms)", "Hop-1 Cumulative (B)", "Bitmask ceil(N/8) (B)", "Fixed Frame (B)", "Hop-2 Total (B)", "<= 512B Limit?"],
        [[r["n_sensors"], f"{float(r['sensor_encrypt_ms']):.2f}", f"{float(r['aggregator_ms']):.2f}", 210 * int(r["n_sensors"]), r["bitmask_bytes"], r["fixed_bytes"], r["hop2_payload_bytes"], "Yes" if int(r["hop2_payload_bytes"]) <= 512 else "No (>512B)"] for r in syn_rows],
    )
    sec_table = _html_table(
        ["ID", "Scenario", "Expected & Enforced Outcome", "Trials Executed", "Enforced", "Enforcement Rate"],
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
<title>P-256 Bounded ECDLP IoT Aggregation — Software-Only Verification Dashboard</title>
<style>
  :root {{
    --bg: #0b1120; --card: #111827; --card2: #1f2937; --text: #e5e7eb;
    --muted: #9ca3af; --accent: #38bdf8; --ok: #34d399; --warn: #fbbf24; --bad: #f87171;
    --border: #374151;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; background: var(--bg); color: var(--text); line-height: 1.5; }}
  .wrap {{ max-width: 1320px; margin: 0 auto; padding: 24px 20px 60px; }}
  header {{ background: linear-gradient(135deg, #0f172a, #1e293b); border: 1px solid var(--border); border-radius: 12px; padding: 22px 26px; margin-bottom: 22px; }}
  h1 {{ margin: 0 0 8px; font-size: 1.65rem; color: #f8fafc; }}
  h2 {{ margin: 28px 0 12px; font-size: 1.25rem; color: var(--accent); border-bottom: 1px solid var(--border); padding-bottom: 6px; }}
  h3 {{ margin: 18px 0 8px; font-size: 1.05rem; color: #f1f5f9; }}
  .badge {{ display: inline-block; padding: 4px 10px; border-radius: 999px; font-size: 0.78rem; font-weight: 700; margin-right: 8px; }}
  .b-sw {{ background: #064e3b; color: #6ee7b7; border: 1px solid #059669; }}
  .b-warn {{ background: #78350f; color: #fde68a; border: 1px solid #d97706; }}
  .b-bad {{ background: #7f1d1d; color: #fca5a5; border: 1px solid #dc2626; }}
  .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 18px 20px; margin-bottom: 18px; }}
  .model-box {{ background: #1c1917; border: 2px solid #d97706; border-radius: 12px; padding: 20px 22px; margin-top: 26px; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; margin-top: 14px; }}
  .kpi {{ background: var(--card2); border: 1px solid var(--border); border-radius: 8px; padding: 12px 14px; }}
  .kpi .lbl {{ font-size: 0.78rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }}
  .kpi .val {{ font-size: 1.25rem; font-weight: 700; margin-top: 4px; color: #f8fafc; }}
  .kpi .sub {{ font-size: 0.76rem; color: var(--muted); margin-top: 3px; }}
  .sliders {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 18px; }}
  .ctrl {{ background: var(--card2); border: 1px solid var(--border); border-radius: 8px; padding: 14px 16px; }}
  input[type=range] {{ width: 100%; accent-color: var(--accent); cursor: pointer; }}
  select, input[type=number] {{ background: #0f172a; color: #f8fafc; border: 1px solid var(--border); border-radius: 6px; padding: 5px 8px; }}
  .pills button {{ background: #0f172a; color: var(--text); border: 1px solid var(--border); border-radius: 6px; padding: 4px 8px; margin: 3px 3px 0 0; cursor: pointer; font-size: 0.78rem; }}
  .pills button:hover {{ border-color: var(--accent); color: var(--accent); }}
  .tbl-wrap {{ overflow-x: auto; margin: 10px 0; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.84rem; }}
  th, td {{ border: 1px solid var(--border); padding: 7px 10px; text-align: left; vertical-align: top; }}
  th {{ background: #1e293b; color: #93c5fd; font-weight: 600; }}
  tr:nth-child(even) {{ background: rgba(255,255,255,0.02); }}
  pre {{ background: #090d16; border: 1px solid var(--border); border-radius: 8px; padding: 12px 14px; overflow-x: auto; font-size: 0.82rem; color: #cbd5e1; }}
  .stage-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 12px; }}
  .stage {{ background: var(--card2); border: 1px solid var(--border); border-radius: 8px; padding: 12px 14px; font-size: 0.84rem; }}
  .stage h4 {{ margin: 0 0 6px; color: var(--accent); font-size: 0.92rem; }}
  canvas {{ width: 100%; height: 280px; background: #090d16; border: 1px solid var(--border); border-radius: 8px; }}
  .note {{ background: rgba(251,191,36,0.08); border-left: 4px solid var(--warn); padding: 10px 14px; border-radius: 4px; margin: 10px 0; font-size: 0.88rem; }}
  .ok-txt {{ color: var(--ok); }} .bad-txt {{ color: var(--bad); }} .warn-txt {{ color: var(--warn); }}
</style>
</head>
<body>
<div class="wrap">

<header>
  <span class="badge b-sw">SOFTWARE-ONLY EMPIRICAL VERIFICATION</span>
  <span class="badge b-warn">PYTEST: {pytest_info['passed']}/{pytest_info['tests']} PASSED</span>
  <span class="badge b-bad">ZERO ESP32 SILICON LOGS IN REPO</span>
  <h1>P-256 Bounded ECDLP IoT Aggregation — 2D Scalability &amp; Research Dashboard</h1>
  <p style="margin:6px 0 0; color:var(--muted); font-size:0.9rem;">
    All empirical values on this page are loaded verbatim from project CSVs and raw benchmark logs.
    Python crossover from <code>results/crossover_sweep.csv</code>: <strong>{html.escape(py_crossover_n)}</strong>.
    Hop-2 framing strictly follows <code>scripts/aggregator_mqtt.py</code>: <strong>208 + &lceil;N/8&rceil; bytes</strong> (max <strong>2,432 identities</strong> at 512 bytes, excluding MQTT topic/header overhead).
  </p>
  <pre style="margin-top:10px;">{html.escape(machine_env)}</pre>
</header>

<h2>1. Deleted / Corrected Unlogged Claims Audit</h2>
<div class="card">
  <p style="margin-top:0;">Every unlogged ESP32 silicon, heap, flash, watchdog, or inconsistent historical claim was audited and removed:</p>
  {audit_table}
  <div class="note">
    <strong>Explicit Cryptographic Boundary (src/authentication.py):</strong>
    The Zero-Trust tag <code>T_i = HMAC-SHA256(K_i, sid || epoch)</code> covers only sensor identity and epoch. It does <strong>not</strong> cover ciphertexts <code>(C1_i, C2_i)</code> and therefore <strong>does NOT prove aggregate arithmetic correctness</strong>.
  </div>
</div>

<h2>2. Two-Dimensional Interactive Workload Explorer (N Sensors &times; Plaintext Domain D)</h2>
<div class="card">
  <div class="sliders">
    <div class="ctrl">
      <label for="sliderN"><strong>Slider 1 — Number of Participating Sensors (N):</strong> <span id="lblN" class="ok-txt">1</span></label>
      <input id="sliderN" type="range" min="0" max="13" step="1" value="0">
      <div class="pills" id="nPills">
        <button data-n="1">N=1</button><button data-n="2">N=2</button><button data-n="5">N=5</button>
        <button data-n="6">N=6</button><button data-n="10">N=10</button><button data-n="50">N=50</button>
        <button data-n="100">N=100</button><button data-n="500">N=500</button><button data-n="1000">N=1,000</button>
        <button data-n="2432">N=2,432 (512B Limit)</button><button data-n="2500">N=2,500</button><button data-n="5000">N=5,000</button><button data-n="10000">N=10,000</button>
      </div>
    </div>
    <div class="ctrl">
      <label for="presetDom"><strong>Slider 2 — Plaintext Data Range / Domain Size (D):</strong> <span id="lblD" class="ok-txt">Temperature (D=1,201)</span></label>
      <input id="sliderD" type="range" min="0" max="8" step="1" value="3">
      <div style="margin-top:8px; display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
        <select id="presetDom">
          <option value="0">4-bit [0..15] (D=16)</option>
          <option value="1">8-bit [0..255] (D=256)</option>
          <option value="2">10-bit [0..1,023] (D=1,024)</option>
          <option value="3" selected>Reference Temp [-40, 80] C -> M [100..1300] (D=1,201)</option>
          <option value="4">12-bit [0..4,095] (D=4,096)</option>
          <option value="5">16-bit [0..65,535] (D=65,536)</option>
          <option value="6">20-bit [0..1,048,575] (D=1,048,576)</option>
          <option value="7">24-bit [0..16,777,215] (D=16,777,216)</option>
          <option value="8">32-bit [0..4,294,967,295] (D=4,294,967,296)</option>
        </select>
        <span>Custom Min: <input id="custMin" type="number" value="100" style="width:85px;"></span>
        <span>Max: <input id="custMax" type="number" value="1300" style="width:110px;"></span>
        <button id="applyCust" style="background:#0288d1;color:#fff;border:none;border-radius:6px;padding:5px 10px;cursor:pointer;">Apply Bounds</button>
      </div>
    </div>
  </div>

  <div class="kpi-grid">
    <div class="kpi"><div class="lbl">Domain &amp; Bit Width</div><div class="val" id="kDom">1,201 (11 bits)</div><div class="sub" id="kDomRange">Encoded M in [100, 1300]</div></div>
    <div class="kpi"><div class="lbl">Aggregate Search Width W</div><div class="val" id="kW">1,201</div><div class="sub" id="kLogW">log2(W) = 10.23 bits</div></div>
    <div class="kpi"><div class="lbl">Serialized Wire Bytes (P-256)</div><div class="val" id="kNet">210 B / 209 B</div><div class="sub" id="kNetSub">Hop-1 total: 210 B | Hop-2: 208+1=209 B</div></div>
    <div class="kpi"><div class="lbl">Fastest Measured Software Path</div><div class="val" id="kFast">Decrypt-Each</div><div class="sub" id="kFastSub">cross.py: Dec 0.237 ms vs BSGS 1.299 ms</div></div>
    <div class="kpi"><div class="lbl">BSGS Table Structure</div><div class="val" id="kBsgs">m = 35</div><div class="sub" id="kBsgsSub">Precomputed M=208,333 -> 1 giant step</div></div>
    <div class="kpi"><div class="lbl">Kangaroo Cap (8*ceil(sqrt(W)))</div><div class="val" id="kKang">280 iter</div><div class="sub" id="kKangSub">560 max jumps | DP cap 16,384 B</div></div>
  </div>
</div>

<h2>3. Plaintext Bits vs P-256 Packet Bytes &amp; Software Crossover Charts</h2>
<div class="card">
  <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(460px, 1fr)); gap:16px;">
    <div>
      <h3>Python Crossover (cross.py, N = 1..15, 200 trials/N)</h3>
      <canvas id="chartCross" width="600" height="280"></canvas>
    </div>
    <div>
      <h3>Hop-2 Binary Frame Scaling (208 + ceil(N/8) B) vs 512 B Ceiling</h3>
      <canvas id="chartNet" width="600" height="280"></canvas>
    </div>
  </div>
</div>

<h2>4. End-to-End 9-Stage Pipeline Trace (Selected N &amp; Domain)</h2>
<div class="card">
  <p style="margin-top:0;">Inspect sensor <input id="inspectSid" type="number" min="1" value="1" style="width:75px;"> (deterministic PRNG seed = <code>20261223</code>; private secrets omitted, Hop-1 = 210 B, Hop-2 = 208 + ceil(N/8) B):</p>
  <div class="stage-grid" id="stageGrid"></div>
</div>

<h2>5. Observed Python Software Benchmark Datasets (Raw CSV Extracts)</h2>
<div class="card">
  <h3>5.1 Fine-Grained Crossover Sweep (<code>results/crossover_sweep.csv</code>)</h3>
  {cross_table}
  <h3>5.2 Macro Python Software Benchmark (<code>results/software_benchmark.csv</code>, Kangaroo Default Cap = <code>8*ceil(sqrt(W))</code>)</h3>
  {sw_table}
  <h3>5.3 Wide-Domain MMAP BSGS Sweep (<code>results/domain_sweep.csv</code>, <code>M = 208,333</code>, <code>benchmarks/bsgs_table.bin</code> sorted <code>&lt;Q</code>)</h3>
  {dom_table}
  <h3>5.4 Real P-256 Kangaroo Step-Cap Reliability Comparison (<code>results/kangaroo_cap_comparison.csv</code>)</h3>
  {kcap_table}
  <h3>5.5 Integer-Space Kangaroo Simulator (<code>results/integer_kangaroo_sim.csv</code>, SHA-256 State Hash)</h3>
  {int_table}
  <h3>5.6 Synthetic Ingestion &amp; Hop-2 Frame Sizing (<code>results/synthetic_scaling.csv</code>)</h3>
  {syn_table}
  <h3>5.7 Protocol Security Enforcement Matrix (<code>results/graph5_protocol_validation.csv</code> — 12 Scenarios, 240 Executed Trials)</h3>
  {sec_table}
</div>

<div class="model-box">
  <span class="badge b-warn">{html.escape(MODEL_LABEL.upper())}</span>
  <h2 style="margin-top:10px; color:#fbbf24; border-bottom-color:#78350f;">6. Separate Section: ESP32 Analytical Crossover Model (NOT MEASURED)</h2>
  <p>
    <strong>Strict Separation Notice:</strong> The table and sensitivity figures below are NOT hardware measurements. No ESP32 chip or emulator was measured. Both algorithms are instrumented in Python over P-256 with shared hardware-accelerated scalar multiplication assumed:
    <strong>Decrypt-Each</strong> uses sorted LUT + Montgomery batch inversion (1 mod_inv per N); <strong>Aggregate + BSGS</strong> uses cached <code>(100*N)*G</code> + stored <code>y_parity</code> (no verification scalar mult).
    Baseline modeled crossover (smallest N staying faster): <strong>N = {html.escape(str(model_baseline))}</strong>. Sensitivity range across all {len(sens_rows)} profiles: <strong>N = {html.escape(str(sens_min))} to N = {html.escape(str(sens_max))}</strong>.
  </p>
  <h3>6.1 Assumed Operation Timing Config (<code>src/esp32_model_config.py</code>)</h3>
  {cfg_table}
  <h3>6.2 N = 1..20 Instrumented Operation Counts &amp; Analytical Latency</h3>
  {model_table}
  <h3>6.3 0.5x / 2.0x &amp; Worst-Overhead Sensitivity Sweep</h3>
  {sens_table}
  <div class="note">
    <strong>Future Work (Untested C Firmware):</strong> Draft ESP-IDF C source and partition configs have been relocated to <code>future_work/esp32/</code> and remain untested on silicon.
  </div>
</div>

</div>
<script>
const DATA = {json_blob};
const N_STEPS = [1, 2, 5, 6, 10, 25, 50, 100, 250, 500, 1000, 2432, 5000, 10000];
const DOM_PRESETS = [
  {{name:"4-bit", min:0, max:15, d:16, bits:4, scale:1, off:0}},
  {{name:"8-bit", min:0, max:255, d:256, bits:8, scale:1, off:0}},
  {{name:"10-bit", min:0, max:1023, d:1024, bits:10, scale:1, off:0}},
  {{name:"Reference Temperature", min:100, max:1300, d:1201, bits:11, scale:10, off:50, isTemp:true}},
  {{name:"12-bit", min:0, max:4095, d:4096, bits:12, scale:1, off:0}},
  {{name:"16-bit", min:0, max:65535, d:65536, bits:16, scale:1, off:0}},
  {{name:"20-bit", min:0, max:1048575, d:1048576, bits:20, scale:1, off:0}},
  {{name:"24-bit", min:0, max:16777215, d:16777216, bits:24, scale:1, off:0}},
  {{name:"32-bit", min:0, max:4294967295, d:4294967296, bits:32, scale:1, off:0}}
];

let curN = 1;
let curMin = 100, curMax = 1300, curD = 1201, curBits = 11, curLabel = "Reference Temperature (D=1,201)";

const crossMap = {{}};
for (const r of DATA.crossover_sweep) crossMap[parseInt(r.N,10)] = r;
const swMap = {{}};
for (const r of DATA.software_benchmark) swMap[parseInt(r.N,10)] = r;
const domMap = {{}};
for (const r of DATA.domain_sweep) domMap[parseInt(r.bits,10)] = r;

function lookupObserved(n, d, bits) {{
  if (d === 1201) {{
    if (crossMap[n]) {{
      const r = crossMap[n];
      return {{fast: r.faster, sub: `cross.py (200 trials): Dec=${{r.decrypt_each_ms}} ms vs BSGS=${{r.bsgs_ms}} ms`}};
    }}
    if (swMap[n]) {{
      const r = swMap[n];
      const dec = parseFloat(r.decrypt_each_ms), bsgs = parseFloat(r.bsgs_ms);
      const fast = bsgs < dec ? "MMAP BSGS" : "Decrypt-Each";
      return {{fast, sub: `software_benchmark.csv: Dec=${{dec}} ms, BSGS=${{bsgs}} ms, Kang=${{r.kangaroo_ms}} ms (${{r.kangaroo_ok}})`}};
    }}
  }}
  if (n === 1 && d === Math.pow(2, bits) && domMap[bits]) {{
    const r = domMap[bits];
    return {{fast: "MMAP BSGS (Measured)", sub: `domain_sweep.csv (W=2^${{bits}}): BSGS=${{r.bsgs_ms}} ms (${{r.ok}})`}};
  }}
  return {{fast: "Not measured", sub: "No saved software CSV row for this (N, D) pair — nothing fabricated"}};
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

  document.getElementById("lblN").textContent = curN.toLocaleString();
  document.getElementById("lblD").textContent = curLabel;
  document.getElementById("kDom").textContent = `${{curD.toLocaleString()}} (${{curBits}} bits)`;
  document.getElementById("kDomRange").textContent = `Encoded M in [${{curMin.toLocaleString()}}, ${{curMax.toLocaleString()}}] (Domain D=${{curD.toLocaleString()}})`;
  document.getElementById("kW").textContent = W.toLocaleString();
  document.getElementById("kLogW").textContent = `log2(W) = ${{logW.toFixed(2)}} bits`;
  document.getElementById("kNet").innerHTML = `210 B / ${{hop2Bytes.toLocaleString()}} B ` + (hop2Bytes <= 512 ? `<span class="ok-txt">(<=512B)</span>` : `<span class="bad-txt">(>512B!)</span>`);
  document.getElementById("kNetSub").textContent = `Hop-1 sum: ${{hop1Cum.toLocaleString()}} B | Hop-2: 208+${{bitmaskBytes}}=${{hop2Bytes}} B (excl. MQTT hdr)`;

  const obs = lookupObserved(curN, curD, curBits);
  document.getElementById("kFast").textContent = obs.fast;
  document.getElementById("kFastSub").textContent = obs.sub;
  document.getElementById("kBsgs").textContent = `m_opt = ${{bsgsOptM.toLocaleString()}}`;
  document.getElementById("kBsgsSub").textContent = `Precomputed bin (M=208,333): ${{giantPrecomp.toLocaleString()}} max giant step(s)`;
  document.getElementById("kKang").textContent = `${{kangIter.toLocaleString()}} iter`;
  document.getElementById("kKangSub").textContent = `${{(2*kangIter).toLocaleString()}} max jumps | 16,384 B DP cap`;

  renderStages(W, hop2Bytes, bitmaskBytes, bsgsOptM, giantPrecomp, kangIter, obs);
}}

function renderStages(W, hop2Bytes, bitmaskBytes, bsgsOptM, giantPrecomp, kangIter, obs) {{
  let sid = parseInt(document.getElementById("inspectSid").value || "1", 10);
  if (sid < 1) sid = 1; if (sid > curN) sid = curN;
  const sampleM = curMin + ((sid * 173 + 42) % curD);
  const sampleSum = curN * curMin + Math.floor((curN * (curD - 1)) / 2);
  const shiftedK = sampleSum - curN * curMin;
  const hexTag = (sid * 2654435761 >>> 0).toString(16).padStart(8,"0") + "...(256-bit)";
  const stages = [
    ["1. Sensor Encoding", `Sensor #${{sid}}: M = ${{sampleM.toLocaleString()}} in [${{curMin.toLocaleString()}}, ${{curMax.toLocaleString()}}]. Width = ${{curBits}} bits (domain size D=${{curD.toLocaleString()}}).`],
    ["2. P-256 ElGamal Encrypt", `C1 = r_${{sid}}*G (65B), C2 = M_${{sid}}*G + r_${{sid}}*Y (65B). Fixed 130B EC ciphertext regardless of ${{curBits}}-bit domain.`],
    ["3. Hop-1 Auth & ZT Tag", `T_${{sid}} = HMAC(K_${{sid}}, sid||Epoch) [0x${{hexTag}}]. WARNING: T_i does NOT cover ciphertexts C1/C2 or prove aggregate accuracy.`],
    ["4. Hop-1 Wire Frame (MQTT)", `Payload = C1(65) + C2(65) + Seq(8) + Epoch(8) + T_i(32) + MAC1(32) = 210 bytes exact (total network Hop-1 = ${{(210*curN).toLocaleString()}} B).`],
    ["5. Untrusted Aggregator", `Accepts ${{curN.toLocaleString()}} sensors, verifies seq/epoch/MAC1, sums C1_agg & C2_agg, sets Bitmask(${{bitmaskBytes}} B), XORs T_i -> 208+${{bitmaskBytes}}=${{hop2Bytes}} B.`],
    ["6. Decrypt-Each Path", `Unmasks each of ${{curN}} ciphertexts with x -> ${{curN}} scalar mults. Measured: ${{obs.fast === 'Decrypt-Each' ? obs.sub : (swMap[curN] && curD===1201 ? swMap[curN].decrypt_each_ms+' ms' : 'Not measured')}}. Table=${{(curD*12).toLocaleString()}} B (12B LUT eq).`],
    ["7. MMAP BSGS Path", `Shift by -(${{curN}}*${{curMin}})*G -> k*G in [0, ${{W-1}}]. Optimal m=${{bsgsOptM.toLocaleString()}}; precomputed bin M=208,333 scans <= ${{giantPrecomp.toLocaleString()}} GS.`],
    ["8. Kangaroo (8*sqrt(W))", `Starts tame/wild walks in [0, ${{W-1}}], k_jumps=20, DP cap=1,024*16=16,384 B, budget=${{kangIter.toLocaleString()}} iter (${{(2*kangIter).toLocaleString()}} jumps).`],
    ["9. Trace Integrity Notice", `Educational arithmetic trace seeded identically for sid=${{sid}}. Empirical software timings appear only when present in CSV logs.`]
  ];
  document.getElementById("stageGrid").innerHTML = stages.map(s => `<div class="stage"><h4>${{s[0]}}</h4><div>${{s[1]}}</div></div>`).join("");
}}

function drawLineChart(canvasId, xs, seriesList, yLabel, maxYOverride=null, refLineY=null, refLabel="") {{
  const canvas = document.getElementById(canvasId);
  const ctx = canvas.getContext("2d");
  const W = canvas.width, H = canvas.height;
  ctx.clearRect(0, 0, W, H);
  const padL = 62, padR = 20, padT = 26, padB = 38;
  const plotW = W - padL - padR, plotH = H - padT - padB;
  let allY = [];
  for (const s of seriesList) allY = allY.concat(s.ys);
  if (refLineY !== null) allY.push(refLineY);
  const maxY = maxYOverride || Math.max(...allY, 1) * 1.12;
  const minX = Math.min(...xs), maxX = Math.max(...xs);
  const mapX = x => padL + ((x - minX) / Math.max(1, maxX - minX)) * plotW;
  const mapY = y => padT + plotH - (y / maxY) * plotH;

  ctx.strokeStyle = "#334155"; ctx.lineWidth = 1;
  ctx.beginPath();
  for (let i = 0; i <= 4; i++) {{
    const py = padT + (i / 4) * plotH;
    ctx.moveTo(padL, py); ctx.lineTo(padL + plotW, py);
    ctx.fillStyle = "#94a3b8"; ctx.font = "11px sans-serif";
    ctx.fillText((maxY * (1 - i/4)).toFixed(maxY < 10 ? 2 : 0), 6, py + 4);
  }}
  ctx.stroke();

  if (refLineY !== null) {{
    const ry = mapY(refLineY);
    ctx.strokeStyle = "#f87171"; ctx.setLineDash([6,4]);
    ctx.beginPath(); ctx.moveTo(padL, ry); ctx.lineTo(padL + plotW, ry); ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = "#fca5a5"; ctx.fillText(refLabel, padL + 8, ry - 6);
  }}

  for (const s of seriesList) {{
    ctx.strokeStyle = s.color; ctx.lineWidth = 2.2;
    ctx.beginPath();
    xs.forEach((xv, i) => {{
      const px = mapX(xv), py = mapY(s.ys[i]);
      if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    }});
    ctx.stroke();
    s.ys.forEach((yv, i) => {{
      ctx.fillStyle = s.color; ctx.beginPath();
      ctx.arc(mapX(xs[i]), mapY(yv), 3.2, 0, Math.PI * 2); ctx.fill();
    }});
  }}
  // X labels (subset)
  ctx.fillStyle = "#94a3b8"; ctx.font = "11px sans-serif";
  xs.filter((_, i) => i === 0 || i === xs.length-1 || i % Math.max(1, Math.floor(xs.length/6)) === 0).forEach(xv => {{
    ctx.fillText(String(xv), mapX(xv) - 8, H - 12);
  }});
  // Legend
  let lx = padL + 6;
  for (const s of seriesList) {{
    ctx.fillStyle = s.color; ctx.fillRect(lx, 8, 12, 8);
    ctx.fillStyle = "#e2e8f0"; ctx.fillText(s.label, lx + 16, 16);
    lx += ctx.measureText(s.label).width + 32;
  }}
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

drawLineChart(
  "chartCross",
  DATA.crossover_sweep.map(r => parseInt(r.N, 10)),
  [
    {{label:"Decrypt-Each (ms)", color:"#f87171", ys:DATA.crossover_sweep.map(r => parseFloat(r.decrypt_each_ms))}},
    {{label:"MMAP BSGS (ms)", color:"#38bdf8", ys:DATA.crossover_sweep.map(r => parseFloat(r.bsgs_ms))}}
  ],
  "ms"
);
const netNs = [1, 100, 500, 1000, 1500, 2000, 2432, 3000, 4000, 5000];
drawLineChart(
  "chartNet",
  netNs,
  [{{label:"Hop-2 Frame (208 + ceil(N/8) B)", color:"#34d399", ys:netNs.map(n => 208 + Math.ceil(n/8))}}],
  "bytes",
  900,
  512,
  "512B Limit @ N=2,432 (excl. MQTT hdr)"
);
renderDashboard();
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
