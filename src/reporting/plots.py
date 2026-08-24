"""Plot generation for an uploaded case."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

import pandas as pd

from ..utils.logger import get_logger

log = get_logger(__name__)


def _safe_matplotlib():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # noqa

    return plt


def generate_plots(
    case_id: str,
    summary_df: pd.DataFrame,
    evidence_df: Optional[pd.DataFrame],
    output_dir: Path,
) -> List[str]:
    plt = _safe_matplotlib()
    output_dir.mkdir(parents=True, exist_ok=True)
    paths: List[str] = []

    # 1. GRR distribution histogram
    if "grr_pct_6sigma" in summary_df.columns:
        fig, ax = plt.subplots(figsize=(8, 4))
        data = summary_df["grr_pct_6sigma"].dropna()
        ax.hist(data, bins=40, color="#667eea", edgecolor="white")
        ax.axvline(10, color="#38ef7d", linestyle="--", label="10% threshold")
        ax.axvline(30, color="#e63946", linestyle="--", label="30% threshold")
        ax.set_xlabel("GRR% (6 sigma)")
        ax.set_ylabel("Test count")
        ax.set_title(f"{case_id} - GRR distribution")
        ax.legend()
        p = output_dir / "grr_distribution.png"
        fig.savefig(p, dpi=110, bbox_inches="tight")
        plt.close(fig)
        paths.append(str(p))

    # 2. Top must-fix bar chart
    if "classification_band" in summary_df.columns:
        must = summary_df[summary_df["classification_band"] == "must_fix"].sort_values(
            "grr_pct_6sigma", ascending=False
        ).head(20)
        if not must.empty:
            fig, ax = plt.subplots(figsize=(10, 5))
            ax.barh(must["test_name"].astype(str), must["grr_pct_6sigma"], color="#e63946")
            ax.invert_yaxis()
            ax.set_xlabel("GRR% (6 sigma)")
            ax.set_title("Top 20 must-fix tests (GRR > 30%)")
            p = output_dir / "top_must_fix.png"
            fig.savefig(p, dpi=110, bbox_inches="tight")
            plt.close(fig)
            paths.append(str(p))

    # 3. Dominant dimension-of-variation bar chart
    if "likely_dimension_of_variation" in summary_df.columns:
        counts = (
            summary_df[summary_df["classification_band"].isin(["explanation", "must_fix"])]
            .groupby("likely_dimension_of_variation")
            .size()
            .sort_values(ascending=False)
        )
        if not counts.empty:
            fig, ax = plt.subplots(figsize=(8, 4))
            ax.bar(counts.index.astype(str), counts.values, color="#764ba2")
            ax.set_ylabel("# flagged tests")
            ax.set_title("Flagged tests by dominant dimension of variation")
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
            p = output_dir / "dimensions.png"
            fig.savefig(p, dpi=110, bbox_inches="tight")
            plt.close(fig)
            paths.append(str(p))

    # 4. Evidence-based site/tester boxplot (if evidence exists)
    if evidence_df is not None and not evidence_df.empty and "measured_value" in evidence_df.columns:
        try:
            fig, axes = plt.subplots(1, 2, figsize=(12, 4))
            # per tester
            testers = sorted(evidence_df["tester_id"].unique())
            axes[0].boxplot(
                [evidence_df[evidence_df["tester_id"] == t]["measured_value"].dropna() for t in testers],
                tick_labels=testers,
            )
            axes[0].set_title("Measured value by tester")
            # per site
            sites = sorted(evidence_df["site_id"].unique())
            axes[1].boxplot(
                [evidence_df[evidence_df["site_id"] == s]["measured_value"].dropna() for s in sites],
                tick_labels=sites,
            )
            axes[1].set_title("Measured value by site")
            plt.setp(axes[1].get_xticklabels(), rotation=45)
            p = output_dir / "evidence_boxplots.png"
            fig.savefig(p, dpi=110, bbox_inches="tight")
            plt.close(fig)
            paths.append(str(p))
        except Exception as e:
            log.warning("Boxplot generation failed: %s", e)

    log.info("Generated %d plots for %s", len(paths), case_id)
    return paths
