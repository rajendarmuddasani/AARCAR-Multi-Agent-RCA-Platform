"""HTML + JSON report rendering for a completed case."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List

from jinja2 import Environment, FileSystemLoader, select_autoescape

from ..schemas.case import CaseState
from ..utils.logger import get_logger

log = get_logger(__name__)

_TEMPLATE_DIR = Path(__file__).resolve().parents[2] / "app" / "templates"


def _env() -> Environment:
    return Environment(
        loader=FileSystemLoader(str(_TEMPLATE_DIR)),
        autoescape=select_autoescape(["html", "xml"]),
    )


def render_html_report(state: CaseState, out_path: Path) -> Path:
    env = _env()
    tpl = env.get_template("report.html")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # make plot paths relative to the HTML file
    rel_plots: List[str] = []
    for p in state.plot_paths:
        try:
            rel_plots.append(str(Path(p).resolve().relative_to(out_path.parent.resolve())))
        except Exception:
            rel_plots.append(str(Path(p).resolve()))

    html = tpl.render(
        state=state,
        plots=rel_plots,
        case=state.case,
        rca=state.final_rca,
    )
    out_path.write_text(html, encoding="utf-8")
    log.info("Wrote HTML report: %s", out_path)
    return out_path


def render_json_report(state: CaseState, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = state.model_dump(mode="json")
    out_path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    log.info("Wrote JSON report: %s", out_path)
    return out_path
