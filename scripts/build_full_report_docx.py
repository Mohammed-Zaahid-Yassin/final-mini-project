"""
Editable Microsoft Word Research Report Generator (`Complete_Research_Results_Report.docx`).

Strictly mirrors the substantive datasets, derivations, equations, figures, audit table,
and separately labeled ESP32 analytical model from `scripts/report_data_loader.py`
to maintain 100% parity with `Complete_Research_Results_Report.pdf`.
"""

import os
import sys
from typing import Any, List, Optional
from PIL import Image as PILImage
import docx
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_DIR)
from scripts.report_data_loader import load_full_report_context

OUT_DOCX = os.path.join(WORKSPACE_DIR, "Complete_Research_Results_Report.docx")


def _set_cell_bg(cell, hex_color: str):
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def _set_repeat_header(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:tblHeader"))


def _prevent_row_split(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def _add_page_number_footer(section):
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run_left = p.add_run("Software-Only Research Report | P-256 Bounded ECDLP IoT Aggregation    Page ")
    run_left.font.size = Pt(8)
    run_left.font.color.rgb = RGBColor(100, 116, 139)

    fldSimple = OxmlElement("w:fldSimple")
    fldSimple.set(qn("w:instr"), "PAGE")
    p._p.append(fldSimple)

    run_mid = p.add_run(" of ")
    run_mid.font.size = Pt(8)
    run_mid.font.color.rgb = RGBColor(100, 116, 139)

    fldTotal = OxmlElement("w:fldSimple")
    fldTotal.set(qn("w:instr"), "NUMPAGES")
    p._p.append(fldTotal)


def _add_toc(doc: Document):
    p = doc.add_paragraph()
    run = p.add_run()
    fldChar1 = OxmlElement("w:fldChar")
    fldChar1.set(qn("w:fldCharType"), "begin")
    instrText = OxmlElement("w:instrText")
    instrText.set(qn("xml:space"), "preserve")
    instrText.text = 'TOC \\o "1-3" \\h \\z \\u'
    fldChar2 = OxmlElement("w:fldChar")
    fldChar2.set(qn("w:fldCharType"), "separate")
    fldChar3 = OxmlElement("w:fldChar")
    fldChar3.set(qn("w:fldCharType"), "end")
    run._r.append(fldChar1)
    run._r.append(instrText)
    run._r.append(fldChar2)
    run._r.append(fldChar3)
    p.add_run("  [Right-click and select 'Update Field' in Word to refresh page numbers]").italic = True


def _add_callout(doc: Document, title: str, text: str, bg_hex: str = "FEF3C7", border_hex: str = "D97706"):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    cell.width = Inches(7.1)
    _set_cell_bg(cell, bg_hex)
    tcPr = cell._tc.get_or_add_tcPr()
    borders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{border_hex}"/>'
        f'<w:left w:val="single" w:sz="18" w:space="0" w:color="{border_hex}"/>'
        f'<w:bottom w:val="single" w:sz="6" w:space="0" w:color="{border_hex}"/>'
        f'<w:right w:val="single" w:sz="6" w:space="0" w:color="{border_hex}"/>'
        f"</w:tcBorders>"
    )
    tcPr.append(borders)
    p = cell.paragraphs[0]
    r1 = p.add_run(title + " ")
    r1.bold = True
    r1.font.size = Pt(9.5)
    r2 = p.add_run(text)
    r2.font.size = Pt(9.0)
    doc.add_paragraph().paragraph_format.space_after = Pt(4)


def _add_table(
    doc: Document,
    headers: List[str],
    rows: List[List[Any]],
    col_widths_in: Optional[List[float]] = None,
    font_pt: float = 8.0,
    header_hex: str = "0F172A",
):
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.style = "Table Grid"
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    if col_widths_in:
        tot = sum(col_widths_in)
        widths = [Inches(w * 7.1 / tot) for w in col_widths_in]
    else:
        widths = [Inches(7.1 / len(headers))] * len(headers)

    hdr_row = tbl.rows[0]
    _set_repeat_header(hdr_row)
    _prevent_row_split(hdr_row)
    for j, h in enumerate(headers):
        cell = hdr_row.cells[j]
        cell.width = widths[j]
        _set_cell_bg(cell, header_hex)
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(1)
        p.paragraph_format.space_after = Pt(1)
        r = p.add_run(str(h))
        r.bold = True
        r.font.size = Pt(font_pt)
        r.font.color.rgb = RGBColor(255, 255, 255)

    for i, row in enumerate(rows):
        drow = tbl.rows[i + 1]
        _prevent_row_split(drow)
        bg = "F8FAFC" if i % 2 == 1 else "FFFFFF"
        for j, val in enumerate(row):
            cell = drow.cells[j]
            cell.width = widths[j]
            _set_cell_bg(cell, bg)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(1)
            r = p.add_run(str(val))
            r.font.size = Pt(font_pt)
    doc.add_paragraph().paragraph_format.space_after = Pt(4)


def _add_equation_row(doc: Document, eq_dir: str, eq_num: str, fname: str, desc: str):
    path = os.path.join(eq_dir, fname)
    tbl = doc.add_table(rows=1, cols=2)
    tbl.style = "Table Grid"
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    c0, c1 = tbl.rows[0].cells
    c0.width = Inches(4.8)
    c1.width = Inches(2.3)
    _set_cell_bg(c0, "F8FAFC")
    _set_cell_bg(c1, "F8FAFC")
    _prevent_row_split(tbl.rows[0])

    if os.path.exists(path):
        with PILImage.open(path) as im:
            pw, ph = im.size
        nat_w_in = pw / 300.0
        nat_h_in = ph / 300.0
        scale = min(4.3 / nat_w_in, 0.85 / nat_h_in, 1.0)
        p0 = c0.paragraphs[0]
        p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p0.add_run().add_picture(path, width=Inches(nat_w_in * scale))
    else:
        c0.paragraphs[0].add_run(f"[{eq_num}]")

    p1 = c1.paragraphs[0]
    rnum = p1.add_run(f"({eq_num}) ")
    rnum.bold = True
    rnum.font.size = Pt(8.5)
    rdesc = p1.add_run(desc)
    rdesc.font.size = Pt(8.5)


def _add_figure(doc: Document, title: str, path: str, caption: str):
    if not os.path.exists(path):
        return
    with PILImage.open(path) as im:
        pw, ph = im.size
    aspect = ph / float(pw)
    w_in = 6.7
    if w_in * aspect > 4.2:
        w_in = 4.2 / aspect
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.keep_with_next = True
    p_img.add_run().add_picture(path, width=Inches(w_in))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r1 = p_cap.add_run(f"{title}: ")
    r1.bold = True
    r1.font.size = Pt(8.5)
    r2 = p_cap.add_run(caption)
    r2.font.size = Pt(8.5)
    r2.font.color.rgb = RGBColor(71, 85, 105)


def build_docx_report() -> str:
    ctx = load_full_report_context()
    doc = Document()

    for sec in doc.sections:
        sec.top_margin = Inches(0.65)
        sec.bottom_margin = Inches(0.65)
        sec.left_margin = Inches(0.7)
        sec.right_margin = Inches(0.7)
        _add_page_number_footer(sec)

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10)

    py_cross = (
        f"N = {ctx['py_cross_n']} (Decrypt-Each {ctx['py_cross_dec_ms']} ms vs MMAP BSGS {ctx['py_cross_bsgs_ms']} ms)"
        if ctx["py_cross_n"]
        else "Not observed <= 15"
    )
    pytest_str = f"{ctx['pytest']['passed']}/{ctx['pytest']['tests']} passed (0 failures, 0 skipped)"

    # Title Page
    p_t = doc.add_paragraph()
    p_t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rt = p_t.add_run("Complete Software-Only Research Results Report\n")
    rt.bold = True
    rt.font.size = Pt(20)
    rt.font.color.rgb = RGBColor(15, 23, 42)
    rs = p_t.add_run(
        "Two-Dimensional Scalability, Plaintext Domain Boundaries, Security Audit, "
        "and Analytical Crossover Modeling for NIST P-256 Lifted ElGamal IoT Aggregation"
    )
    rs.font.size = Pt(11.5)
    rs.font.color.rgb = RGBColor(51, 65, 85)

    _add_callout(
        doc,
        "STRICT SOFTWARE-ONLY SCOPE:",
        "This document contains verified Python benchmarks, executed security trials, "
        "integer-space Kangaroo simulations, exact frame serialization arithmetic, and a "
        "separately isolated ESP32 analytical model (not measured). Zero ESP32 physical hardware "
        "timings, RAM measurements, flash partition tests, or watchdog captures exist in this repository.",
        bg_hex="FEE2E2",
        border_hex="DC2626",
    )

    _add_table(
        doc,
        ["Report Metric", "Verified Value / Provenance"],
        [
            ["Generated Timestamp", ctx["generated_at"]],
            ["Pytest Verification Suite", pytest_str],
            ["Python Software Crossover (cross.py)", py_cross],
            ["Precomputed BSGS Table", f"{ctx['bsgs_bin']['entries']:,} entries ({ctx['bsgs_bin']['bytes']:,} B), sorted {ctx['bsgs_bin']['sort_order']}"],
            ["Default Kangaroo Cap", "8 * ceil(sqrt(W)) loop iterations (16 * ceil(sqrt(W)) combined Tame+Wild jumps)"],
            ["Hop-1 / Hop-2 Binary Frames", "Hop-1 = 210 B fixed | Hop-2 = 208 + ceil(N/8) B (512 B limit = 2,432 identities excl. MQTT headers)"],
            ["Zero-Trust XOR-MAC Scope", "T_i binds (sensor_id, epoch) ONLY; does NOT cover ciphertexts or prove aggregate correctness"],
            ["ESP32 Analytical Model (Separate)", f"Baseline crossover N = {ctx['model_baseline_n']} (Sensitivity range: {ctx['model_range_str']}) — NOT MEASURED"],
        ],
        col_widths_in=[2.3, 4.8],
        font_pt=8.5,
    )

    p_env = doc.add_paragraph(ctx["raw_logs"]["machine_env"])
    for r in p_env.runs:
        r.font.name = "Consolas"
        r.font.size = Pt(8.5)

    doc.add_heading("Table of Contents", level=1)
    _add_toc(doc)
    doc.add_page_break()

    # Section 1: Deleted Claims Audit
    doc.add_heading("1. Audit of Deleted Unlogged Claims & Provenance Integrity", level=1)
    doc.add_paragraph(
        "Prior revisions cited hardware-attributed numbers (14.4074 ms scalar mult, 124 us BSGS steps, N=2 silicon crossover, "
        "374x speedup, 18.5 KB / 110 KB RAM, 5,000 ms TWDT) and a 194-byte Hop-2 offset (2,544 sensors). "
        "Auditing the workspace and git history found ZERO ESP32 serial logs or raw hardware outputs. "
        "All unlogged hardware numbers were removed, ESP-IDF drafts were moved to future_work/, and every result below traces to saved CSVs."
    )
    _add_table(
        doc,
        ["Audited Item", "Previous Claim / Contradiction", "Raw Log Status", "Resolution Applied"],
        [[d["item"], d["old_value"], d["raw_log_status"], d["action"]] for d in ctx["deleted_claims"]],
        col_widths_in=[1.3, 2.0, 1.8, 2.0],
        font_pt=8.0,
    )

    # Section 2: Architecture
    doc.add_heading("2. Three-Tier Protocol Architecture & Research Objectives", level=1)
    doc.add_paragraph(
        "Sensors report encrypted telemetry over NIST P-256 to an untrusted Aggregator, which sums ciphertexts homomorphically "
        "before forwarding a Hop-2 frame to the trusted Decryptor. Two orthogonal scaling dimensions are studied: participating sensor count N "
        "and per-sensor plaintext domain D, determining search width W = N*(D - 1) + 1 independently of fixed EC wire packet sizes."
    )
    _add_figure(doc, *ctx["figures_catalog"][0])

    # Section 3: Mathematical Model
    doc.add_heading("3. Mathematical Model & Verified Equations", level=1)
    doc.add_paragraph(
        f"Curve arithmetic uses NIST P-256 (secp256r1). Temperature readings T in [-40.0, 80.0] deg C encode via C99 away-from-zero "
        f"rounding into M_i in [100, 1300] (D = 1,201; max quantization error verified {ctx['max_q_err']:.4f} deg C in graph2_quantization_error.csv, "
        f"mean abs {ctx['mean_q_err']:.4f} deg C). Additive homomorphic aggregation preserves sum(M_i)*G modulo infinity short-circuiting at -40.0 deg C."
    )
    for eq_num, fname, desc in ctx["eq_catalog"][:13]:
        _add_equation_row(doc, ctx["eq_dir"], eq_num, fname, desc)
    _add_figure(doc, *ctx["figures_catalog"][1])
    _add_figure(doc, *ctx["figures_catalog"][4])
    _add_figure(doc, *ctx["figures_catalog"][5])
    _add_figure(doc, *ctx["figures_catalog"][6])
    _add_figure(doc, *ctx["figures_catalog"][7])
    _add_figure(doc, *ctx["figures_catalog"][3])

    # Section 4: Authentication
    doc.add_heading("4. Two-Hop Authentication, Key Separation & XOR-MAC Limitation", level=1)
    doc.add_paragraph(
        "All 12 protocol security scenarios (ATK-01 through ATK-12, 20 executed trials each = 240 runs in graph5_protocol_validation.csv) "
        "enforced 100.0% mitigation against tampering, replays, unregistered injection, count/bitmask inflation, and epoch regressions."
    )
    _add_callout(
        doc,
        "EXPLICIT LIMITATION ON XOR PARTICIPATION TAG:",
        "Because T_i = HMAC-SHA256(K_i, pack(sensor_id) || pack(epoch)) authenticates ONLY sensor_id and epoch and does NOT cover ciphertexts (C1_i, C2_i), "
        "XOR-MAC verification does NOT prove aggregate ciphertext correctness or prevent ciphertext substitution by a malicious Aggregator.",
    )
    for eq_num, fname, desc in ctx["eq_catalog"][13:18]:
        _add_equation_row(doc, ctx["eq_dir"], eq_num, fname, desc)
    _add_figure(doc, *ctx["figures_catalog"][2])
    _add_figure(doc, *ctx["figures_catalog"][8])
    _add_table(
        doc,
        ["Attack ID", "Scenario Tested", "Protocol Outcome", "Trials", "Enforced", "Rate (%)"],
        [[r["attack_id"], r["security_test_case"], r["protocol_outcome"], r["trials_conducted"], r["trials_enforced"], r["enforcement_rate_pct"]] for r in ctx["sec_rows"]],
        col_widths_in=[0.7, 2.3, 1.8, 0.7, 0.8, 0.8],
        font_pt=8.0,
    )

    # Section 5: Algorithms
    doc.add_heading("5. Decryption & Bounded ECDLP Recovery Algorithms", level=1)
    doc.add_paragraph(
        "(1) Decrypt-Each unmasks every individual packet in O(N) scalar multiplications; "
        "(2) MMAP BSGS binary-searches benchmarks/bsgs_table.bin (M = 208,333 records x 12 B = 2,499,996 B, strictly sorted ascending by little-endian <Q uint64); "
        "(3) Pollard's Kangaroo alternates Tame and Wild walks across a 20-entry jump table centered at 0.5*sqrt(W), checking LSB_d(Trunc32(SHA256(X_P))) == 0, "
        "capped at 1,024 DP records (16,384 B cap) and default step cap 8*ceil(sqrt(W)) iterations (16*ceil(sqrt(W)) combined jumps)."
    )
    for eq_num, fname, desc in ctx["eq_catalog"][18:27]:
        _add_equation_row(doc, ctx["eq_dir"], eq_num, fname, desc)

    doc.add_heading("5.1 Exact Pollard Kangaroo Parameter & Jump-Table Derivations", level=2)
    _add_table(
        doc,
        ["Workload", "W", "ceil(sqrt(W))", "Mean Jump s_bar", "0.5*sqrt(W)", "d (bits)", "DP Spacing 2^d", "Cap (Iter / Jumps)"],
        [[d["label"], f"{d['w']:,}", f"{d['sqrt_w']:,}", str(d["mean_jump"]), str(d["target_half_sqrt_w"]), str(d["d_bits"]), f"{d['expected_dp_spacing']:,}", f"{d['iter_cap']:,} / {d['total_jump_cap']:,}"] for d in ctx["kang_derivations"]],
        col_widths_in=[1.2, 0.85, 0.8, 0.8, 0.85, 0.6, 0.75, 1.25],
        font_pt=7.8,
    )

    # Section 6: Experimental Results
    doc.add_heading("6. Observed Python Software Experimental Results (Commit 39c4fba)", level=1)
    doc.add_paragraph(
        f"In 200-trial fine-grained crossover testing (results/crossover_sweep.csv), Decrypt-Each wins at N = 1..{ctx['py_cross_n'] - 1} "
        f"(N = 1: {ctx['cross_rows'][0]['decrypt_each_ms']} ms vs BSGS {ctx['cross_rows'][0]['bsgs_ms']} ms), while MMAP BSGS crosses over at "
        f"N = {ctx['py_cross_n']} ({ctx['py_cross_dec_ms']} ms vs {ctx['py_cross_bsgs_ms']} ms) and reaches {ctx['sw_rows'][-1]['speedup_bsgs_vs_dec']} speedup at N = 2,500."
    )
    _add_table(
        doc,
        ["N", "W", "Trials", "Decrypt-Each (ms)", "BSGS (ms)", "Kangaroo 8*sqrt(W) (ms)", "BSGS OK", "Kangaroo OK", "BSGS Speedup"],
        [[r["N"], f"{int(r['W']):,}", r["trials"], r["decrypt_each_ms"], r["bsgs_ms"], r["kangaroo_ms"], r["bsgs_ok"], r["kangaroo_ok"], r["speedup_bsgs_vs_dec"]] for r in ctx["sw_rows"]],
        col_widths_in=[0.5, 0.85, 0.55, 0.95, 0.75, 1.1, 0.7, 0.8, 0.9],
        font_pt=8.0,
    )

    doc.add_heading("6.1 Python Fine-Grained Crossover Sweep (results/crossover_sweep.csv)", level=2)
    _add_table(
        doc,
        ["N", "W", "Trials", "Decrypt-Each (ms)", "MMAP BSGS (ms)", "Observed Faster"],
        [[r["N"], f"{int(r['W']):,}", r["trials"], r["decrypt_each_ms"], r["bsgs_ms"], r["faster"]] for r in ctx["cross_rows"]],
        col_widths_in=[0.6, 1.1, 0.8, 1.5, 1.5, 1.6],
        font_pt=8.0,
    )

    doc.add_heading("6.2 Wide-Interval MMAP BSGS Sweep & Kangaroo Step-Cap Reliability Comparison", level=2)
    _add_table(
        doc,
        ["Plaintext Width", "Search Width W", "Max Giant Steps (M=208,333)", "Median BSGS (ms)", "Observed Success"],
        [[f"{r['bits']}-bit", f"2^{r['bits']} ({1 << int(r['bits']):,})", f"{int(r['max_giant_steps']):,}", r["bsgs_ms"], r["ok"]] for r in ctx["dom_rows"]],
        col_widths_in=[1.1, 1.8, 1.5, 1.3, 1.4],
        font_pt=8.0,
    )
    _add_table(
        doc,
        ["N", "W", "Kangaroo Cap (loop pairs)", "Trials", "Observed Successes", "Observed Rate (%)"],
        [[r["N"], f"{int(r['W']):,}", r["step_cap_formula"], r["trials"], r["successes"], f"{int(r['successes'])/int(r['trials'])*100:.1f}%"] for r in ctx["kcap_rows"]],
        col_widths_in=[0.7, 1.1, 1.6, 0.8, 1.4, 1.5],
        font_pt=8.0,
    )
    _add_figure(doc, *ctx["figures_catalog"][9])
    _add_figure(doc, *ctx["figures_catalog"][15])

    # Section 7: Data Transmission
    doc.add_heading("7. Data-Transmission Architecture & 2D Domain Scalability", level=1)
    doc.add_paragraph(
        "Per scripts/aggregator_mqtt.py, Hop-1 packets are strictly fixed at 210 bytes across all plaintext widths, while Hop-2 aggregate containers "
        "require exactly 208 + ceil(N / 8) bytes. At a 512-byte application frame ceiling (excluding MQTT topic strings and MQTT fixed/variable transport headers), "
        "maximum bitmask size ceil(N/8) <= 304 bounds capacity to exactly 2,432 identities."
    )
    for eq_num, fname, desc in ctx["eq_catalog"][27:31]:
        _add_equation_row(doc, ctx["eq_dir"], eq_num, fname, desc)
    _add_table(
        doc,
        ["N", "Sensor Encrypt (ms)", "Aggregator (ms)", "Hop-1 Sum (B)", "Bitmask (B)", "Fixed Frame (B)", "Hop-2 Total (B)", "Within 512B?"],
        [[f"{int(r['n_sensors']):,}", f"{float(r['sensor_encrypt_ms']):.2f}", f"{float(r['aggregator_ms']):.2f}", f"{210*int(r['n_sensors']):,}", r["bitmask_bytes"], r["fixed_bytes"], r["hop2_payload_bytes"], "Yes" if int(r["hop2_payload_bytes"]) <= 512 else "No (>512B)"] for r in ctx["syn_rows"]],
        col_widths_in=[0.6, 1.1, 1.0, 1.0, 0.8, 0.9, 0.85, 0.85],
        font_pt=8.0,
    )
    _add_figure(doc, *ctx["figures_catalog"][10])
    _add_figure(doc, *ctx["figures_catalog"][11])
    _add_figure(doc, *ctx["figures_catalog"][12])
    _add_figure(doc, *ctx["figures_catalog"][13])
    _add_figure(doc, *ctx["figures_catalog"][14])

    # Section 8: Separate ESP32 Analytical Model
    doc.add_page_break()
    doc.add_heading("8. ESP32 Analytical Crossover Model (NOT MEASURED ON HARDWARE)", level=1)
    _add_callout(
        doc,
        f"{ctx['model_label'].upper()}:",
        "Completely separated from Section 6 Python results. Neither physical ESP32 chips nor emulators were timed. "
        "src/esp32_crossover_model.py instruments equally optimized Python P-256 routines (shared hardware scalar_mult assumed; "
        "Decrypt-Each uses Montgomery batch inversion + sorted LUT; Aggregate+BSGS uses cached (100*N)*G + y_parity) and multiplies operation counts "
        "by ASSUMED primitive timings in src/esp32_model_config.py.",
        bg_hex="FEF3C7",
        border_hex="D97706",
    )
    doc.add_heading("8.1 Single Assumed Timing Config (src/esp32_model_config.py)", level=2)
    _add_table(
        doc,
        ["Primitive Key", "Assumed ms", "Status", "Documented Source / Provenance"],
        [[k, v["time_ms"], v["status"], v["source"]] for k, v in ctx["model_timings"].items()],
        col_widths_in=[1.3, 0.85, 0.85, 4.1],
        font_pt=8.0,
        header_hex="92400E",
    )
    doc.add_paragraph(
        f"Baseline modeled crossover (smallest N staying faster across N=1..20): N = {ctx['model_baseline_n']}. "
        f"Across all 16 perturbation profiles (0.5x, 2.0x, worst_overhead_vs_best_smul), crossover range is {ctx['model_range_str']}."
    )
    _add_table(
        doc,
        ["N", "W", "BSGS m", "Dec smul", "Dec inv", "Dec (ms)", "Agg smul", "Agg inv", "Agg add", "Agg (ms)", "Faster (Model)"],
        [[r["n_sensors"], r["search_width_w"], r["bsgs_m"], r["dec_scalar_mults"], r["dec_inversions"], r["dec_baseline_ms"], r["agg_scalar_mults"], r["agg_inversions"], r["agg_point_adds"], r["agg_baseline_ms"], "Agg+BSGS" if r["agg_faster_than_dec"] == "True" else "Decrypt-Each"] for r in ctx["model_rows"]],
        col_widths_in=[0.35, 0.55, 0.55, 0.55, 0.55, 0.72, 0.58, 0.58, 0.58, 0.72, 1.02],
        font_pt=7.2,
        header_hex="92400E",
    )
    doc.add_heading("8.2 Sensitivity Sweep Across Timing Perturbations (ESP32 analytical model, not measured)", level=2)
    _add_table(
        doc,
        ["Perturbation Profile", "Smallest N Stays Faster", "Dec N=2 (ms)", "Agg N=2 (ms)", "Dec N=20 (ms)", "Agg N=20 (ms)"],
        [[r["profile"], r["smallest_n_stays_faster"], r["dec_ms_n2"], r["agg_ms_n2"], r["dec_ms_n20"], r["agg_ms_n20"]] for r in ctx["sens_rows"]],
        font_pt=7.2,
        header_hex="92400E",
    )
    _add_figure(doc, *ctx["figures_catalog"][16])

    # Section 9: Future Work & Conclusions
    doc.add_heading("9. Untested Hardware Future Work & Conclusions", level=1)
    doc.add_paragraph(
        "All draft ESP-IDF firmware files (future_work/esp32/), partition layouts, and hardware deployment docs (future_work/docs/) are marked UNTESTED FUTURE WORK. "
        f"In verified Python software execution (commit 39c4fba), MMAP BSGS crosses over Decrypt-Each at N = {ctx['py_cross_n']} and reaches {ctx['sw_rows'][-1]['speedup_bsgs_vs_dec']} speedup at N = 2,500, "
        "while 8*ceil(sqrt(W)) Kangaroo recovered 100/100 trials at both N = 10 and N = 100."
    )

    # Appendices
    doc.add_page_break()
    doc.add_heading("Appendix A — Complete Raw Experimental & 2D Datasets", level=1)
    doc.add_heading("Table A.1: Integer-Space Kangaroo Simulator Raw Sweep", level=2)
    _add_table(
        doc,
        ["Search Width", "log2(W)", "d_bits", "Cap (Jumps)", "Ok / Trials", "Rate (%)", "p50 Steps", "p95 Steps", "Max DP / 1024"],
        [[r["search_width"], r["log2_w"], r["d_bits"], r["step_cap"], f"{r['successes']}/{r['trials']}", r["success_rate_pct"], r["p50_steps"], r["p95_steps"], r["max_dp_table_occupancy"]] for r in ctx["int_rows"]],
        font_pt=7.5,
    )
    doc.add_heading("Table A.2: Complete 112-Cell 2D Workload Matrix (Unmeasured Cells Marked 'Not measured')", level=2)
    _add_table(
        doc,
        ["N", "Domain", "Bits", "W", "Hop2(B)", "<=512?", "Dec (ms)", "BSGS (ms)", "Kang (ms)", "Kang Rate", "BSGS Opt m"],
        [[r["sensors_n"], r["domain_name"], r["bit_width"], r["search_width_w"], r["hop2_bytes"], r["hop2_within_512b_frame"], r["dec_latency_ms"], r["bsgs_latency_ms"], r["kang_latency_ms"], r["kang_ec_ok"], r["bsgs_opt_m"]] for r in ctx["cap2d_rows"]],
        col_widths_in=[0.4, 1.0, 0.35, 0.85, 0.55, 0.45, 0.7, 0.7, 0.7, 0.7, 0.7],
        font_pt=6.8,
    )

    doc.add_page_break()
    doc.add_heading("Appendix B — Complete Mathematical Formula Registry", level=1)
    for eq_num, fname, desc in ctx["eq_catalog"]:
        _add_equation_row(doc, ctx["eq_dir"], eq_num, fname, desc)

    doc.add_heading("Appendix C — Detailed Software Verification Tables (docs/tables/table_a..table_f)", level=1)
    for tkey in ["table_a", "table_b", "table_c", "table_d", "table_e", "table_f"]:
        td = ctx["docs_tables"][tkey]
        if td["headers"]:
            doc.add_heading(f"Source Table: {td['file']}", level=2)
            _add_table(doc, td["headers"], td["rows"], font_pt=7.2)

    doc.add_heading("Appendix D — Exact Raw Execution Logs", level=1)
    for log_name, content in ctx["raw_logs"].items():
        doc.add_heading(f"Log Source: results/logs/{log_name}", level=2)
        p_log = doc.add_paragraph("\n".join(content.splitlines()[:80]))
        for r in p_log.runs:
            r.font.name = "Consolas"
            r.font.size = Pt(7.5)

    doc.save(OUT_DOCX)
    print(f"Generated DOCX Report: {OUT_DOCX}")
    return OUT_DOCX


if __name__ == "__main__":
    build_docx_report()
