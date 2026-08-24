"""Config + path helpers shared across the project."""

from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv  # type: ignore

    load_dotenv()
except Exception:  # pragma: no cover
    pass


REPO_ROOT = Path(__file__).resolve().parents[2]

DATA_ROOT = Path(os.getenv("AARCAR_DATA_ROOT", REPO_ROOT / "data"))
SYNTH_ROOT = DATA_ROOT / "synthetic"
CATALOG_DIR = SYNTH_ROOT / "catalog"
HIST_ROOT = SYNTH_ROOT / "historical"
HIST_HEADERS_DIR = HIST_ROOT / "report_headers"
HIST_SUMMARY_DIR = HIST_ROOT / "report_summary"
HIST_EVIDENCE_DIR = HIST_ROOT / "measurement_evidence"
HIST_RCA_DIR = HIST_ROOT / "rca_comments"
HIST_PLOTS_DIR = HIST_ROOT / "plots"
CHROMA_DOCS_DIR = SYNTH_ROOT / "chroma_docs"

UPLOADS_ROOT = DATA_ROOT / "uploads"
UPLOADS_SUMMARIES_DIR = UPLOADS_ROOT / "summaries"
UPLOADS_EVIDENCE_DIR = UPLOADS_ROOT / "measurement_evidence"
UPLOADS_PLOTS_DIR = UPLOADS_ROOT / "plots"

OUTPUT_ROOT = REPO_ROOT / "output"
OUTPUT_CASES_DIR = OUTPUT_ROOT / "cases"


def ensure_dirs() -> None:
    for p in [
        CATALOG_DIR,
        HIST_HEADERS_DIR,
        HIST_SUMMARY_DIR,
        HIST_EVIDENCE_DIR,
        HIST_RCA_DIR,
        HIST_PLOTS_DIR,
        CHROMA_DOCS_DIR,
        UPLOADS_SUMMARIES_DIR,
        UPLOADS_EVIDENCE_DIR,
        UPLOADS_PLOTS_DIR,
        OUTPUT_CASES_DIR,
    ]:
        p.mkdir(parents=True, exist_ok=True)


# ---------- env ----------

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "aarcar_dev_password")

CHROMADB_PATH = os.getenv("CHROMADB_PATH", str(DATA_ROOT / "chromadb"))
CHROMA_COLLECTION = os.getenv("CHROMA_COLLECTION", "aarcar_rca")

# LLM provider: "openai" or "ollama"
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "openai").lower()
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")

# corpus generation defaults
CORPUS_REPORTS = int(os.getenv("CORPUS_REPORTS", "2000"))
CORPUS_UNIQUE_TESTS = int(os.getenv("CORPUS_UNIQUE_TESTS", "10000"))
CORPUS_EVIDENCE_RETAIN_PCT = float(os.getenv("CORPUS_EVIDENCE_RETAIN_PCT", "0.25"))
CORPUS_SEED = int(os.getenv("CORPUS_SEED", "42"))
