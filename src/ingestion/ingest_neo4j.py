"""Ingest synthetic corpus into Neo4j."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from ..services.neo4j_client import Neo4jService
from ..utils import config as cfg
from ..utils.logger import get_logger

log = get_logger(__name__)


def _safe_rows(df: pd.DataFrame) -> list[dict]:
    return [
        {k: (None if pd.isna(v) else v) for k, v in row.items()}
        for row in df.to_dict(orient="records")
    ]


def _build_setup_row_from_evidence_file(path: Path) -> dict | None:
    df = pd.read_parquet(
        path,
        columns=["report_id", "tester_id", "load_board_id", "site_id"],
    )
    if df.empty:
        return None
    report_ids = df["report_id"].dropna().astype(str).unique().tolist()
    if not report_ids:
        return None
    return {
        "report_id": report_ids[0],
        "tester_ids": sorted(df["tester_id"].dropna().astype(str).unique().tolist()),
        "load_board_ids": sorted(df["load_board_id"].dropna().astype(str).unique().tolist()),
        "site_ids": sorted(df["site_id"].dropna().astype(str).unique().tolist()),
    }


def ingest_all_neo4j() -> dict:
    svc = Neo4jService()
    try:
        svc.apply_constraints()

        # catalog
        catalog_path = cfg.CATALOG_DIR / "test_catalog.parquet"
        if catalog_path.exists():
            cat = pd.read_parquet(catalog_path)
            n = svc.ingest_catalog(_safe_rows(cat))
            log.info("Neo4j: ingested %d catalog rows", n)

        # headers
        headers_path = cfg.HIST_HEADERS_DIR / "report_headers.parquet"
        if headers_path.exists():
            h = pd.read_parquet(headers_path)
            n = svc.ingest_reports(_safe_rows(h))
            log.info("Neo4j: ingested %d report headers", n)

        # report-level tester / load-board / site signatures from retained evidence
        setup_rows: list[dict] = []
        for evidence_dir in sorted(cfg.HIST_EVIDENCE_DIR.glob("report_id=*")):
            measurements_path = evidence_dir / "measurements.parquet"
            if not measurements_path.exists():
                continue
            row = _build_setup_row_from_evidence_file(measurements_path)
            if row is not None:
                setup_rows.append(row)
        if setup_rows:
            n = svc.ingest_report_setups(setup_rows)
            log.info("Neo4j: ingested %d report setup signatures", n)

        # summary rows
        total_summary = 0
        for pq in sorted(cfg.HIST_SUMMARY_DIR.glob("report_summary_*.parquet")):
            df = pd.read_parquet(pq)
            total_summary += svc.ingest_summary_rows(_safe_rows(df))
            log.info("Neo4j: %s -> cumulative summary rows %d", pq.name, total_summary)

        # rca comments
        rca_path = cfg.HIST_RCA_DIR / "rca_comments.parquet"
        if rca_path.exists():
            rdf = pd.read_parquet(rca_path)
            svc.clear_rca_comments()
            n = svc.ingest_rca_comments(_safe_rows(rdf))
            log.info("Neo4j: ingested %d RCA comments", n)

        counts = svc.count_labels()
        log.info("Neo4j label counts: %s", counts)
        return {"summary_rows": total_summary, "label_counts": counts}
    finally:
        svc.close()


if __name__ == "__main__":  # pragma: no cover
    ingest_all_neo4j()
