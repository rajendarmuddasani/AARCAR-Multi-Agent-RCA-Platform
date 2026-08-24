"""Historical Graph Retrieval Agent (Neo4j, deterministic)."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

import pandas as pd

from ..schemas.case import AgentFinding, CaseState
from ..services.neo4j_client import Neo4jService
from .base_agent import BaseAgent


def _load_setup_signatures(evidence_path: Optional[str]) -> dict[str, List[str]]:
    if not evidence_path or not Path(evidence_path).exists():
        return {"tester_ids": [], "load_board_ids": [], "site_ids": []}
    df = pd.read_parquet(
        evidence_path,
        columns=["tester_id", "load_board_id", "site_id"],
    )
    return {
        "tester_ids": sorted(df["tester_id"].dropna().astype(str).unique().tolist()),
        "load_board_ids": sorted(df["load_board_id"].dropna().astype(str).unique().tolist()),
        "site_ids": sorted(df["site_id"].dropna().astype(str).unique().tolist()),
    }


class HistoricalGraphRetrievalAgent(BaseAgent):
    name = "HistoricalGraphRetrievalAgent"

    def __init__(self, neo4j: Optional[Neo4jService] = None, top_k_tests: int = 30, per_test_limit: int = 3):
        super().__init__()
        self.neo4j = neo4j
        self.top_k_tests = top_k_tests
        self.per_test_limit = per_test_limit

    def run(self, state: CaseState) -> CaseState:
        # choose most-impactful tests from summary to query graph for
        flagged = [
            r for r in state.summary_rows
            if r.get("classification_band") in ("explanation", "must_fix")
        ]
        flagged.sort(
            key=lambda r: (r.get("grr_pct_6sigma") or 0.0),
            reverse=True,
        )
        test_numbers: List[str] = [str(r["test_number"]) for r in flagged[: self.top_k_tests]]

        if self.neo4j is None:
            try:
                self.neo4j = Neo4jService()
            except Exception as e:
                state.graph_finding = AgentFinding(
                    agent_name=self.name,
                    summary="Neo4j unavailable; graph retrieval skipped.",
                    confidence=0.0,
                    errors=[str(e)],
                )
                return state

        try:
            exact_matches = self.neo4j.find_related_rca_for_tests(test_numbers, limit_per_test=self.per_test_limit)
        except Exception as e:
            state.graph_finding = AgentFinding(
                agent_name=self.name,
                summary="Neo4j query failed; graph retrieval skipped.",
                confidence=0.0,
                errors=[str(e)],
            )
            return state

        setup_ids = {"tester_ids": [], "load_board_ids": [], "site_ids": []}
        setup_errors: List[str] = []
        setup_matches: List[dict] = []
        if state.case.evidence_path and Path(state.case.evidence_path).exists():
            try:
                setup_ids = _load_setup_signatures(state.case.evidence_path)
                setup_matches = self.neo4j.find_related_rca_for_setup_signatures(
                    tester_ids=setup_ids["tester_ids"],
                    load_board_ids=setup_ids["load_board_ids"],
                    site_ids=setup_ids["site_ids"],
                    limit_per_value=self.per_test_limit,
                )
            except Exception as e:
                setup_errors.append(f"Setup-signature graph query failed: {e}")

        seen: set[tuple] = set()
        matches: List[dict] = []
        for match in exact_matches + setup_matches:
            key = (
                match.get("match_basis"),
                match.get("report_id"),
                match.get("test_number"),
                match.get("setup_value"),
            )
            if key in seen:
                continue
            seen.add(key)
            matches.append(match)

        setup_value_count = sum(len(v) for v in setup_ids.values())
        state.graph_finding = AgentFinding(
            agent_name=self.name,
            summary=(
                f"Retrieved {len(exact_matches)} exact-test historical RCA matches and "
                f"{len(setup_matches)} setup-signature matches across {len(test_numbers)} flagged tests"
                + (f" using {setup_value_count} setup values from uploaded evidence." if setup_value_count else ".")
            ),
            items=matches,
            confidence=min(1.0, len(matches) / max(1, len(test_numbers) + setup_value_count)),
            errors=setup_errors,
        )
        return state
