"""
AARCAR LangGraph workflow.

Five-agent orchestration per spec section 6 + 19:

  initialize -> [graph_retrieval || semantic_retrieval] -> evidence_analysis
             -> rca_synthesis -> reporting -> END

Graph retrieval and Semantic retrieval are independent and may run in parallel.
Measurement Evidence Analysis always runs.
Root Cause Analysis always consumes normalized findings from all available agents.
Reporting Agent always runs last.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Optional

import pandas as pd

from ..agents import (
    HistoricalGraphRetrievalAgent,
    MeasurementEvidenceAnalysisAgent,
    ReportingAgent,
    RootCauseAnalysisAgent,
    SemanticRetrievalAgent,
)
from ..schemas.case import CaseState, UploadedCase
from ..utils.logger import get_logger

log = get_logger(__name__)


try:
    from langgraph.graph import END, StateGraph

    LANGGRAPH_AVAILABLE = True
except Exception:  # pragma: no cover
    LANGGRAPH_AVAILABLE = False


class AARCARWorkflow:
    def __init__(
        self,
        graph_agent: Optional[HistoricalGraphRetrievalAgent] = None,
        semantic_agent: Optional[SemanticRetrievalAgent] = None,
        evidence_agent: Optional[MeasurementEvidenceAnalysisAgent] = None,
        rca_agent: Optional[RootCauseAnalysisAgent] = None,
        reporting_agent: Optional[ReportingAgent] = None,
    ):
        self.graph_agent = graph_agent or HistoricalGraphRetrievalAgent()
        self.semantic_agent = semantic_agent or SemanticRetrievalAgent()
        self.evidence_agent = evidence_agent or MeasurementEvidenceAnalysisAgent()
        self.rca_agent = rca_agent or RootCauseAnalysisAgent()
        self.reporting_agent = reporting_agent or ReportingAgent()

        self._graph = self._build_graph() if LANGGRAPH_AVAILABLE else None

    def _build_graph(self):
        # Sequential graph: LangGraph's default LastValue channel cannot merge
        # two parallel branches that both update the root CaseState. The spec allows
        # (but does not require) concurrency here; sequential order is correct.
        g = StateGraph(CaseState)

        g.add_node("graph_retrieval", lambda s: self.graph_agent(s))
        g.add_node("semantic_retrieval", lambda s: self.semantic_agent(s))
        g.add_node("evidence_analysis", lambda s: self.evidence_agent(s))
        g.add_node("rca_synthesis", lambda s: self.rca_agent(s))
        g.add_node("reporting", lambda s: self.reporting_agent(s))

        g.set_entry_point("graph_retrieval")
        g.add_edge("graph_retrieval", "semantic_retrieval")
        g.add_edge("semantic_retrieval", "evidence_analysis")
        g.add_edge("evidence_analysis", "rca_synthesis")
        g.add_edge("rca_synthesis", "reporting")
        g.add_edge("reporting", END)
        return g.compile()

    def run(self, state: CaseState) -> CaseState:
        if self._graph is None:
            # sequential fallback
            state = self.graph_agent(state)
            state = self.semantic_agent(state)
            state = self.evidence_agent(state)
            state = self.rca_agent(state)
            state = self.reporting_agent(state)
            return state
        # LangGraph returns a dict-like; re-hydrate
        result = self._graph.invoke(state)
        if isinstance(result, CaseState):
            return result
        return CaseState(**result) if not isinstance(result, dict) else CaseState.model_validate(result)


# ---------- convenience loader ----------


def _load_summary(path: Path) -> list[dict]:
    if path.suffix.lower() == ".csv":
        df = pd.read_csv(path)
    else:
        df = pd.read_parquet(path)
    rows = df.to_dict(orient="records")
    # make sure classification_band exists; if not, compute
    from ..schemas.core import classify_grr

    for r in rows:
        if "classification_band" not in r or r.get("classification_band") in (None, "", float("nan")):
            r["classification_band"] = classify_grr(r.get("grr_pct_6sigma")).value
    return rows


def load_uploaded_case(
    summary_path: str,
    evidence_path: Optional[str] = None,
    product_family: Optional[str] = None,
    case_id: Optional[str] = None,
    notes: str = "",
) -> CaseState:
    case_id = case_id or f"CASE-{uuid.uuid4().hex[:10]}"
    case = UploadedCase(
        case_id=case_id,
        summary_path=str(summary_path),
        evidence_path=str(evidence_path) if evidence_path else None,
        product_family=product_family,
        notes=notes,
    )
    rows = _load_summary(Path(summary_path))
    evidence_sample: list[dict] = []
    has_evidence = False
    if evidence_path and Path(evidence_path).exists():
        has_evidence = True
        try:
            evidence_sample = pd.read_parquet(evidence_path).head(5).to_dict(orient="records")
        except Exception as e:
            log.warning("Evidence sample load failed: %s", e)
    return CaseState(
        case=case,
        summary_rows=rows,
        evidence_rows_sample=evidence_sample,
        has_evidence=has_evidence,
    )


def run_case(
    summary_path: str,
    evidence_path: Optional[str] = None,
    product_family: Optional[str] = None,
    case_id: Optional[str] = None,
) -> CaseState:
    state = load_uploaded_case(summary_path, evidence_path, product_family, case_id)
    wf = AARCARWorkflow()
    return wf.run(state)
