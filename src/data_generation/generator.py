"""
Vectorized synthetic AARCAR corpus generator.

Produces the full scale specified in
docs/AARCAR_PRODUCTION_SOURCE_OF_TRUTH_SPEC.md:
  - 2000 historical GRR reports (default)
  - 10000 unique tests
  - 3000 to 5000 summary rows per report
  - measurement evidence retained for ~25% of reports
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional, Tuple

import numpy as np
import pandas as pd

from ..schemas.core import ClassificationBand, StudyType, TemperatureCorner
from ..utils import config as cfg
from ..utils.logger import get_logger

log = get_logger(__name__)


PRODUCT_FAMILIES = [
    "AtomCore-A1",
    "AtomCore-B2",
    "XeonLite-C3",
    "MobileSoC-D4",
    "IoTChip-E5",
]

TEST_GROUPS = [
    "DC_Parametric",
    "AC_Timing",
    "Functional",
    "Power",
    "Leakage",
    "RF_Cal",
    "PLL_Lock",
    "SerDes_BER",
    "Analog_Bias",
    "Memory_BIST",
]

UNITS = ["mA", "mV", "uA", "ns", "ps", "dB", "MHz", "count"]

DIMENSIONS = np.array(
    ["tester", "load_board", "site", "temperature", "repeatability", "limits", "mixed"]
)
DIM_PROBS = np.array([0.18, 0.18, 0.18, 0.14, 0.16, 0.08, 0.08])

KNOWN_ROOT_CAUSE_TEMPLATES = {
    "tester": "Tester-to-tester bias on {tester_a} vs {tester_b} produced systematic offset; calibration drift on shared reference.",
    "load_board": "Load board {lb_a} shows elevated contact resistance vs {lb_b}, driving reproducibility gap.",
    "site": "Site {site} imbalance (DIB routing length) inflates spread vs other sites.",
    "temperature": "Temperature-dependent leakage at {corner} corner widens distribution beyond repeatability.",
    "repeatability": "Run-to-run repeatability dominates; likely noise on DUT supply or insufficient settling.",
    "limits": "Limits (LSL/USL) are set too tight relative to natural process sigma; not a true GRR defect.",
    "mixed": "Compounded tester+load board interaction, with secondary temperature component.",
}

CORRECTIVE_ACTIONS = {
    "tester": [
        "Re-run cross-tester correlation and apply per-tester offset",
        "Schedule tester reference calibration and verify on golden unit",
    ],
    "load_board": [
        "Inspect and re-seat pogo pins on affected load board",
        "Swap load board and rerun GRR study",
    ],
    "site": [
        "Verify DIB routing and site impedance matching",
        "Rebalance site loading; re-run site-to-site",
    ],
    "temperature": [
        "Increase soak time at problematic corner",
        "Add temperature-specific compensation in test program",
    ],
    "repeatability": [
        "Increase averaging / settling on the measurement",
        "Check for supply noise; add decoupling / guarding",
    ],
    "limits": [
        "Statistically re-derive limits from Cpk study",
        "Review spec margins with design owner",
    ],
    "mixed": [
        "Decompose by setup; address top contributor first",
        "Run orthogonal study to isolate dominant factor",
    ],
}


def _dimension_probabilities(dominant_dimension: Optional[str] = None) -> np.ndarray:
    if dominant_dimension is None:
        return DIM_PROBS
    if dominant_dimension not in DIMENSIONS:
        raise ValueError(f"Unsupported dominant_dimension: {dominant_dimension}")

    dominant_idx = int(np.where(DIMENSIONS == dominant_dimension)[0][0])
    probs = DIM_PROBS.astype(float).copy()
    probs[dominant_idx] = 0.0
    probs = probs / probs.sum()
    probs *= 0.30
    probs[dominant_idx] = 0.70
    return probs


def _rng(seed: Optional[int] = None) -> np.random.Generator:
    return np.random.default_rng(seed if seed is not None else cfg.CORPUS_SEED)


def generate_test_catalog(
    n_tests: Optional[int] = None, seed: Optional[int] = None
) -> pd.DataFrame:
    n_tests = n_tests or cfg.CORPUS_UNIQUE_TESTS
    rng = _rng(seed)
    cfg.ensure_dirs()

    idx = np.arange(n_tests)
    centers = rng.uniform(-10, 100, n_tests)
    spans = rng.uniform(0.5, 20.0, n_tests)
    lsl = centers - spans / 2
    usl = centers + spans / 2
    missing = rng.random(n_tests) < 0.05
    lsl = np.where(missing, np.nan, lsl)
    usl = np.where(missing, np.nan, usl)

    df = pd.DataFrame(
        dict(
            test_number=(10_000_000 + idx).astype(str),
            test_name=[f"{TEST_GROUPS[i % len(TEST_GROUPS)]}_{i:05d}" for i in idx],
            product_family=np.array(PRODUCT_FAMILIES)[
                rng.integers(0, len(PRODUCT_FAMILIES), n_tests)
            ],
            test_group=[TEST_GROUPS[i % len(TEST_GROUPS)] for i in idx],
            measurement_unit=np.array(UNITS)[rng.integers(0, len(UNITS), n_tests)],
            LSL=lsl,
            USL=usl,
            soft_bin=rng.integers(1, 50, n_tests),
            hard_bin=rng.integers(1, 20, n_tests),
            description=[
                f"Auto-generated {TEST_GROUPS[i % len(TEST_GROUPS)]} test" for i in idx
            ],
        )
    )
    out = cfg.CATALOG_DIR / "test_catalog.parquet"
    df.to_parquet(out, index=False)
    log.info("Wrote test catalog: %s (%d tests)", out, len(df))
    return df


@dataclass
class _StudyPlan:
    study_type: StudyType
    tester_ids: List[str]
    load_board_ids: List[str]
    site_ids: List[str]
    temp_corners: List[TemperatureCorner]
    repeat_count: int
    device_count: int


def _plan_study(
    rng: np.random.Generator,
    required_dimension: Optional[str] = None,
) -> _StudyPlan:
    roll = rng.random()
    sites = [f"S{i+1}" for i in range(8)]
    if roll < 0.15:
        st, testers, lbs = StudyType.MINI, ["T1"], ["LB1"]
    elif roll < 0.45:
        st, testers, lbs = StudyType.TESTER_TO_TESTER, ["T1", "T2"], ["LB1"]
    elif roll < 0.65:
        st, testers, lbs = StudyType.LOAD_BOARD_TO_LOAD_BOARD, ["T1"], ["LB1", "LB2"]
    elif roll < 0.85:
        st, testers, lbs = StudyType.SITE_TO_SITE, ["T1"], ["LB1"]
    else:
        st, testers, lbs = StudyType.MIXED, ["T1", "T2"], ["LB1", "LB2"]

    corners = [TemperatureCorner.ROOM]
    if rng.random() < 0.6:
        corners.append(TemperatureCorner.HOT)
    if rng.random() < 0.6:
        corners.append(TemperatureCorner.COLD)

    if required_dimension == "tester" and len(testers) < 2:
        testers = ["T1", "T2"]
        st = StudyType.TESTER_TO_TESTER if len(lbs) == 1 else StudyType.MIXED
    if required_dimension == "load_board" and len(lbs) < 2:
        lbs = ["LB1", "LB2"]
        st = StudyType.LOAD_BOARD_TO_LOAD_BOARD if len(testers) == 1 else StudyType.MIXED
    if required_dimension == "temperature" and len(corners) < 3:
        corners = [TemperatureCorner.ROOM, TemperatureCorner.HOT, TemperatureCorner.COLD]

    repeats = 2 if rng.random() < 0.75 else 3
    devices = int(rng.choice([96, 128, 192, 256, 384]))
    return _StudyPlan(st, testers, lbs, sites, corners, repeats, devices)


def _build_summary_rows(
    rng: np.random.Generator,
    report_id: str,
    tests_subset: pd.DataFrame,
    plan: _StudyPlan,
    dominant_dimension: Optional[str] = None,
) -> Tuple[pd.DataFrame, dict]:
    n = len(tests_subset)
    lsl = tests_subset["LSL"].to_numpy(dtype=float)
    usl = tests_subset["USL"].to_numpy(dtype=float)
    has_limits = ~(np.isnan(lsl) | np.isnan(usl))
    span = np.where(has_limits, usl - lsl, 1.0)
    sigma_nat = np.where(has_limits, np.maximum(1e-3, span / 30.0), 1.0)

    dims = rng.choice(DIMENSIONS, size=n, p=_dimension_probabilities(dominant_dimension))
    has_t2 = len(plan.tester_ids) > 1
    has_lb2 = len(plan.load_board_ids) > 1
    has_temp = len(plan.temp_corners) > 1

    mult = np.ones(n)
    for dim_name, low, high, enabled in [
        ("tester", 1.6, 4.0, has_t2),
        ("load_board", 1.5, 3.5, has_lb2),
        ("site", 1.4, 3.0, True),
        ("temperature", 1.4, 3.0, has_temp),
        ("repeatability", 1.3, 2.5, True),
        ("limits", 1.2, 2.0, True),
        ("mixed", 2.0, 5.0, True),
    ]:
        mask = dims == dim_name
        if enabled and mask.any():
            mult[mask] = rng.uniform(low, high, mask.sum())

    sigma_eff = sigma_nat * mult
    skew = rng.random(n)
    sev_mult = np.where(skew < 0.65, 0.4, np.where(skew < 0.90, 1.2, 2.5))
    sigma_eff = sigma_eff * sev_mult

    grr6 = np.where(has_limits, 6.0 * sigma_eff / span * 100.0, np.nan)
    grr515 = np.where(has_limits, 5.15 * sigma_eff / span * 100.0, np.nan)

    healthy = ClassificationBand.HEALTHY.value
    explanation = ClassificationBand.EXPLANATION.value
    must_fix = ClassificationBand.MUST_FIX.value
    band = np.where(
        np.isnan(grr6),
        explanation,
        np.where(
            grr6 < 10.0,
            healthy,
            np.where(grr6 <= 30.0, explanation, must_fix),
        ),
    )

    need_issue = (band != healthy) & (rng.random(n) < 0.25)
    issue_nums = rng.integers(1000, 9999, n)
    issue_ref = np.where(
        need_issue,
        np.array(
            [f"https://github.com/aarcar-org/grr-issues/issues/{i}" for i in issue_nums]
        ),
        None,
    )

    needs_rca = band != healthy

    df = pd.DataFrame(
        dict(
            report_id=report_id,
            test_number=tests_subset["test_number"].to_numpy(),
            test_name=tests_subset["test_name"].to_numpy(),
            soft_bin=tests_subset["soft_bin"].to_numpy(),
            hard_bin=tests_subset["hard_bin"].to_numpy(),
            LSL=lsl,
            USL=usl,
            sigma_estimate=sigma_eff,
            grr_pct_6sigma=grr6,
            grr_pct_5p15sigma=grr515,
            classification_band=band,
            likely_dimension_of_variation=dims,
            known_issue_reference=issue_ref,
            needs_rca=needs_rca,
        )
    )

    band_counts = pd.Series(band).value_counts().to_dict()
    dim_counts = (
        pd.Series(dims[needs_rca]).value_counts().to_dict() if needs_rca.any() else {}
    )
    return df, dict(band_counts=band_counts, dim_counts=dim_counts)


def _build_evidence_rows(
    rng: np.random.Generator,
    report_id: str,
    product_family: str,
    plan: _StudyPlan,
    tests_subset: pd.DataFrame,
    devices_cap: int = 32,
    dominant_dimension: Optional[str] = None,
) -> pd.DataFrame:
    n_tests = len(tests_subset)
    devices = min(plan.device_count, devices_cap)
    testers = np.array(plan.tester_ids)
    lbs = np.array(plan.load_board_ids)
    sites = np.array(plan.site_ids)
    corners = np.array([c.value for c in plan.temp_corners])
    repeats = plan.repeat_count

    mesh = np.array(
        np.meshgrid(
            np.arange(devices),
            np.arange(len(testers)),
            np.arange(len(lbs)),
            np.arange(len(sites)),
            np.arange(len(corners)),
            np.arange(repeats),
            indexing="ij",
        )
    ).reshape(6, -1).T
    n_setup = mesh.shape[0]

    lsl = tests_subset["LSL"].to_numpy(dtype=float)
    usl = tests_subset["USL"].to_numpy(dtype=float)
    has_limits = ~(np.isnan(lsl) | np.isnan(usl))
    span = np.where(has_limits, usl - lsl, 1.0)
    sigma_nat = np.where(has_limits, np.maximum(1e-3, span / 30.0), 1.0)
    center = np.where(has_limits, (lsl + usl) / 2.0, 0.0)

    total = n_tests * n_setup
    test_idx = np.repeat(np.arange(n_tests), n_setup)
    setup_idx = np.tile(np.arange(n_setup), n_tests)

    dev_idx = mesh[setup_idx, 0]
    t_idx = mesh[setup_idx, 1]
    lb_idx = mesh[setup_idx, 2]
    s_idx = mesh[setup_idx, 3]
    c_idx = mesh[setup_idx, 4]
    r_idx = mesh[setup_idx, 5]

    s_nat = sigma_nat[test_idx]
    c_val = center[test_idx]
    lsl_e = lsl[test_idx]
    usl_e = usl[test_idx]

    noise = rng.normal(0.0, s_nat)
    bias = np.zeros(total)
    is_t2 = testers[t_idx] == "T2"
    is_lb2 = lbs[lb_idx] == "LB2"
    this_corner = corners[c_idx]
    site_center = (len(sites) - 1) / 2 if len(sites) > 1 else 0.0
    site_position = (s_idx.astype(float) - site_center) / max(1.0, len(sites) - 1)

    tester_scale = 2.4 if dominant_dimension in {"tester", "mixed"} else 0.8
    lb_scale = 2.1 if dominant_dimension in {"load_board", "mixed"} else 0.6
    temp_scale = 1.8 if dominant_dimension in {"temperature", "mixed"} else 0.3
    site_scale = 2.4 if dominant_dimension in {"site", "mixed"} else 0.25
    repeat_scale = 1.6 if dominant_dimension in {"repeatability", "mixed"} else 0.15

    bias += np.where(is_t2, s_nat * tester_scale, 0.0)
    bias += np.where(is_lb2, s_nat * lb_scale, 0.0)
    bias += np.where(this_corner == TemperatureCorner.HOT.value, s_nat * temp_scale, 0.0)
    bias += np.where(this_corner == TemperatureCorner.COLD.value, -s_nat * temp_scale, 0.0)
    bias += site_position * s_nat * site_scale

    repeat_noise = rng.normal(0.0, s_nat * repeat_scale, total)
    measured = c_val + bias + noise + repeat_noise

    base_ts = pd.Timestamp(
        datetime.now(timezone.utc) - timedelta(days=int(rng.integers(1, 365)))
    )
    timestamps = pd.to_datetime(base_ts) + pd.to_timedelta(r_idx + dev_idx, unit="s")

    df = pd.DataFrame(
        dict(
            report_id=report_id,
            device_id=["D" + str(d).zfill(4) for d in dev_idx],
            product_family=product_family,
            tester_id=testers[t_idx],
            load_board_id=lbs[lb_idx],
            site_id=sites[s_idx],
            temp_corner=this_corner,
            repeat_index=r_idx.astype(int),
            test_number=tests_subset["test_number"].to_numpy()[test_idx],
            test_name=tests_subset["test_name"].to_numpy()[test_idx],
            measured_value=measured.astype(float),
            LSL=lsl_e,
            USL=usl_e,
            soft_bin=tests_subset["soft_bin"].to_numpy()[test_idx],
            hard_bin=tests_subset["hard_bin"].to_numpy()[test_idx],
            timestamp=timestamps,
            setup_type=[
                f"{t}|{lb}|{c}"
                for t, lb, c in zip(testers[t_idx], lbs[lb_idx], this_corner)
            ],
        )
    )
    return df


def generate_historical_corpus(
    n_reports: Optional[int] = None,
    seed: Optional[int] = None,
    evidence_retain_pct: Optional[float] = None,
    rows_per_report: Tuple[int, int] = (3000, 5000),
    max_evidence_tests_per_report: int = 10,
    max_evidence_devices: int = 32,
    summary_batch: int = 100,
) -> None:
    n_reports = n_reports or cfg.CORPUS_REPORTS
    evidence_retain_pct = (
        evidence_retain_pct
        if evidence_retain_pct is not None
        else cfg.CORPUS_EVIDENCE_RETAIN_PCT
    )
    rng = _rng(seed)
    cfg.ensure_dirs()

    catalog_path = cfg.CATALOG_DIR / "test_catalog.parquet"
    if not catalog_path.exists():
        generate_test_catalog(seed=seed)
    catalog = pd.read_parquet(catalog_path)
    catalog_size = len(catalog)

    headers: list[dict] = []
    rca_comments: list[dict] = []
    chroma_docs: list[dict] = []

    batch_dfs: list[pd.DataFrame] = []
    batch_idx = 0

    def _flush_summary():
        nonlocal batch_dfs, batch_idx
        if not batch_dfs:
            return
        df = pd.concat(batch_dfs, ignore_index=True)
        out = cfg.HIST_SUMMARY_DIR / f"report_summary_{batch_idx:04d}.parquet"
        df.to_parquet(out, index=False)
        log.info("Wrote %s (%d rows)", out.name, len(df))
        batch_dfs.clear()
        batch_idx += 1

    t0 = datetime.now(timezone.utc)
    for r in range(n_reports):
        report_id = f"GRR-{r:06d}"
        plan = _plan_study(rng)
        family = PRODUCT_FAMILIES[int(rng.integers(0, len(PRODUCT_FAMILIES)))]
        n_rows = int(rng.integers(rows_per_report[0], rows_per_report[1] + 1))
        n_rows = min(n_rows, catalog_size)
        tests_subset = catalog.sample(
            n=n_rows,
            replace=False,
            random_state=int(rng.integers(0, 1_000_000_000)),
        ).reset_index(drop=True)

        summary_df, meta = _build_summary_rows(rng, report_id, tests_subset, plan)
        batch_dfs.append(summary_df)

        bc = meta["band_counts"]
        if bc.get(ClassificationBand.MUST_FIX.value, 0) > 0:
            dominant = ClassificationBand.MUST_FIX.value
        elif bc.get(ClassificationBand.EXPLANATION.value, 0) > 0:
            dominant = ClassificationBand.EXPLANATION.value
        else:
            dominant = ClassificationBand.HEALTHY.value

        issue_ref_hdr = (
            f"https://github.com/aarcar-org/grr-issues/issues/{int(rng.integers(1000,9999))}"
            if dominant != ClassificationBand.HEALTHY.value and rng.random() < 0.25
            else None
        )

        headers.append(
            dict(
                report_id=report_id,
                product_family=family,
                report_type=plan.study_type.value,
                creation_date=(
                    date.today() - timedelta(days=int(rng.integers(1, 730)))
                ).isoformat(),
                study_scope=f"{plan.study_type.value} study on {family}",
                device_count=plan.device_count,
                site_count=len(plan.site_ids),
                temperature_corners=",".join(c.value for c in plan.temp_corners),
                repeat_count=plan.repeat_count,
                tester_count=len(plan.tester_ids),
                load_board_count=len(plan.load_board_ids),
                dominant_problem_class=dominant,
                external_issue_reference=issue_ref_hdr,
            )
        )

        dim_counts = meta.get("dim_counts") or {}
        top_dim = max(dim_counts, key=dim_counts.get) if dim_counts else "repeatability"
        flagged = summary_df[summary_df["needs_rca"]]
        if not flagged.empty:
            n_comments = int(rng.integers(1, 4))
            targets = flagged.sample(
                n=min(n_comments, len(flagged)),
                random_state=int(rng.integers(0, 1_000_000_000)),
            )
            for _, tgt in targets.iterrows():
                corner = rng.choice([c.value for c in plan.temp_corners])
                confirmed = KNOWN_ROOT_CAUSE_TEMPLATES[top_dim].format(
                    tester_a="T1",
                    tester_b="T2",
                    lb_a="LB1",
                    lb_b="LB2",
                    site=f"S{int(rng.integers(1, 9))}",
                    corner=corner,
                )
                symptom = (
                    f"Elevated GRR on {top_dim} dimension across "
                    f"{plan.study_type.value} study."
                )
                suspected = f"Suspect {top_dim}-driven variation; see supporting plots."
                corrective = "; ".join(
                    rng.choice(CORRECTIVE_ACTIONS[top_dim], size=2, replace=False)
                )
                preventive = f"Add {top_dim} monitor to CI qualification flow."
                owner_note = str(
                    rng.choice(
                        [
                            "Closed after owner verification.",
                            "Waiting on load board RMA.",
                            "Needs re-run next cycle.",
                            "Root cause accepted by design team.",
                        ]
                    )
                )
                issue_ref = (
                    f"https://github.com/aarcar-org/grr-issues/issues/{int(rng.integers(1000,9999))}"
                    if rng.random() < 0.25
                    else None
                )
                rca_comments.append(
                    dict(
                        report_id=report_id,
                        test_number=str(tgt["test_number"]),
                        issue_reference=issue_ref,
                        symptom_text=symptom,
                        suspected_cause_text=suspected,
                        confirmed_root_cause_text=confirmed,
                        corrective_action_text=corrective,
                        preventive_action_text=preventive,
                        owner_note_text=owner_note,
                    )
                )
                chroma_docs.append(
                    dict(
                        doc_id=f"{report_id}:{tgt['test_number']}:{uuid.uuid4().hex[:8]}",
                        text=(
                            f"Report {report_id} ({plan.study_type.value}, {family}). "
                            f"Test {tgt['test_number']} {tgt['test_name']}. "
                            f"Symptom: {symptom} Suspected cause: {suspected} "
                            f"Confirmed root cause: {confirmed} Corrective action: {corrective} "
                            f"Preventive action: {preventive} Owner note: {owner_note}"
                        ),
                        metadata=dict(
                            report_id=report_id,
                            test_number=str(tgt["test_number"]),
                            test_name=str(tgt["test_name"]),
                            product_family=family,
                            classification_band=dominant,
                            study_type=plan.study_type.value,
                            dominant_dim=top_dim,
                            issue_reference=issue_ref or "",
                        ),
                    )
                )

        if rng.random() < evidence_retain_pct:
            sub = tests_subset.head(max_evidence_tests_per_report)
            ev_df = _build_evidence_rows(
                rng,
                report_id,
                family,
                plan,
                sub,
                devices_cap=max_evidence_devices,
                dominant_dimension=top_dim,
            )
            ev_dir = cfg.HIST_EVIDENCE_DIR / f"report_id={report_id}"
            ev_dir.mkdir(parents=True, exist_ok=True)
            ev_df.to_parquet(ev_dir / "measurements.parquet", index=False)

        if (r + 1) % summary_batch == 0:
            _flush_summary()
            elapsed = (datetime.now(timezone.utc) - t0).total_seconds()
            log.info(
                "Generated %d / %d reports (rca=%d, chroma_docs=%d, elapsed=%.1fs)",
                r + 1,
                n_reports,
                len(rca_comments),
                len(chroma_docs),
                elapsed,
            )

    _flush_summary()

    pd.DataFrame(headers).to_parquet(
        cfg.HIST_HEADERS_DIR / "report_headers.parquet", index=False
    )
    log.info("Wrote %d report headers", len(headers))

    rca_df = pd.DataFrame(rca_comments)
    rca_df.to_parquet(cfg.HIST_RCA_DIR / "rca_comments.parquet", index=False)
    with open(cfg.HIST_RCA_DIR / "rca_comments.jsonl", "w", encoding="utf-8") as f:
        for row in rca_comments:
            f.write(json.dumps(row) + "\n")
    log.info("Wrote %d RCA comments", len(rca_comments))

    with open(cfg.CHROMA_DOCS_DIR / "chroma_docs.jsonl", "w", encoding="utf-8") as f:
        for d in chroma_docs:
            f.write(json.dumps(d) + "\n")
    log.info("Wrote %d chroma docs", len(chroma_docs))


def generate_uploaded_case(
    case_id: Optional[str] = None,
    seed: Optional[int] = None,
    include_evidence: bool = True,
    n_tests: int = 1500,
    evidence_tests: int = 10,
    evidence_devices: int = 24,
    dominant_dimension: Optional[str] = None,
) -> dict:
    rng = _rng(seed)
    cfg.ensure_dirs()

    catalog = pd.read_parquet(cfg.CATALOG_DIR / "test_catalog.parquet")
    case_id = case_id or f"CASE-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}"
    plan = _plan_study(rng, required_dimension=dominant_dimension)
    family = PRODUCT_FAMILIES[int(rng.integers(0, len(PRODUCT_FAMILIES)))]
    tests_subset = catalog.sample(
        n=min(n_tests, len(catalog)),
        replace=False,
        random_state=int(rng.integers(0, 1_000_000_000)),
    ).reset_index(drop=True)

    summary_df, meta = _build_summary_rows(
        rng,
        case_id,
        tests_subset,
        plan,
        dominant_dimension=dominant_dimension,
    )
    summary_path = cfg.UPLOADS_SUMMARIES_DIR / f"{case_id}_summary.csv"
    summary_df.to_csv(summary_path, index=False)

    evidence_path = None
    if include_evidence:
        sub = tests_subset.head(evidence_tests)
        ev_df = _build_evidence_rows(
            rng,
            case_id,
            family,
            plan,
            sub,
            devices_cap=evidence_devices,
            dominant_dimension=dominant_dimension,
        )
        evidence_path = cfg.UPLOADS_EVIDENCE_DIR / f"{case_id}_evidence.parquet"
        ev_df.to_parquet(evidence_path, index=False)

    inferred_dimension = dominant_dimension
    if inferred_dimension is None and meta.get("dim_counts"):
        inferred_dimension = max(meta["dim_counts"], key=meta["dim_counts"].get)

    return dict(
        case_id=case_id,
        summary_path=str(summary_path),
        evidence_path=str(evidence_path) if evidence_path else None,
        product_family=family,
        ground_truth_dimension=inferred_dimension,
        summary_dimension_counts=meta.get("dim_counts", {}),
    )


if __name__ == "__main__":  # pragma: no cover
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--reports", type=int, default=cfg.CORPUS_REPORTS)
    p.add_argument("--tests", type=int, default=cfg.CORPUS_UNIQUE_TESTS)
    p.add_argument("--seed", type=int, default=cfg.CORPUS_SEED)
    p.add_argument("--skip-catalog", action="store_true")
    args = p.parse_args()

    if not args.skip_catalog:
        generate_test_catalog(n_tests=args.tests, seed=args.seed)
    generate_historical_corpus(n_reports=args.reports, seed=args.seed)
"""
Vectorized synthetic AARCAR corpus generator.

Produces the full scale specified in
docs/AARCAR_PRODUCTION_SOURCE_OF_TRUTH_SPEC.md:
  - 2000 historical GRR reports (default)
  - 10000 unique tests
  - 3000 to 5000 summary rows per report
  - measurement evidence retained for ~25% of reports

Outputs under data/synthetic/:
  catalog/test_catalog.parquet
  historical/report_headers/report_headers.parquet
  historical/report_summary/report_summary_<batch>.parquet
  historical/measurement_evidence/report_id=<id>/measurements.parquet   (subset)
  historical/rca_comments/rca_comments.parquet
  historical/rca_comments/rca_comments.jsonl
  chroma_docs/chroma_docs.jsonl
"""
