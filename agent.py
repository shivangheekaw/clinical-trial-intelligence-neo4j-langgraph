"""
agent.py

LangGraph workflow — 5-step Clinical Trial Intelligence pipeline.
Uses Groq (langchain-groq) instead of OpenAI.

Steps:
    1. accept_drug_input    -- validate & normalise the drug name
    2. retrieve_trials      -- fetch trial data from Neo4j
    3. identify_competitors -- map competitive landscape via graph
    4. analyze_outcomes     -- compute success/failure metrics
    5. generate_brief       -- produce AI-powered regulatory strategy brief via Groq
"""

from __future__ import annotations

import json
import os
from typing import Any, TypedDict

from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langgraph.graph import END, START, StateGraph
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from graph_queries import ClinicalTrialGraph

load_dotenv()
console = Console()


# ---------------------------------------------------------------------------
# Shared state schema
# ---------------------------------------------------------------------------

class AgentState(TypedDict, total=False):
    raw_drug_name: str
    drug_name: str
    drug_info: list[dict]
    drug_found: bool
    trials: list[dict]
    competitors: list[dict]
    outcome_stats: dict
    regulatory_context: dict
    regulatory_brief: str
    error: str | None


# ---------------------------------------------------------------------------
# LLM  (Groq)
# ---------------------------------------------------------------------------

def get_llm() -> ChatGroq:
    return ChatGroq(
        model=os.getenv("OPENAI_MODEL", "llama-3.1-8b-instant"),   # key reused for model name
        temperature=0.3,
        api_key=os.getenv("OPENAI_API_KEY"),                        # Groq API key
        max_tokens=4096,
    )


# ---------------------------------------------------------------------------
# Graph DB instance
# ---------------------------------------------------------------------------

_graph_db: ClinicalTrialGraph | None = None


def get_graph_db() -> ClinicalTrialGraph:
    global _graph_db
    if _graph_db is None:
        _graph_db = ClinicalTrialGraph()
    return _graph_db


# ---------------------------------------------------------------------------
# Node 1 – Accept and validate drug input
# ---------------------------------------------------------------------------

def accept_drug_input(state: AgentState) -> AgentState:
    console.print(Panel("[bold blue]Step 1: Validating drug name[/bold blue]"))

    raw = state.get("raw_drug_name", "").strip()
    if not raw:
        return {**state, "error": "No drug name provided.", "drug_found": False}

    db = get_graph_db()
    results = db.find_drug(raw)

    if not results:
        return {
            **state,
            "drug_name": raw,
            "drug_info": [],
            "drug_found": False,
            "error": f"Drug '{raw}' not found in the database.",
        }

    drug_info = [r["drug"] for r in results]
    canonical_name = drug_info[0]["name"]

    console.print(f"  Found      : [yellow]{canonical_name}[/yellow] ({drug_info[0].get('generic_name','N/A')})")
    console.print(f"  Mechanism  : [cyan]{drug_info[0].get('mechanism','N/A')}[/cyan]")
    console.print(f"  Area       : [green]{drug_info[0].get('therapeutic_area','N/A')}[/green]")
    console.print(f"  Status     : [magenta]{drug_info[0].get('approval_status','N/A')}[/magenta]")

    return {**state, "drug_name": canonical_name, "drug_info": drug_info, "drug_found": True}


# ---------------------------------------------------------------------------
# Node 2 – Retrieve clinical trials
# ---------------------------------------------------------------------------

def retrieve_trials(state: AgentState) -> AgentState:
    if not state.get("drug_found"):
        return state

    console.print(Panel("[bold blue]Step 2: Retrieving clinical trials from Neo4j[/bold blue]"))

    db = get_graph_db()
    trials = db.get_trials_for_drug(state["drug_name"])

    if not trials:
        console.print("  [yellow]No trials found.[/yellow]")
        return {**state, "trials": []}

    table = Table(title=f"Trials for {state['drug_name']}", show_lines=True)
    table.add_column("Trial ID",  style="cyan",    no_wrap=True)
    table.add_column("Phase",     style="magenta")
    table.add_column("Status")
    table.add_column("Outcome",   style="green")
    table.add_column("Indication")
    table.add_column("Sponsor")

    for row in trials:
        t = row["trial"]
        table.add_row(
            t.get("trial_id", ""),
            t.get("phase", ""),
            t.get("status", ""),
            t.get("outcome", ""),
            ", ".join(row.get("indications", [])),
            row.get("sponsor") or "",
        )

    console.print(table)
    return {**state, "trials": trials}


# ---------------------------------------------------------------------------
# Node 3 – Identify competitor drugs
# ---------------------------------------------------------------------------

def identify_competitors(state: AgentState) -> AgentState:
    if not state.get("drug_found"):
        return state

    console.print(Panel("[bold blue]Step 3: Mapping competitive landscape[/bold blue]"))

    db = get_graph_db()
    competitors = db.get_competitor_drugs(state["drug_name"])

    # Deduplicate by competitor name
    seen: set[str] = set()
    unique: list[dict] = []
    for c in competitors:
        key = c["competitor_name"]
        if key not in seen:
            seen.add(key)
            unique.append(c)

    console.print(f"  Found [yellow]{len(unique)}[/yellow] unique competitors:")
    for c in unique:
        console.print(
            f"    - [cyan]{c['competitor_name']}[/cyan] "
            f"({c.get('mechanism','N/A')}) "
            f"[[{c.get('relationship_type','')}]]"
        )

    return {**state, "competitors": unique}


# ---------------------------------------------------------------------------
# Node 4 – Analyze outcome statistics
# ---------------------------------------------------------------------------

def analyze_outcomes(state: AgentState) -> AgentState:
    if not state.get("drug_found"):
        return state

    console.print(Panel("[bold blue]Step 4: Analyzing success/failure rates[/bold blue]"))

    db = get_graph_db()
    stats = db.get_outcome_stats(state["drug_name"])

    if stats["drug_stats"]:
        s      = stats["drug_stats"][0]
        total  = s.get("total_trials") or 1
        pos    = s.get("positive_trials") or 0
        rate   = round((pos / total) * 100, 1)

        console.print(f"  [bold]{state['drug_name']}[/bold]")
        console.print(f"    Total trials : [yellow]{total}[/yellow]")
        console.print(f"    Positive     : [green]{pos}[/green]  ({rate}%)")
        hr = s.get("avg_hazard_ratio")
        ae = s.get("avg_ae_rate")
        console.print(f"    Avg HR       : [cyan]{round(hr,3) if hr else 'N/A'}[/cyan]")
        console.print(f"    Avg AE (G3+) : [red]{round(ae,1) if ae else 'N/A'}%[/red]")

    if stats["competitor_stats"]:
        console.print("\n  [bold]Competitor comparison:[/bold]")
        for cs in stats["competitor_stats"]:
            ct  = cs.get("total_trials") or 1
            cp  = cs.get("positive_trials") or 0
            csr = round((cp / ct) * 100, 1)
            hr  = cs.get("avg_hazard_ratio")
            console.print(
                f"    {cs['drug']}: {cp}/{ct} positive ({csr}%), "
                f"avg HR={round(hr,3) if hr else 'N/A'}"
            )

    return {**state, "outcome_stats": stats}


# ---------------------------------------------------------------------------
# Node 5 – Generate regulatory strategy brief via Groq
# ---------------------------------------------------------------------------

_BRIEF_SYSTEM_PROMPT = """
You are a senior pharmaceutical regulatory strategist with 20+ years of experience
advising biotech and pharma companies on FDA, EMA, and global regulatory submissions.

You will receive structured clinical trial graph data about a drug and its competitive
landscape. Produce a concise, professional Regulatory Strategy Brief that a VP of
Regulatory Affairs could present to an executive committee.

Structure the brief with these sections:
1. Executive Summary (2-3 sentences)
2. Drug Profile
3. Clinical Evidence Summary
4. Competitive Intelligence
5. Regulatory Pathway Recommendations
6. Risk Assessment
7. Strategic Opportunities

Be specific, data-driven, and actionable. Reference trial IDs and exact metrics
where available. Do not invent data that is not present in the input.
"""


def generate_brief(state: AgentState) -> AgentState:
    if not state.get("drug_found"):
        return {**state, "regulatory_brief": f"Error: {state.get('error','Drug not found.')}"}

    console.print(Panel("[bold blue]Step 5: Generating regulatory strategy brief via Groq[/bold blue]"))

    db = get_graph_db()
    regulatory_context = db.get_regulatory_context(state["drug_name"])

    context_payload = {
        "drug_info": state.get("drug_info", []),
        "trials": [
            {
                "trial_id":                          r["trial"].get("trial_id"),
                "title":                             r["trial"].get("title"),
                "phase":                             r["trial"].get("phase"),
                "status":                            r["trial"].get("status"),
                "outcome":                           r["trial"].get("outcome"),
                "enrollment":                        r["trial"].get("enrollment"),
                "primary_endpoint":                  r["trial"].get("primary_endpoint"),
                "overall_survival_months":           r["trial"].get("overall_survival_months"),
                "hazard_ratio":                      r["trial"].get("hazard_ratio"),
                "p_value":                           r["trial"].get("p_value"),
                "adverse_events_grade3plus_pct":     r["trial"].get("adverse_events_grade3plus_pct"),
                "indications":                       r.get("indications", []),
                "sponsor":                           r.get("sponsor"),
                "hospitals":                         r.get("hospitals", []),
                "researchers":                       r.get("researchers", []),
            }
            for r in state.get("trials", [])
        ],
        "competitors":          state.get("competitors", []),
        "outcome_stats":        state.get("outcome_stats", {}),
        "regulatory_context":   regulatory_context,
    }

    llm = get_llm()
    user_msg = (
        f"Generate a Regulatory Strategy Brief for: {state['drug_name']}\n\n"
        f"Graph-retrieved data:\n{json.dumps(context_payload, indent=2, default=str)}"
    )

    response = llm.invoke([
        {"role": "system", "content": _BRIEF_SYSTEM_PROMPT},
        {"role": "user",   "content": user_msg},
    ])

    brief = response.content
    console.print(Panel(
        brief,
        title=f"Regulatory Strategy Brief - {state['drug_name']}",
        expand=True,
    ))

    return {**state, "regulatory_context": regulatory_context, "regulatory_brief": brief}


# ---------------------------------------------------------------------------
# Conditional routing
# ---------------------------------------------------------------------------

def route_after_validation(state: AgentState) -> str:
    return "continue" if state.get("drug_found") else "abort"


def abort_node(state: AgentState) -> AgentState:
    console.print(f"[bold red]Agent aborted:[/bold red] {state.get('error','Unknown error')}")
    return state


# ---------------------------------------------------------------------------
# Build & compile the LangGraph workflow
# ---------------------------------------------------------------------------

def build_workflow() -> StateGraph:
    wf = StateGraph(AgentState)

    wf.add_node("accept_drug_input",   accept_drug_input)
    wf.add_node("retrieve_trials",     retrieve_trials)
    wf.add_node("identify_competitors",identify_competitors)
    wf.add_node("analyze_outcomes",    analyze_outcomes)
    wf.add_node("generate_brief",      generate_brief)
    wf.add_node("abort",               abort_node)

    wf.add_edge(START, "accept_drug_input")
    wf.add_conditional_edges(
        "accept_drug_input",
        route_after_validation,
        {"continue": "retrieve_trials", "abort": "abort"},
    )
    wf.add_edge("retrieve_trials",      "identify_competitors")
    wf.add_edge("identify_competitors", "analyze_outcomes")
    wf.add_edge("analyze_outcomes",     "generate_brief")
    wf.add_edge("generate_brief",       END)
    wf.add_edge("abort",                END)

    return wf


def run_agent(drug_name: str) -> AgentState:
    """Entry point: run the full 5-step pipeline for a given drug name."""
    app = build_workflow().compile()
    return app.invoke({"raw_drug_name": drug_name})
