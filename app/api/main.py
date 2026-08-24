"""FastAPI app for AARCAR upload-to-report UI."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from src.utils import config as cfg
from src.utils.logger import get_logger
from src.workflows.aarcar_workflow import AARCARWorkflow, load_uploaded_case

log = get_logger(__name__)
cfg.ensure_dirs()

# repo_root/app/templates (not app/api/templates)
APP_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = APP_ROOT / "templates"
STATIC_DIR = APP_ROOT / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="AARCAR", version="1.0")
templates = Jinja2Templates(directory=str(TEMPLATE_DIR))

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.mount("/cases", StaticFiles(directory=str(cfg.OUTPUT_CASES_DIR)), name="cases")

_workflow: Optional[AARCARWorkflow] = None


def _get_workflow() -> AARCARWorkflow:
    global _workflow
    if _workflow is None:
        _workflow = AARCARWorkflow()
    return _workflow


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse("upload.html", {"request": request})


@app.post("/api/v1/cases")
async def create_case(
    request: Request,
    summary: UploadFile = File(...),
    evidence: Optional[UploadFile] = File(None),
    product_family: Optional[str] = Form(None),
    notes: Optional[str] = Form(""),
):
    case_id = f"CASE-{uuid.uuid4().hex[:10]}"

    summary_ext = Path(summary.filename or "summary.csv").suffix.lower() or ".csv"
    summary_path = cfg.UPLOADS_SUMMARIES_DIR / f"{case_id}_summary{summary_ext}"
    with summary_path.open("wb") as f:
        shutil.copyfileobj(summary.file, f)

    evidence_path = None
    if evidence and evidence.filename:
        evidence_path = cfg.UPLOADS_EVIDENCE_DIR / f"{case_id}_evidence.parquet"
        with evidence_path.open("wb") as f:
            shutil.copyfileobj(evidence.file, f)

    state = load_uploaded_case(
        summary_path=str(summary_path),
        evidence_path=str(evidence_path) if evidence_path else None,
        product_family=product_family,
        case_id=case_id,
        notes=notes or "",
    )
    wf = _get_workflow()
    final = wf.run(state)
    return RedirectResponse(url=f"/api/v1/cases/{case_id}/report", status_code=303)


@app.get("/api/v1/cases/{case_id}/report", response_class=HTMLResponse)
def get_report(case_id: str):
    path = cfg.OUTPUT_CASES_DIR / case_id / "report.html"
    if not path.exists():
        raise HTTPException(404, "report not found")
    return FileResponse(path, media_type="text/html")


@app.get("/api/v1/cases/{case_id}/json")
def get_report_json(case_id: str):
    path = cfg.OUTPUT_CASES_DIR / case_id / "report.json"
    if not path.exists():
        raise HTTPException(404, "json not found")
    return FileResponse(path, media_type="application/json")


@app.get("/api/v1/cases/{case_id}")
def get_case_meta(case_id: str):
    path = cfg.OUTPUT_CASES_DIR / case_id
    if not path.exists():
        raise HTTPException(404, "case not found")
    files = [p.name for p in path.glob("**/*") if p.is_file()]
    return JSONResponse({"case_id": case_id, "files": files})


@app.post("/api/v1/ingest/historical")
def ingest_historical():
    """Trigger Neo4j + Chroma ingestion from the already-generated synthetic corpus."""
    from src.ingestion.ingest_chroma import ingest_all_chroma
    from src.ingestion.ingest_neo4j import ingest_all_neo4j

    neo = ingest_all_neo4j()
    chroma = ingest_all_chroma()
    return {"neo4j": neo, "chroma": chroma}
