"""
Measurement Evidence Analysis Agent.

Deterministic + auditable. Operates on:
  - the uploaded summary CSV/Parquet (state.summary_rows)
  - the uploaded measurement evidence Parquet (state.evidence_rows_sample / full parquet)

Produces structured findings consumed by the RCA agent.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd

from ..schemas.case import AgentFinding, CaseState
from .base_agent import BaseAgent


def _safe_std(x: pd.Series) -> float:
    x = x.dropna()
    return float(x.std(ddof=1)) if len(x) > 1 else 0.0


class MeasurementEvidenceAnalysisAgent(BaseAgent):
    name = "MeasurementEvidenceAnalysisAgent"

    def run(self, state: CaseState) -> CaseState:
        summary_df = pd.DataFrame(state.summary_rows)
        findings: List[Dict[str, Any]] = []
        flagged_analysis: List[Dict[str, Any]] = []
        missing_findings: List[str] = []

        if summary_df.empty:
            state.evidence_finding = AgentFinding(
                agent_name=self.name,
                summary="No summary rows uploaded.",
                errors=["empty summary"],
            )
            return state

        # ---- summary-level classification counts ----
        counts = summary_df["classification_band"].value_counts().to_dict()
        must_fix_n = int(counts.get("must_fix", 0))
        explanation_n = int(counts.get("explanation", 0))
        healthy_n = int(counts.get("healthy", 0))

        # missing limits check
        if "LSL" in summary_df.columns and "USL" in summary_df.columns:
            missing_limits = summary_df[summary_df["LSL"].isna() | summary_df["USL"].isna()]
            if not missing_limits.empty:
                missing_findings.append(
                    f"{len(missing_limits)} tests have missing LSL/USL and cannot be scored reliably."
                )

        # top offenders
        if "grr_pct_6sigma" in summary_df.columns:
            top = summary_df.sort_values("grr_pct_6sigma", ascending=False).head(10)
            for _, r in top.iterrows():
                flagged_analysis.append(
                    dict(
                        test_number=str(r.get("test_number")),
                        test_name=str(r.get("test_name")),
                        grr_pct_6sigma=float(r.get("grr_pct_6sigma") or 0.0),
                        grr_pct_5p15sigma=float(r.get("grr_pct_5p15sigma") or 0.0),
                        classification_band=str(r.get("classification_band")),
                        likely_dimension_of_variation=str(r.get("likely_dimension_of_variation")),
                    )
                )

        # ---- evidence-level deterministic stats ----
        setup_effects: Dict[str, Any] = {}
        temperature_effects: Dict[str, Any] = {}
        repeatability: Dict[str, Any] = {}
        reproducibility: Dict[str, Any] = {}

        evidence_df = None
        if state.case.evidence_path and Path(state.case.evidence_path).exists():
            try:
                evidence_df = pd.read_parquet(state.case.evidence_path)
            except Exception as e:
                missing_findings.append(f"Failed to read evidence parquet: {e}")

        if evidence_df is not None and not evidence_df.empty:
            grouped = evidence_df.groupby("test_number")
            # per-test std across testers / load boards / sites / temps / repeats
            per_test_rows = []
            for tn, g in grouped:
                per_test_rows.append(
                    dict(
                        test_number=str(tn),
                        total_std=_safe_std(g["measured_value"]),
                        tester_std=float(g.groupby("tester_id")["measured_value"].mean().std(ddof=1) or 0.0),
                        lb_std=float(g.groupby("load_board_id")["measured_value"].mean().std(ddof=1) or 0.0),
                        site_std=float(g.groupby("site_id")["measured_value"].mean().std(ddof=1) or 0.0),
                        temp_std=float(g.groupby("temp_corner")["measured_value"].mean().std(ddof=1) or 0.0),
                        repeat_std=float(g.groupby(["device_id", "tester_id", "site_id"])["measured_value"].std(ddof=1).mean() or 0.0),
                    )
                )
            per_test_df = pd.DataFrame(per_test_rows)

            def _dominant(dim_std_cols: List[str]) -> Dict[str, int]:
                if per_test_df.empty:
                    return {}
                idx = per_test_df[dim_std_cols].idxmax(axis=1)
                return idx.value_counts().to_dict()

            setup_effects["per_test"] = per_test_df.head(15).to_dict(orient="records")
            setup_effects["dominant_dim_counts"] = _dominant(
                ["tester_std", "lb_std", "site_std", "temp_std", "repeat_std"]
            )

            # temperature corners present
            temperature_effects["corners_present"] = sorted(evidence_df["temp_corner"].unique().tolist())
            temperature_effects["n_rows"] = int(len(evidence_df))

            # repeatability vs reproducibility macro ratio
            total_std = _safe_std(evidence_df["measured_value"])
            rep_std = float(
                evidence_df.groupby(["device_id", "tester_id", "site_id"])["measured_value"].std(ddof=1).mean() or 0.0
            )
            repro_std = max(0.0, (total_std**2 - rep_std**2) ** 0.5) if total_std > rep_std else 0.0
            repeatability["mean_within_device_std"] = rep_std
            reproducibility["between_setup_std"] = repro_std
            reproducibility["total_std"] = total_std

        # confidence: more flagged tests + evidence present => higher confidence that findings are grounded
        conf = 0.3
        if must_fix_n or explanation_n:
            conf += 0.3
        if evidence_df is not None and not evidence_df.empty:
            conf += 0.4
        conf = min(conf, 0.95)

        findings.append(
            dict(
                classification_counts=dict(
                    healthy=healthy_n, explanation=explanation_n, must_fix=must_fix_n
                ),
                top_offenders=flagged_analysis,
                setup_effects=setup_effects,
                temperature_effects=temperature_effects,
                repeatability_findings=repeatability,
                reproducibility_findings=reproducibility,
            )
        )

        state.evidence_finding = AgentFinding(
            agent_name=self.name,
            summary=(
                f"Deterministic evidence analysis: {must_fix_n} must-fix, {explanation_n} explanation, "
                f"{healthy_n} healthy tests"
                + (f"; evidence rows {len(evidence_df)}" if evidence_df is not None else "; no evidence parquet")
            ),
            items=findings,
            confidence=conf,
            errors=missing_findings,
        )
        return state
