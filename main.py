#!/usr/bin/env python3
"""
AARCAR production CLI.

Commands:
  python main.py generate-corpus [--reports N] [--tests N]
  python main.py ingest-neo4j
  python main.py ingest-chroma
  python main.py run --summary PATH [--evidence PATH] [--product FAMILY]
  python main.py demo-case
  python main.py smoke
    python main.py benchmark-correctness
  python main.py serve [--host 0.0.0.0] [--port 8000]
  python main.py counts            # print corpus + Neo4j + Chroma counts
"""

from __future__ import annotations

import argparse
import json
import sys

from src.utils import config as cfg
from src.utils.logger import get_logger

log = get_logger(__name__)


def cmd_generate_corpus(args):
    from src.data_generation.generator import generate_historical_corpus, generate_test_catalog

    if not args.skip_catalog:
        generate_test_catalog(n_tests=args.tests, seed=args.seed)
    generate_historical_corpus(
        n_reports=args.reports,
        seed=args.seed,
        evidence_retain_pct=args.evidence_pct,
        rows_per_report=(args.rows_min, args.rows_max),
        max_evidence_tests_per_report=args.evidence_tests,
    )
    print("Corpus generation complete. See data/synthetic/")


def cmd_ingest_neo4j(args):
    from src.ingestion.ingest_neo4j import ingest_all_neo4j

    print(json.dumps(ingest_all_neo4j(), indent=2, default=str))


def cmd_ingest_chroma(args):
    from src.ingestion.ingest_chroma import ingest_all_chroma

    print(json.dumps(ingest_all_chroma(), indent=2, default=str))


def cmd_run(args):
    from src.workflows.aarcar_workflow import AARCARWorkflow, load_uploaded_case

    state = load_uploaded_case(
        summary_path=args.summary,
        evidence_path=args.evidence,
        product_family=args.product,
        case_id=args.case_id,
    )
    wf = AARCARWorkflow()
    final = wf.run(state)
    print(json.dumps({
        "case_id": final.case.case_id,
        "html_report": final.html_report_path,
        "json_report": final.json_report_path,
        "must_fix": len(final.final_rca.must_fix_tests) if final.final_rca else 0,
        "explanation": len(final.final_rca.explanation_tests) if final.final_rca else 0,
        "graph_matches": len(final.graph_finding.items) if final.graph_finding else 0,
        "semantic_matches": len(final.semantic_finding.items) if final.semantic_finding else 0,
        "errors": final.errors,
    }, indent=2, default=str))


def cmd_demo_case(args):
    from src.data_generation.generator import generate_uploaded_case
    from src.workflows.aarcar_workflow import AARCARWorkflow, load_uploaded_case

    info = generate_uploaded_case(include_evidence=not args.no_evidence, n_tests=args.tests)
    state = load_uploaded_case(
        summary_path=info["summary_path"],
        evidence_path=info["evidence_path"],
        product_family=info["product_family"],
        case_id=info["case_id"],
    )
    final = AARCARWorkflow().run(state)
    print(json.dumps({
        "case_id": final.case.case_id,
        "html_report": final.html_report_path,
        "graph_matches": len(final.graph_finding.items) if final.graph_finding else 0,
        "semantic_matches": len(final.semantic_finding.items) if final.semantic_finding else 0,
        "must_fix": len(final.final_rca.must_fix_tests) if final.final_rca else 0,
    }, indent=2, default=str))


def cmd_smoke(args):
    from src.evaluation.evaluate import run_smoke_evaluation

    print(json.dumps(run_smoke_evaluation(include_evidence=not args.no_evidence), indent=2, default=str))


def cmd_benchmark_correctness(args):
    from src.evaluation.evaluate import run_correctness_benchmark

    print(
        json.dumps(
            run_correctness_benchmark(
                cases_per_dimension=args.cases_per_dimension,
                n_tests=args.tests,
                evidence_tests=args.evidence_tests,
                evidence_devices=args.evidence_devices,
            ),
            indent=2,
            default=str,
        )
    )


def cmd_counts(args):
    from src.evaluation.counts import print_corpus_counts, print_db_counts
    print_corpus_counts()
    print_db_counts()


def cmd_serve(args):
    import uvicorn
    uvicorn.run("app.api.main:app", host=args.host, port=args.port, reload=args.reload)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="aarcar", description="AARCAR CLI")
    sub = p.add_subparsers(dest="command", required=True)

    g = sub.add_parser("generate-corpus")
    g.add_argument("--reports", type=int, default=cfg.CORPUS_REPORTS)
    g.add_argument("--tests", type=int, default=cfg.CORPUS_UNIQUE_TESTS)
    g.add_argument("--seed", type=int, default=cfg.CORPUS_SEED)
    g.add_argument("--skip-catalog", action="store_true")
    g.add_argument("--evidence-pct", type=float, default=cfg.CORPUS_EVIDENCE_RETAIN_PCT)
    g.add_argument("--rows-min", type=int, default=3000)
    g.add_argument("--rows-max", type=int, default=5000)
    g.add_argument("--evidence-tests", type=int, default=40)
    g.set_defaults(func=cmd_generate_corpus)

    sub.add_parser("ingest-neo4j").set_defaults(func=cmd_ingest_neo4j)
    sub.add_parser("ingest-chroma").set_defaults(func=cmd_ingest_chroma)

    r = sub.add_parser("run")
    r.add_argument("--summary", required=True)
    r.add_argument("--evidence", default=None)
    r.add_argument("--product", default=None)
    r.add_argument("--case-id", default=None)
    r.set_defaults(func=cmd_run)

    d = sub.add_parser("demo-case")
    d.add_argument("--tests", type=int, default=1500)
    d.add_argument("--no-evidence", action="store_true")
    d.set_defaults(func=cmd_demo_case)

    s = sub.add_parser("smoke")
    s.add_argument("--no-evidence", action="store_true")
    s.set_defaults(func=cmd_smoke)

    bc = sub.add_parser("benchmark-correctness")
    bc.add_argument("--cases-per-dimension", type=int, default=5)
    bc.add_argument("--tests", type=int, default=180)
    bc.add_argument("--evidence-tests", type=int, default=12)
    bc.add_argument("--evidence-devices", type=int, default=24)
    bc.set_defaults(func=cmd_benchmark_correctness)

    sub.add_parser("counts").set_defaults(func=cmd_counts)

    srv = sub.add_parser("serve")
    srv.add_argument("--host", default="0.0.0.0")
    srv.add_argument("--port", type=int, default=8000)
    srv.add_argument("--reload", action="store_true")
    srv.set_defaults(func=cmd_serve)

    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    args.func(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())