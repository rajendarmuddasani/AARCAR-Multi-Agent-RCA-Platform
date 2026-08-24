"""Neo4j service wrapper for AARCAR."""

from __future__ import annotations

from contextlib import contextmanager
import hashlib
from typing import Any, Dict, Iterable, List, Optional

from ..utils import config as cfg
from ..utils.logger import get_logger

log = get_logger(__name__)


class Neo4jService:
    def __init__(
        self,
        uri: Optional[str] = None,
        user: Optional[str] = None,
        password: Optional[str] = None,
    ):
        from neo4j import GraphDatabase  # lazy import

        self._driver = GraphDatabase.driver(
            uri or cfg.NEO4J_URI,
            auth=(user or cfg.NEO4J_USER, password or cfg.NEO4J_PASSWORD),
        )

    def close(self) -> None:
        self._driver.close()

    @contextmanager
    def session(self):
        with self._driver.session() as s:
            yield s

    # ---------- schema / constraints ----------

    def apply_constraints(self) -> None:
        stmts = [
            "CREATE CONSTRAINT test_number IF NOT EXISTS FOR (t:Test) REQUIRE t.test_number IS UNIQUE",
            "CREATE CONSTRAINT report_id IF NOT EXISTS FOR (r:GRRReport) REQUIRE r.report_id IS UNIQUE",
            "CREATE CONSTRAINT rca_comment_key IF NOT EXISTS FOR (c:RCAComment) REQUIRE c.comment_key IS UNIQUE",
            "CREATE CONSTRAINT product_family IF NOT EXISTS FOR (p:ProductFamily) REQUIRE p.name IS UNIQUE",
            "CREATE CONSTRAINT tester_id IF NOT EXISTS FOR (t:Tester) REQUIRE t.tester_id IS UNIQUE",
            "CREATE CONSTRAINT lb_id IF NOT EXISTS FOR (l:LoadBoard) REQUIRE l.load_board_id IS UNIQUE",
            "CREATE CONSTRAINT site_id IF NOT EXISTS FOR (s:Site) REQUIRE s.site_id IS UNIQUE",
            "CREATE CONSTRAINT temp_corner IF NOT EXISTS FOR (c:TemperatureCorner) REQUIRE c.corner IS UNIQUE",
            "CREATE CONSTRAINT soft_bin IF NOT EXISTS FOR (b:SoftBin) REQUIRE b.soft_bin IS UNIQUE",
            "CREATE CONSTRAINT hard_bin IF NOT EXISTS FOR (b:HardBin) REQUIRE b.hard_bin IS UNIQUE",
            "CREATE CONSTRAINT ext_issue IF NOT EXISTS FOR (i:ExternalIssue) REQUIRE i.url IS UNIQUE",
        ]
        with self.session() as s:
            for stmt in stmts:
                s.run(stmt)

    # ---------- writes ----------

    def ingest_catalog(self, rows: Iterable[Dict[str, Any]], batch_size: int = 1000) -> int:
        rows = list(rows)
        q = """
        UNWIND $rows AS r
        MERGE (t:Test {test_number: r.test_number})
          SET t.test_name = r.test_name,
              t.product_family = r.product_family,
              t.test_group = r.test_group,
              t.measurement_unit = r.measurement_unit,
              t.LSL = r.LSL, t.USL = r.USL,
              t.soft_bin = r.soft_bin, t.hard_bin = r.hard_bin
        MERGE (p:ProductFamily {name: r.product_family})
        MERGE (t)-[:BELONGS_TO]->(p)
        FOREACH (_ IN CASE WHEN r.soft_bin IS NULL THEN [] ELSE [1] END |
          MERGE (sb:SoftBin {soft_bin: r.soft_bin})
          MERGE (t)-[:AFFECTS_SOFT_BIN]->(sb)
        )
        FOREACH (_ IN CASE WHEN r.hard_bin IS NULL THEN [] ELSE [1] END |
          MERGE (hb:HardBin {hard_bin: r.hard_bin})
          MERGE (t)-[:AFFECTS_HARD_BIN]->(hb)
        )
        """
        total = 0
        with self.session() as s:
            for i in range(0, len(rows), batch_size):
                batch = rows[i : i + batch_size]
                s.run(q, rows=batch)
                total += len(batch)
        return total

    def ingest_reports(self, headers: Iterable[Dict[str, Any]], batch_size: int = 500) -> int:
        rows = list(headers)
        q = """
        UNWIND $rows AS r
        MERGE (g:GRRReport {report_id: r.report_id})
          SET g.report_type = r.report_type,
              g.creation_date = r.creation_date,
              g.study_scope = r.study_scope,
              g.device_count = r.device_count,
              g.site_count = r.site_count,
              g.repeat_count = r.repeat_count,
              g.tester_count = r.tester_count,
              g.load_board_count = r.load_board_count,
              g.dominant_problem_class = r.dominant_problem_class
        MERGE (p:ProductFamily {name: r.product_family})
        MERGE (g)-[:ASSOCIATED_WITH]->(p)
        WITH g, r
        FOREACH (corner IN split(r.temperature_corners, ',') |
          MERGE (c:TemperatureCorner {corner: corner})
          MERGE (g)-[:OBSERVED_AT_TEMP]->(c)
        )
        FOREACH (_ IN CASE WHEN r.external_issue_reference IS NULL THEN [] ELSE [1] END |
          MERGE (i:ExternalIssue {url: r.external_issue_reference})
          MERGE (g)-[:REFERENCES_ISSUE]->(i)
        )
        """
        total = 0
        with self.session() as s:
            for i in range(0, len(rows), batch_size):
                s.run(q, rows=rows[i : i + batch_size])
                total += len(rows[i : i + batch_size])
        return total

    def ingest_report_setups(self, rows: Iterable[Dict[str, Any]], batch_size: int = 500) -> int:
        data = list(rows)
        q = """
        UNWIND $rows AS r
        MERGE (g:GRRReport {report_id: r.report_id})
        FOREACH (tester_id IN coalesce(r.tester_ids, []) |
            MERGE (t:Tester {tester_id: tester_id})
            MERGE (g)-[:OBSERVED_ON_TESTER]->(t)
        )
        FOREACH (load_board_id IN coalesce(r.load_board_ids, []) |
            MERGE (l:LoadBoard {load_board_id: load_board_id})
            MERGE (g)-[:OBSERVED_ON_LOAD_BOARD]->(l)
        )
        FOREACH (site_id IN coalesce(r.site_ids, []) |
            MERGE (s:Site {site_id: site_id})
            MERGE (g)-[:OBSERVED_AT_SITE]->(s)
        )
        """
        total = 0
        with self.session() as s:
            for i in range(0, len(data), batch_size):
                batch = data[i : i + batch_size]
                s.run(q, rows=batch)
                total += len(batch)
        return total

    def ingest_summary_rows(self, rows: Iterable[Dict[str, Any]], batch_size: int = 2000) -> int:
        data = list(rows)
        q = """
        UNWIND $rows AS r
        MERGE (g:GRRReport {report_id: r.report_id})
        MERGE (t:Test {test_number: r.test_number})
          ON CREATE SET t.test_name = r.test_name
        MERGE (g)-[c:CONTAINS_TEST]->(t)
          SET c.grr_pct_6sigma = r.grr_pct_6sigma,
              c.grr_pct_5p15sigma = r.grr_pct_5p15sigma,
              c.sigma_estimate = r.sigma_estimate,
              c.classification_band = r.classification_band,
              c.likely_dimension_of_variation = r.likely_dimension_of_variation,
              c.needs_rca = r.needs_rca,
              c.known_issue_reference = r.known_issue_reference
        """
        total = 0
        with self.session() as s:
            for i in range(0, len(data), batch_size):
                s.run(q, rows=data[i : i + batch_size])
                total += len(data[i : i + batch_size])
        return total

    def ingest_rca_comments(self, rows: Iterable[Dict[str, Any]], batch_size: int = 500) -> int:
        data = []
        for row in rows:
            item = dict(row)
            item["comment_key"] = item.get("comment_key") or self._build_comment_key(item)
            data.append(item)
        q = """
        UNWIND $rows AS r
        MERGE (g:GRRReport {report_id: r.report_id})
        MERGE (t:Test {test_number: r.test_number})
        MERGE (c:RCAComment {comment_key: r.comment_key})
          SET c.id = coalesce(c.id, randomUUID()),
              c.symptom_text = r.symptom_text,
              c.suspected_cause_text = r.suspected_cause_text,
              c.confirmed_root_cause_text = r.confirmed_root_cause_text,
              c.corrective_action_text = r.corrective_action_text,
              c.preventive_action_text = r.preventive_action_text,
              c.owner_note_text = r.owner_note_text
        MERGE (g)-[:HAS_RCA]->(c)
        MERGE (c)-[:ROOT_CAUSE_FOR]->(t)
        FOREACH (_ IN CASE WHEN r.issue_reference IS NULL THEN [] ELSE [1] END |
          MERGE (i:ExternalIssue {url: r.issue_reference})
          MERGE (c)-[:REFERENCES_ISSUE]->(i)
        )
        """
        total = 0
        with self.session() as s:
            for i in range(0, len(data), batch_size):
                s.run(q, rows=data[i : i + batch_size])
                total += len(data[i : i + batch_size])
        return total

    def clear_rca_comments(self) -> None:
        with self.session() as s:
            s.run("MATCH (c:RCAComment) DETACH DELETE c")

    @staticmethod
    def _build_comment_key(row: Dict[str, Any]) -> str:
        fields = [
            str(row.get("report_id") or ""),
            str(row.get("test_number") or ""),
            str(row.get("issue_reference") or ""),
            str(row.get("symptom_text") or ""),
            str(row.get("suspected_cause_text") or ""),
            str(row.get("confirmed_root_cause_text") or ""),
            str(row.get("corrective_action_text") or ""),
            str(row.get("preventive_action_text") or ""),
            str(row.get("owner_note_text") or ""),
        ]
        digest = hashlib.sha1("||".join(fields).encode("utf-8")).hexdigest()
        return f"rca:{digest}"

    # ---------- reads (used by Historical Graph Retrieval Agent) ----------

    def find_related_rca_for_tests(
        self,
        test_numbers: List[str],
        limit_per_test: int = 5,
    ) -> List[Dict[str, Any]]:
        if not test_numbers:
            return []
        q = """
        UNWIND $tns AS tn
        MATCH (t:Test {test_number: tn})<-[:ROOT_CAUSE_FOR]-(c:RCAComment)<-[:HAS_RCA]-(g:GRRReport)
        OPTIONAL MATCH (c)-[:REFERENCES_ISSUE]->(i:ExternalIssue)
        WITH tn, t, c, g, i
        ORDER BY g.creation_date DESC
        WITH tn, collect({
            match_basis: 'exact_test_number',
            test_number: tn,
            queried_test_number: tn,
            test_name: t.test_name,
            report_id: g.report_id,
            study_type: g.report_type,
            symptom: c.symptom_text,
            suspected_cause: c.suspected_cause_text,
            confirmed_root_cause: c.confirmed_root_cause_text,
            corrective_action: c.corrective_action_text,
            preventive_action: c.preventive_action_text,
            issue_reference: i.url
        })[0..$limit] AS matches
        UNWIND matches AS m
        RETURN m AS match
        """
        with self.session() as s:
            res = s.run(q, tns=test_numbers, limit=limit_per_test)
            return [r["match"] for r in res]

    def _find_setup_matches(
        self,
        *,
        label: str,
        property_name: str,
        relationship_type: str,
        values: List[str],
        match_basis: str,
        limit_per_value: int,
    ) -> List[Dict[str, Any]]:
        if not values:
            return []
        q = f"""
        UNWIND $values AS value
        MATCH (g:GRRReport)-[:{relationship_type}]->(n:{label} {{{property_name}: value}})
        MATCH (g)-[:HAS_RCA]->(c:RCAComment)-[:ROOT_CAUSE_FOR]->(t:Test)
        OPTIONAL MATCH (c)-[:REFERENCES_ISSUE]->(i:ExternalIssue)
        WITH value, g, c, t, i
        ORDER BY g.creation_date DESC
        WITH value, collect({{
            match_basis: $match_basis,
            setup_value: value,
            report_id: g.report_id,
            study_type: g.report_type,
            test_number: t.test_number,
            test_name: t.test_name,
            symptom: c.symptom_text,
            suspected_cause: c.suspected_cause_text,
            confirmed_root_cause: c.confirmed_root_cause_text,
            corrective_action: c.corrective_action_text,
            preventive_action: c.preventive_action_text,
            issue_reference: i.url
        }})[0..$limit] AS matches
        UNWIND matches AS m
        RETURN m AS match
        """
        with self.session() as s:
            res = s.run(q, values=values, match_basis=match_basis, limit=limit_per_value)
            return [r["match"] for r in res]

    def find_related_rca_for_setup_signatures(
        self,
        *,
        tester_ids: Optional[List[str]] = None,
        load_board_ids: Optional[List[str]] = None,
        site_ids: Optional[List[str]] = None,
        limit_per_value: int = 3,
    ) -> List[Dict[str, Any]]:
        matches: List[Dict[str, Any]] = []
        matches.extend(
            self._find_setup_matches(
                label="Tester",
                property_name="tester_id",
                relationship_type="OBSERVED_ON_TESTER",
                values=tester_ids or [],
                match_basis="tester_signature",
                limit_per_value=limit_per_value,
            )
        )
        matches.extend(
            self._find_setup_matches(
                label="LoadBoard",
                property_name="load_board_id",
                relationship_type="OBSERVED_ON_LOAD_BOARD",
                values=load_board_ids or [],
                match_basis="load_board_signature",
                limit_per_value=limit_per_value,
            )
        )
        matches.extend(
            self._find_setup_matches(
                label="Site",
                property_name="site_id",
                relationship_type="OBSERVED_AT_SITE",
                values=site_ids or [],
                match_basis="site_signature",
                limit_per_value=limit_per_value,
            )
        )
        return matches

    def count_labels(self) -> Dict[str, int]:
        labels = [
            "Test",
            "GRRReport",
            "RCAComment",
            "Tester",
            "LoadBoard",
            "Site",
            "TemperatureCorner",
            "ProductFamily",
            "SoftBin",
            "HardBin",
            "ExternalIssue",
        ]
        out: Dict[str, int] = {}
        with self.session() as s:
            for lbl in labels:
                r = s.run(f"MATCH (n:{lbl}) RETURN count(n) AS c").single()
                out[lbl] = int(r["c"]) if r else 0
        return out
