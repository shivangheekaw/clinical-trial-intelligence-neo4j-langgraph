"""
main.py

CLI for the Healthcare Clinical Trial Intelligence Agent.

Commands:
    python main.py run "Keytruda"
    python main.py run "pembrolizumab" --output brief.txt
    python main.py list-drugs
    python main.py setup-db
    python main.py show-graph "Keytruda"
    python main.py excel-preview
"""

import os
from pathlib import Path

import typer
from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

load_dotenv()
app     = typer.Typer(help="Healthcare Clinical Trial Intelligence Agent (Groq + Neo4j + Excel)")
console = Console()

EXCEL_PATH = "clinical_trials_data.xlsx"


@app.command()
def run(
    drug_name: str = typer.Argument(..., help="Drug brand or generic name to analyse"),
    output: str    = typer.Option(None, "--output", "-o", help="Save brief to a text file"),
):
    """Run the full 5-step clinical trial intelligence pipeline for a drug."""
    from agent import run_agent

    console.print(Panel(
        f"[bold cyan]Healthcare Clinical Trial Intelligence Agent[/bold cyan]\n"
        f"Model    : [yellow]{os.getenv('OPENAI_MODEL','llama-3.1-8b-instant')}[/yellow] via Groq\n"
        f"Drug     : [yellow]{drug_name}[/yellow]",
        expand=False,
    ))

    final_state = run_agent(drug_name)

    if output and final_state.get("regulatory_brief"):
        Path(output).write_text(final_state["regulatory_brief"], encoding="utf-8")
        console.print(f"\n[green]Brief saved to:[/green] {output}")

    return final_state


@app.command("setup-db")
def setup_db(
    excel: str = typer.Option(EXCEL_PATH, "--excel", "-e",
                               help="Path to the Excel data source"),
):
    """Create Neo4j schema and load data from the Excel file."""
    import db_setup
    db_setup.EXCEL_PATH = excel
    db_setup.setup_database()


@app.command("generate-excel")
def generate_excel(
    output: str = typer.Option(EXCEL_PATH, "--output", "-o",
                                help="Output path for the Excel file"),
):
    """(Re)generate the clinical_trials_data.xlsx seed file."""
    import create_excel_data
    create_excel_data.OUTPUT_PATH = output
    create_excel_data.create_excel()
    console.print(f"[green]Excel file created:[/green] {output}")


@app.command("excel-preview")
def excel_preview(
    excel: str = typer.Option(EXCEL_PATH, "--excel", "-e",
                               help="Path to the Excel data source"),
):
    """Print a summary of every sheet in the Excel data file."""
    import pandas as pd
    xl = pd.ExcelFile(excel)
    for sheet in xl.sheet_names:
        df = pd.read_excel(excel, sheet_name=sheet)
        table = Table(title=f"[bold]{sheet}[/bold]  ({len(df)} rows)", show_lines=True)
        for col in df.columns:
            table.add_column(str(col), style="cyan", no_wrap=False, max_width=25)
        for _, row in df.head(4).iterrows():
            table.add_row(*[str(v) if v is not None else "" for v in row])
        console.print(table)
        console.print()


@app.command("list-drugs")
def list_drugs():
    """List all drugs currently in the Neo4j database."""
    from graph_queries import ClinicalTrialGraph
    db = ClinicalTrialGraph()
    with db.driver.session() as session:
        rows = list(session.run(
            """
            MATCH (d:Drug)
            OPTIONAL MATCH (d)-[:TESTED_IN]->(t:Trial)
            RETURN d.name AS name, d.generic_name AS generic,
                   d.therapeutic_area AS area, d.approval_status AS status,
                   count(t) AS trial_count
            ORDER BY d.therapeutic_area, d.name
            """
        ))
    table = Table(title="Drugs in Neo4j", show_lines=True)
    table.add_column("Brand Name",     style="cyan")
    table.add_column("Generic Name")
    table.add_column("Therapeutic Area", style="green")
    table.add_column("Approval Status",  style="yellow")
    table.add_column("Trials", justify="right", style="magenta")
    for row in rows:
        table.add_row(row["name"], row["generic"] or "", row["area"] or "",
                      row["status"] or "", str(row["trial_count"]))
    console.print(table)
    db.close()


@app.command("show-graph")
def show_graph(
    drug_name: str = typer.Argument(..., help="Drug name to visualise relationships for"),
):
    """Print a text-based 2-hop graph neighbourhood for a drug."""
    from graph_queries import ClinicalTrialGraph
    db = ClinicalTrialGraph()
    with db.driver.session() as session:
        paths = list(session.run(
            "MATCH path = (d:Drug)-[*1..2]-(n) WHERE toLower(d.name) CONTAINS toLower($name) "
            "RETURN path LIMIT 60",
            name=drug_name,
        ))

    if not paths:
        console.print(f"[red]No relationships found for '{drug_name}'.[/red]")
        db.close()
        return

    console.print(Panel(f"[bold]Graph neighbourhood:[/bold] {drug_name}"))
    seen: set[str] = set()
    for record in paths:
        path  = record["path"]
        nodes = path.nodes
        rels  = path.relationships
        for i, rel in enumerate(rels):
            s_name = (dict(nodes[i]).get("name") or dict(nodes[i]).get("trial_id") or "?")
            e_name = (dict(nodes[i+1]).get("name") or dict(nodes[i+1]).get("trial_id") or "?")
            s_lbl  = list(nodes[i].labels)[0]
            e_lbl  = list(nodes[i+1].labels)[0]
            key    = f"{s_name}--{rel.type}--{e_name}"
            if key in seen:
                continue
            seen.add(key)
            console.print(
                f"  [cyan]({s_lbl}) {s_name}[/cyan]"
                f" --[yellow]{rel.type}[/yellow]--> "
                f"[green]({e_lbl}) {e_name}[/green]"
            )
    db.close()


if __name__ == "__main__":
    app()
