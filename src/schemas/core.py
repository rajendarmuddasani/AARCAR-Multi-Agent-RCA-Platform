"""
Canonical AARCAR schemas.

These are the contract used by:
- synthetic data generator
- Neo4j ingestion
- ChromaDB ingestion
- Agents
- Upload UI

Source of truth: docs/AARCAR_PRODUCTION_SOURCE_OF_TRUTH_SPEC.md
"""

from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field


# ---------- Enums ----------


class TemperatureCorner(str, Enum):
    ROOM = "room"
    HOT = "hot"
    COLD = "cold"


class StudyType(str, Enum):
    MINI = "mini_report"
    TESTER_TO_TESTER = "tester_to_tester"
    LOAD_BOARD_TO_LOAD_BOARD = "load_board_to_load_board"
    SITE_TO_SITE = "site_to_site"
    MIXED = "mixed_composite"


class ClassificationBand(str, Enum):
    HEALTHY = "healthy"          # GRR < 10%
    EXPLANATION = "explanation"  # 10% <= GRR <= 30%
    MUST_FIX = "must_fix"        # GRR > 30%


# ---------- Business rules ----------


def compute_grr_pcts(sigma: float, lsl: Optional[float], usl: Optional[float]) -> dict:
    """
    Compute both GRR% variants.

    grr_pct_6sigma    = 6    * sigma / (USL - LSL) * 100
    grr_pct_5p15sigma = 5.15 * sigma / (USL - LSL) * 100
    """
    if lsl is None or usl is None or usl <= lsl or sigma is None:
        return {"grr_pct_6sigma": None, "grr_pct_5p15sigma": None}
    span = usl - lsl
    return {
        "grr_pct_6sigma": 6.0 * sigma / span * 100.0,
        "grr_pct_5p15sigma": 5.15 * sigma / span * 100.0,
    }


def classify_grr(grr_pct_6sigma: Optional[float]) -> ClassificationBand:
    """
    MVP decision rule (spec section 3):
      < 10%  -> healthy
      10..30 -> explanation
      > 30%  -> must_fix
    """
    if grr_pct_6sigma is None:
        return ClassificationBand.EXPLANATION
    if grr_pct_6sigma < 10.0:
        return ClassificationBand.HEALTHY
    if grr_pct_6sigma <= 30.0:
        return ClassificationBand.EXPLANATION
    return ClassificationBand.MUST_FIX


# ---------- Core entities ----------


class TestCatalogEntry(BaseModel):
    test_number: str
    test_name: str
    product_family: str
    test_group: str
    measurement_unit: str
    LSL: Optional[float] = None
    USL: Optional[float] = None
    soft_bin: Optional[int] = None
    hard_bin: Optional[int] = None
    description: str = ""


class ReportHeader(BaseModel):
    report_id: str
    product_family: str
    report_type: StudyType
    creation_date: date
    study_scope: str
    device_count: int
    site_count: int
    temperature_corners: List[TemperatureCorner]
    repeat_count: int
    tester_count: int
    load_board_count: int
    dominant_problem_class: ClassificationBand
    external_issue_reference: Optional[str] = None


class ReportSummaryRow(BaseModel):
    report_id: str
    test_number: str
    test_name: str
    soft_bin: Optional[int] = None
    hard_bin: Optional[int] = None
    LSL: Optional[float] = None
    USL: Optional[float] = None
    sigma_estimate: Optional[float] = None
    grr_pct_6sigma: Optional[float] = None
    grr_pct_5p15sigma: Optional[float] = None
    classification_band: ClassificationBand
    likely_dimension_of_variation: Optional[str] = None   # e.g. "tester","load_board","site","temperature","repeatability"
    known_issue_reference: Optional[str] = None
    needs_rca: bool = False


class RCAComment(BaseModel):
    report_id: str
    test_number: str
    issue_reference: Optional[str] = None
    symptom_text: str = ""
    suspected_cause_text: str = ""
    confirmed_root_cause_text: str = ""
    corrective_action_text: str = ""
    preventive_action_text: str = ""
    owner_note_text: str = ""


class MeasurementEvidenceRow(BaseModel):
    report_id: str
    device_id: str
    product_family: str
    tester_id: str
    load_board_id: str
    site_id: str
    temp_corner: TemperatureCorner
    repeat_index: int
    test_number: str
    test_name: str
    measured_value: Optional[float] = None
    LSL: Optional[float] = None
    USL: Optional[float] = None
    soft_bin: Optional[int] = None
    hard_bin: Optional[int] = None
    timestamp: datetime
    setup_type: str = "default"


class ChromaDoc(BaseModel):
    """Document stored in ChromaDB with metadata."""

    doc_id: str
    text: str
    metadata: dict = Field(default_factory=dict)
