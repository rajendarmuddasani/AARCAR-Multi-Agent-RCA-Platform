"""Print exact corpus + DB counts for audit/validation."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from ..utils import config as cfg


def print_corpus_counts() -> dict:
    out: dict = {"artifact_exists": {}}

    catalog_path = cfg.CATALOG_DIR / "test_catalog.parquet"
    headers_path = cfg.HIST_HEADERS_DIR / "report_headers.parquet"
    rca_path = cfg.HIST_RCA_DIR / "rca_comments.parquet"
    chroma_docs_path = cfg.CHROMA_DOCS_DIR / "chroma_docs.jsonl"

    out["artifact_exists"]["catalog"] = catalog_path.exists()
    out["artifact_exists"]["headers"] = headers_path.exists()
    out["artifact_exists"]["rca"] = rca_path.exists()
    out["artifact_exists"]["chroma_docs"] = chroma_docs_path.exists()

    out["catalog_tests"] = int(len(pd.read_parquet(catalog_path))) if catalog_path.exists() else 0
    out["report_headers"] = int(len(pd.read_parquet(headers_path))) if headers_path.exists() else 0

    summary_files = sorted(cfg.HIST_SUMMARY_DIR.glob("report_summary_*.parquet"))
    out["summary_partitions"] = len(summary_files)
    total_summary_rows = 0
    for f in summary_files:
        total_summary_rows += int(pd.read_parquet(f, columns=["report_id"]).shape[0])
    out["summary_rows_total"] = total_summary_rows

    evidence_dirs = list(cfg.HIST_EVIDENCE_DIR.glob("report_id=*"))
    out["evidence_partitions"] = len(evidence_dirs)
    total_evidence_rows = 0
    for d in evidence_dirs:
        p = d / "measurements.parquet"
        if p.exists():
            total_evidence_rows += int(pd.read_parquet(p, columns=["report_id"]).shape[0])
    out["evidence_rows_total"] = total_evidence_rows

    out["rca_comments"] = int(len(pd.read_parquet(rca_path))) if rca_path.exists() else 0
    out["chroma_source_docs"] = (
        sum(1 for _ in open(chroma_docs_path, "r", encoding="utf-8")) if chroma_docs_path.exists() else 0
    )

    print("=== CORPUS COUNTS ===")
    print(json.dumps(out, indent=2, default=str))
    return out


def print_db_counts() -> dict:
    out: dict = {}
    # Neo4j
    try:
        from ..services.neo4j_client import Neo4jService

        svc = Neo4jService()
        out["neo4j"] = svc.count_labels()
        svc.close()
    except Exception as e:
        out["neo4j"] = {"error": str(e)}

    # Chroma
    try:
        from ..services.chroma_client import ChromaService

        svc = ChromaService()
        out["chroma_collection_count"] = svc.count()
    except Exception as e:
        out["chroma"] = {"error": str(e)}

    print("=== DB COUNTS ===")
    print(json.dumps(out, indent=2, default=str))
    return out


if __name__ == "__main__":  # pragma: no cover
    print_corpus_counts()
    print_db_counts()
