from pathlib import Path

import pandas as pd

from src.agents.historical_graph_retrieval_agent import HistoricalGraphRetrievalAgent
from src.ingestion.ingest_neo4j import _build_setup_row_from_evidence_file
from src.schemas.case import CaseState, UploadedCase


def test_build_setup_row_from_evidence_file_deduplicates_ids(tmp_path):
    evidence_path = tmp_path / "measurements.parquet"
    pd.DataFrame(
        [
            {"report_id": "R1", "tester_id": "T2", "load_board_id": "LB1", "site_id": "S2"},
            {"report_id": "R1", "tester_id": "T1", "load_board_id": "LB2", "site_id": "S1"},
            {"report_id": "R1", "tester_id": "T2", "load_board_id": "LB1", "site_id": "S2"},
        ]
    ).to_parquet(evidence_path, index=False)

    row = _build_setup_row_from_evidence_file(evidence_path)

    assert row == {
        "report_id": "R1",
        "tester_ids": ["T1", "T2"],
        "load_board_ids": ["LB1", "LB2"],
        "site_ids": ["S1", "S2"],
    }


class _FakeNeo4jService:
    def __init__(self):
        self.test_numbers = None
        self.setup_args = None

    def find_related_rca_for_tests(self, test_numbers, limit_per_test=0):
        self.test_numbers = list(test_numbers)
        return [{"match_basis": "exact_test_number", "report_id": "GRR-1", "test_number": "1001"}]

    def find_related_rca_for_setup_signatures(self, **kwargs):
        self.setup_args = kwargs
        return [{"match_basis": "tester_signature", "report_id": "GRR-2", "test_number": "1002", "setup_value": "T1"}]


def test_historical_graph_agent_uses_uploaded_evidence_setup_signatures(tmp_path):
    evidence_path = tmp_path / "uploaded_evidence.parquet"
    pd.DataFrame(
        [
            {"tester_id": "T1", "load_board_id": "LB1", "site_id": "S1"},
            {"tester_id": "T2", "load_board_id": "LB1", "site_id": "S2"},
        ]
    ).to_parquet(evidence_path, index=False)

    state = CaseState(
        case=UploadedCase(
            case_id="CASE-TEST",
            summary_path=str(tmp_path / "summary.csv"),
            evidence_path=str(evidence_path),
            product_family="AtomCore-A1",
        ),
        summary_rows=[
            {"test_number": "1001", "classification_band": "must_fix", "grr_pct_6sigma": 45.0},
            {"test_number": "1003", "classification_band": "healthy", "grr_pct_6sigma": 2.0},
        ],
    )
    fake = _FakeNeo4jService()

    final = HistoricalGraphRetrievalAgent(neo4j=fake, top_k_tests=10, per_test_limit=3).run(state)

    assert fake.test_numbers == ["1001"]
    assert fake.setup_args == {
        "tester_ids": ["T1", "T2"],
        "load_board_ids": ["LB1"],
        "site_ids": ["S1", "S2"],
        "limit_per_value": 3,
    }
    assert final.graph_finding is not None
    assert len(final.graph_finding.items) == 2
    assert "setup-signature matches" in final.graph_finding.summary