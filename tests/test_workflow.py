"""Workflow end-to-end test (no external services)."""

import pytest

from src.data_generation.generator import (
    generate_historical_corpus,
    generate_test_catalog,
    generate_uploaded_case,
)
from src.utils import config as cfg
from src.workflows.aarcar_workflow import AARCARWorkflow, load_uploaded_case


@pytest.fixture(scope="module", autouse=True)
def _tiny_corpus():
    cfg.ensure_dirs()
    if not (cfg.CATALOG_DIR / "test_catalog.parquet").exists():
        generate_test_catalog(n_tests=200)
    if not list(cfg.HIST_SUMMARY_DIR.glob("*.parquet")):
        generate_historical_corpus(n_reports=3, rows_per_report=(150, 200), evidence_retain_pct=0.5)


def test_workflow_runs_with_no_external_services():
    info = generate_uploaded_case(include_evidence=True, n_tests=60)
    state = load_uploaded_case(
        summary_path=info["summary_path"],
        evidence_path=info["evidence_path"],
        product_family=info["product_family"],
        case_id=info["case_id"],
    )
    final = AARCARWorkflow().run(state)

    assert final.final_rca is not None
    assert final.evidence_finding is not None
    assert final.html_report_path is not None
    assert final.json_report_path is not None
    assert len(final.plot_paths) >= 1
