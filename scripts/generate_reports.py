"""
Master Software-Only Report Orchestrator.
Rebuilds all figures, historical archive CSVs, interactive HTML dashboard,
and publication-grade DOCX & PDF reports strictly from current CSV datasets.
"""

import os
import sys

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_DIR)


def main():
    print("=" * 72)
    print("  REBUILDING ALL SOFTWARE-ONLY DELIVERABLES FROM CSV DATASETS")
    print("=" * 72)

    from scripts.capacity_search_2d import run_2d_analysis
    from scripts.generate_diagrams import main as gen_diagrams
    from scripts.generate_graphs import main as gen_graphs
    from scripts.generate_final_figures import main as gen_final_figs
    from scripts.generate_report_figures import main as gen_rep_figs
    from scripts.equation_renderer import render_all_equations
    from scripts.recover_historical_data import main as gen_archive
    from scripts.build_html_dashboard import generate_html_dashboard
    from scripts.build_full_report_pdf import build_pdf_report
    from scripts.build_full_report_docx import build_docx_report

    run_2d_analysis()
    gen_diagrams()
    gen_graphs()
    gen_final_figs()
    gen_rep_figs()
    render_all_equations()
    gen_archive()
    generate_html_dashboard()
    pdf_path = build_pdf_report()
    docx_path = build_docx_report()

    print("\n" + "=" * 72)
    print("  ALL REPORTS GENERATED STRICTLY FROM VERIFIED CSV DATA")
    print(f"  PDF:  {pdf_path}")
    print(f"  DOCX: {docx_path}")
    print("=" * 72)


if __name__ == "__main__":
    main()
