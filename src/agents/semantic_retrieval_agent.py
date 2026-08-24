"""Semantic Retrieval Agent (ChromaDB, deterministic)."""

from __future__ import annotations

from typing import Optional

from ..schemas.case import AgentFinding, CaseState
from ..services.chroma_client import ChromaService
from .base_agent import BaseAgent


class SemanticRetrievalAgent(BaseAgent):
    name = "SemanticRetrievalAgent"

    def __init__(self, chroma: Optional[ChromaService] = None, top_k: int = 8):
        super().__init__()
        self.chroma = chroma
        self.top_k = top_k

    def _build_query(self, state: CaseState) -> str:
        rows = state.summary_rows
        must = [r for r in rows if r.get("classification_band") == "must_fix"]
        must.sort(key=lambda r: r.get("grr_pct_6sigma") or 0.0, reverse=True)
        top = must[:15] or [r for r in rows if r.get("classification_band") == "explanation"][:15]
        parts = []
        for r in top:
            parts.append(
                f"{r.get('test_name')} GRR {r.get('grr_pct_6sigma'):.1f}%"
                if r.get("grr_pct_6sigma") is not None
                else f"{r.get('test_name')}"
            )
        header = f"GRR case {state.case.case_id} product {state.case.product_family or ''}"
        return header + " | " + " ; ".join(parts)

    def run(self, state: CaseState) -> CaseState:
        if self.chroma is None:
            try:
                self.chroma = ChromaService()
            except Exception as e:
                state.semantic_finding = AgentFinding(
                    agent_name=self.name,
                    summary="Chroma unavailable; semantic retrieval skipped.",
                    errors=[str(e)],
                )
                return state

        query = self._build_query(state)
        try:
            matches = self.chroma.query(query, n_results=self.top_k)
        except Exception as e:
            state.semantic_finding = AgentFinding(
                agent_name=self.name,
                summary="Chroma query failed; semantic retrieval skipped.",
                errors=[str(e)],
            )
            return state
        state.semantic_finding = AgentFinding(
            agent_name=self.name,
            summary=f"Retrieved {len(matches)} semantically similar RCA narratives.",
            items=matches,
            confidence=min(1.0, len(matches) / max(1, self.top_k)),
        )
        return state
