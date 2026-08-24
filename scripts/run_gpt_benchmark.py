#!/usr/bin/env python3
"""
GPT synthesis benchmark for AARCAR.

Generates N demo cases with known ground-truth dimension labels, runs each
through the full OpenAI-backed synthesis path, records tokens, latency, and
top-1 dimension accuracy, then writes evidence/gpt_synthesis_benchmark.json.

Usage:
    python scripts/run_gpt_benchmark.py          # 20 cases (default)
    python scripts/run_gpt_benchmark.py --cases 10
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from statistics import mean, quantiles

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.utils.logger import get_logger
from src.services.llm_client import LLMService

log = get_logger("gpt_benchmark")


def main(n_cases: int = 20) -> None:
    # ── guard: require real API key ──────────────────────────────────────────
    llm = LLMService()
    if not llm.available:
        print(
            "ERROR: OpenAI client unavailable.\n"
            "Add your OPENAI_API_KEY to .env and re-run.",
            file=sys.stderr,
        )
        sys.exit(1)

    print(f"OpenAI client ready (model={llm.model}). Running {n_cases} cases …")

    from src.data_generation.generator import generate_uploaded_case
    from src.workflows.aarcar_workflow import AARCARWorkflow, load_uploaded_case
    from src.services.neo4j_client import Neo4jService
    from src.services.chroma_client import ChromaService

    neo4j = Neo4jService()
    chroma = ChromaService()
    wf = AARCARWorkflow(
        graph_agent=None,  # uses defaults
        semantic_agent=None,
        evidence_agent=None,
        rca_agent=None,
        reporting_agent=None,
    )

    # inject live LLM into the RCA agent
    wf.rca_agent.llm = llm

    results = []
    latencies: list[float] = []
    tokens: list[int] = []
    correct = 0

    dimensions = ["tester", "load_board", "site", "temperature", "repeatability"]

    for i in range(n_cases):
        dim = dimensions[i % len(dimensions)]
        info = generate_uploaded_case(include_evidence=True, n_tests=5)
        state = load_uploaded_case(
            summary_path=info["summary_path"],
            evidence_path=info.get("evidence_path"),
            product_family=info.get("product_family"),
            case_id=info["case_id"],
        )

        t0 = time.perf_counter()
        final = wf.run(state)
        elapsed = time.perf_counter() - t0

        rca = final.final_rca
        tok = rca.tokens_used if rca and rca.tokens_used else 0
        top_dim = (
            rca.ranked_hypotheses[0].dimension_of_variation
            if rca and rca.ranked_hypotheses
            else None
        )
        used_fallback = tok == 0
        is_correct = top_dim == dim if top_dim else None

        latencies.append(elapsed)
        tokens.append(tok)
        if is_correct:
            correct += 1

        results.append({
            "case_id": info["case_id"],
            "ground_truth_dim": dim,
            "predicted_dim": top_dim,
            "correct": is_correct,
            "tokens_used": tok,
            "elapsed_seconds": round(elapsed, 3),
            "fallback": used_fallback,
        })
        print(
            f"  [{i+1:02d}/{n_cases}] {info['case_id']}  dim={top_dim}  "
            f"tokens={tok}  {elapsed:.2f}s  {'✓' if is_correct else '✗'}"
        )

    answerable = [r for r in results if r["correct"] is not None]
    top1_acc = correct / len(answerable) if answerable else None
    fallback_rate = sum(1 for r in results if r["fallback"]) / len(results)
    gpt_ran = [r for r in results if not r["fallback"]]
    p95_lat = quantiles(latencies, n=20)[18] if len(latencies) >= 20 else max(latencies)

    summary = {
        "schema_version": "1.0",
        "benchmark": "gpt_synthesis",
        "model": llm.model,
        "cases_run": n_cases,
        "gpt_path_cases": len(gpt_ran),
        "fallback_cases": len(results) - len(gpt_ran),
        "fallback_rate": round(fallback_rate, 4),
        "top1_accuracy": round(top1_acc, 4) if top1_acc is not None else None,
        "correct_count": correct,
        "answerable_count": len(answerable),
        "tokens_total": sum(tokens),
        "tokens_mean": round(mean(tokens), 1) if tokens else 0,
        "latency_mean_seconds": round(mean(latencies), 3),
        "latency_p95_seconds": round(p95_lat, 3),
        "estimated_cost_usd": round(sum(tokens) / 1_000_000 * 0.60, 6),  # gpt-4o-mini ~$0.60/1M tokens
        "cases": results,
    }

    out = ROOT / "evidence" / "gpt_synthesis_benchmark.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(summary, indent=2, default=str))
    print(f"\nBenchmark complete → {out}")
    print(f"  Top-1 accuracy : {top1_acc:.1%}" if top1_acc is not None else "  Top-1 accuracy : N/A")
    print(f"  Mean latency   : {mean(latencies):.2f}s")
    print(f"  Total tokens   : {sum(tokens):,}")
    print(f"  Est. cost      : ${summary['estimated_cost_usd']:.4f}")
    neo4j.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=int, default=20)
    args = parser.parse_args()
    main(args.cases)
