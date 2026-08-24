"""
Root Cause Analysis Agent.

Primary LLM reasoning layer. Takes findings from the three retrieval/analysis agents
and produces a structured FinalRCA. Gracefully degrades when LLM is unavailable.
"""

from __future__ import annotations

import json
from typing import List

from ..schemas.case import CaseState, FinalRCA, RCAHypothesis
from ..services.llm_client import LLMService, get_default_llm
from .base_agent import BaseAgent


SYSTEM_PROMPT = """You are a senior semiconductor test-engineering RCA specialist.
You will receive three structured inputs about a GRR (Gage R&R) investigation:
  - graph_finding: historical related RCA cases from Neo4j
  - semantic_finding: semantically similar historical RCA narratives
  - evidence_finding: deterministic statistics from the uploaded report and measurement evidence
Rules:
  - GRR < 10% tests are HEALTHY and must be excluded from recommendations.
  - 10% <= GRR <= 30% tests require an EXPLANATION.
  - GRR > 30% tests require MUST-FIX root cause + corrective action.
  - Ground every claim in the provided findings. If evidence is missing, say so in missing_information.
Output JSON only.
"""

SCHEMA_HINT = """
{
  "executive_summary": "string",
  "ranked_hypotheses": [
    {
      "hypothesis": "string",
      "dimension_of_variation": "tester|load_board|site|temperature|repeatability|limits|mixed",
      "supporting_evidence": ["string", ...],
      "corrective_actions": ["string", ...],
      "confidence": 0.0
    }
  ],
  "recommendations": ["string", ...],
  "missing_information": ["string", ...],
  "overall_confidence": 0.0
}
"""

RAW_DIMENSION_TO_CANONICAL = {
    "tester": "tester",
    "lb": "load_board",
    "site": "site",
    "temp": "temperature",
    "repeat": "repeatability",
    "limits": "limits",
    "mixed": "mixed",
}


class RootCauseAnalysisAgent(BaseAgent):
    name = "RootCauseAnalysisAgent"

    def __init__(self, llm: LLMService = None):
        super().__init__()
        self.llm = llm or get_default_llm()

    def _deterministic_fallback(self, state: CaseState) -> FinalRCA:
        """Build an RCA without LLM using the evidence agent output."""
        ef = state.evidence_finding
        gf = state.graph_finding
        sf = state.semantic_finding

        must_fix_tests = []
        explanation_tests = []
        ranked: List[RCAHypothesis] = []

        if ef and ef.items:
            top = ef.items[0].get("top_offenders", []) if ef.items else []
            for t in top:
                if t.get("classification_band") == "must_fix":
                    must_fix_tests.append(t)
                elif t.get("classification_band") == "explanation":
                    explanation_tests.append(t)

            dim_counts = ef.items[0].get("setup_effects", {}).get("dominant_dim_counts", {})
            # create 1 hypothesis per dominant dim
            for dim_col, n in sorted(dim_counts.items(), key=lambda x: x[1], reverse=True)[:3]:
                raw_dim = dim_col.replace("_std", "")
                dim = RAW_DIMENSION_TO_CANONICAL.get(raw_dim, raw_dim)
                ranked.append(
                    RCAHypothesis(
                        hypothesis=f"Dominant variation component: {dim} ({n} tests).",
                        dimension_of_variation=dim,
                        supporting_evidence=[
                            f"Deterministic evidence analysis flags {dim} as dominant for {n} tests."
                        ],
                        corrective_actions=[
                            {
                                "tester": "Run cross-tester correlation and apply per-tester offset",
                                "load_board": "Swap load board and rerun GRR study",
                                "site": "Rebalance site loading; verify DIB routing",
                                "temperature": "Increase soak time; verify temperature stability",
                                "repeatability": "Increase averaging and settling time",
                            }.get(dim, "Investigate dominant contributor via orthogonal study")
                        ],
                        confidence=0.5,
                    )
                )

        recs = [h.corrective_actions[0] for h in ranked if h.corrective_actions]
        missing = []
        if gf and gf.errors:
            missing.extend(gf.errors)
        if sf and sf.errors:
            missing.extend(sf.errors)
        if not (ef and ef.items and ef.items[0].get("temperature_effects", {}).get("n_rows")):
            missing.append("No measurement evidence parquet provided; analysis uses summary rows only.")

        exec_summary = (
            f"Case {state.case.case_id}: {len(must_fix_tests)} must-fix tests, "
            f"{len(explanation_tests)} explanation tests flagged. "
            f"Graph matches: {len(gf.items) if gf else 0}. "
            f"Semantic matches: {len(sf.items) if sf else 0}."
        )

        return FinalRCA(
            executive_summary=exec_summary,
            must_fix_tests=must_fix_tests,
            explanation_tests=explanation_tests,
            ranked_hypotheses=ranked,
            recommendations=recs or ["Review flagged tests and validate setup calibration."],
            missing_information=missing,
            overall_confidence=0.45,
        )

    def run(self, state: CaseState) -> CaseState:
        # Always start from a deterministic skeleton so the report is never empty.
        rca = self._deterministic_fallback(state)

        # Try LLM polish
        payload = {
            "case": state.case.model_dump(mode="json"),
            "graph_finding": state.graph_finding.model_dump() if state.graph_finding else None,
            "semantic_finding": state.semantic_finding.model_dump() if state.semantic_finding else None,
            "evidence_finding": state.evidence_finding.model_dump() if state.evidence_finding else None,
        }
        user = "Findings JSON:\n" + json.dumps(payload, default=str)[:12000]
        js = self.llm.chat_json(SYSTEM_PROMPT, user, schema_hint=SCHEMA_HINT)
        if js and not js.get("_fallback"):
            try:
                rca.executive_summary = js.get("executive_summary", rca.executive_summary)
                rca.recommendations = js.get("recommendations", rca.recommendations) or rca.recommendations
                rca.missing_information = js.get("missing_information", rca.missing_information) or rca.missing_information
                rca.overall_confidence = float(js.get("overall_confidence", rca.overall_confidence))
                new_hyps = []
                for h in js.get("ranked_hypotheses", []):
                    try:
                        new_hyps.append(
                            RCAHypothesis(
                                hypothesis=h.get("hypothesis", ""),
                                dimension_of_variation=h.get("dimension_of_variation"),
                                supporting_evidence=h.get("supporting_evidence", []) or [],
                                corrective_actions=h.get("corrective_actions", []) or [],
                                confidence=float(h.get("confidence", 0.5)),
                            )
                        )
                    except Exception:
                        continue
                if new_hyps:
                    rca.ranked_hypotheses = new_hyps
            except Exception as e:
                self.log.warning("LLM output merge failed: %s", e)

        state.final_rca = rca
        return state
