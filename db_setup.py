from __future__ import annotations

import os
import ssl
import certifi

os.environ['SSL_CERT_FILE'] = certifi.where()
os.environ['REQUESTS_CA_BUNDLE'] = certifi.where()
ssl._create_default_https_context = ssl._create_unverified_context

import pandas as pd
from dotenv import load_dotenv
from neo4j import GraphDatabase
from rich.console import Console
from rich.panel import Panel

load_dotenv()
console = Console()

EXCEL_PATH = "clinical_trials_data.xlsx"

CONSTRAINTS = [
    "CREATE CONSTRAINT IF NOT EXISTS FOR (d:Drug) REQUIRE d.name IS UNIQUE",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (t:Trial) REQUIRE t.trial_id IS UNIQUE",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (s:Sponsor) REQUIRE s.name IS UNIQUE",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (r:Researcher) REQUIRE r.name IS UNIQUE",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (h:Hospital) REQUIRE h.name IS UNIQUE",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (i:Indication) REQUIRE i.name IS UNIQUE",
]

INDEXES = [
    "CREATE INDEX IF NOT EXISTS FOR (d:Drug) ON (d.therapeutic_area)",
    "CREATE INDEX IF NOT EXISTS FOR (t:Trial) ON (t.phase)",
    "CREATE INDEX IF NOT EXISTS FOR (t:Trial) ON (t.status)",
    "CREATE INDEX IF NOT EXISTS FOR (t:Trial) ON (t.outcome)",
]


def safe(val):
    if val is None:
        return None
    try:
        import math
        if isinstance(val, float) and math.isnan(val):
            return None
    except Exception:
        pass
    if val == "":
        return None
    return val


def load_excel():
    sheets = pd.read_excel(EXCEL_PATH, sheet_name=None)
    return {k: df.where(pd.notna(df), None) for k, df in sheets.items()}


def setup_database():
    uri      = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    user     = os.getenv("NEO4J_USERNAME", "neo4j")
    password = os.getenv("NEO4J_PASSWORD", "")

    console.print(Panel("[bold cyan]Healthcare Trial Intelligence - DB Setup[/bold cyan]"))
    console.print(f"Data source : [yellow]{EXCEL_PATH}[/yellow]")
    console.print(f"Neo4j       : [yellow]{uri}[/yellow]")

    data   = load_excel()
    driver = GraphDatabase.driver(uri, auth=(user, password))

    with driver.session() as s:

        console.print("\n[bold]Creating constraints & indexes...[/bold]")
        for stmt in CONSTRAINTS + INDEXES:
            s.run(stmt)
        console.print("  [green]OK[/green]")

        console.print("\n[bold]Loading Sponsors...[/bold]")
        for _, row in data["Sponsors"].iterrows():
            s.run(
                "MERGE (n:Sponsor {name: $name}) SET n.country=$country, n.type=$type",
                name=row["Name"], country=safe(row["Country"]), type=safe(row["Type"])
            )
        console.print(f"  [green]{len(data['Sponsors'])} sponsors[/green]")

        console.print("\n[bold]Loading Hospitals...[/bold]")
        for _, row in data["Hospitals"].iterrows():
            s.run(
                "MERGE (n:Hospital {name: $name}) SET n.location=$loc, n.tier=$tier",
                name=row["Name"], loc=safe(row["Location"]), tier=safe(row["Tier"])
            )
        console.print(f"  [green]{len(data['Hospitals'])} hospitals[/green]")

        console.print("\n[bold]Loading Researchers...[/bold]")
        for _, row in data["Researchers"].iterrows():
            s.run(
                "MERGE (n:Researcher {name: $name}) SET n.specialty=$spec, n.h_index=$hi",
                name=row["Name"], spec=safe(row["Specialty"]),
                hi=int(row["H-Index"]) if safe(row["H-Index"]) else None
            )
        console.print(f"  [green]{len(data['Researchers'])} researchers[/green]")

        console.print("\n[bold]Loading Indications...[/bold]")
        for _, row in data["Indications"].iterrows():
            s.run(
                "MERGE (n:Indication {name: $name}) SET n.icd10=$icd, n.category=$cat",
                name=row["Name"], icd=safe(row["ICD-10"]), cat=safe(row["Category"])
            )
        console.print(f"  [green]{len(data['Indications'])} indications[/green]")

        console.print("\n[bold]Loading Drugs...[/bold]")
        for _, row in data["Drugs"].iterrows():
            yr = safe(row["Approval Year"])
            s.run(
                """
                MERGE (d:Drug {name: $name})
                SET d.generic_name=$gen, d.mechanism=$mech,
                    d.therapeutic_area=$area, d.approval_status=$status,
                    d.approval_year=$yr, d.developer=$dev
                """,
                name=row["Name"], gen=safe(row["Generic Name"]),
                mech=safe(row["Mechanism"]), area=safe(row["Therapeutic Area"]),
                status=safe(row["Approval Status"]),
                yr=int(yr) if yr and str(yr).strip() != "" else None,
                dev=safe(row["Developer"])
            )
        console.print(f"  [green]{len(data['Drugs'])} drugs[/green]")

        console.print("\n[bold]Loading Trials & relationships...[/bold]")
        df_trials = data["Trials"]

        for _, row in df_trials.iterrows():
            tid  = row["Trial ID"]
            drug = row["Drug Name"]
            hr   = safe(row["Hazard Ratio"])
            pval = safe(row["P-Value"])
            ae   = safe(row["AE Grade3+ %"])
            osm  = safe(row["Overall Survival Months"])
            enr  = safe(row["Enrollment"])
            syr  = safe(row["Start Year"])
            eyr  = safe(row["End Year"])

            s.run(
                """
                MERGE (t:Trial {trial_id: $tid})
                SET t.title=$title, t.phase=$phase, t.status=$status,
                    t.enrollment=$enr, t.start_year=$syr, t.end_year=$eyr,
                    t.primary_endpoint=$ep, t.outcome=$outcome,
                    t.overall_survival_months=$osm, t.hazard_ratio=$hr,
                    t.p_value=$pval, t.adverse_events_grade3plus_pct=$ae
                """,
                tid=tid, title=safe(row["Title"]),
                phase=safe(row["Phase"]), status=safe(row["Status"]),
                enr=int(enr) if enr else None,
                syr=int(syr) if syr else None,
                eyr=int(eyr) if eyr else None,
                ep=safe(row["Primary Endpoint"]),
                outcome=safe(row["Outcome"]),
                osm=float(osm) if osm else None,
                hr=float(hr) if hr else None,
                pval=float(pval) if pval else None,
                ae=float(ae) if ae else None,
            )

            s.run(
                """
                MATCH (d:Drug {name:$drug}), (t:Trial {trial_id:$tid})
                MERGE (d)-[:TESTED_IN {dosing:$dosing}]->(t)
                """,
                drug=drug, tid=tid, dosing=safe(row["Dosing"])
            )

            ind = safe(row["Indication"])
            if ind:
                s.run(
                    """
                    MATCH (t:Trial {trial_id:$tid}), (i:Indication {name:$ind})
                    MERGE (t)-[:TARGETS]->(i)
                    """,
                    tid=tid, ind=ind
                )

            sponsor = safe(row["Sponsor"])
            if sponsor:
                s.run(
                    """
                    MATCH (t:Trial {trial_id:$tid}), (s:Sponsor {name:$sp})
                    MERGE (t)-[:SPONSORED_BY]->(s)
                    """,
                    tid=tid, sp=sponsor
                )

            for hcol in ["Hospital 1", "Hospital 2"]:
                h = safe(row[hcol])
                if h:
                    s.run(
                        """
                        MATCH (t:Trial {trial_id:$tid}), (h:Hospital {name:$h})
                        MERGE (t)-[:CONDUCTED_AT]->(h)
                        """,
                        tid=tid, h=h
                    )

            pi = safe(row["Principal Investigator"])
            if pi:
                s.run(
                    """
                    MATCH (t:Trial {trial_id:$tid}), (r:Researcher {name:$pi})
                    MERGE (t)-[:LED_BY {role:'Principal Investigator'}]->(r)
                    """,
                    tid=tid, pi=pi
                )

            basis = safe(row["Competition Basis"])
            for ccol in ["Competitor 1", "Competitor 2"]:
                comp = safe(row[ccol])
                if comp:
                    s.run(
                        """
                        MATCH (d:Drug {name:$drug}), (c:Drug {name:$comp})
                        MERGE (d)-[:COMPETES_WITH {basis:$basis}]->(c)
                        MERGE (c)-[:COMPETES_WITH {basis:$basis}]->(d)
                        """,
                        drug=drug, comp=comp, basis=basis
                    )

        console.print(f"  [green]{len(df_trials)} trials[/green]")

        console.print("\n[bold]Verification:[/bold]")
        for label in ["Drug", "Trial", "Sponsor", "Researcher", "Hospital", "Indication"]:
            c = s.run(f"MATCH (n:{label}) RETURN count(n) AS c").single()["c"]
            console.print(f"  {label}: [yellow]{c}[/yellow]")

        rel_count = s.run("MATCH ()-[r]->() RETURN count(r) AS c").single()["c"]
        console.print(f"  Relationships: [yellow]{rel_count}[/yellow]")

    driver.close()
    console.print("\n[bold green]Database setup complete.[/bold green]")


if __name__ == "__main__":
    setup_database()
