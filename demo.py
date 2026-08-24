#!/usr/bin/env python3
"""AARCAR quick demo: generate small synthetic corpus + run one case end-to-end."""

from pathlib import Path

from src.data_generation.generator import (
    generate_historical_corpus,
    generate_test_catalog,
    generate_uploaded_case,
)
from src.utils import config as cfg
from src.workflows.aarcar_workflow import AARCARWorkflow, load_uploaded_case


def main():
    print("=" * 72)
    print("AARCAR demo - synthetic corpus + single-case end-to-end")
    print("=" * 72)
    cfg.ensure_dirs()

    catalog_path = cfg.CATALOG_DIR / "test_catalog.parquet"
    if not catalog_path.exists():
        print("1/3 generating small test catalog (500 tests)...")
        generate_test_catalog(n_tests=500)

    headers_path = cfg.HIST_HEADERS_DIR / "report_headers.parquet"
    if not headers_path.exists():
        print("2/3 generating small historical corpus (20 reports)...")
        generate_historical_corpus(n_reports=20, rows_per_report=(200, 400))

    print("3/3 generating uploaded case and running 5-agent workflow...")
    info = generate_uploaded_case(include_evidence=True, n_tests=200)
    state = load_uploaded_case(
        summary_path=info["summary_path"],
        evidence_path=info["evidence_path"],
        product_family=info["product_family"],
        case_id=info["case_id"],
    )
    final = AARCARWorkflow().run(state)

    print("\nErrors (non-fatal):", final.errors)
    print("Must-fix tests   :", len(final.final_rca.must_fix_tests) if final.final_rca else 0)
    print("Explanation tests:", len(final.final_rca.explanation_tests) if final.final_rca else 0)
    print("Graph matches    :", len(final.graph_finding.items) if final.graph_finding else 0)
    print("Semantic matches :", len(final.semantic_finding.items) if final.semantic_finding else 0)
    print("HTML report      :", final.html_report_path)
    print("JSON report      :", final.json_report_path)


if __name__ == "__main__":
    main()
