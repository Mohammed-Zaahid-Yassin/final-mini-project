"""
Master Document Generation Script.
Builds:
  1. Complete_Research_Results_Report.docx
  2. Complete_Research_Results_Report.pdf

Incorporates complete experimental results, mathematical derivations, optimizations,
historical recovery data, data-transmission analysis, figures, and tables.
"""

import os
import sys
import csv
import json
import time

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARCHIVE_DIR = os.path.join(WORKSPACE_DIR, "Historical_Results_Archive")
FIGURES_DIR = os.path.join(WORKSPACE_DIR, "reproducibility", "figures")
DOCS_FIGURES_DIR = os.path.join(WORKSPACE_DIR, "docs", "figures")
BENCH_FIGURES_DIR = os.path.join(WORKSPACE_DIR, "benchmarks", "figures")
EQUATIONS_DIR = os.path.join(WORKSPACE_DIR, "reproducibility", "equations")

DOCX_OUTPUT_PATH = os.path.join(WORKSPACE_DIR, "Complete_Research_Results_Report.docx")
PDF_OUTPUT_PATH = os.path.join(WORKSPACE_DIR, "Complete_Research_Results_Report.pdf")

# Load consolidated dataset
CONSOLIDATED_DATA = []
with open(os.path.join(ARCHIVE_DIR, "Complete_Consolidated_Dataset.csv"), "r", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    for r in reader:
        CONSOLIDATED_DATA.append(r)

print(f"Loaded {len(CONSOLIDATED_DATA)} consolidated records for document generation.")

# Load 2D Capacity Search JSON
with open(os.path.join(WORKSPACE_DIR, "results", "capacity_search_2d.json"), "r", encoding="utf-8") as f:
    CAPACITY_2D = json.load(f)["data"]

# Load Historical Inventory & Reconciliation
RECONCILIATION_ROWS = []
with open(os.path.join(ARCHIVE_DIR, "Historical_Results_Reconciliation.csv"), "r", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    for r in reader:
        RECONCILIATION_ROWS.append(r)

# Load Security Matrix
SECURITY_ROWS = []
with open(os.path.join(WORKSPACE_DIR, "docs", "tables", "table_e_authentication_attack_matrix.csv"), "r", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    for r in reader:
        SECURITY_ROWS.append(r)

print("All datasets loaded successfully!")
