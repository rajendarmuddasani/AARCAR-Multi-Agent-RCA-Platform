from pathlib import Path

from src.agents.semantic_retrieval_agent import SemanticRetrievalAgent
from src.data_generation.generator import generate_test_catalog
from src.evaluation.evaluate import run_correctness_benchmark
from src.schemas.case import CaseState, UploadedCase
from src.utils import config as cfg


def _ensure_catalog() -> None:
    cfg.ensure_dirs()
    if not (cfg.CATALOG_DIR / "test_catalog.parquet").exists():
        generate_test_catalog(n_tests=200)


def test_semantic_query_omits_hidden_dimension_label():
    state = CaseState(
        case=UploadedCase(case_id="CASE-HIDDEN-LABEL", summary_path="synthetic-summary.csv"),
        summary_rows=[
            {
                "test_name": "AC_Timing_00001",
                "grr_pct_6sigma": 42.0,
                "classification_band": "must_fix",
                "likely_dimension_of_variation": "tester",
            }
        ],
        evidence_rows_sample=[],
        has_evidence=False,
    )

    query = SemanticRetrievalAgent()._build_query(state)

    assert "AC_Timing_00001" in query
    assert "42.0" in query
    assert "tester" not in query.lower()


def test_correctness_benchmark_runs_and_writes_reports():
    _ensure_catalog()

    summary = run_correctness_benchmark(
        cases_per_dimension=1,
        n_tests=40,
        evidence_tests=6,
        evidence_devices=8,
    )

    assert summary["total_cases"] == 5
    assert summary["hidden_label_leakage_prevented"] is True
    assert summary["coverage_pct"] > 0.0
    assert Path(summary["report_paths"]["json"]).exists()
    assert Path(summary["report_paths"]["markdown"]).exists()