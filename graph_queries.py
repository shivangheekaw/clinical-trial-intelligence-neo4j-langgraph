from __future__ import annotations

import os
import ssl
import certifi

os.environ['SSL_CERT_FILE'] = certifi.where()
os.environ['REQUESTS_CA_BUNDLE'] = certifi.where()
ssl._create_default_https_context = ssl._create_unverified_context

from typing import Any

from dotenv import load_dotenv
from neo4j import GraphDatabase

load_dotenv()


class ClinicalTrialGraph:
    """Thin wrapper around a Neo4j driver exposing domain-specific queries."""

    def __init__(self):
        uri      = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        user     = os.getenv("NEO4J_USERNAME", "neo4j")
        password = os.getenv("NEO4J_PASSWORD", "")
        self.driver = GraphDatabase.driver(uri, auth=(user, password))

    def close(self):
        self.driver.close()

    def _run(self, cypher: str, **params) -> list[dict[str, Any]]:
        with self.driver.session() as session:
            result = session.run(cypher, **params)
            return [dict(record) for record in result]

    def find_drug(self, drug_name: str) -> list[dict]:
        return self._run(
            """
            MATCH (d:Drug)
            WHERE toLower(d.name) CONTAINS toLower($name)
               OR toLower(d.generic_name) CONTAINS toLower($name)
            RETURN d {.*} AS drug
            """,
            name=drug_name,
        )

    def get_trials_for_drug(self, drug_name: str) -> list[dict]:
        return self._run(
            """
            MATCH (d:Drug)-[r:TESTED_IN]->(t:Trial)
            WHERE toLower(d.name) CONTAINS toLower($name)
               OR toLower(d.generic_name) CONTAINS toLower($name)
            OPTIONAL MATCH (t)-[:TARGETS]->(i:Indication)
            OPTIONAL MATCH (t)-[:SPONSORED_BY]->(s:Sponsor)
            OPTIONAL MATCH (t)-[:CONDUCTED_AT]->(h:Hospital)
            OPTIONAL MATCH (t)-[:LED_BY]->(res:Researcher)
            RETURN
                d.name                          AS drug_name,
                t {.*}                          AS trial,
                collect(DISTINCT i.name)         AS indications,
                s.name                          AS sponsor,
                collect(DISTINCT h.name)         AS hospitals,
                collect(DISTINCT res.name)       AS researchers
            """,
            name=drug_name,
        )

    def get_competitor_drugs(self, drug_name: str) -> list[dict]:
        return self._run(
            """
            MATCH (d:Drug)-[c:COMPETES_WITH]-(comp:Drug)
            WHERE toLower(d.name) CONTAINS toLower($name)
               OR toLower(d.generic_name) CONTAINS toLower($name)
            RETURN
                comp.name             AS competitor_name,
                comp.generic_name     AS generic_name,
                comp.mechanism        AS mechanism,
                comp.approval_status  AS approval_status,
                comp.therapeutic_area AS therapeutic_area,
                c.basis               AS competition_basis,
                'direct'              AS relationship_type
            UNION
            MATCH (d:Drug)-[:TESTED_IN]->(t1:Trial)-[:TARGETS]->(i:Indication)
                  <-[:TARGETS]-(t2:Trial)<-[:TESTED_IN]-(comp:Drug)
            WHERE (toLower(d.name) CONTAINS toLower($name)
                   OR toLower(d.generic_name) CONTAINS toLower($name))
              AND comp.name <> d.name
            RETURN
                comp.name             AS competitor_name,
                comp.generic_name     AS generic_name,
                comp.mechanism        AS mechanism,
                comp.approval_status  AS approval_status,
                comp.therapeutic_area AS therapeutic_area,
                i.name                AS competition_basis,
                'same_indication'     AS relationship_type
            """,
            name=drug_name,
        )

    def get_outcome_stats(self, drug_name: str) -> dict:
        drug_stats = self._run(
            """
            MATCH (d:Drug)-[:TESTED_IN]->(t:Trial)
            WHERE toLower(d.name) CONTAINS toLower($name)
               OR toLower(d.generic_name) CONTAINS toLower($name)
            RETURN
                d.name                                                             AS drug,
                count(t)                                                           AS total_trials,
                sum(CASE WHEN t.outcome STARTS WITH 'Positive' THEN 1 ELSE 0 END) AS positive_trials,
                sum(CASE WHEN t.outcome = 'Negative' THEN 1 ELSE 0 END)           AS negative_trials,
                collect(DISTINCT t.phase)                                          AS phases,
                avg(t.hazard_ratio)                                                AS avg_hazard_ratio,
                avg(t.adverse_events_grade3plus_pct)                               AS avg_ae_rate
            """,
            name=drug_name,
        )
        competitor_stats = self._run(
            """
            MATCH (d:Drug)-[:COMPETES_WITH]-(comp:Drug)-[:TESTED_IN]->(t:Trial)
            WHERE toLower(d.name) CONTAINS toLower($name)
               OR toLower(d.generic_name) CONTAINS toLower($name)
            RETURN
                comp.name                                                          AS drug,
                count(t)                                                           AS total_trials,
                sum(CASE WHEN t.outcome STARTS WITH 'Positive' THEN 1 ELSE 0 END) AS positive_trials,
                avg(t.hazard_ratio)                                                AS avg_hazard_ratio,
                avg(t.adverse_events_grade3plus_pct)                               AS avg_ae_rate
            """,
            name=drug_name,
        )
        phase_breakdown = self._run(
            """
            MATCH (d:Drug)-[:TESTED_IN]->(t:Trial)
            WHERE toLower(d.name) CONTAINS toLower($name)
               OR toLower(d.generic_name) CONTAINS toLower($name)
            RETURN t.phase AS phase, t.outcome AS outcome, count(t) AS count
            ORDER BY t.phase
            """,
            name=drug_name,
        )
        return {
            "drug_stats": drug_stats,
            "competitor_stats": competitor_stats,
            "phase_breakdown": phase_breakdown,
        }

    def get_regulatory_context(self, drug_name: str) -> dict:
        indication_landscape = self._run(
            """
            MATCH (d:Drug)-[:TESTED_IN]->(t:Trial)-[:TARGETS]->(i:Indication)
            WHERE toLower(d.name) CONTAINS toLower($name)
               OR toLower(d.generic_name) CONTAINS toLower($name)
            RETURN
                i.name             AS indication,
                i.category         AS category,
                collect(t.phase)   AS phases_tested,
                collect(t.outcome) AS outcomes
            """,
            name=drug_name,
        )
        sponsor_history = self._run(
            """
            MATCH (d:Drug)-[:TESTED_IN]->(t:Trial)-[:SPONSORED_BY]->(s:Sponsor)
            WHERE toLower(d.name) CONTAINS toLower($name)
               OR toLower(d.generic_name) CONTAINS toLower($name)
            RETURN
                s.name    AS sponsor,
                s.country AS country,
                s.type    AS type,
                count(t)  AS trials_sponsored
            ORDER BY trials_sponsored DESC
            """,
            name=drug_name,
        )
        key_researchers = self._run(
            """
            MATCH (d:Drug)-[:TESTED_IN]->(t:Trial)-[:LED_BY]->(r:Researcher)
            WHERE toLower(d.name) CONTAINS toLower($name)
               OR toLower(d.generic_name) CONTAINS toLower($name)
            RETURN
                r.name      AS researcher,
                r.specialty AS specialty,
                r.h_index   AS h_index,
                count(t)    AS trials_led
            ORDER BY trials_led DESC, r.h_index DESC
            LIMIT 5
            """,
            name=drug_name,
        )
        return {
            "indication_landscape": indication_landscape,
            "sponsor_history": sponsor_history,
            "key_researchers": key_researchers,
        }
