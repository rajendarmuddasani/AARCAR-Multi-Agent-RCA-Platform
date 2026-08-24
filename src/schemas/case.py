"""
Runtime case / workflow state schemas.

A "case" is one uploaded GRR report (plus optional evidence Parquet) being analyzed.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class UploadedCase(BaseModel):
    case_id: str
    uploaded_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    summary_path: str
    evidence_path: Optional[str] = None
    product_family: Optional[str] = None
    notes: str = ""


class AgentFinding(BaseModel):
    """Normalized output from one agent."""

    agent_name: str
    summary: str = ""
    items: List[Dict[str, Any]] = Field(default_factory=list)
    confidence: float = 0.0
    errors: List[str] = Field(default_factory=list)


class RCAHypothesis(BaseModel):
    hypothesis: str
    dimension_of_variation: Optional[str] = None   # tester, load_board, site, temperature, repeatability, limits, mixed
    supporting_evidence: List[str] = Field(default_factory=list)
    corrective_actions: List[str] = Field(default_factory=list)
    confidence: float = 0.0


class FinalRCA(BaseModel):
    executive_summary: str = ""
    must_fix_tests: List[Dict[str, Any]] = Field(default_factory=list)
    explanation_tests: List[Dict[str, Any]] = Field(default_factory=list)
    ranked_hypotheses: List[RCAHypothesis] = Field(default_factory=list)
    recommendations: List[str] = Field(default_factory=list)
    missing_information: List[str] = Field(default_factory=list)
    overall_confidence: float = 0.0


class CaseState(BaseModel):
    """
    Shared LangGraph state.

    All five agents read and write into this object.
    """

    case: UploadedCase

    # uploaded data (loaded once)
    summary_rows: List[Dict[str, Any]] = Field(default_factory=list)
    evidence_rows_sample: List[Dict[str, Any]] = Field(default_factory=list)
    has_evidence: bool = False

    # per-agent findings
    graph_finding: Optional[AgentFinding] = None
    semantic_finding: Optional[AgentFinding] = None
    evidence_finding: Optional[AgentFinding] = None

    # RCA
    final_rca: Optional[FinalRCA] = None

    # reporting
    html_report_path: Optional[str] = None
    json_report_path: Optional[str] = None
    plot_paths: List[str] = Field(default_factory=list)

    # bookkeeping
    errors: List[str] = Field(default_factory=list)
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    finished_at: Optional[datetime] = None

    model_config = ConfigDict(arbitrary_types_allowed=True)
