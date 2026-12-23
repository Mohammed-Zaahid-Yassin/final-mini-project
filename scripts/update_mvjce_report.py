"""
Updates the MVJCE Mini Project Report (`Mini_Project_Report_ECDLP_SoftwareFinal.docx`)
with all newly verified software benchmark results, Kangaroo 8*sqrt(W) calibration,
N=6 Python crossover, 208 + ceil(N/8) framing (limit 2,432), 12 security scenarios,
87 passing pytest tests, and the separately labeled ESP32 analytical crossover model.

Formatting rules enforced strictly per user instructions:
  - Preserve original template layout, margins, fonts, cover, certificates, headings, captions.
  - Zero bold text inside prose paragraphs or bullet points (only headings/banners/captions keep bold).
  - Invisible table borders (`w:val="none"`, `sz="0"`, `color="FFFFFF"`) across every table and cell.
  - Rich explanatory prose added to all Chapter 6 result subsections.
  - Two-pass Microsoft Word COM PDF export to synchronize exact TOC / Figure / Table page numbers.
"""

import copy
import csv
import math
import os
import re
import shutil
import sys
import xml.etree.ElementTree as ET
from typing import Dict, List, Optional, Tuple
from PIL import Image as PILImage
import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np
import pypdf

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS_DIR = os.path.join(WORKSPACE_DIR, "results")
FIGS_OUT_DIR = os.path.join(WORKSPACE_DIR, "reproducibility", "mvjce_figures")
TEMPLATE_DOCX = r"D:\College stuff\Mini Project\Results\Mini_Project_Report_ECDLP_SoftwareFinal.docx"

OUT_CODEBASE_DOCX = os.path.join(WORKSPACE_DIR, "Mini_Project_Report_ECDLP_Updated.docx")
OUT_CODEBASE_PDF = os.path.join(WORKSPACE_DIR, "Mini_Project_Report_ECDLP_Updated.pdf")
OUT_RESULTS_DOCX = r"D:\College stuff\Mini Project\Results\Mini_Project_Report_ECDLP_Software_Updated.docx"
OUT_RESULTS_PDF = r"D:\College stuff\Mini Project\Results\Mini_Project_Report_ECDLP_Software_Updated.pdf"

sys.path.insert(0, WORKSPACE_DIR)

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9.5,
    "axes.titlesize": 10.5,
    "axes.labelsize": 9.5,
    "legend.fontsize": 8.5,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
})


def _read_csv(name: str) -> List[Dict[str, str]]:
    with open(os.path.join(RESULTS_DIR, name), "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _load_data() -> Dict:
    sw = _read_csv("software_benchmark.csv")
    cross = _read_csv("crossover_sweep.csv")
    dom = _read_csv("domain_sweep.csv")
    kcap = _read_csv("kangaroo_cap_comparison.csv")
    isim = _read_csv("integer_kangaroo_sim.csv")
    syn = _read_csv("synthetic_scaling.csv")
    sec = _read_csv("graph5_protocol_validation.csv")
    cap2d = _read_csv("capacity_search_2d.csv")
    emodel = _read_csv("esp32_crossover_model.csv")
    esens = _read_csv("esp32_crossover_sensitivity.csv")
    edyn = _read_csv("esp32_crossover_dynamic_model.csv")
    edynsens = _read_csv("esp32_crossover_dynamic_sensitivity.csv")

    xml_path = os.path.join(RESULTS_DIR, "test_results.xml")
    root = ET.parse(xml_path).getroot()
    ts = root.find("testsuite") if root.tag == "testsuites" else root
    total_tests = int(ts.attrib.get("tests", 0))
    passed_tests = total_tests - int(ts.attrib.get("failures", 0)) - int(ts.attrib.get("errors", 0)) - int(ts.attrib.get("skipped", 0))

    cross_n = None
    for i in range(len(cross)):
        if all(float(cross[j]["bsgs_ms"]) < float(cross[j]["decrypt_each_ms"]) for j in range(i, len(cross))):
            cross_n = int(cross[i]["N"])
            break

    base_model_n = next((r["smallest_n_stays_faster"] for r in esens if r["profile"] == "baseline"), "?")
    dyn_model_n = next((r["smallest_n_stays_faster"] for r in edynsens if r["profile"] == "baseline"), "?")
    dyn_sens_vals = [int(r["smallest_n_stays_faster"]) for r in edynsens if not r["smallest_n_stays_faster"].startswith(">")]
    return {
        "sw": sw, "cross": cross, "dom": dom, "kcap": kcap, "isim": isim,
        "syn": syn, "sec": sec, "cap2d": cap2d,
        "emodel": emodel, "esens": esens, "edyn": edyn, "edynsens": edynsens,
        "passed_tests": passed_tests, "total_tests": total_tests,
        "cross_n": cross_n, "base_model_n": base_model_n,
        "dyn_model_n": dyn_model_n,
        "dyn_min": min(dyn_sens_vals) if dyn_sens_vals else "?",
        "dyn_max": max(dyn_sens_vals) if dyn_sens_vals else "?",
    }


def _generate_mvjce_figures(data: Dict) -> Dict[str, str]:
    os.makedirs(FIGS_OUT_DIR, exist_ok=True)
    paths = {}

    # Fig 6.1: Python Software Crossover & Macro Scaling (image6.png slot)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.2, 3.6), dpi=300)
    c_n = [int(r["N"]) for r in data["cross"]]
    c_dec = [float(r["decrypt_each_ms"]) for r in data["cross"]]
    c_bsgs = [float(r["bsgs_ms"]) for r in data["cross"]]
    ax1.plot(c_n, c_dec, "o-", color="#b91c1c", lw=1.8, markersize=4, label="Decrypt-Each")
    ax1.plot(c_n, c_bsgs, "s-", color="#1d4ed8", lw=1.8, markersize=4, label="MMAP BSGS")
    cn = data["cross_n"]
    if cn in c_n:
        idx = c_n.index(cn)
        ax1.axvline(cn, color="#334155", ls="--", lw=1.2)
        ax1.annotate(f"Python crossover N={cn}", xy=(cn, c_bsgs[idx]), xytext=(cn + 1.4, 0.72),
                     arrowprops=dict(arrowstyle="->", color="#334155"), fontsize=8)
    ax1.set_title("Fine-grained Python crossover (cross.py)", fontweight="bold", fontsize=9.5)
    ax1.set_xlabel("Sensors (N)")
    ax1.set_ylabel("Median latency (ms)")
    ax1.grid(True, ls="--", alpha=0.45)
    ax1.legend(loc="upper left")

    s_n = [int(r["N"]) for r in data["sw"]]
    s_dec = [float(r["decrypt_each_ms"]) for r in data["sw"]]
    s_bsgs = [float(r["bsgs_ms"]) for r in data["sw"]]
    s_kang = [float(r["kangaroo_ms"]) for r in data["sw"]]
    ax2.plot(s_n, s_dec, "o-", color="#b91c1c", lw=1.8, markersize=4, label="Decrypt-Each")
    ax2.plot(s_n, s_bsgs, "s-", color="#1d4ed8", lw=1.8, markersize=4, label="MMAP BSGS")
    ax2.plot(s_n, s_kang, "^-", color="#15803d", lw=1.8, markersize=4, label="Kangaroo (8*sqrt(W))")
    ax2.set_xscale("log")
    ax2.set_yscale("log")
    ax2.set_title("Macro Python benchmark (N=1..2,500)", fontweight="bold", fontsize=9.5)
    ax2.set_xlabel("Sensors (N, log)")
    ax2.set_ylabel("Median latency (ms, log)")
    ax2.grid(True, which="both", ls=":", alpha=0.45)
    ax2.legend(loc="upper left", fontsize=7.5)
    plt.tight_layout()
    p61 = os.path.join(FIGS_OUT_DIR, "fig61_python_crossover.png")
    plt.savefig(p61, dpi=300)
    plt.close(fig)
    paths["fig61"] = p61

    # Fig 6.1b: Separate ESP32 Analytical Model (not measured) — Audited Precomputed M=208,333 & Dynamic m=ceil(sqrt(W))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.4, 3.7), dpi=300)
    mn = [int(r["n_sensors"]) for r in data["emodel"]]
    mdec = [float(r["dec_baseline_ms"]) for r in data["emodel"]]
    magg_pre = [float(r["agg_baseline_ms"]) for r in data["emodel"]]
    magg_dyn = [float(r["agg_baseline_ms"]) for r in data["edyn"]]
    ax1.plot(mn, mdec, "o-", color="#b91c1c", lw=1.8, markersize=3.8, label="Opt. Decrypt-Each (batch inv)")
    ax1.plot(mn, magg_pre, "s-", color="#1d4ed8", lw=1.8, markersize=3.8, label="Agg+BSGS M=208,333 (1 GS)")
    ax1.plot(mn, magg_dyn, "^--", color="#15803d", lw=1.6, markersize=3.5, label="Agg+BSGS dynamic m (Jac. batch)")
    bn = int(data["base_model_n"])
    dn = int(data["dyn_model_n"])
    if bn in mn:
        idx = mn.index(bn)
        ax1.axvline(bn, color="#1d4ed8", ls=":", lw=1.1)
        ax1.annotate(f"Precomp N={bn}", xy=(bn, magg_pre[idx]), xytext=(bn + 3.0, 26),
                     arrowprops=dict(arrowstyle="->", color="#1d4ed8"), fontsize=7.2)
    if dn in mn:
        idx = mn.index(dn)
        ax1.axvline(dn, color="#15803d", ls=":", lw=1.1)
        ax1.annotate(f"Dynamic N={dn}", xy=(dn, magg_dyn[idx]), xytext=(dn + 3.0, 62),
                     arrowprops=dict(arrowstyle="->", color="#15803d"), fontsize=7.2)
    ax1.set_title("Audited ESP32 model, not measured", fontweight="bold", fontsize=9.2)
    ax1.set_xlabel("Sensors (N)")
    ax1.set_ylabel("Assumed latency (ms)")
    ax1.grid(True, ls="--", alpha=0.45)
    ax1.legend(loc="upper left", fontsize=6.9)

    key_names = [
        "baseline", "scalar_mult@0.5x", "scalar_mult@2.0x",
        "point_add@0.5x", "point_add@2.0x", "field_mul@0.5x",
        "sha256_compress@2.0x", "worst_overhead_vs_best_smul"
    ]
    key_profs = [r for r in data["edynsens"] if r["profile"] in key_names]
    pre_map = {r["profile"]: int(r["smallest_n_stays_faster"]) for r in data["esens"]}
    all_pre = list(pre_map.values())
    pre_min, pre_max = min(all_pre), max(all_pre)
    y_p = np.arange(len(key_profs))
    h = 0.36
    dyn_vals = [int(r["smallest_n_stays_faster"]) for r in key_profs]
    pre_vals = [pre_map[r["profile"]] for r in key_profs]
    ax2.barh(y_p - h/2, pre_vals, color="#1d4ed8", height=h, label=f"Precomp M=208,333 (N={pre_min}..{pre_max})")
    ax2.barh(y_p + h/2, dyn_vals, color="#15803d", height=h, label=f"Dynamic m Jac. batch (N={data['dyn_min']}..{data['dyn_max']})")
    ax2.set_yticks(y_p)
    ax2.set_yticklabels([r["profile"] for r in key_profs], fontsize=6.9)
    ax2.invert_yaxis()
    ax2.set_xlim(0, max(dyn_vals) + 3.0)
    for i, (pv, dv) in enumerate(zip(pre_vals, dyn_vals)):
        ax2.text(pv + 0.2, i - h/2, f"N={pv}", va="center", fontsize=6.5, color="#1e3a8a")
        ax2.text(dv + 0.2, i + h/2, f"N={dv}", va="center", fontsize=6.5, color="#14532d")
    ax2.set_title("Sensitivity (cand*G charged, no y_parity)", fontweight="bold", fontsize=8.8)
    ax2.set_xlabel(f"Smallest N staying faster (all <= {data['dyn_max']})")
    ax2.grid(True, axis="x", ls=":", alpha=0.45)
    ax2.legend(loc="upper right", fontsize=6.6)
    plt.tight_layout()
    p61b = os.path.join(FIGS_OUT_DIR, "fig61b_esp32_model.png")
    plt.savefig(p61b, dpi=300)
    plt.close(fig)
    paths["fig61b"] = p61b

    # Fig 6.2: Wide-Domain BSGS Sweep & Software Measurement Coverage (image7.png slot)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.2, 3.8), dpi=300, gridspec_kw={"width_ratios": [1.35, 1.0]})
    cap_rows = data["cap2d"]
    ns = sorted(list({int(r["sensors_n"]) for r in cap_rows}))
    doms = []
    for r in cap_rows:
        if r["domain_name"] not in doms:
            doms.append(r["domain_name"])
    lookup = {(int(r["sensors_n"]), r["domain_name"]): r for r in cap_rows}
    grid = np.zeros((len(doms), len(ns)), dtype=int)
    for i, dn in enumerate(doms):
        for j, n in enumerate(ns):
            r = lookup[(n, dn)]
            if r["bsgs_status"] == "Measured (Python CSV)":
                grid[i, j] = 2
            elif r["hop2_within_512b_frame"] == "True":
                grid[i, j] = 1
            else:
                grid[i, j] = 0
    from matplotlib.colors import ListedColormap
    ax1.imshow(grid, cmap=ListedColormap(["#fee2e2", "#f1f5f9", "#bbf7d0"]), aspect="auto", origin="lower", vmin=0, vmax=2)
    for i, dn in enumerate(doms):
        for j, n in enumerate(ns):
            txt = "Meas." if grid[i, j] == 2 else ("NM" if grid[i, j] == 1 else ">512B")
            ax1.text(j, i, txt, ha="center", va="center", fontsize=5.5, color="#0f172a")
    ax1.set_xticks(range(len(ns)))
    ax1.set_xticklabels([str(n) if n < 1000 else f"{n/1000:.1f}k" if n%1000 else f"{n//1000}k" for n in ns], rotation=45, fontsize=6.5)
    ax1.set_yticks(range(len(doms)))
    ax1.set_yticklabels([d.split(" ")[0] for d in doms], fontsize=7)
    ax1.set_title("2D Measurement & Frame Coverage", fontweight="bold", fontsize=9)
    ax1.set_xlabel("Sensors (N) [Green=Meas, Grey=NM, Red=>512B]", fontsize=7.5)

    dbits = [int(r["bits"]) for r in data["dom"]]
    dms = [float(r["bsgs_ms"]) for r in data["dom"]]
    ax2.plot(dbits, dms, "s-", color="#1d4ed8", lw=1.8, markersize=4.5)
    ax2.set_yscale("log")
    ax2.set_xticks(dbits)
    ax2.set_xticklabels([f"{b}b" for b in dbits], fontsize=8)
    for b, v, r in zip(dbits, dms, data["dom"]):
        ax2.text(b, v * 1.35, f"{v} ms", ha="center", fontsize=7)
    ax2.set_ylim(0.3, max(dms) * 5.0)
    ax2.set_title("Wide-domain BSGS (domain_sweep.csv)", fontweight="bold", fontsize=9)
    ax2.set_xlabel("Search width bits (all 15/15 ok)")
    ax2.set_ylabel("Latency (ms, log)")
    ax2.grid(True, which="both", ls=":", alpha=0.45)
    plt.tight_layout()
    p62 = os.path.join(FIGS_OUT_DIR, "fig62_domain_coverage.png")
    plt.savefig(p62, dpi=300)
    plt.close(fig)
    paths["fig62"] = p62

    # Fig 6.3: Kangaroo Integer Simulation & P-256 Step-Cap Comparison (image8.png slot)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.2, 3.6), dpi=300)
    iw = [int(r["log2_w"]) for r in data["isim"]]
    ip50 = [int(r["p50_steps"]) for r in data["isim"]]
    ip95 = [int(r["p95_steps"]) for r in data["isim"]]
    icap = [int(r["step_cap"]) for r in data["isim"]]
    ax1.plot(iw, ip50, "o-", color="#1d4ed8", lw=1.8, label="Integer Sim p50")
    ax1.plot(iw, ip95, "s--", color="#b91c1c", lw=1.6, label="Integer Sim p95")
    ax1.plot(iw, icap, ":", color="#334155", lw=1.4, label="Cap (16*sqrt(W) jumps)")
    ax1.set_yscale("log")
    ax1.set_xticks(iw)
    ax1.set_xticklabels([f"2^{k}" for k in iw])
    ax1.set_title("Integer Kangaroo steps (all 50/50)", fontweight="bold", fontsize=9)
    ax1.set_xlabel("Search width W")
    ax1.set_ylabel("Total jumps (log)")
    ax1.grid(True, which="both", ls=":", alpha=0.45)
    ax1.legend(loc="upper left", fontsize=7.2)

    caps = ["4*sqrt(W)", "8*sqrt(W)", "16*sqrt(W)"]
    r10 = [next(float(x["successes"]) / float(x["trials"]) * 100 for x in data["kcap"] if int(x["N"])==10 and x["step_cap_formula"]==c) for c in caps]
    r100 = [next(float(x["successes"]) / float(x["trials"]) * 100 for x in data["kcap"] if int(x["N"])==100 and x["step_cap_formula"]==c) for c in caps]
    xp = np.arange(3)
    w = 0.34
    b1 = ax2.bar(xp - w/2, r10, w, color="#1d4ed8", label="N=10 (100 trials)")
    b2 = ax2.bar(xp + w/2, r100, w, color="#15803d", label="N=100 (100 trials)")
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax2.text(bar.get_x() + bar.get_width()/2, h + 1.5, f"{h:.0f}%", ha="center", fontsize=7.5)
    ax2.set_ylim(0, 130)
    ax2.set_xticks(xp)
    ax2.set_xticklabels(caps, fontsize=8)
    ax2.set_title("Real P-256 curve cap comparison", fontweight="bold", fontsize=9)
    ax2.set_ylabel("Success rate (%)")
    ax2.grid(True, axis="y", ls="--", alpha=0.45)
    ax2.legend(loc="upper left", fontsize=7.2)
    plt.tight_layout()
    p63 = os.path.join(FIGS_OUT_DIR, "fig63_kangaroo.png")
    plt.savefig(p63, dpi=300)
    plt.close(fig)
    paths["fig63"] = p63

    # Fig 6.4: Software Table-Structure Allocations (image9.png slot)
    fig, ax = plt.subplots(figsize=(7.6, 3.3), dpi=300)
    methods = ["Decrypt-Each LUT\n(D=1,201, 12B eq)", "Kangaroo DP Cap\n(1,024 x 16 B)", "MMAP BSGS File\n(208,333 x 12 B)"]
    kb_vals = [1201 * 12 / 1024.0, 16384 / 1024.0, 2499996 / 1024.0]
    bars = ax.bar(methods, kb_vals, color=["#b91c1c", "#15803d", "#1d4ed8"], width=0.5)
    ax.set_yscale("log")
    ax.set_ylim(1, 12000)
    for bar, kv in zip(bars, kb_vals):
        ax.text(bar.get_x() + bar.get_width()/2, kv * 1.25, f"{kv:,.1f} KB\n({int(round(kv*1024)):,} B)", ha="center", fontsize=8)
    ax.set_title("Software Data-Structure Footprints (Arithmetic Allocation, Not ESP32 RAM)", fontweight="bold", fontsize=9.5)
    ax.set_ylabel("Table size (KB, log)")
    ax.grid(True, axis="y", ls="--", alpha=0.45)
    plt.tight_layout()
    p64 = os.path.join(FIGS_OUT_DIR, "fig64_memory.png")
    plt.savefig(p64, dpi=300)
    plt.close(fig)
    paths["fig64"] = p64

    # Fig 6.5: Corrected 208 + ceil(N/8) Hop-2 Message Size vs 512 B Ceiling (image10.png slot)
    fig, ax = plt.subplots(figsize=(7.6, 3.4), dpi=300)
    ns_line = np.array([1, 100, 500, 1000, 1500, 2000, 2432, 3000, 4000, 5000])
    hop2_line = np.array([208 + math.ceil(n / 8) for n in ns_line])
    ax.plot(ns_line, hop2_line, color="#1d4ed8", lw=2.0, label="Serialized Hop-2 frame: 208 + ceil(N/8) B")
    syn_n = [int(r["n_sensors"]) for r in data["syn"]]
    syn_b = [int(r["hop2_payload_bytes"]) for r in data["syn"]]
    ax.scatter(syn_n, syn_b, color="#d97706", edgecolor="black", s=45, zorder=5, label="Measured synthetic_scaling.csv")
    ax.axhline(512, color="#b91c1c", ls="--", lw=1.4, label="512-byte payload budget (excl. MQTT headers)")
    ax.axvline(2432, color="#15803d", ls="-.", lw=1.3)
    ax.annotate("Limit: 2,432 identities\n(208 + ceil(2432/8) = 512 B)", xy=(2432, 512), xytext=(2750, 310),
                arrowprops=dict(arrowstyle="->", color="#15803d"), fontsize=8,
                bbox=dict(boxstyle="round,pad=0.25", fc="#ecfdf5", ec="#15803d"))
    ax.set_title("Aggregate Hop-2 Frame Size (208 Fixed Bytes + Bitmask)", fontweight="bold", fontsize=9.5)
    ax.set_xlabel("Enrolled sensor identities (N)")
    ax.set_ylabel("Aggregate payload (bytes)")
    ax.grid(True, ls="--", alpha=0.45)
    ax.legend(loc="upper left", fontsize=8)
    plt.tight_layout()
    p65 = os.path.join(FIGS_OUT_DIR, "fig65_bandwidth.png")
    plt.savefig(p65, dpi=300)
    plt.close(fig)
    paths["fig65"] = p65

    # Fig 6.6: Protocol Validation (All 12 Executed Scenarios, 240 Runs) (image11.png slot)
    fig, ax = plt.subplots(figsize=(8.6, 3.8), dpi=300)
    labels = [f"{r['attack_id']}: {r['security_test_case']}" for r in data["sec"]]
    trials = [int(r["trials_conducted"]) for r in data["sec"]]
    cols = ["#15803d" if r["attack_id"] == "ATK-01" else "#b91c1c" for r in data["sec"]]
    y = np.arange(len(labels))
    ax.barh(y, trials, color=cols, height=0.65)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=7.5)
    ax.invert_yaxis()
    ax.set_xlim(0, 35)
    for i, r in enumerate(data["sec"]):
        ax.text(int(r["trials_conducted"]) + 0.4, i, f"{r['trials_enforced']}/{r['trials_conducted']} ({r['protocol_outcome']})", va="center", fontsize=7.2)
    ax.set_title("Executed Python Protocol Validation Trials (graph5_protocol_validation.csv)", fontweight="bold", fontsize=9.5)
    ax.set_xlabel("Executed trials per scenario (total = 240, 100% enforced)")
    ax.grid(True, axis="x", ls=":", alpha=0.45)
    plt.tight_layout()
    p66 = os.path.join(FIGS_OUT_DIR, "fig66_security.png")
    plt.savefig(p66, dpi=300)
    plt.close(fig)
    paths["fig66"] = p66

    paths["fig67"] = os.path.join(WORKSPACE_DIR, "docs", "figures", "graph1_fixed_point_encoding.png")
    paths["fig68"] = os.path.join(WORKSPACE_DIR, "docs", "figures", "graph3_aggregation_correctness.png")
    return paths


def _replace_paragraph_text(par, text: str, bold: bool = False):
    """Preserves paragraph pPr while replacing text as plain unbold (or specified) runs."""
    # Capture template rPr from first run if present
    template_rPr = None
    if par.runs:
        r0_rPr = par.runs[0]._r.find(qn("w:rPr"))
        if r0_rPr is not None:
            template_rPr = copy.deepcopy(r0_rPr)
    for r in list(par._p.findall(qn("w:r"))):
        par._p.remove(r)
    run = par.add_run(text)
    if template_rPr is not None:
        new_rPr = copy.deepcopy(template_rPr)
        for tag in ("w:b", "w:bCs"):
            el = new_rPr.find(qn(tag))
            if el is not None:
                new_rPr.remove(el)
        cur_rPr = run._r.find(qn("w:rPr"))
        if cur_rPr is not None:
            run._r.remove(cur_rPr)
        run._r.insert(0, new_rPr)
    run.bold = bold


def _add_body_paragraph_after(anchor_par, text: str, style_from_par=None):
    """Inserts a new Normal justified body paragraph directly after anchor_par with ZERO bold."""
    new_p = OxmlElement("w:p")
    src_par = style_from_par if style_from_par is not None else anchor_par
    anchor_pPr = src_par._p.find(qn("w:pPr"))
    if anchor_pPr is not None:
        new_p.append(copy.deepcopy(anchor_pPr))
    else:
        pPr = parse_xml(f'<w:pPr {nsdecls("w")}><w:spacing w:after="160" w:line="360" w:lineRule="auto"/><w:jc w:val="both"/></w:pPr>')
        new_p.append(pPr)
    r = OxmlElement("w:r")
    t = OxmlElement("w:t")
    t.text = text
    r.append(t)
    new_p.append(r)
    anchor_par._p.addnext(new_p)
    # Return wrapped Paragraph via parent
    return docx.text.paragraph.Paragraph(new_p, anchor_par._parent)


def _add_caption_after(anchor_par, text: str):
    """Inserts a centered bold caption paragraph kept attached to the following table/figure."""
    new_p = OxmlElement("w:p")
    pPr = parse_xml(f'<w:pPr {nsdecls("w")}><w:keepNext/><w:spacing w:before="120" w:after="80" w:line="276" w:lineRule="auto"/><w:jc w:val="center"/></w:pPr>')
    new_p.append(pPr)
    r = OxmlElement("w:r")
    rPr = parse_xml(f'<w:rPr {nsdecls("w")}><w:b/><w:sz w:val="22"/><w:szCs w:val="22"/></w:rPr>')
    r.append(rPr)
    t = OxmlElement("w:t")
    t.text = text
    r.append(t)
    new_p.append(r)
    anchor_par._p.addnext(new_p)
    return docx.text.paragraph.Paragraph(new_p, anchor_par._parent)


def _add_picture_paragraph_after(anchor_par, img_path: str, width_in: float = 5.20833):
    new_p = OxmlElement("w:p")
    pPr = parse_xml(f'<w:pPr {nsdecls("w")}><w:spacing w:after="60" w:line="276" w:lineRule="auto"/><w:jc w:val="center"/></w:pPr>')
    new_p.append(pPr)
    anchor_par._p.addnext(new_p)
    par = docx.text.paragraph.Paragraph(new_p, anchor_par._parent)
    with PILImage.open(img_path) as im:
        pw, ph = im.size
    h_in = width_in * (ph / float(pw))
    par.add_run().add_picture(img_path, width=Inches(width_in), height=Inches(h_in))
    return par


def _replace_embedded_image(doc, img_par, new_img_path: str, target_w_in: float = 5.20833):
    REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    blips = img_par._p.xpath(".//*[local-name()='blip']")
    if not blips or not os.path.exists(new_img_path):
        return
    rid = blips[0].get(f"{{{REL_NS}}}embed")
    part = doc.part.related_parts[rid]
    with open(new_img_path, "rb") as f:
        part._blob = f.read()
    with PILImage.open(new_img_path) as im:
        pw, ph = im.size
    cx = int(target_w_in * 914400)
    cy = int(target_w_in * (ph / float(pw)) * 914400)
    for el in img_par._p.xpath(".//*[local-name()='extent']"):
        el.set("cx", str(cx))
        el.set("cy", str(cy))
    for el in img_par._p.xpath(".//*[local-name()='ext']"):
        if el.get("cx") is not None:
            el.set("cx", str(cx))
            el.set("cy", str(cy))


def _set_table_data(tbl, headers: List[str], rows: List[List[str]]):
    # Resize row count to match 1 + len(rows)
    while len(tbl.rows) > 1 + len(rows):
        tr = tbl.rows[-1]._tr
        tbl._tbl.remove(tr)
    while len(tbl.rows) < 1 + len(rows):
        new_tr = copy.deepcopy(tbl.rows[-1]._tr)
        tbl._tbl.append(new_tr)

    # Set header cells (bold as header) and body cells (never bold)
    for j, h in enumerate(headers):
        _replace_paragraph_text(tbl.rows[0].cells[j].paragraphs[0], str(h), bold=True)
    for i, rvals in enumerate(rows):
        row = tbl.rows[i + 1]
        for j, v in enumerate(rvals):
            # Remove extra paragraphs in cell if any
            c = row.cells[j]
            while len(c.paragraphs) > 1:
                c._tc.remove(c.paragraphs[-1]._p)
            _replace_paragraph_text(c.paragraphs[0], str(v), bold=False)


def _clone_table_after(anchor_par, template_tbl, headers: List[str], rows: List[List[str]]):
    """Clones template_tbl structure after anchor_par with new col count, data, and invisible borders."""
    new_tbl_el = copy.deepcopy(template_tbl._tbl)
    anchor_par._p.addnext(new_tbl_el)
    new_tbl = docx.table.Table(new_tbl_el, anchor_par._parent)
    # Adjust column count if different
    cur_cols = len(new_tbl.columns)
    target_cols = len(headers)
    if cur_cols != target_cols:
        # Rebuild gridCols equally over total width
        tblGrid = new_tbl._tbl.tblGrid
        gcols = list(tblGrid.findall(qn("w:gridCol")))
        tot_w = sum(int(g.get(qn("w:w"))) for g in gcols) or 9000
        per_col = tot_w // target_cols
        for g in gcols:
            tblGrid.remove(g)
        for _ in range(target_cols):
            tblGrid.append(parse_xml(f'<w:gridCol {nsdecls("w")} w:w="{per_col}"/>'))
        for tr in new_tbl._tbl.findall(qn("w:tr")):
            tcs = list(tr.findall(qn("w:tc")))
            while len(tcs) > target_cols:
                tr.remove(tcs.pop())
            while len(tcs) < target_cols:
                ntc = copy.deepcopy(tcs[-1])
                tr.append(ntc)
                tcs.append(ntc)
            for tc in tr.findall(qn("w:tc")):
                tcPr = tc.get_or_add_tcPr()
                tcW = tcPr.find(qn("w:tcW"))
                if tcW is not None:
                    tcW.set(qn("w:w"), str(per_col))
    _set_table_data(new_tbl, headers, rows)
    return new_tbl


def _make_all_table_borders_invisible(doc):
    """Removes every border from every table and every cell cleanly."""
    invisible_tbl_borders = (
        f'<w:tblBorders {nsdecls("w")}>'
        '<w:top w:val="none" w:sz="0" w:space="0" w:color="FFFFFF"/>'
        '<w:left w:val="none" w:sz="0" w:space="0" w:color="FFFFFF"/>'
        '<w:bottom w:val="none" w:sz="0" w:space="0" w:color="FFFFFF"/>'
        '<w:right w:val="none" w:sz="0" w:space="0" w:color="FFFFFF"/>'
        '<w:insideH w:val="none" w:sz="0" w:space="0" w:color="FFFFFF"/>'
        '<w:insideV w:val="none" w:sz="0" w:space="0" w:color="FFFFFF"/>'
        '</w:tblBorders>'
    )
    invisible_tc_borders = (
        f'<w:tcBorders {nsdecls("w")}>'
        '<w:top w:val="none" w:sz="0" w:space="0" w:color="FFFFFF"/>'
        '<w:left w:val="none" w:sz="0" w:space="0" w:color="FFFFFF"/>'
        '<w:bottom w:val="none" w:sz="0" w:space="0" w:color="FFFFFF"/>'
        '<w:right w:val="none" w:sz="0" w:space="0" w:color="FFFFFF"/>'
        '<w:insideH w:val="none" w:sz="0" w:space="0" w:color="FFFFFF"/>'
        '<w:insideV w:val="none" w:sz="0" w:space="0" w:color="FFFFFF"/>'
        '</w:tcBorders>'
    )
    for tbl in doc.tables:
        tblPr = tbl._tbl.tblPr
        for old in tblPr.findall(qn("w:tblBorders")):
            tblPr.remove(old)
        tblPr.append(parse_xml(invisible_tbl_borders))
        for row in tbl.rows:
            for cell in row.cells:
                tcPr = cell._tc.get_or_add_tcPr()
                for old in tcPr.findall(qn("w:tcBorders")):
                    tcPr.remove(old)
                tcPr.append(parse_xml(invisible_tc_borders))


def _strip_bold_from_prose_paragraphs(doc):
    """
    Ensures zero bold text inside ANY prose/bullet paragraph across the whole document
    while preserving headings, chapter banners, cover titles, and captions.
    """
    heading_styles = {"Heading 1", "Heading 2", "Heading 3", "Title", "Subtitle"}
    for idx, par in enumerate(doc.paragraphs):
        txt = par.text.strip()
        if not txt:
            continue
        if par.style.name in heading_styles:
            continue
        # Keep cover page blocks (P000..P020), Certificate/Declaration/Abstract/TOC titles & signature block (P026..P029, P035..P039, P041, P049, P054..P056)
        if idx in (0, 1, 4, 7, 10, 11, 17, 18, 19, 20, 26, 27, 28, 29, 35, 36, 37, 38, 39, 41, 49, 54, 55, 56):
            continue
        # Keep CHAPTER X cover/banner pairs and Table/Fig captions
        if txt.startswith("CHAPTER ") or txt in (
            "INTRODUCTION", "LITERATURE SURVEY", "EXISTING AND PROPOSED SYSTEM",
            "METHODOLOGY", "IMPLEMENTATION", "RESULTS AND DISCUSSIONS",
            "CONCLUSIONS AND FUTURE SCOPE", "REFERENCES",
        ):
            continue
        if re.match(r"^(Fig|Table)\s+\d+\.\d+[a-z]?\b", txt):
            continue
        # Otherwise strip bold strictly from every run in this paragraph
        for r in par.runs:
            r.bold = False
            rPr = r._r.find(qn("w:rPr"))
            if rPr is not None:
                for tag in ("w:b", "w:bCs"):
                    el = rPr.find(qn(tag))
                    if el is not None:
                        rPr.remove(el)


def _export_pdf_via_word(docx_path: str, pdf_path: str):
    import win32com.client
    print(f"Exporting PDF via Word COM: {docx_path} -> {pdf_path}", flush=True)
    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        doc = word.Documents.Open(
            os.path.abspath(docx_path),
            ConfirmConversions=False,
            ReadOnly=False,
            AddToRecentFiles=False,
        )
        doc.ExportAsFixedFormat(
            OutputFileName=os.path.abspath(pdf_path),
            ExportFormat=17,  # wdExportFormatPDF
            OpenAfterExport=False,
        )
        doc.Close(False)
    finally:
        word.Quit(0)


def _extract_pdf_page_map(pdf_path: str) -> Tuple[Dict[str, str], List[Tuple[int, str]]]:
    """Extracts printed footer page labels (roman or arabic) matching headings, tables, and figures."""
    reader = pypdf.PdfReader(pdf_path)
    pages_text = [p.extract_text() or "" for p in reader.pages]

    def get_footer_label(ptxt: str) -> str:
        m = re.search(r"Page\s*\|\s*(\d+)", ptxt)
        if m:
            return m.group(1)
        lines = [l.strip() for l in ptxt.splitlines() if l.strip()]
        if lines and re.fullmatch(r"[ivxlcdm]+", lines[-1]):
            return lines[-1]
        return "?"

    def find_label(pattern: str, min_page_idx: int = 0) -> str:
        rx = re.compile(pattern, re.I)
        for pi in range(min_page_idx, len(pages_text)):
            if rx.search(pages_text[pi]):
                return get_footer_label(pages_text[pi])
        return "?"

    return pages_text, [get_footer_label(t) for t in pages_text]


def build_updated_mvjce_report():
    data = _load_data()
    figs = _generate_mvjce_figures(data)

    doc = docx.Document(TEMPLATE_DOCX)
    pars = doc.paragraphs
    tbls = doc.tables

    # 1. Abstract (P052)
    pre_sens_vals = [int(r["smallest_n_stays_faster"]) for r in data["esens"]]
    pre_min, pre_max = min(pre_sens_vals), max(pre_sens_vals)
    _replace_paragraph_text(
        pars[52],
        f"The evaluation uses {data['passed_tests']} passing automated tests in Python, real Python software benchmarks up to N = 2,500 sensors and 32-bit plaintext intervals, an integer-space Kangaroo simulation, and a separate ESP32 analytical crossover model (not measured on silicon) with assumed operation timings. In Python, Decrypt-Each is faster for N = 1 to 5, whereas memory-mapped BSGS crosses over at N = {data['cross_n']} and reaches a 201.26x speedup at N = 2,500. Calibrating Kangaroo from 4*sqrt(W) to 8*ceil(sqrt(W)) eliminated timeouts on tested P-256 walks (100/100 at N = 10 and N = 100). Separately, after auditing the ESP32 analytical model to precompute m*G, apply the same Jacobian plus single Montgomery batch inversion rule to both paths, and charge the cand*G verification scalar multiplication (because bsgs_table.bin stores <QI without y_parity), the precomputed M = 208,333 single-giant-step model is at near parity at N = {data['base_model_n']} (21.343 ms vs 21.326 ms, 0.017 ms margin, not a clear speed advantage; range N = {pre_min} to {pre_max} across 16 profiles), while the dynamic m = ceil(sqrt(W)) Jacobian-batch variant crosses over at N = {data['dyn_model_n']} (range N = {data['dyn_min']} to {data['dyn_max']}).",
    )

    # 2. Chapter 1 updates (P069-P071, P073)
    _replace_paragraph_text(pars[69], "Decrypt-Each decrypts each of the N ciphertexts individually and recovers each scalar using a 1,201-entry lookup table. Its cost scales linearly with N.")
    _replace_paragraph_text(pars[70], "BSGS uses a precomputed 208,333-entry binary table sorted by little-endian uint64 SHA-256 X-coordinate fingerprints (2,499,996 bytes) mapped into memory for bounded aggregate recovery.")
    _replace_paragraph_text(pars[71], "Pollard's Kangaroo uses alternating tame and wild walks with distinguished points and a 8*ceil(sqrt(W)) default iteration cap as a lower-storage alternative bounded at 1,024 DP records.")
    _replace_paragraph_text(pars[73], "The parameters studied are measured Python recovery latency, data-structure table storage, binary frame size (210 bytes at Hop-1 and 208 + ceil(N/8) bytes at Hop-2), the number of simulated sensors N, plaintext domain size D, search width W = N*(D - 1) + 1, and a separate ESP32 analytical model (not measured).")

    # 3. Chapter 3 Table 3.1 (tbls[5])
    _set_table_data(tbls[5], ["Evaluation component", "Software status"], [
        ["P-256 Lifted ElGamal and encoding", "Python modules, 20 KAT vectors and unit tests"],
        ["BSGS recovery", "Python mmap binary lookup (<Q sorted) and benchmarks"],
        ["Kangaroo recovery", "Python P-256 walks (8*sqrt(W)) and integer simulator"],
        ["Two-hop HMAC, epoch and quorum", "240 executed protocol trials across ATK-01..ATK-12"],
        ["XOR participation tag", "Python tag generation (sid||epoch; excludes ciphertext)"],
        ["Simulated IoT messaging", "210B Hop-1 / 208 + ceil(N/8) B Hop-2 serializer"],
        ["ESP32 analytical crossover model", "Separate instrumented op-count model (not measured)"],
        ["ESP-IDF C firmware prototypes", "Relocated to future_work/esp32/ (untested on hardware)"],
    ])

    # 4. Chapter 4 Table 4.1 (tbls[6]) & prose (P176, P180, P182, P184, P186-P188)
    _set_table_data(tbls[6], ["Item", "Specification"], [
        ["Curve", "NIST P-256 (secp256r1)"],
        ["Simulated temperature range", "-40 C to 80 C, 0.1 C resolution (D = 1,201)"],
        ["Extended domains explored", "4-bit to 32-bit unsigned intervals via domain_mapping.py"],
        ["Search width", "W = N*(D - 1) + 1 (1200N + 1 for temperature)"],
        ["Kangaroo default cap", "8 * ceil(sqrt(W)) loop iterations (1,024 max DP records)"],
        ["Precomputed BSGS binary file", "208,333 entries x 12 B = 2,499,996 B (sorted <Q)"],
        ["Packet framing limits", "Hop-1: 210 B; Hop-2: 208 + ceil(N/8) B (N <= 2,432 at 512 B)"],
    ])
    _replace_paragraph_text(pars[176], "Limitation: the tag Ti covers only sensor_id and epoch and does not cover the ciphertexts (C1, C2). It detects fabricated offline sensor identities against an aggregator lacking sensor keys, but it does not prove aggregate ciphertext correctness.")
    _replace_paragraph_text(pars[180], "The BSGS module precomputes M = 208,333 baby steps in benchmarks/bsgs_table.bin (2,499,996 B), packing 12-byte records (<QI: uint64 X-fingerprint and uint32 index j) sorted ascending by little-endian uint64 order matching every binary search.")
    _replace_paragraph_text(pars[182], "Pollard's Kangaroo alternates tame and wild walks across 20 geometric jumps around 0.5*sqrt(W), checking distinguished points via LSB_d(Trunc32(SHA256(X_P))) == 0 (max 1,024 records = 16,384 B). The default step cap was calibrated to 8*ceil(sqrt(W)) iterations (16*ceil(sqrt(W)) total jumps).")
    _replace_paragraph_text(pars[184], "Python runtimes are measured directly via benchmark_software.py, sweep.py, and cross.py (commit 39c4fba). Separately, src/esp32_crossover_model.py models hardware using ASSUMED primitive timings with identical rules on both paths: precomputed constants ((100*N)*G, m*G), Jacobian arithmetic, one Montgomery batch inversion per epoch, and a charged cand*G verification scalar multiplication because benchmarks/bsgs_table.bin (<QI) does not store y_parity.")
    _replace_paragraph_text(pars[186], "Python 3.14 with fastecdsa 4.0.0 for NIST P-256 elliptic-curve arithmetic.")
    _replace_paragraph_text(pars[187], f"pytest ({data['passed_tests']} passing tests) and matplotlib / reportlab / python-docx for automated verification and reporting.")
    _replace_paragraph_text(pars[188], "Binary Hop-1/Hop-2 framing serializer (scripts/aggregator_mqtt.py) and paho-mqtt client compatibility.")

    # 5. Chapter 5 Table 5.1 (tbls[7]) & P197, P205
    _set_table_data(tbls[7], ["Module", "Function"], [
        ["encoding.py, elgamal.py, domain_mapping.py", "Fixed-point encoding, Optional typing fix, wide domain presets"],
        ["aggregation.py, protocol.py, authentication.py", "Homomorphic aggregation, XOR participation tag, two-hop HMAC"],
        ["bsgs.py, kangaroo.py", "<Q sorted mmap BSGS and 8*ceil(sqrt(W)) P-256 Kangaroo"],
        ["benchmark_software.py, sweep.py, cross.py", "Macro, wide-domain, crossover, and step-cap CSV benchmarks"],
        ["esp32_model_config.py, esp32_crossover_model.py", "Separate ASSUMED ESP32 analytical model (not measured)"],
        ["aggregator_mqtt.py, integer_kangaroo_sim.py", "208 + ceil(N/8) framing and SHA-256 integer simulator"],
    ])
    _replace_paragraph_text(pars[197], f"The updated verification suite (results/test_results.xml and results/logs/pytest_all.log) passes {data['passed_tests']} out of {data['total_tests']} automated pytest tests (including operation-count unit tests for both paths of the ESP32 analytical model), with zero failures and zero skipped tests.")
    _replace_paragraph_text(pars[205], "Unlogged ESP32 claims and draft C files were relocated to future_work/esp32/ (untested); analytical estimates are reported separately.")

    # 6. Chapter 6: Comprehensive Results Updates + New Tables + Rich Unbold Explanations
    _replace_paragraph_text(
        pars[212],
        "All results reported in this chapter derive strictly from committed Python execution on Windows 11 (Intel Core i5-13450HX, Python 3.14.3, fastecdsa 4.0.0, git commit 39c4fba), verifiable CSV files under results/, and a separately labeled ESP32 analytical crossover model (not measured on hardware). Every prior unlogged hardware number (such as 14.4074 ms scalar multiplication, N = 2 silicon crossover, 374x speedup, 194-byte fixed header, 2,544-sensor framing ceiling, and 5,000 ms watchdog claims) was audited and removed because zero ESP32 serial or build logs existed in the repository."
    )

    # 6.2 Computational Crossover -> Table 6.1 (tbls[8]), explanation, Table 6.1b (Model), Fig 6.1, Fig 6.1b
    _replace_paragraph_text(pars[214], "Table 6.1 Measured Python recovery latency (ms, results/software_benchmark.csv)", bold=True)
    sw_tbl_rows = []
    for r in data["sw"]:
        dec, bsgs, kang = float(r["decrypt_each_ms"]), float(r["bsgs_ms"]), float(r["kangaroo_ms"])
        sp = f"{dec / bsgs:.2f}x" if bsgs > 0 else "0"
        sw_tbl_rows.append([r["N"], f"{int(r['W']):,}", r["decrypt_each_ms"], r["bsgs_ms"], r["kangaroo_ms"], f"{sp} ({r['bsgs_ok']}, {r['kangaroo_ok']})"])
    _set_table_data(tbls[8], ["N", "W", "Decrypt-Each", "BSGS (mmap)", "Kangaroo 8*sqrt(W)", "BSGS Speedup & Rate"], sw_tbl_rows)

    _replace_paragraph_text(
        pars[216],
        f"In fine-grained 200-trial runs executed by cross.py (results/crossover_sweep.csv), Decrypt-Each remains faster for N = 1 through N = 5 because unmasking and dictionary lookup costs only 0.237 ms at N = 1 and 1.189 ms at N = 5, compared to BSGS initialization and binary-search overhead of 1.299 ms to 1.317 ms. At N = {data['cross_n']}, BSGS crosses over at 1.312 ms versus 1.418 ms for Decrypt-Each and remains faster for every larger fleet size tested. At N = 2,500, Decrypt-Each requires 597.329 ms across 2,500 individual point unmaskings whereas MMAP BSGS solves the same shifted aggregate in 2.968 ms, delivering a verified 201.26x speedup. Pollard's Kangaroo avoids large precomputed storage by walking online over curve points, taking 43.793 ms to 1,678.817 ms across N = 1..2,500 with 100% observed recovery under the 8*ceil(sqrt(W)) cap."
    )
    _replace_embedded_image(doc, pars[217], figs["fig61"])
    _replace_paragraph_text(pars[218], "Fig 6.1 Measured Python software crossover (cross.py) and macro scaling (benchmark_software.py)", bold=True)

    # Insert Separate ESP32 Analytical Crossover Model right after Fig 6.1 caption (pars[218])
    p_mod_intro = _add_body_paragraph_after(
        pars[218],
        f"Separate ESP32 Analytical Crossover Model (ESP32 analytical model, not measured): Unlike software execution, hardware estimation requires transparent per-primitive assumptions because no ESP32 silicon timings exist in this project. Auditing src/esp32_crossover_model.py fixed three accounting issues: (1) m*G is precomputed as a constant rather than charged at runtime; (2) both paths use the same Jacobian arithmetic and single Montgomery batch inversion rule (1 modular inversion total, eliminating the prior 17.7 to 81.8 affine inversions); and (3) because benchmarks/bsgs_table.bin stores packed 12-byte <QI records without y_parity, the verification scalar multiplication cand*G is explicitly charged on Agg+BSGS (2.0 scalar_mults total: x*C1_agg plus cand*G). For precomputed M = 208,333 (1 giant step, i = 0 for N = 1..20), N = {data['base_model_n']} is near parity rather than a clear speed advantage (Decrypt-Each 21.343 ms vs Agg+BSGS 21.326 ms, 0.017 ms margin; sensitivity range N = {pre_min} to {pre_max}, with field_mul@0.5x and sha256_compress@2.0x shifting to N = 3), while Agg+BSGS pulls clearly ahead from N = 3 onward (31.577 ms vs 21.350 ms). For the dynamic m = ceil(sqrt(W)) Jacobian-batch variant, baseline crossover is N = {data['dyn_model_n']} (Decrypt-Each 41.810 ms vs Agg+BSGS 34.849 ms; sensitivity range N = {data['dyn_min']} to {data['dyn_max']}).",
        style_from_par=pars[216],
    )
    p_t61b_cap = _add_caption_after(p_mod_intro, "Table 6.1b Audited ESP32 analytical crossover model, not measured (precomputed M=208,333 primary & dynamic m comparison)")
    emodel_pick = [r for r in data["emodel"] if int(r["n_sensors"]) in (1, 2, 3, 4, 6, 7, 10, 15, 20)]
    edyn_map = {int(r["n_sensors"]): r for r in data["edyn"]}
    t61b_rows = [
        [r["n_sensors"], r["dec_scalar_mults"], r["dec_inversions"], r["dec_baseline_ms"],
         r["agg_scalar_mults"], r["agg_inversions"], r["agg_baseline_ms"],
         f"{edyn_map[int(r['n_sensors'])]['agg_baseline_ms']} ({edyn_map[int(r['n_sensors'])]['agg_point_adds']} add)",
         "Agg+BSGS" if r["agg_faster_than_dec"] == "True" else "Decrypt-Each"]
        for r in emodel_pick
    ]
    tbl61b = _clone_table_after(
        p_t61b_cap, tbls[8],
        ["N", "Dec smul", "Dec inv", "Dec (ms)", "Agg smul", "Agg inv", "Precomp (ms)", "Dyn m (ms)", "Faster (Precomp)"],
        t61b_rows,
    )
    # Put Figure 6.1b immediately after Table 6.1b using paragraph XML insertion after tbl61b
    p_anchor_fig61b = OxmlElement("w:p")
    tbl61b._tbl.addnext(p_anchor_fig61b)
    p_tmp = docx.text.paragraph.Paragraph(p_anchor_fig61b, p_t61b_cap._parent)
    p_fig61b_img = _add_picture_paragraph_after(p_tmp, figs["fig61b"])
    p_tmp._p.getparent().remove(p_tmp._p)  # remove empty helper
    p_fig61b_cap = _add_caption_after(p_fig61b_img, "Fig 6.1b ESP32 analytical model, not measured: N = 1..20 curve and sensitivity range")

    # 6.3 Workload and Plaintext Domain -> Table 6.2 (tbls[9]), Fig 6.2, explanation
    _replace_paragraph_text(pars[220], "Table 6.2 Measured Python wide-domain BSGS sweep (results/domain_sweep.csv) & 2D limits", bold=True)
    _set_table_data(tbls[9], ["Domain / Tier", "Search Width (W)", "Max Giant Steps / Config", "Measured BSGS Latency & Rate"], [
        [f"{r['bits']}-bit (2^{r['bits']})", f"{1 << int(r['bits']):,}", f"{int(r['max_giant_steps']):,} giant {'step' if int(r['max_giant_steps'])==1 else 'steps'}", f"{r['bsgs_ms']} ms ({r['ok']})"]
        for r in data["dom"]
    ] + [
        ["Temp (D=1,201, N=2,500)", "3,000,001", "15 giant steps (M=208,333)", f"{data['sw'][-1]['bsgs_ms']} ms ({data['sw'][-1]['bsgs_ok']})"],
        ["Other (N, D) grid pairs", "N*(D - 1) + 1", "Up to N=2,432 (512 B frame)", "Not measured (no fabrication)"],
    ])
    p_h9 = OxmlElement("w:p")
    tbls[9]._tbl.addnext(p_h9)
    p_h9_w = docx.text.paragraph.Paragraph(p_h9, pars[220]._parent)
    _add_body_paragraph_after(
        p_h9_w,
        "Extending per-sensor plaintext width expands aggregate search width W = N*(D - 1) + 1 exponentially while keeping the precomputed table fixed at M = 208,333 records. Because giant-step search work scales as ceil(W / M), every additional 4 plaintext bits increases worst-case giant-step count by roughly 16x (from 1 step at 16-bit to 6 at 20-bit, 81 at 24-bit, 1,289 at 28-bit, and 20,616 steps at 32-bit). In Python sweep.py tests across 15 random scalars per domain, BSGS achieved 100% recovery at all widths, requiring 11.12 ms at 24-bit, 121.47 ms at 28-bit, and 2,317.69 ms at 32-bit. Across the two-dimensional capacity matrix in results/capacity_search_2d.csv, only executed software combinations report timings, while untested (N, D) pairs are strictly reported as Not measured.",
        style_from_par=pars[216],
    )
    p_h9_w._p.getparent().remove(p_h9_w._p)

    _replace_embedded_image(doc, pars[222], figs["fig62"])
    _replace_paragraph_text(pars[223], "Fig 6.2 Two-dimensional measurement coverage and wide-domain BSGS latency scaling", bold=True)

    # 6.4 Kangaroo Simulation -> Table 6.3 (tbls[10]), Table 6.3b (cap comparison), P227 explanation, Fig 6.3
    _replace_paragraph_text(pars[225], "Table 6.3 Integer-space Kangaroo calibration (results/integer_kangaroo_sim.csv, 8*ceil(sqrt(W)) cap)", bold=True)
    _set_table_data(tbls[10], ["W", "DP bits d", "p50 jumps", "p95 jumps", "Observed Success"], [
        [f"2^{r['log2_w']} ({int(r['search_width']):,})", r["d_bits"], f"{int(r['p50_steps']):,}", f"{int(r['p95_steps']):,}", f"{r['successes']}/{r['trials']} ({r['success_rate_pct']}%)"]
        for r in data["isim"]
    ])
    _replace_paragraph_text(
        pars[227],
        "Integer-space Kangaroo simulation using deterministic SHA-256 state hashing (seed=42, 50 trials per search tier) recovered 50/50 runs across W = 2^12 through 2^24 under the updated 8*ceil(sqrt(W)) iteration cap (16*ceil(sqrt(W)) maximum combined jumps), keeping peak distinguished-point table occupancy between 77 and 104 entries out of the 1,024-record ceiling. However, real NIST P-256 walks exhibit different collision variance because jump indices select via affine X_P mod 20 rather than SHA-256 hashing. When evaluated on 100 real P-256 curve instances per configuration in cross.py (Table 6.3b), the legacy 4*sqrt(W) limit suffered 33% timeouts at N = 10 (67/100) and 17% timeouts at N = 100 (83/100), whereas 8*sqrt(W) and 16*sqrt(W) achieved 100/100 recovery at both sensor counts."
    )
    p_t63b_cap = _add_caption_after(pars[227], "Table 6.3b Real P-256 Kangaroo step-cap comparison (results/kangaroo_cap_comparison.csv)")
    _clone_table_after(
        p_t63b_cap, tbls[10],
        ["N", "W", "Iteration Cap", "Trials", "Observed Success"],
        [[r["N"], f"{int(r['W']):,}", r["step_cap_formula"], r["trials"], f"{r['rate_str']} ({int(r['successes'])/int(r['trials'])*100:.0f}%)"] for r in data["kcap"]],
    )
    _replace_embedded_image(doc, pars[228], figs["fig63"])
    _replace_paragraph_text(pars[229], "Fig 6.3 Integer-space step scaling (8*sqrt(W)) and real P-256 step-cap reliability", bold=True)

    # 6.5 Memory Usage -> Table 6.4 (tbls[11]), Fig 6.4, add explanation
    _replace_paragraph_text(pars[231], "Table 6.4 Software data-structure table sizes (arithmetic allocation, not ESP32 RAM)", bold=True)
    _set_table_data(tbls[11], ["Method", "Bounded In-Memory / LUT Structure", "Persistent Precomputed Binary Storage"], [
        ["Decrypt-Each (D = 1,201)", "1,201-entry X-coordinate lookup table (14,412 B at 12 B/entry)", "0 bytes"],
        ["MMAP BSGS", "O(1) transient curve accumulators during mmap binary search", "2,499,996 bytes (208,333 records x 12 B, <Q sorted)"],
        ["Pollard's Kangaroo", "16,384 bytes cap (1,024 DP records x 16 B) + 20 jump entries", "0 bytes"],
    ])
    _replace_embedded_image(doc, pars[233], figs["fig64"])
    _replace_paragraph_text(pars[234], "Fig 6.4 Software data-structure footprint comparison across recovery algorithms", bold=True)
    _add_body_paragraph_after(
        pars[234],
        "Table 6.4 and Fig 6.4 summarize the structural space-time trade-off between precomputation and bounded working tables in software. Decrypt-Each requires a lookup table scaling linearly with per-sensor domain size D (12*D bytes in packed representation, equal to 14,412 bytes at D = 1,201 but exceeding 786 KB for a 16-bit domain). MMAP BSGS offloads baby-step storage into the immutable 2,499,996-byte binary file mapped read-only during search, enabling sub-3 ms queries for N = 2,500. Pollard's Kangaroo avoids any persistent baby-step file by holding at most 1,024 distinguished-point records (16,384 bytes equivalent capacity), trading larger step counts for minimal space. Because ESP32 hardware remains untested, physical SRAM heap high-water marks are not reported.",
        style_from_par=pars[216],
    )

    # 6.6 Network Bandwidth -> P236, Fig 6.5 (image10.png), synthetic scaling explanation
    _replace_paragraph_text(
        pars[236],
        f"In scripts/aggregator_mqtt.py, every Hop-1 sensor packet is strictly fixed at 210 bytes (two 65-byte uncompressed P-256 points C1 and C2, 8-byte sequence counter, 8-byte epoch, 32-byte participation tag, and 32-byte Hop-1 HMAC), so cumulative Hop-1 ingress grows linearly as 210*N bytes per epoch (21,000 B at N = 100; 210,000 B at N = 1,000; 1,050,000 B at N = 5,000 in results/synthetic_scaling.csv). By contrast, the serialized Hop-2 aggregate container is exactly 208 + ceil(N / 8) bytes, combining aggregated C1 and C2 points, metadata, bitmask, aggregate XOR tag, and Hop-2 HMAC. Verified outputs in synthetic_scaling.csv measured 221 bytes at N = 100 (0.269 s encrypt / 0.145 s aggregate), 333 bytes at N = 1,000, and 833 bytes at N = 5,000. Under a 512-byte application frame ceiling (excluding MQTT topic strings and transport headers), maximum identity capacity is strictly N = 2,432 sensors, replacing the legacy 194-byte / 2,544 estimate. Furthermore, because P-256 SEC1 points remain 65 bytes each regardless of integer domain width, expanding telemetry from 4-bit to 32-bit leaves Hop-1 (210 B) and Hop-2 (208 + ceil(N/8) B) wire byte sizes unchanged."
    )
    _replace_embedded_image(doc, pars[237], figs["fig65"])
    _replace_paragraph_text(pars[238], "Fig 6.5 Aggregate Hop-2 frame scaling (208 + ceil(N/8) B) and 512-byte ceiling at N = 2,432", bold=True)

    # 6.7 Security Validation -> Table 6.5 (tbls[12]), Fig 6.6 (image11.png), add explanation
    _replace_paragraph_text(pars[240], "Table 6.5 Executed protocol validation trials in Python (results/graph5_protocol_validation.csv)", bold=True)
    _set_table_data(tbls[12], ["Case", "Trials", "Outcome"], [
        [f"{r['attack_id']}: {r['security_test_case']}", f"{r['trials_enforced']}/{r['trials_conducted']}", r["protocol_outcome"]]
        for r in data["sec"]
    ])
    _replace_embedded_image(doc, pars[242], figs["fig66"])
    _replace_paragraph_text(pars[243], "Fig 6.6 Executed protocol security enforcement across all 12 scenarios (240 runs)", bold=True)
    _add_body_paragraph_after(
        pars[243],
        "Protocol enforcement was measured dynamically across all 12 documented cases (ATK-01 through ATK-12), executing 20 real protocol invocations per scenario (240 total runs saved per-trial in results/logs/protocol_validation_240.log and summarized in results/graph5_protocol_validation.csv). Split into valid versus attack cases, the valid baseline scenario (ATK-01) achieved 20/20 accepted (100.0%), and the 11 attack scenarios (ATK-02 through ATK-12) achieved 220/220 rejected (100.0%) across ciphertext modifications, forged HMAC tags, packet replays, out-of-order sequences, stale epochs, unregistered sensor injections, aggregate count/bitmask tampering, decryptor epoch rollbacks, and cross-sensor key confusion attacks. As established in Section 4.3, the XOR participation tag validates enrolled participation against an untrusted aggregator lacking sensor keys, while aggregate ciphertext arithmetic integrity remains outside the XOR tag's cryptographic coverage.",
        style_from_par=pars[216],
    )

    # 6.8 Encoding and Correctness -> Fig 6.7, Fig 6.8, add explanation
    _replace_embedded_image(doc, pars[245], figs["fig67"])
    _replace_embedded_image(doc, pars[247], figs["fig68"])
    _add_body_paragraph_after(
        pars[248],
        "Fig 6.7 confirms strict linear monotonicity of C99 round-away-from-zero fixed-point encoding across the reference interval T in [-40.0, 80.0] deg C mapped to M in [100, 1300]. Across 1,201 fine-grained 0.1 deg C verification steps with fractional offsets in results/graph2_quantization_error.csv, maximum absolute quantization error was measured at 0.0400 deg C (mean 0.0256 deg C), strictly inside the theoretical +-0.05 deg C bound. Fig 6.8 verifies additive homomorphic aggregation across N = 1 to 100 sensors in results/graph3_aggregation_correctness.csv (sum M = 653 at N = 1 up to 75,869 at N = 100), confirming P_shifted == (M_sum - 100*N)*G on every scale tier alongside Point at Infinity short-circuiting when all nodes report -40.0 deg C.",
        style_from_par=pars[216],
    )

    # 7. Chapter 7 Conclusion & Future Scope
    _replace_paragraph_text(
        pars[255],
        f"The mini project delivered a software-verified Python reference implementation of privacy-preserving three-tier IoT telemetry aggregation over NIST P-256 Lifted ElGamal, backed by {data['passed_tests']}/{data['total_tests']} passing pytest tests, 240 executed protocol validation runs (20/20 valid accepted and 220/220 attack rejected, including in-epoch ATK-04 replay and wrong-but-in-range ATK-09 count mismatch), and reproducible CSV benchmarks. Across empirical Python runs, Decrypt-Each leads up to N = 5, while MMAP BSGS crosses over at N = {data['cross_n']} and achieves a 201.26x speedup at N = 2,500 alongside 100% wide-domain recovery up to 32-bit search intervals. Updating Pollard's Kangaroo to an 8*ceil(sqrt(W)) cap restored 100/100 observed P-256 recovery, and binary serialization analysis corrected Hop-2 capacity strictly to 2,432 identities under a 512-byte budget. Separately, the audited ESP32 analytical model (not measured; m*G precomputed, Jacobian batch inversion on both paths, cand*G verification charged since bsgs_table.bin stores <QI without y_parity) indicates near parity at N = {data['base_model_n']} (21.343 ms vs 21.326 ms, 0.017 ms margin, not a clear speed advantage; range N = {pre_min} to {pre_max}) for precomputed M = 208,333 single-giant-step search, and crossover at N = {data['dyn_model_n']} (range N = {data['dyn_min']} to {data['dyn_max']}) for the dynamic m = ceil(sqrt(W)) Jacobian-batch variant."
    )
    _replace_paragraph_text(pars[257], "Compile, flash, and measure the untested ESP-IDF C prototypes located in future_work/esp32/ on physical ESP32 hardware after fixing the BSGS loop ceiling in flash_bsgs.c.")
    _replace_paragraph_text(pars[258], "Profile real MQTT broker transport framing, TLS overhead, and end-to-end Wi-Fi latency beyond the 208 + ceil(N/8)-byte application payload.")
    _replace_paragraph_text(pars[259], "Replace assumed timing parameters in src/esp32_model_config.py with verified Mbed TLS ESP32 silicon timings once hardware instrumentation is available.")
    _replace_paragraph_text(pars[260], "Evaluate adaptive recovery or partitioning strategies for multi-sensor workloads above 32-bit combined search widths.")
    _replace_paragraph_text(pars[261], "Investigate compact aggregate-correctness proofs (e.g., batched zero-knowledge range/sum proofs) to complement participation XOR-MACs.")

    # Apply global formatting rules strictly:
    # 1. Zero bold inside any paragraph / list item (keep only headings, cover blocks, captions, table headers)
    _strip_bold_from_prose_paragraphs(doc)
    # 2. Invisible table borders on ALL tables
    _make_all_table_borders_invisible(doc)

    # Save Pass 1 and export PDF via Word to read exact rendered page numbers for TOC / Fig List / Table List
    os.makedirs(os.path.dirname(OUT_RESULTS_DOCX), exist_ok=True)
    doc.save(OUT_CODEBASE_DOCX)
    _export_pdf_via_word(OUT_CODEBASE_DOCX, OUT_CODEBASE_PDF)

    # Pass 2: Extract real page numbers from Pass 1 PDF and update Table 2 (TOC), Table 3 (Figures), Table 4 (Tables)
    reader = pypdf.PdfReader(OUT_CODEBASE_PDF)
    pages_txt = [p.extract_text() or "" for p in reader.pages]

    def page_lbl(ptxt: str) -> str:
        m = re.search(r"Page\s*\|\s*(\d+)", ptxt)
        if m:
            return m.group(1)
        lines = [l.strip() for l in ptxt.splitlines() if l.strip()]
        if lines and re.fullmatch(r"[ivxlcdm]+", lines[-1]):
            return lines[-1]
        return "?"

    def find_pg(regex: str, start_idx: int = 8) -> str:
        rx = re.compile(regex)
        for pi in range(start_idx, len(pages_txt)):
            if rx.search(pages_txt[pi]):
                return page_lbl(pages_txt[pi])
        return "?"

    # Update Table 2 (TOC) page numbers dynamically
    roman_front = {"CERTIFICATE": "ii", "DECLARATION": "iii", "ACKNOWLEDGEMENT": "iv", "ABSTRACT": "v"}
    for row in tbls[2].rows[1:]:
        title = row.cells[1].text.strip()
        if title in roman_front:
            pg = roman_front[title]
        elif title in ("INTRODUCTION", "LITERATURE SURVEY", "EXISTING AND PROPOSED SYSTEM", "METHODOLOGY", "IMPLEMENTATION", "RESULTS AND DISCUSSIONS", "CONCLUSIONS AND FUTURE SCOPE", "REFERENCES"):
            pg = find_pg(rf"(?m)^\s*{re.escape(title)}\s*$", 7)
        elif title == "2.1–2.12 Paper-wise Literature Review":
            pg = find_pg(r"2\.1\s+A Fully Homomorphic", 7)
        else:
            key_prefix = re.escape(title[:22])
            pg = find_pg(key_prefix, 7)
        _replace_paragraph_text(row.cells[2].paragraphs[0], pg, bold=False)

    # Update Table 3 (List of Figures) including new Fig 6.1b and updated Fig 6.5 title
    fig_entries = [
        ["3.1", "Three-tier system architecture", find_pg(r"Fig\s+3\.1", 8)],
        ["4.1", "Encryption and aggregation pipeline", find_pg(r"Fig\s+4\.1", 8)],
        ["4.2", "Two-hop authentication sequence", find_pg(r"Fig\s+4\.2", 8)],
        ["6.1", "Measured Python software crossover and macro scaling", find_pg(r"Fig\s+6\.1\b", 8)],
        ["6.1b", "ESP32 analytical model (not measured): curve and sensitivity", find_pg(r"Fig\s+6\.1b", 8)],
        ["6.2", "Two-dimensional coverage and wide-domain BSGS latency", find_pg(r"Fig\s+6\.2", 8)],
        ["6.3", "Integer Kangaroo scaling and P-256 step-cap reliability", find_pg(r"Fig\s+6\.3", 8)],
        ["6.4", "Software data-structure footprint comparison", find_pg(r"Fig\s+6\.4", 8)],
        ["6.5", "Aggregate Hop-2 frame size (208 + ceil(N/8) B) and 512 B ceiling", find_pg(r"Fig\s+6\.5", 8)],
        ["6.6", "Executed protocol security validation across 12 scenarios", find_pg(r"Fig\s+6\.6", 8)],
        ["6.7", "Fixed-point temperature encoding", find_pg(r"Fig\s+6\.7", 8)],
        ["6.8", "Homomorphic aggregation correctness", find_pg(r"Fig\s+6\.8", 8)],
    ]
    _set_table_data(tbls[3], ["S. No.", "Name of Figure", "Page No."], fig_entries)

    # Update Table 4 (List of Tables) including new Table 6.1b and Table 6.3b
    tbl_entries = [
        ["3.1", "Software implementation and evaluation status", find_pg(r"Table\s+3\.1", 8)],
        ["4.1", "Design specifications", find_pg(r"Table\s+4\.1", 8)],
        ["5.1", "Main software modules", find_pg(r"Table\s+5\.1", 8)],
        ["6.1", "Measured Python recovery latency (ms)", find_pg(r"Table\s+6\.1\b", 8)],
        ["6.1b", "ESP32 analytical crossover model (not measured)", find_pg(r"Table\s+6\.1b", 8)],
        ["6.2", "Measured Python wide-domain BSGS sweep", find_pg(r"Table\s+6\.2", 8)],
        ["6.3", "Integer-space Kangaroo calibration (8*sqrt(W))", find_pg(r"Table\s+6\.3\b", 8)],
        ["6.3b", "Real P-256 Kangaroo step-cap comparison", find_pg(r"Table\s+6\.3b", 8)],
        ["6.4", "Software data-structure table sizes", find_pg(r"Table\s+6\.4", 8)],
        ["6.5", "Executed protocol validation trials in Python", find_pg(r"Table\s+6\.5", 8)],
    ]
    _set_table_data(tbls[4], ["S. No.", "Name of Table", "Page No."], tbl_entries)

    # Re-apply borderless formatting cleanly to resized TOC/List tables
    _make_all_table_borders_invisible(doc)
    _strip_bold_from_prose_paragraphs(doc)

    # Final Save & Export to both Codebase and Results paths
    doc.save(OUT_CODEBASE_DOCX)
    _export_pdf_via_word(OUT_CODEBASE_DOCX, OUT_CODEBASE_PDF)
    for src_p, dst_p in ((OUT_CODEBASE_DOCX, OUT_RESULTS_DOCX), (OUT_CODEBASE_PDF, OUT_RESULTS_PDF)):
        try:
            shutil.copy2(src_p, dst_p)
            print(f"Copied to Results/: {dst_p}")
        except PermissionError:
            print(f"WARNING: {dst_p} is currently open/locked in another app; updated file saved at {src_p}")


if __name__ == "__main__":
    build_updated_mvjce_report()
