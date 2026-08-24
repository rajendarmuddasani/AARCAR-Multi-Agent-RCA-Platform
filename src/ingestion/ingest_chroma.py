"""Ingest synthetic corpus into ChromaDB."""

from __future__ import annotations

import json

from ..services.chroma_client import ChromaService
from ..utils import config as cfg
from ..utils.logger import get_logger

log = get_logger(__name__)


def ingest_all_chroma() -> dict:
    svc = ChromaService()
    docs_path = cfg.CHROMA_DOCS_DIR / "chroma_docs.jsonl"
    if not docs_path.exists():
        log.warning("No chroma docs file at %s", docs_path)
        return {"ingested": 0, "count": svc.count()}
    docs = []
    with open(docs_path, "r", encoding="utf-8") as f:
        for line in f:
            docs.append(json.loads(line))
    n = svc.upsert_docs(docs)
    total = svc.count()
    log.info("Chroma: ingested %d docs, collection now %d", n, total)
    return {"ingested": n, "count": total}


if __name__ == "__main__":  # pragma: no cover
    ingest_all_chroma()
