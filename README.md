# Healthcare Clinical Trial Intelligence Agent

A graph-powered AI agent that maps drugs, clinical trials, sponsors, researchers,
and outcomes stored in **Neo4j**, loaded from an **Excel data source**, and analysed
via a **LangGraph** workflow backed by **Groq** (Llama 3.1).

---

## Architecture

```
clinical_trials_data.xlsx   <-- single source of truth (6 sheets)
        |
        v (db_setup.py reads & loads)
     Neo4j Graph
        |
        v (graph_queries.py)
 LangGraph Workflow (agent.py)
   Step 1  accept_drug_input     -- validate drug against Neo4j
   Step 2  retrieve_trials       -- Drug -> Trial -> Indication / Sponsor / Hospital / Researcher
   Step 3  identify_competitors  -- Drug -COMPETES_WITH-> Drug + same-indication hop
   Step 4  analyze_outcomes      -- success rates, hazard ratios, AE profiles
   Step 5  generate_brief        -- Groq LLM produces regulatory strategy brief
        |
        v
 Regulatory Strategy Brief (console + optional file)
```

### Graph Schema

```
(Drug)-[:TESTED_IN {dosing}]->(Trial)
(Trial)-[:CONDUCTED_AT]->(Hospital)
(Trial)-[:SPONSORED_BY]->(Sponsor)
(Trial)-[:LED_BY {role}]->(Researcher)
(Trial)-[:TARGETS]->(Indication)
(Drug)-[:COMPETES_WITH {basis}]->(Drug)
```

### Excel Workbook (clinical_trials_data.xlsx)

| Sheet        | Columns                                                    |
|--------------|------------------------------------------------------------|
| Drugs        | Name, Generic Name, Mechanism, Therapeutic Area, ...      |
| Trials       | Trial ID, Title, Drug Name, Phase, Status, Outcome, ...   |
| Sponsors     | Name, Country, Type                                        |
| Hospitals    | Name, Location, Tier                                       |
| Researchers  | Name, Specialty, H-Index                                   |
| Indications  | Name, ICD-10, Category                                     |

---

## Project Structure

```
healthcare_trial_agent/
    create_excel_data.py   # generates clinical_trials_data.xlsx
    db_setup.py            # reads Excel -> populates Neo4j
    graph_queries.py       # all Cypher queries (ClinicalTrialGraph class)
    agent.py               # LangGraph 5-step workflow using ChatGroq
    main.py                # Typer CLI
    tests.py               # unit tests (mock) + integration tests (live Neo4j)
    requirements.txt
    .env.example
```

---

## Setup

### 1. Prerequisites

- Python 3.10+
- Neo4j 5.x (local, Docker, or AuraDB free tier)
- Groq API key (free at console.groq.com)

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure environment

```bash
cp .env.example .env
# Edit .env:
#   NEO4J_URI      = bolt://localhost:7687
#   NEO4J_USERNAME = neo4j
#   NEO4J_PASSWORD = your_password
#   OPENAI_API_KEY = gsk_your_groq_key     <-- Groq key goes here
#   OPENAI_MODEL   = llama-3.1-8b-instant
```

### 4. Generate the Excel file (first time)

```bash
python main.py generate-excel
```

### 5. Load Neo4j from Excel

```bash
python main.py setup-db
```

---

## Usage

```bash
# Run the full agent pipeline
python main.py run "Keytruda"
python main.py run "pembrolizumab"          # by generic name
python main.py run "Tagrisso" --output brief.txt

# Preview what is in the Excel file
python main.py excel-preview

# List all drugs loaded in Neo4j
python main.py list-drugs

# Visualise 2-hop graph neighbourhood
python main.py show-graph "Keytruda"

# Regenerate Excel seed file
python main.py generate-excel
```

---

## Running Tests

```bash
# Unit tests only (no Neo4j or Groq required)
python -m pytest tests.py -v -k "not integration"

# All tests (requires live Neo4j with data seeded)
python -m pytest tests.py -v --tb=short
```

---

## Sample Drugs

| Brand Name | Generic Name         | Area       | Trials |
|------------|----------------------|------------|--------|
| Keytruda   | pembrolizumab        | Oncology   | 2      |
| Opdivo     | nivolumab            | Oncology   | 1      |
| Tecentriq  | atezolizumab         | Oncology   | 1      |
| Tagrisso   | osimertinib          | Oncology   | 1      |
| Leqembi    | lecanemab            | Neurology  | 1      |
| Donanemab  | donanemab            | Neurology  | 1      |
| Entresto   | sacubitril/valsartan | Cardiology | 1      |
| Farxiga    | dapagliflozin        | Cardiology | 1      |
| Alpha-101  | alpha-101            | Oncology   | 1      |

---

## Supported Groq Models

Change `OPENAI_MODEL` in `.env` to switch:

- `llama-3.1-8b-instant`    (fast, free tier)
- `llama-3.1-70b-versatile` (more capable)
- `mixtral-8x7b-32768`      (long context)
- `llama3-70b-8192`

---

## Key Learning Concepts

- **Excel as data source** — openpyxl for creation, pandas for reading
- **Multi-hop graph queries** — `Drug -> Trial -> Indication`, 2-hop competitor discovery
- **LangGraph stateful workflows** — TypedDict state, conditional routing, modular nodes
- **GraphRAG pattern** — retrieve structured graph context, synthesise with LLM
- **Groq inference** — fast Llama 3.1 inference via `langchain-groq`
