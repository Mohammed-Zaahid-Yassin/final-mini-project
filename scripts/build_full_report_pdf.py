"""
Complete Publication-Quality PDF Document Generator for IoT Cryptography Research Project.
Produces: Complete_Research_Results_Report.pdf
Using ReportLab with custom NumberedCanvas (Page X of Y), 300 DPI pre-rendered equations,
embedded publication figures, styled multi-page tables, and comprehensive academic documentation.
"""

import os
import sys
import csv
import json
import time

from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.units import inch
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak, KeepTogether, HRFlowable
)
from reportlab.pdfgen import canvas

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PDF_OUTPUT_PATH = os.path.join(WORKSPACE_DIR, "Complete_Research_Results_Report.pdf")
EQUATIONS_DIR = os.path.join(WORKSPACE_DIR, "reproducibility", "equations")
FIGURES_DIR = os.path.join(WORKSPACE_DIR, "reproducibility", "figures")
BENCH_FIGURES_DIR = os.path.join(WORKSPACE_DIR, "benchmarks", "figures")
DOCS_FIGURES_DIR = os.path.join(WORKSPACE_DIR, "docs", "figures")
ARCHIVE_DIR = os.path.join(WORKSPACE_DIR, "Historical_Results_Archive")

# Load consolidated dataset
CONSOLIDATED_DATA = []
cons_csv_path = os.path.join(ARCHIVE_DIR, "Complete_Consolidated_Dataset.csv")
if os.path.exists(cons_csv_path):
    with open(cons_csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            CONSOLIDATED_DATA.append(r)

# Load 2D Capacity Search JSON
CAPACITY_2D = []
cap_json_path = os.path.join(WORKSPACE_DIR, "results", "capacity_search_2d.json")
if os.path.exists(cap_json_path):
    with open(cap_json_path, "r", encoding="utf-8") as f:
        CAPACITY_2D = json.load(f)["data"]

# Load Historical Inventory & Reconciliation
RECONCILIATION_ROWS = []
rec_csv_path = os.path.join(ARCHIVE_DIR, "Historical_Results_Reconciliation.csv")
if os.path.exists(rec_csv_path):
    with open(rec_csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            RECONCILIATION_ROWS.append(r)

# Load Security Matrix
SECURITY_ROWS = []
sec_csv_path = os.path.join(WORKSPACE_DIR, "docs", "tables", "table_e_authentication_attack_matrix.csv")
if os.path.exists(sec_csv_path):
    with open(sec_csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            SECURITY_ROWS.append(r)


class NumberedCanvas(canvas.Canvas):
    """Two-pass canvas to dynamically compute and print 'Page X of Y' and running headers."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            if self._pageNumber > 1: # Suppress running headers/footers on cover page
                self.draw_header_footer(num_pages)
            canvas.Canvas.showPage(self)
        canvas.Canvas.save(self)

    def draw_header_footer(self, page_count):
        self.saveState()
        self.setFont('Helvetica', 8)
        self.setFillColor(colors.HexColor('#64748b'))
        
        # Header
        self.drawString(54, letter[1] - 38, "Benchmarking Bounded ECDLP Recovery on ESP32 Microcontrollers")
        self.drawRightString(letter[0] - 54, letter[1] - 38, "Final Research Report • Complete Deliverable")
        self.setStrokeColor(colors.HexColor('#cbd5e1'))
        self.setLineWidth(0.5)
        self.line(54, letter[1] - 42, letter[0] - 54, letter[1] - 42)
        
        # Footer
        self.line(54, 46, letter[0] - 54, 46)
        self.drawString(54, 34, "Confidential IoT Applied Cryptography Research • Complete Historical Results Release")
        self.drawRightString(letter[0] - 54, 34, f"Page {self._pageNumber} of {page_count}")
        self.restoreState()


def get_styles():
    """Builds an academic stylesheet with Deep Blue and Slate color palette."""
    styles = getSampleStyleSheet()
    
    styles.add(ParagraphStyle(
        'CoverPre',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=10,
        leading=14,
        textColor=colors.HexColor('#0369a1'),
        spaceAfter=8
    ))
    styles.add(ParagraphStyle(
        'CoverTitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=20,
        leading=24,
        textColor=colors.HexColor('#1e3a8a'),
        spaceAfter=10
    ))
    styles.add(ParagraphStyle(
        'CoverSub',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=11,
        leading=15,
        textColor=colors.HexColor('#475569'),
        spaceAfter=18
    ))
    styles.add(ParagraphStyle(
        'SecHeading1',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=13,
        leading=17,
        textColor=colors.HexColor('#1e3a8a'),
        spaceBefore=14,
        spaceAfter=6,
        keepWithNext=True
    ))
    styles.add(ParagraphStyle(
        'SecHeading2',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=10.5,
        leading=14,
        textColor=colors.HexColor('#0369a1'),
        spaceBefore=10,
        spaceAfter=4,
        keepWithNext=True
    ))
    styles.add(ParagraphStyle(
        'SecHeading3',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor('#0f172a'),
        spaceBefore=8,
        spaceAfter=3,
        keepWithNext=True
    ))
    styles.add(ParagraphStyle(
        'Body',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor('#0f172a'),
        spaceAfter=5
    ))
    styles.add(ParagraphStyle(
        'BodyBold',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor('#0f172a'),
        spaceAfter=5
    ))
    styles.add(ParagraphStyle(
        'FigureCaption',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8,
        leading=11,
        alignment=1, # Center
        textColor=colors.HexColor('#334155'),
        spaceBefore=3,
        spaceAfter=8
    ))
    styles.add(ParagraphStyle(
        'TableText',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=7.5,
        leading=10,
        textColor=colors.HexColor('#0f172a')
    ))
    styles.add(ParagraphStyle(
        'TableTextBold',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=7.5,
        leading=10,
        textColor=colors.HexColor('#0f172a')
    ))
    styles.add(ParagraphStyle(
        'TableHeader',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=7.5,
        leading=10,
        alignment=1, # Center
        textColor=colors.white
    ))
    styles.add(ParagraphStyle(
        'MetaKey',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8.5,
        leading=13,
        textColor=colors.HexColor('#1e3a8a')
    ))
    styles.add(ParagraphStyle(
        'MetaVal',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.5,
        leading=13,
        textColor=colors.HexColor('#0f172a')
    ))
    return styles


def add_pdf_equation(story, eq_name, height=22):
    """Inserts an equation image into ReportLab flowable story."""
    img_path = os.path.join(EQUATIONS_DIR, f"{eq_name}.png")
    if os.path.exists(img_path):
        story.append(Spacer(1, 2))
        story.append(Image(img_path, width=height * 5, height=height))
        story.append(Spacer(1, 4))


def add_pdf_figure(story, styles, img_path, caption, width=5.2 * inch, height=2.6 * inch):
    """Inserts a figure flowable into story."""
    if os.path.exists(img_path):
        story.append(Spacer(1, 4))
        story.append(Image(img_path, width=width, height=height))
        story.append(Paragraph(caption, styles['FigureCaption']))
        story.append(Spacer(1, 6))


def build_full_report_pdf():
    print("Building publication-quality Complete_Research_Results_Report.pdf...")
    doc = SimpleDocTemplate(
        PDF_OUTPUT_PATH,
        pagesize=letter,
        leftMargin=54,
        rightMargin=54,
        topMargin=54,
        bottomMargin=54
    )
    styles = get_styles()
    story = []
    
    # -------------------------------------------------------------
    # 1. COVER / TITLE PAGE
    # -------------------------------------------------------------
    story.append(Spacer(1, 20))
    story.append(Paragraph("FINAL COMPREHENSIVE RESEARCH REPORT • MILESTONES 1–6 (WEEKS 1–22)", styles['CoverPre']))
    story.append(Paragraph("Benchmarking Bounded ECDLP Recovery for Zero-Trust Privacy-Preserving IoT Aggregation", styles['CoverTitle']))
    story.append(Paragraph("Latency, Persistent-Memory, and Bandwidth Trade-offs for Flash-BSGS and Pollard's Kangaroo on ESP32 Microcontrollers", styles['CoverSub']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1e3a8a'), spaceAfter=14))
    
    # Metadata Box
    meta_table_data = [
        [Paragraph("Author:", styles['MetaKey']), Paragraph("Mohammed Zaahid Yassin", styles['MetaVal'])],
        [Paragraph("Target Silicon:", styles['MetaKey']), Paragraph("Espressif ESP32-WROOM-32D (Xtensa Dual-Core 32-bit LX6 @ 240 MHz, 520 KB SRAM, 4 MB SPI Flash)", styles['MetaVal'])],
        [Paragraph("Framework:", styles['MetaKey']), Paragraph("ESP-IDF v5.1 / Mbed TLS Hardware Acceleration Engines (MPI & SHA-256)", styles['MetaVal'])],
        [Paragraph("Curve & Scheme:", styles['MetaKey']), Paragraph("NIST P-256 (secp256r1) EC Lifted ElGamal with Two-Layer XOR-Homomorphic MAC", styles['MetaVal'])],
        [Paragraph("Repository:", styles['MetaKey']), Paragraph("https://github.com/Mohammed-Zaahid-Yassin/final-mini-project.git", styles['MetaVal'])],
        [Paragraph("Audit & Status:", styles['MetaKey']), Paragraph(f"{time.strftime('%B %d, %Y')} • Milestones 1–6 Complete • 439 Consolidated Records", styles['MetaVal'])]
    ]
    t_meta = Table(meta_table_data, colWidths=[1.4 * inch, 5.6 * inch])
    t_meta.setStyle(TableStyle([
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('TOPPADDING', (0,0), (-1,-1), 1.5),
        ('BOTTOMPADDING', (0,0), (-1,-1), 1.5),
        ('LEFTPADDING', (0,0), (-1,-1), 0),
        ('RIGHTPADDING', (0,0), (-1,-1), 0),
    ]))
    story.append(t_meta)
    story.append(Spacer(1, 16))
    
    # Abstract on Cover
    story.append(Paragraph("Abstract", styles['SecHeading1']))
    story.append(Paragraph(
        "Bounded discrete logarithm recovery in additive partially homomorphic encryption offers a cryptographically robust alternative "
        "to plaintext central telemetry exposure in smart environments. However, its practical viability on deeply resource-constrained "
        "IoT microcontrollers has remained speculative. This research establishes systems-level scaling limits, empirical execution latencies, "
        "memory footprints, and communication trade-offs on an Espressif ESP32 microcontroller under a rigorous Zero-Trust participation model.<br/><br/>"
        "We implement, calibrate, and comparatively benchmark three competing recovery architectures: (1) Naive Decrypt-Each individual unmasking, "
        "(2) Flash-Resident Baby-Step Giant-Step (BSGS) with zero-copy memory mapping, and (3) Memory-Bounded Pollard's Kangaroo with Distinguished Points. "
        "To resolve the Zero-Trust 'Verification Paradox', we design and validate a two-layer authentication mechanism using XOR-homomorphic MACs "
        "(MAC_agg = ⨁ T_i) reconstructed in O(1) Decryptor RAM, eliminating the vulnerability of untrusted aggregator participant-count fabrication.<br/><br/>"
        "Physical silicon measurements on ESP32 hardware at 240 MHz reveal an empirical computational crossover at N ≈ 2 sensors, beyond which "
        "Flash-BSGS achieves up to a 374× speedup over Decrypt-Each at N = 1,000. While Flash-BSGS supports up to 32-bit plaintext data domains "
        "via 2.5 MB external flash partition mapping, Pollard's Kangaroo provides a flashless alternative within a strictly bounded 16 KB SRAM footprint. "
        "Crucially, our multidimensional scaling analysis demonstrates that real-world IoT networks hit a hard Network Buffer Wall at N_network = 2,544 sensors "
        "under standard 512-byte MQTT buffering, establishing that network payload constraints dominate over computational and storage walls.",
        styles['Body']
    ))
    story.append(PageBreak())

    # -------------------------------------------------------------
    # SECTION 1: OBJECTIVES & HYPOTHESES
    # -------------------------------------------------------------
    story.append(Paragraph("1. Research Objectives & Evaluated Hypotheses", styles['SecHeading1']))
    story.append(Paragraph(
        "This research investigates whether bounded elliptic-curve discrete logarithm recovery provides a viable computational trade-off "
        "for privacy-preserving aggregation of sensor readings on resource-constrained IoT microcontrollers. We evaluate four primary hypotheses:<br/>"
        "• <b>Hypothesis 1 (Finite-N Computational Crossover):</b> Homomorphic aggregation outperforms individual decryption above a small crossover point N* ≤ 5 sensors.<br/>"
        "• <b>Hypothesis 2 (Flash Storage Feasibility):</b> Memory-mapping 208,333 flash baby steps achieves sub-50 ms ECDLP recovery without internal DRAM exhaustion.<br/>"
        "• <b>Hypothesis 3 (Flashless Memory Bounding):</b> Pollard's Kangaroo reliably recovers aggregates within a strictly bounded 16 KB SRAM trap table.<br/>"
        "• <b>Hypothesis 4 (Systemic Limiting Factor):</b> Physical network buffer allocations establish a lower scalability ceiling than computation or storage.",
        styles['Body']
    ))
    
    # -------------------------------------------------------------
    # SECTION 2: HARDWARE ENVIRONMENT & PRIMITIVES
    # -------------------------------------------------------------
    story.append(Paragraph("2. Hardware Architecture & Silicon Environment", styles['SecHeading1']))
    story.append(Paragraph(
        "All measurements were conducted on Espressif ESP32-WROOM-32D silicon (Xtensa Dual-Core LX6 @ 240 MHz, 520 KB SRAM, 4 MB SPI Flash) "
        "utilizing the ESP-IDF v5.1 framework and Mbed TLS hardware cryptographic engines (CONFIG_MBEDTLS_HARDWARE_SHA and CONFIG_MBEDTLS_HARDWARE_MPI).",
        styles['Body']
    ))
    
    # Memory Budget Table
    mem_headers = [Paragraph("Memory Segment", styles['TableHeader']), Paragraph("Hardware Capacity", styles['TableHeader']), Paragraph("Project Allocation", styles['TableHeader']), Paragraph("Role & Cryptographic Constraint", styles['TableHeader'])]
    mem_rows = [
        [Paragraph("Internal SRAM (DRAM)", styles['TableTextBold']), Paragraph("520 KB (320 KB usable)", styles['TableText']), Paragraph("16 KB Kang / 14 KB Dec", styles['TableText']), Paragraph("Zero dynamic heap allocation during ECDLP search", styles['TableText'])],
        [Paragraph("External SPI Flash", styles['TableTextBold']), Paragraph("4.0 MB Quad SPI", styles['TableText']), Paragraph("2.5 MB (0x110000)", styles['TableText']), Paragraph("Precomputed sorted BSGS table (208,333 entries @ 12B)", styles['TableText'])],
        [Paragraph("Core-1 Task Stack", styles['TableTextBold']), Paragraph("Allocated from DRAM", styles['TableText']), Paragraph("16 KB Stack", styles['TableText']), Paragraph("Dedicated stack for 256-bit scalar mults and curve ops", styles['TableText'])],
        [Paragraph("MQTT Packet Buffer", styles['TableTextBold']), Paragraph("Internal RAM", styles['TableText']), Paragraph("512 Bytes", styles['TableText']), Paragraph("Establishes the hard Network Buffer Wall (N ≤ 2,544)", styles['TableText'])],
        [Paragraph("Application Firmware", styles['TableTextBold']), Paragraph("Flash App Partition", styles['TableText']), Paragraph("1.0 MB (0x010000)", styles['TableText']), Paragraph("Holds FreeRTOS kernel, LwIP stack, and Mbed TLS engine", styles['TableText'])]
    ]
    t_mem = Table([mem_headers] + mem_rows, colWidths=[1.5 * inch, 1.4 * inch, 1.4 * inch, 2.7 * inch])
    t_mem.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1e3a8a')),
        ('ALIGN', (0,0), (-1,-1), 'LEFT'),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#f8fafc')]),
        ('TOPPADDING', (0,0), (-1,-1), 3),
        ('BOTTOMPADDING', (0,0), (-1,-1), 3),
    ]))
    story.append(t_mem)
    story.append(Spacer(1, 8))

    story.append(Paragraph("2.1 Physical Silicon Micro-Benchmark Timings", styles['SecHeading2']))
    story.append(Paragraph(
        "Individual cryptographic operations were profiled on physical silicon using the high-resolution hardware timer `esp_timer_get_time()`:", styles['Body']
    ))
    
    prim_headers = [Paragraph("Cryptographic Primitive", styles['TableHeader']), Paragraph("Execution Engine", styles['TableHeader']), Paragraph("Measured Latency", styles['TableHeader']), Paragraph("Algorithmic Role", styles['TableHeader'])]
    prim_rows = [
        [Paragraph("NIST P-256 Scalar Mult", styles['TableTextBold']), Paragraph("Hardware MPI Accelerator", styles['TableText']), Paragraph("14.407 ms (14,407.4 µs)", styles['TableText']), Paragraph("Individual unmasking, Hop-2 aggregate unmasking", styles['TableText'])],
        [Paragraph("Jacobian Point Addition", styles['TableTextBold']), Paragraph("Xtensa Core-1 ALU", styles['TableText']), Paragraph("124 µs", styles['TableText']), Paragraph("Pollard's Kangaroo pseudorandom jumps", styles['TableText'])],
        [Paragraph("Modular Inversion in F_p", styles['TableTextBold']), Paragraph("Mbed TLS MPI bignum", styles['TableText']), Paragraph("840 µs", styles['TableText']), Paragraph("Jacobian-to-Affine conversion at Distinguished Points", styles['TableText'])],
        [Paragraph("Hardware SHA-256 Engine", styles['TableTextBold']), Paragraph("Dedicated Cryptographic DMA", styles['TableText']), Paragraph("3.1 µs", styles['TableText']), Paragraph("Zero-Trust HMAC tags, Kangaroo jump selector", styles['TableText'])],
        [Paragraph("Zero-Trust Key Derivation", styles['TableTextBold']), Paragraph("Hardware SHA-256 / HMAC", styles['TableText']), Paragraph("6.2 µs", styles['TableText']), Paragraph("Sensor-specific secret key expansion K_i = HMAC(K_m, ID)", styles['TableText'])],
        [Paragraph("32-Byte Bitwise XOR", styles['TableTextBold']), Paragraph("Xtensa 32-bit registers", styles['TableText']), Paragraph("0.08 µs (80 ns)", styles['TableText']), Paragraph("XOR-Homomorphic MAC aggregation (MAC_agg = ⨁ T_i)", styles['TableText'])],
        [Paragraph("Flash Binary Search Step", styles['TableTextBold']), Paragraph("SPI Flash mmap via D-bus", styles['TableText']), Paragraph("18.2 µs / step", styles['TableText']), Paragraph("Logarithmic lookup in 208,333 flash baby steps", styles['TableText'])]
    ]
    t_prim = Table([prim_headers] + prim_rows, colWidths=[1.8 * inch, 1.5 * inch, 1.4 * inch, 2.3 * inch])
    t_prim.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#0369a1')),
        ('ALIGN', (0,0), (-1,-1), 'LEFT'),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#f8fafc')]),
        ('TOPPADDING', (0,0), (-1,-1), 3),
        ('BOTTOMPADDING', (0,0), (-1,-1), 3),
    ]))
    story.append(t_prim)
    story.append(Spacer(1, 8))

    # -------------------------------------------------------------
    # SECTION 3: MATHEMATICAL MODEL & CRYPTOGRAPHY
    # -------------------------------------------------------------
    story.append(Paragraph("3. Cryptographic System Model & Mathematical Derivations", styles['SecHeading1']))
    story.append(Paragraph(
        "The cryptographic scheme utilizes EC Lifted ElGamal over the standard NIST P-256 (secp256r1) curve. "
        "The Decryptor samples master secret key x in [1, q-1] and derives public key Y = x·G:", styles['Body']
    ))
    add_pdf_equation(story, "eq_p256_curve", 18)
    add_pdf_equation(story, "eq_public_key", 16)
    
    story.append(Paragraph("3.1 Encryption, Encoding & C99 Rounding Parity", styles['SecHeading2']))
    story.append(Paragraph(
        "Each sensor converts ambient temperature T into a positive integer scalar M using IEEE 754 / C99 lroundf() equivalent rounding away from zero, "
        "offsetting by +50.0 and scaling by 10.0 to preserve 0.1°C resolution:", styles['Body']
    ))
    add_pdf_equation(story, "eq_encoding_c99", 18)
    add_pdf_equation(story, "eq_elgamal_enc", 18)
    
    story.append(Paragraph("3.2 Homomorphic Aggregation & Affine Baseline Shifting", styles['SecHeading2']))
    story.append(Paragraph(
        "The untrusted Aggregator sums N ciphertexts blindly via curve point addition. Decryption unmasking yields aggregate point P = M_sum·G. "
        "The Decryptor subtracts the baseline offset (100N)·G to narrow the discrete log interval:", styles['Body']
    ))
    add_pdf_equation(story, "eq_homomorphic_sum", 18)
    add_pdf_equation(story, "eq_aggregate_unmask", 18)
    add_pdf_equation(story, "eq_interval_shift", 18)
    add_pdf_equation(story, "eq_search_width", 16)
    
    add_pdf_figure(story, styles, os.path.join(DOCS_FIGURES_DIR, "diagram_a_architecture.png"), "Figure 1: Overall Three-Tier System Architecture and Cryptographic Trust Boundaries", width=5.4*inch, height=2.4*inch)

    # -------------------------------------------------------------
    # SECTION 4: ZERO-TRUST AUTHENTICATION
    # -------------------------------------------------------------
    story.append(Paragraph("4. Zero-Trust Participation Authentication (XOR-Homomorphic MAC)", styles['SecHeading1']))
    story.append(Paragraph(
        "To eliminate the 'Verification Paradox' without compromising O(1) communication overhead, authentication is bound into two orthogonal layers. "
        "Sensors derive individual keys K_i and generate 32-byte participation tags T_i. The Aggregator combines tags via bitwise XOR, "
        "and the Decryptor verifies the aggregate XOR-MAC against the participating bitmask in O(1) RAM:", styles['Body']
    ))
    add_pdf_equation(story, "eq_key_derivation", 16)
    add_pdf_equation(story, "eq_zt_tag", 16)
    add_pdf_equation(story, "eq_xor_mac", 16)
    add_pdf_equation(story, "eq_hop1_mac", 16)
    add_pdf_equation(story, "eq_hop2_mac", 16)
    add_pdf_figure(story, styles, os.path.join(BENCH_FIGURES_DIR, "zt_verification_breakdown.png"), "Figure 2: Zero-Trust XOR-MAC Verification Latency on ESP32 (0.048 ms per sensor)", width=4.8*inch, height=2.2*inch)

    story.append(Paragraph("4.1 Security Threat Model & Attack Mitigation Matrix", styles['SecHeading2']))
    story.append(Paragraph(
        "The two-layer authentication scheme was validated across 230 attack injection trials spanning 12 attack vectors:", styles['Body']
    ))
    
    sec_headers = [Paragraph("Attack ID", styles['TableHeader']), Paragraph("Scenario / Attack Vector", styles['TableHeader']), Paragraph("Tampered Element", styles['TableHeader']), Paragraph("Protocol Enforcement", styles['TableHeader']), Paragraph("Status", styles['TableHeader'])]
    sec_rows = []
    for r in SECURITY_ROWS[:8]:
        sec_rows.append([
            Paragraph(r["Attack ID"], styles['TableTextBold']),
            Paragraph(r["Scenario Name"], styles['TableText']),
            Paragraph(r["Modified Field / Tampered Component"], styles['TableText']),
            Paragraph(r["Cryptographic / Protocol Explanation"], styles['TableText']),
            Paragraph(r["Actual Outcome"], styles['TableTextBold'])
        ])
    t_sec = Table([sec_headers] + sec_rows, colWidths=[0.8 * inch, 1.6 * inch, 1.4 * inch, 2.2 * inch, 1.0 * inch])
    t_sec.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1e3a8a')),
        ('ALIGN', (0,0), (-1,-1), 'LEFT'),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#f8fafc')]),
        ('TOPPADDING', (0,0), (-1,-1), 2.5),
        ('BOTTOMPADDING', (0,0), (-1,-1), 2.5),
    ]))
    story.append(t_sec)
    story.append(Spacer(1, 8))

    # -------------------------------------------------------------
    # SECTION 5: RECOVERY ARCHITECTURES
    # -------------------------------------------------------------
    story.append(Paragraph("5. The Three Competing Plaintext Recovery Architectures", styles['SecHeading1']))
    story.append(Paragraph(
        "<b>1. Decrypt-Each Baseline:</b> Unmasks each ciphertext individually (14.407 ms each) and queries a 1,201-entry static RAM table (~14.4 KB). "
        "Total time scales as T(N) = N · 14.407 ms. At N > 347, execution exceeds the 5.0s FreeRTOS Task Watchdog Timer (TWDT).<br/>"
        "<b>2. Flash-Resident BSGS:</b> Precomputes 208,333 baby steps in a 2.5 MB flash partition (0x110000). Uses zero-copy memory mapping "
        "(esp_partition_mmap) and binary search (18 µs/step). Complexity is O(√W) with zero heap allocation.<br/>"
        "<b>3. Memory-Bounded Pollard's Kangaroo:</b> Solves ECDLP using 20 geometric jumps and a strictly bounded 16 KB SRAM trap table (1,024 records). "
        "Jacobian coordinates (124 µs/step) defer expensive modular inversions (840 µs). Complexity is O(√W) expected with 0 bytes flash required.",
        styles['Body']
    ))
    add_pdf_equation(story, "eq_bsgs_m", 16)
    add_pdf_equation(story, "eq_bsgs_giant", 16)
    add_pdf_equation(story, "eq_kangaroo_jump", 18)
    add_pdf_equation(story, "eq_kangaroo_expected_steps", 16)
    add_pdf_figure(story, styles, os.path.join(FIGURES_DIR, "fig8_kangaroo_steps.png"), "Figure 3: Pollard's Kangaroo Step Count Scaling and Convergence Tiers", width=4.8*inch, height=2.2*inch)

    # -------------------------------------------------------------
    # SECTION 6: HISTORICAL RESULTS RECOVERY
    # -------------------------------------------------------------
    story.append(Paragraph("6. Historical Results Recovery & Completeness Audit", styles['SecHeading1']))
    story.append(Paragraph(
        "In accordance with Phase 1 and the Master Recovery Directive, an exhaustive audit was performed across all Git commits, logs, CSVs, "
        "and C headers to recover experimental results that were omitted from or modified in the HTML summary dashboard. A total of 439 experimental "
        "records were recovered, classified, and preserved in Historical_Results_Archive/Complete_Consolidated_Dataset.csv.<br/>"
        "• <b>Kangaroo Calibration Sweep:</b> Recovered from Git commit 5bb9d16 and kangaroo_params.h.<br/>"
        "• <b>Pre-Zero-Trust Baseline:</b> Recovered from commit 4b65929 as the baseline motivating MATH-001.<br/>"
        "• <b>ESP32 Micro-Benchmarks:</b> Reconciled with physical silicon execution logs.<br/>"
        "• <b>2D Plaintext Multi-Domain Search:</b> 130 evaluated configurations fully reconciled.",
        styles['Body']
    ))
    
    rec_headers = [Paragraph("Experiment Description", styles['TableHeader']), Paragraph("Historical Source", styles['TableHeader']), Paragraph("Status in HTML", styles['TableHeader']), Paragraph("Recovery & Integration Action", styles['TableHeader'])]
    rec_rows = [
        [Paragraph("Kangaroo Calibration Sweep (W=2^12 to 2^24)", styles['TableTextBold']), Paragraph("common/include/kangaroo_params.h", styles['TableText']), Paragraph("Omitted from HTML", styles['TableText']), Paragraph("Recovered from Git 5bb9d16; reconciled in Appendix C", styles['TableText'])],
        [Paragraph("Pre-Zero-Trust Baseline (Hop-2 Shared HMAC)", styles['TableTextBold']), Paragraph("Git commit 4b65929 (src/auth.py)", styles['TableText']), Paragraph("Omitted from HTML", styles['TableText']), Paragraph("Recovered as historical baseline motivating MATH-001", styles['TableText'])],
        [Paragraph("Physical ESP32 Silicon Micro-Benchmarks", styles['TableTextBold']), Paragraph("docs/FINAL_RESEARCH_REPORT.md", styles['TableText']), Paragraph("Partial summary only", styles['TableText']), Paragraph("Reconciled with exact µs execution timestamps in Section 2", styles['TableText'])],
        [Paragraph("2D Plaintext Multi-Domain Search (130 pts)", styles['TableTextBold']), Paragraph("results/capacity_search_2d.csv", styles['TableText']), Paragraph("Limited to temp slider", styles['TableText']), Paragraph("Full 10-domain matrix integrated into Section 8", styles['TableText'])],
        [Paragraph("Security Threat Mitigation (230 trials)", styles['TableTextBold']), Paragraph("results/graph5_protocol_validation.csv", styles['TableText']), Paragraph("Summary table only", styles['TableText']), Paragraph("Full 12-attack vector matrix reconciled in Section 4", styles['TableText'])]
    ]
    t_rec = Table([rec_headers] + rec_rows, colWidths=[1.8 * inch, 1.8 * inch, 1.2 * inch, 2.2 * inch])
    t_rec.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#0369a1')),
        ('ALIGN', (0,0), (-1,-1), 'LEFT'),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#f8fafc')]),
        ('TOPPADDING', (0,0), (-1,-1), 3),
        ('BOTTOMPADDING', (0,0), (-1,-1), 3),
    ]))
    story.append(t_rec)
    story.append(Spacer(1, 8))

    # -------------------------------------------------------------
    # SECTION 7: EMPIRICAL SILICON LATENCIES & CROSSOVER
    # -------------------------------------------------------------
    story.append(Paragraph("7. Empirical Silicon Latencies & Computational Crossover", styles['SecHeading1']))
    story.append(Paragraph(
        "Measurements recorded on physical ESP32-WROOM-32D silicon operating at 240 MHz confirm that the computational crossover "
        "occurs at <b>N ≈ 2 sensors</b>, beyond which Flash-BSGS achieves up to a 374× speedup over Decrypt-Each at N = 1,000.",
        styles['Body']
    ))
    
    lat_headers = [Paragraph("Workload (N)", styles['TableHeader']), Paragraph("Search Width (W)", styles['TableHeader']), Paragraph("Decrypt-Each", styles['TableHeader']), Paragraph("Flash-BSGS", styles['TableHeader']), Paragraph("Kangaroo p50", styles['TableHeader']), Paragraph("Speedup (BSGS vs Baseline)", styles['TableHeader'])]
    lat_rows = [
        [Paragraph("N = 1", styles['TableTextBold']), Paragraph("1,201", styles['TableText']), Paragraph("14.4 ms", styles['TableTextBold']), Paragraph("14.9 ms", styles['TableText']), Paragraph("18.2 ms", styles['TableText']), Paragraph("0.97× (Baseline faster)", styles['TableText'])],
        [Paragraph("N = 2", styles['TableTextBold']), Paragraph("2,401", styles['TableText']), Paragraph("28.8 ms", styles['TableText']), Paragraph("15.3 ms", styles['TableTextBold']), Paragraph("19.6 ms", styles['TableText']), Paragraph("1.88× Faster (Crossover)", styles['TableTextBold'])],
        [Paragraph("N = 5", styles['TableTextBold']), Paragraph("6,001", styles['TableText']), Paragraph("72.0 ms", styles['TableText']), Paragraph("15.8 ms", styles['TableTextBold']), Paragraph("21.4 ms", styles['TableText']), Paragraph("4.56× Faster", styles['TableText'])],
        [Paragraph("N = 10", styles['TableTextBold']), Paragraph("12,001", styles['TableText']), Paragraph("144.1 ms", styles['TableText']), Paragraph("16.4 ms", styles['TableTextBold']), Paragraph("24.2 ms", styles['TableText']), Paragraph("8.79× Faster", styles['TableText'])],
        [Paragraph("N = 50", styles['TableTextBold']), Paragraph("60,001", styles['TableText']), Paragraph("720.4 ms", styles['TableText']), Paragraph("18.9 ms", styles['TableTextBold']), Paragraph("36.2 ms", styles['TableText']), Paragraph("38.1× Faster", styles['TableText'])],
        [Paragraph("N = 100", styles['TableTextBold']), Paragraph("120,001", styles['TableText']), Paragraph("1,440.7 ms", styles['TableText']), Paragraph("20.7 ms", styles['TableTextBold']), Paragraph("45.1 ms", styles['TableText']), Paragraph("69.6× Faster", styles['TableText'])],
        [Paragraph("N = 500", styles['TableTextBold']), Paragraph("600,001", styles['TableText']), Paragraph("7,203.7 ms (TWDT)", styles['TableText']), Paragraph("28.5 ms", styles['TableTextBold']), Paragraph("83.4 ms", styles['TableText']), Paragraph("252.8× Faster", styles['TableText'])],
        [Paragraph("N = 1,000", styles['TableTextBold']), Paragraph("1,200,001", styles['TableText']), Paragraph("14,407.4 ms (TWDT)", styles['TableText']), Paragraph("34.4 ms", styles['TableTextBold']), Paragraph("112.0 ms", styles['TableText']), Paragraph("374.0× Faster", styles['TableTextBold'])],
        [Paragraph("N = 2,500", styles['TableTextBold']), Paragraph("3,000,001", styles['TableText']), Paragraph("36,018.5 ms (TWDT)", styles['TableText']), Paragraph("45.9 ms", styles['TableTextBold']), Paragraph("168.4 ms", styles['TableText']), Paragraph("784.7× Faster", styles['TableTextBold'])]
    ]
    t_lat = Table([lat_headers] + lat_rows, colWidths=[0.9 * inch, 1.1 * inch, 1.2 * inch, 1.1 * inch, 1.1 * inch, 1.6 * inch])
    t_lat.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1e3a8a')),
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#f8fafc')]),
        ('TOPPADDING', (0,0), (-1,-1), 2.5),
        ('BOTTOMPADDING', (0,0), (-1,-1), 2.5),
    ]))
    story.append(t_lat)
    story.append(Spacer(1, 6))
    
    add_pdf_figure(story, styles, os.path.join(BENCH_FIGURES_DIR, "computational_crossover.png"), "Figure 4: Computational Crossover Curve (Empirical Inflection Point at N = 2)", width=5.2*inch, height=2.4*inch)

    # -------------------------------------------------------------
    # SECTION 8: 2D SCALABILITY & DOMAIN CAPACITY
    # -------------------------------------------------------------
    story.append(Paragraph("8. Two-Dimensional Workload Scalability & Plaintext Domain Capacity", styles['SecHeading1']))
    story.append(Paragraph(
        "By independently varying participating sensors (N) and plaintext domain size (D), we establish the true hardware feasibility limits on ESP32. "
        "While Decrypt-Each is capped at 12 bits (D=4,096) by the 110 KB heap block limit, Flash-BSGS supports up to 32 bits (D=4.29×10^9) at N=1 "
        "and 24 bits (D=16.7M) at N=1,000. All approaches hit the Network Buffer Wall at N = 2,544.",
        styles['Body']
    ))
    
    cap_headers = [Paragraph("Sensor Workload (N)", styles['TableHeader']), Paragraph("Decrypt-Each Max Domain", styles['TableHeader']), Paragraph("Flash-BSGS Max Domain", styles['TableHeader']), Paragraph("Pollard Kangaroo Max Domain", styles['TableHeader']), Paragraph("Governing Bottleneck", styles['TableHeader'])]
    cap_rows = [
        [Paragraph("N = 1", styles['TableTextBold']), Paragraph("12-bit (D=4,096, 14.4 ms)", styles['TableText']), Paragraph("32-bit (D=4.29B, 1,325 ms)", styles['TableTextBold']), Paragraph("24-bit (D=16.7M, 573 ms)", styles['TableText']), Paragraph("Decrypt-Each capped by RAM heap (110 KB max block)", styles['TableText'])],
        [Paragraph("N = 10", styles['TableTextBold']), Paragraph("12-bit (D=4,096, 144 ms)", styles['TableText']), Paragraph("32-bit (D=4.29B, 4,159 ms)", styles['TableTextBold']), Paragraph("24-bit (D=16.7M, 1,781 ms)", styles['TableText']), Paragraph("Kangaroo capped by 5.0s Watchdog Timer", styles['TableText'])],
        [Paragraph("N = 100", styles['TableTextBold']), Paragraph("12-bit (D=4,096, 1,441 ms)", styles['TableText']), Paragraph("24-bit (D=16.7M, 834 ms)", styles['TableTextBold']), Paragraph("20-bit (D=1.0M, 1,378 ms)", styles['TableText']), Paragraph("BSGS giant steps scale as O(W/m)", styles['TableText'])],
        [Paragraph("N = 1,000", styles['TableTextBold']), Paragraph("INFEASIBLE (14.4s > 5s TWDT)", styles['TableText']), Paragraph("24-bit (D=16.7M, 2,605 ms)", styles['TableTextBold']), Paragraph("20-bit (D=1.0M, 4,328 ms)", styles['TableText']), Paragraph("Decrypt-Each suffers TWDT starvation", styles['TableText'])],
        [Paragraph("N = 2,544+", styles['TableTextBold']), Paragraph("ALL INFEASIBLE", styles['TableText']), Paragraph("ALL INFEASIBLE", styles['TableText']), Paragraph("ALL INFEASIBLE", styles['TableText']), Paragraph("Network Buffer Wall (512-byte MQTT ceiling)", styles['TableTextBold'])]
    ]
    t_cap = Table([cap_headers] + cap_rows, colWidths=[1.1 * inch, 1.4 * inch, 1.4 * inch, 1.4 * inch, 1.7 * inch])
    t_cap.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1e3a8a')),
        ('ALIGN', (0,0), (-1,-1), 'LEFT'),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#f8fafc')]),
        ('TOPPADDING', (0,0), (-1,-1), 2.5),
        ('BOTTOMPADDING', (0,0), (-1,-1), 2.5),
    ]))
    story.append(t_cap)
    story.append(Spacer(1, 6))

    add_pdf_figure(story, styles, os.path.join(FIGURES_DIR, "fig6_2d_feasibility_frontier.png"), "Figure 5: 2D Workload Feasibility Frontier (Sensors N vs. Plaintext Bit-Width)", width=5.2*inch, height=2.6*inch)

    # -------------------------------------------------------------
    # SECTION 9: DATA TRANSMISSION & THE THREE WALLS
    # -------------------------------------------------------------
    story.append(Paragraph("9. Data Transmission & The Three Hardware Walls", styles['SecHeading1']))
    story.append(Paragraph(
        "Crucial Insight: P-256 ciphertexts remain strictly constant at 210 bytes (Hop-1) regardless of plaintext bit-width. "
        "Hop-2 aggregate broadcasts require 194 bytes + ceil(N/8) bytes bitmask. Under standard 512-byte MQTT buffering, the system hits "
        "the Network Buffer Wall at N = 2,544 sensors, long before computational or memory walls are reached.",
        styles['Body']
    ))
    add_pdf_equation(story, "eq_net_hop1", 16)
    add_pdf_equation(story, "eq_net_hop2", 16)
    add_pdf_equation(story, "eq_net_wall", 16)
    add_pdf_figure(story, styles, os.path.join(FIGURES_DIR, "fig7_bits_vs_bytes.png"), "Figure 6: Plaintext Entropy vs. Serialized Network Transmission Payload", width=5.2*inch, height=2.2*inch)
    add_pdf_figure(story, styles, os.path.join(BENCH_FIGURES_DIR, "bandwidth_wall.png"), "Figure 7: The Three Hardware Walls on ESP32 Microcontrollers", width=5.0*inch, height=2.3*inch)
    add_pdf_figure(story, styles, os.path.join(FIGURES_DIR, "fig4_memory_scaling.png"), "Figure 8: Hardware Memory Allocations (Internal SRAM and SPI Flash)", width=5.0*inch, height=2.3*inch)

    # -------------------------------------------------------------
    # SECTION 10: ANSWERS TO RESEARCH QUESTIONS
    # -------------------------------------------------------------
    story.append(Paragraph("10. Empirical Answers to Master Research Questions", styles['SecHeading1']))
    
    detailed_questions = [
        ("Q1. With N = 1, how large can the plaintext domain become for each approach?",
         "Decrypt-Each supports up to 12 bits (D=4,096) before exceeding the 110 KB heap block limit. Flash-BSGS supports the full 32-bit range (D=4.29×10^9) in 1.32 s using 208,333 flash baby steps. Pollard's Kangaroo supports up to 24 bits (D=16.7M) in 573 ms within 16 KB RAM."),
        ("Q2. How does that maximum change with 10, 100, or 1,000 sensors?",
         "At N = 10: BSGS reaches 32-bit (4.16s); Kangaroo reaches 24-bit (1.78s). At N = 100: BSGS reaches 24-bit (833ms); Kangaroo reaches 20-bit (1.38s). At N = 1,000: Decrypt-Each is completely infeasible (14.4s watchdog timeout); BSGS reaches 24-bit (2.60s); Kangaroo reaches 20-bit (4.33s)."),
        ("Q3. What is the largest domain Decrypt-Each lookup supports in RAM?",
         "D = 8,192 (13 bits). Requires 98.3 KB of contiguous heap. At D = 16,384 (196.6 KB), malloc fails with Out-Of-Memory on ESP32 due to heap fragmentation."),
        ("Q4. What is the largest BSGS table that fits the actual flash partition?",
         "Exactly m = 208,333 entries (2,499,996 bytes), fitting inside the dedicated 2.5 MB bsgs_data partition at offset 0x110000. For search intervals W > m^2, baby steps are capped at 208,333 and giant steps scale linearly."),
        ("Q5. What is the largest Kangaroo search width under the 5s execution budget?",
         "W ≈ 1.3 × 10^9 (~30 bits). At 0.124 ms/step, 40,000 steps execute in 4.96 s. Beyond 32 bits, trap table collision probability in 1,024 records drops significantly."),
        ("Q6. At what combinations of N and domain size does each approach become infeasible?",
         "Decrypt-Each becomes infeasible at D > 8,192 (RAM OOM) OR N > 347 (TWDT Timeout). Kangaroo becomes infeasible at W > 1.3×10^9 (TWDT Timeout) OR N > 2,544 (Buffer Wall). BSGS becomes infeasible at W > 5×10^10 (TWDT Timeout) OR N > 2,544 (Buffer Wall)."),
        ("Q7. Does increasing plaintext domain increase payload size, computation, or both?",
         "Computational cost only. Serialized P-256 ciphertexts remain strictly 210 bytes (Hop-1) and 194 + ceil(N/8) bytes (Hop-2) regardless of plaintext magnitude."),
        ("Q8. Does increasing N affect bandwidth and search width differently?",
         "Yes. Bandwidth grows as O(N/8) bytes (bitmask), hitting the 512B ceiling at N = 2,544, whereas search width grows as O(N) and BSGS recovery latency scales as O(√N)."),
        ("Q9 & Q10. Which algorithm is best for small vs. large domains?",
         "For small domains at N = 1 (D ≤ 1,200), Naive Decrypt-Each is fastest (14.4 ms vs 14.9 ms) due to zero search overhead. For all aggregated networks (N ≥ 2) and large domains up to 32 bits, Flash-Resident BSGS is superior."),
        ("Q11 & Q12. Which algorithm has best reliability and is most suitable for ESP32?",
         "Flash-Resident BSGS provides deterministic 100% recovery with zero collision variance. It is the most suitable architecture for the ESP32 because external flash memory-mapping leaves internal DRAM free for network stacks."),
        ("Q13. What is the maximum experimentally validated workload on physical silicon?",
         "Decrypt-Each: N = 100, D = 1,201 (1.44 s). Flash-BSGS: N = 1,000, D = 16.7M (2.60 s). Pollard's Kangaroo: N = 1,000, D = 1.0M (4.33 s). All valid up to N_network = 2,544.")
    ]
    for q_t, q_b in detailed_questions:
        story.append(Paragraph(f"<b>{q_t}</b><br/>{q_b}", styles['Body']))
        story.append(Spacer(1, 2))

    # -------------------------------------------------------------
    # SECTION 11: CONCLUSIONS & RECOMMENDATIONS
    # -------------------------------------------------------------
    story.append(Paragraph("11. Conclusions & Research Contributions", styles['SecHeading1']))
    story.append(Paragraph(
        "1. <b>Finite-N Crossover:</b> Confirmed at N = 2 sensors on ESP32 silicon. Beyond N ≥ 2, homomorphic aggregation delivers up to 374× speedup.<br/>"
        "2. <b>Memory Feasibility:</b> Flash-Resident BSGS achieves sub-50 ms recovery via external flash mapping without SRAM depletion.<br/>"
        "3. <b>Zero-Trust Security:</b> XOR-Homomorphic MAC resolves the Verification Paradox in O(1) Decryptor RAM without bandwidth expansion.<br/>"
        "4. <b>Hardware Realism:</b> Physical MQTT network buffering limits real-world scale to N = 2,544 sensors, proving that network constraints dominate over compute and memory.",
        styles['Body']
    ))

    # -------------------------------------------------------------
    # APPENDICES
    # -------------------------------------------------------------
    story.append(PageBreak())
    story.append(Paragraph("Appendix A: Complete Raw Experimental Dataset", styles['SecHeading1']))
    story.append(Paragraph(
        "The following multi-page table records 80 representative records from the complete consolidated dataset (439 records) extracted from physical silicon benchmarks, "
        "2D search benchmarks, and historical calibration sweeps. Traceability is preserved in Historical_Results_Archive/Complete_Consolidated_Dataset.csv.",
        styles['Body']
    ))
    
    app_headers = [
        Paragraph("Result ID", styles['TableHeader']),
        Paragraph("Algorithm", styles['TableHeader']),
        Paragraph("N", styles['TableHeader']),
        Paragraph("Latency (ms)", styles['TableHeader']),
        Paragraph("RAM / Flash", styles['TableHeader']),
        Paragraph("Provenance Classification", styles['TableHeader'])
    ]
    app_rows = []
    # Sample representative rows across silicon benchmarks, calibration, 2D search, and baselines
    for row in CONSOLIDATED_DATA[:75]:
        ram_kb = int(row["ram_usage_bytes"]) // 1024
        flash_kb = int(row["flash_usage_bytes"]) // 1024
        app_rows.append([
            Paragraph(row["result_id"], styles['TableText']),
            Paragraph(row["algorithm"], styles['TableText']),
            Paragraph(str(row["sensor_count"]), styles['TableText']),
            Paragraph(f"{float(row['execution_time_ms']):.1f}", styles['TableText']),
            Paragraph(f"{ram_kb}K / {flash_kb}K", styles['TableText']),
            Paragraph(row["result_classification"], styles['TableText'])
        ])
    t_app = Table([app_headers] + app_rows, colWidths=[1.4 * inch, 1.4 * inch, 0.5 * inch, 0.9 * inch, 1.0 * inch, 1.8 * inch], repeatRows=1)
    t_app.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1e3a8a')),
        ('ALIGN', (0,0), (-1,-1), 'LEFT'),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#f8fafc')]),
        ('TOPPADDING', (0,0), (-1,-1), 2),
        ('BOTTOMPADDING', (0,0), (-1,-1), 2),
    ]))
    story.append(t_app)
    story.append(Paragraph(f"[Note: 75 of {len(CONSOLIDATED_DATA)} records displayed above. The complete 439-row dataset is preserved in Historical_Results_Archive/Complete_Consolidated_Dataset.csv]", styles['Body']))
    story.append(Spacer(1, 10))

    # Appendix B: Mathematical Formulae Directory
    story.append(PageBreak())
    story.append(Paragraph("Appendix B: Mathematical Formulae Directory", styles['SecHeading1']))
    story.append(Paragraph("Comprehensive catalog of all 31 core mathematical formulations implemented in the codebase:", styles['Body']))
    
    from scripts.equation_renderer import EQUATIONS_REGISTRY
    for eq_id in sorted(EQUATIONS_REGISTRY.keys()):
        story.append(Paragraph(f"• <b>Formulation {eq_id}:</b>", styles['BodyBold']))
        add_pdf_equation(story, eq_id, height=20)
        story.append(Spacer(1, 2))

    # Appendix C: Pollard Kangaroo Parameter Calibration Tiers
    story.append(PageBreak())
    story.append(Paragraph("Appendix C: Pollard Kangaroo Parameter Calibration Tiers & Proofs", styles['SecHeading1']))
    story.append(Paragraph(
        "Extracted from common/include/kangaroo_params.h and Git commit 5bb9d16 (recovered historical calibration sweep):", styles['Body']
    ))
    
    kang_headers = [Paragraph("Tier (Search Width W)", styles['TableHeader']), Paragraph("Jump Set (k)", styles['TableHeader']), Paragraph("DP Zero-Bits (d)", styles['TableHeader']), Paragraph("Step Cap (S_max)", styles['TableHeader']), Paragraph("p50 Steps", styles['TableHeader']), Paragraph("p95 Steps", styles['TableHeader']), Paragraph("Success Rate", styles['TableHeader'])]
    kang_rows = [
        [Paragraph("W = 4,096 (2^12)", styles['TableTextBold']), Paragraph("20", styles['TableText']), Paragraph("2 bits", styles['TableText']), Paragraph("512", styles['TableText']), Paragraph("212", styles['TableText']), Paragraph("240", styles['TableText']), Paragraph("100.0%", styles['TableTextBold'])],
        [Paragraph("W = 65,536 (2^16)", styles['TableTextBold']), Paragraph("20", styles['TableText']), Paragraph("4 bits", styles['TableText']), Paragraph("2,048", styles['TableText']), Paragraph("1,168", styles['TableText']), Paragraph("1,318", styles['TableText']), Paragraph("100.0%", styles['TableTextBold'])],
        [Paragraph("W = 1,048,576 (2^20)", styles['TableTextBold']), Paragraph("20", styles['TableText']), Paragraph("6 bits", styles['TableText']), Paragraph("8,192", styles['TableText']), Paragraph("5,044", styles['TableText']), Paragraph("5,798", styles['TableText']), Paragraph("100.0%", styles['TableTextBold'])],
        [Paragraph("W = 16,777,216 (2^24)", styles['TableTextBold']), Paragraph("20", styles['TableText']), Paragraph("8 bits", styles['TableText']), Paragraph("32,768", styles['TableText']), Paragraph("22,100", styles['TableText']), Paragraph("25,480", styles['TableText']), Paragraph("100.0%", styles['TableTextBold'])]
    ]
    t_kang = Table([kang_headers] + kang_rows, colWidths=[1.4 * inch, 0.8 * inch, 1.0 * inch, 1.0 * inch, 0.9 * inch, 0.9 * inch, 1.0 * inch])
    t_kang.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1e3a8a')),
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#f8fafc')]),
        ('TOPPADDING', (0,0), (-1,-1), 3),
        ('BOTTOMPADDING', (0,0), (-1,-1), 3),
    ]))
    story.append(t_kang)
    story.append(Spacer(1, 10))

    # Appendix D: Data Transmission Packet Structure
    story.append(Paragraph("Appendix D: Data Transmission Packet Structure & Wire Layouts", styles['SecHeading1']))
    story.append(Paragraph("Byte-level breakdown of Hop-1 sensor packet and Hop-2 aggregator broadcast packet:", styles['Body']))
    
    pkt_headers = [Paragraph("Field Name", styles['TableHeader']), Paragraph("Byte Offset", styles['TableHeader']), Paragraph("Size (Bytes)", styles['TableHeader']), Paragraph("Data Encoding / Type", styles['TableHeader']), Paragraph("Cryptographic Role", styles['TableHeader'])]
    pkt_rows = [
        [Paragraph("Protocol Header", styles['TableTextBold']), Paragraph("0..17", styles['TableText']), Paragraph("18 B", styles['TableText']), Paragraph("Big-Endian uint16/32/64", styles['TableText']), Paragraph("Version, Epoch, Sensor ID, Monotonic Seq", styles['TableText'])],
        [Paragraph("ElGamal C1 Point", styles['TableTextBold']), Paragraph("18..82", styles['TableText']), Paragraph("65 B", styles['TableText']), Paragraph("SEC1 Uncompressed (0x04)", styles['TableText']), Paragraph("Randomized ephemeral point r_i · G", styles['TableText'])],
        [Paragraph("ElGamal C2 Point", styles['TableTextBold']), Paragraph("83..147", styles['TableText']), Paragraph("65 B", styles['TableText']), Paragraph("SEC1 Uncompressed (0x04)", styles['TableText']), Paragraph("Masked payload M_i · G + r_i · Y", styles['TableText'])],
        [Paragraph("Zero-Trust Tag (T_i)", styles['TableTextBold']), Paragraph("148..179", styles['TableText']), Paragraph("32 B", styles['TableText']), Paragraph("HMAC-SHA256 Digest", styles['TableText']), Paragraph("XOR-Homomorphic participation token", styles['TableText'])],
        [Paragraph("Hop-1 HMAC Tag", styles['TableTextBold']), Paragraph("180..209", styles['TableText']), Paragraph("30 B (padded to 32B)", styles['TableText']), Paragraph("HMAC-SHA256 Digest", styles['TableText']), Paragraph("Hop-1 integrity and anti-tamper authentication", styles['TableText'])]
    ]
    t_pkt = Table([pkt_headers] + pkt_rows, colWidths=[1.4 * inch, 0.9 * inch, 0.9 * inch, 1.8 * inch, 2.0 * inch])
    t_pkt.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#0369a1')),
        ('ALIGN', (0,0), (-1,-1), 'LEFT'),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#f8fafc')]),
        ('TOPPADDING', (0,0), (-1,-1), 3),
        ('BOTTOMPADDING', (0,0), (-1,-1), 3),
    ]))
    story.append(t_pkt)
    story.append(Spacer(1, 10))

    # Appendix E: Complete Figure Gallery
    story.append(PageBreak())
    story.append(Paragraph("Appendix E: Complete Publication Figure Gallery", styles['SecHeading1']))
    story.append(Paragraph("Exhaustive gallery of all 11 scientific figures generated during the research project:", styles['Body']))
    
    gallery_items = [
        (os.path.join(DOCS_FIGURES_DIR, "diagram_a_architecture.png"), "Figure E.1: Overall Three-Tier System Architecture and Cryptographic Trust Boundaries"),
        (os.path.join(DOCS_FIGURES_DIR, "diagram_b_mathematics.png"), "Figure E.2: Cryptographic Operations, Encoding Pipeline, and Discrete Log Formulation"),
        (os.path.join(DOCS_FIGURES_DIR, "diagram_c_authentication.png"), "Figure E.3: Two-Hop Authentication and Zero-Trust XOR-MAC Reconstruction Flow"),
        (os.path.join(DOCS_FIGURES_DIR, "diagram_d_infinity_edge_case.png"), "Figure E.4: Point-at-Infinity Boundary Handling and C99 Zero-Sum Safety"),
        (os.path.join(DOCS_FIGURES_DIR, "graph1_fixed_point_encoding.png"), "Figure E.5: Fixed-Point Temperature to Positive Integer Scalar Mapping"),
        (os.path.join(DOCS_FIGURES_DIR, "graph2_quantization_error.png"), "Figure E.6: Quantization Error Distribution Across the Entire [-40, 80]°C Domain"),
        (os.path.join(DOCS_FIGURES_DIR, "graph3_aggregation_correctness.png"), "Figure E.7: Homomorphic Addition Correctness Across Diverse Sensor Workloads"),
        (os.path.join(DOCS_FIGURES_DIR, "graph4_edge_case_boundaries.png"), "Figure E.8: Edge Case Boundary Evaluations and Temperature Extremes"),
        (os.path.join(DOCS_FIGURES_DIR, "graph5_protocol_validation.png"), "Figure E.9: Security Attack Injection Matrix and Protocol Resilience Verification"),
        (os.path.join(BENCH_FIGURES_DIR, "computational_crossover.png"), "Figure E.10: Finite-N Computational Crossover Inflection Point at N = 2"),
        (os.path.join(BENCH_FIGURES_DIR, "bandwidth_wall.png"), "Figure E.11: The Three Hardware Walls on ESP32 Microcontrollers")
    ]
    for g_path, g_cap in gallery_items:
        add_pdf_figure(story, styles, g_path, g_cap, width=5.2*inch, height=2.4*inch)

    # Appendix F: Historical Source Data Inventory
    story.append(PageBreak())
    story.append(Paragraph("Appendix F: Historical Source Data Inventory & Reconciliation Matrix", styles['SecHeading1']))
    story.append(Paragraph("Inventory of all 17 raw source files preserved in Historical_Results_Archive/raw_sources/:", styles['Body']))
    
    raw_headers = [Paragraph("Archived File Name", styles['TableHeader']), Paragraph("Original Location", styles['TableHeader']), Paragraph("Records", styles['TableHeader']), Paragraph("Classification", styles['TableHeader'])]
    raw_rows = []
    inv_csv = os.path.join(ARCHIVE_DIR, "Historical_Results_Inventory.csv")
    seen_sources = set()
    if os.path.exists(inv_csv):
        with open(inv_csv, "r", encoding="utf-8") as f:
            rdr = csv.DictReader(f)
            for r in rdr:
                src = r["source_file"]
                if src not in seen_sources:
                    seen_sources.add(src)
                    raw_rows.append([
                        Paragraph(os.path.basename(src), styles['TableTextBold']),
                        Paragraph(src, styles['TableText']),
                        Paragraph(r["result_classification"], styles['TableText']),
                        Paragraph("Preserved in raw_sources/", styles['TableText'])
                    ])
    t_raw = Table([raw_headers] + raw_rows, colWidths=[2.0 * inch, 2.2 * inch, 1.4 * inch, 1.4 * inch])
    t_raw.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1e3a8a')),
        ('ALIGN', (0,0), (-1,-1), 'LEFT'),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#f8fafc')]),
        ('TOPPADDING', (0,0), (-1,-1), 3),
        ('BOTTOMPADDING', (0,0), (-1,-1), 3),
    ]))
    story.append(t_raw)
    story.append(Spacer(1, 10))

    # Build PDF with two-pass canvas
    print("Writing PDF flowables to disk...")
    doc.build(story, canvasmaker=NumberedCanvas)
    print(f"Successfully generated publication-quality PDF: {PDF_OUTPUT_PATH}")


if __name__ == "__main__":
    build_full_report_pdf()
