"""
Reporting Agent.

Deterministic: generates plots, HTML, JSON using the CaseState built by prior agents.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import pandas as pd

from ..reporting.html_report import render_html_report, render_json_report
from ..reporting.plots import generate_plots
from ..schemas.case import CaseState
from ..utils import config as cfg
from .base_agent import BaseAgent


class ReportingAgent(BaseAgent):
    name = "ReportingAgent"

    def __init__(self, output_dir: Optional[Path] = None):
        super().__init__()
        self.output_dir = output_dir or cfg.OUTPUT_CASES_DIR

    def run(self, state: CaseState) -> CaseState:
        case_dir = self.output_dir / state.case.case_id
        case_dir.mkdir(parents=True, exist_ok=True)
        plots_dir = case_dir / "plots"

        summary_df = pd.DataFrame(state.summary_rows)
        evidence_df = None
        if state.case.evidence_path and Path(state.case.evidence_path).exists():
            try:
                evidence_df = pd.read_parquet(state.case.evidence_path)
            except Exception as e:
                self.log.warning("Evidence load failed: %s", e)

        state.plot_paths = generate_plots(state.case.case_id, summary_df, evidence_df, plots_dir)

        html_path = case_dir / "report.html"
        json_path = case_dir / "report.json"
        render_html_report(state, html_path)
        render_json_report(state, json_path)
        state.html_report_path = str(html_path)
        state.json_report_path = str(json_path)
        state.finished_at = datetime.now(timezone.utc)
        return state
