import streamlit as st
import json
import os
import sys

# SSL fix for Windows + Neo4j Aura - must be before any other imports
import ssl
import certifi
os.environ['SSL_CERT_FILE'] = certifi.where()
os.environ['REQUESTS_CA_BUNDLE'] = certifi.where()
ssl._create_default_https_context = ssl._create_unverified_context

from dotenv import load_dotenv
load_dotenv()

from agent import run_agent

# ── Page config ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Clinical Trial Intelligence Agent",
    page_icon="🧬",
    layout="wide",
)

# ── Styling ───────────────────────────────────────────────────────────────────
st.markdown("""
<style>
    .main-header {
        background: linear-gradient(135deg, #1F4E79, #2E86AB);
        padding: 2rem;
        border-radius: 12px;
        color: white;
        margin-bottom: 2rem;
    }
    .step-card {
        background: #f8f9fa;
        border-left: 4px solid #1F4E79;
        padding: 1rem 1.5rem;
        border-radius: 0 8px 8px 0;
        margin-bottom: 1rem;
    }
    .metric-card {
        background: white;
        border: 1px solid #e0e0e0;
        border-radius: 8px;
        padding: 1rem;
        text-align: center;
    }
    .brief-box {
        background: #f0f4f8;
        border: 1px solid #ccd6e0;
        border-radius: 8px;
        padding: 1.5rem;
        font-size: 0.95rem;
        line-height: 1.7;
    }
    .competitor-tag {
        display: inline-block;
        background: #e8f4fd;
        border: 1px solid #2E86AB;
        color: #1F4E79;
        padding: 0.2rem 0.7rem;
        border-radius: 20px;
        margin: 0.2rem;
        font-size: 0.85rem;
    }
</style>
""", unsafe_allow_html=True)

# ── Header ────────────────────────────────────────────────────────────────────
st.markdown("""
<div class="main-header">
    <h1 style="margin:0; font-size:2rem;">Healthcare Clinical Trial Intelligence Agent</h1>
    <p style="margin:0.5rem 0 0 0; opacity:0.85;">
        Graph-powered drug analysis using Neo4j + LangGraph + Groq (Llama 3.1)
    </p>
</div>
""", unsafe_allow_html=True)

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("Available Drugs")
    st.markdown("""
    Try any of these:
    - **Keytruda** (pembrolizumab)
    - **Opdivo** (nivolumab)
    - **Tecentriq** (atezolizumab)
    - **Tagrisso** (osimertinib)
    - **Leqembi** (lecanemab)
    - **Donanemab**
    - **Entresto** (sacubitril/valsartan)
    - **Farxiga** (dapagliflozin)
    - **Alpha-101**
    """)

    st.divider()
    st.caption(f"Model: {os.getenv('OPENAI_MODEL', 'llama-3.1-8b-instant')}")
    st.caption(f"Neo4j: {os.getenv('NEO4J_URI', 'Not set')}")

# ── Input ─────────────────────────────────────────────────────────────────────
col1, col2 = st.columns([3, 1])
with col1:
    drug_name = st.text_input(
        "Enter drug name or generic name",
        placeholder="e.g. Keytruda, pembrolizumab, Tagrisso...",
        label_visibility="collapsed",
    )
with col2:
    run_button = st.button("Analyze", type="primary", use_container_width=True)

# ── Run agent ─────────────────────────────────────────────────────────────────
if run_button and drug_name.strip():
    with st.spinner(f"Running 5-step pipeline for '{drug_name}'..."):
        try:
            state = run_agent(drug_name.strip())
        except Exception as e:
            st.error(f"Error running agent: {e}")
            st.stop()

    if not state.get("drug_found"):
        st.error(f"Drug '{drug_name}' not found in the database. Try one of the drugs listed in the sidebar.")
        st.stop()

    # ── Step 1: Drug info ─────────────────────────────────────────────────────
    st.markdown("### Step 1 — Drug Profile")
    drug_info = state.get("drug_info", [{}])[0]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Brand Name", drug_info.get("name", "N/A"))
    c2.metric("Generic Name", drug_info.get("generic_name", "N/A"))
    c3.metric("Approval Status", drug_info.get("approval_status", "N/A"))
    c4.metric("Approval Year", drug_info.get("approval_year", "N/A"))

    c5, c6 = st.columns(2)
    c5.metric("Mechanism", drug_info.get("mechanism", "N/A"))
    c6.metric("Therapeutic Area", drug_info.get("therapeutic_area", "N/A"))

    st.divider()

    # ── Step 2: Trials ────────────────────────────────────────────────────────
    st.markdown("### Step 2 — Clinical Trials from Neo4j")
    trials = state.get("trials", [])
    if trials:
        trial_rows = []
        for row in trials:
            t = row["trial"]
            trial_rows.append({
                "Trial ID":         t.get("trial_id", ""),
                "Title":            t.get("title", ""),
                "Phase":            t.get("phase", ""),
                "Status":           t.get("status", ""),
                "Outcome":          t.get("outcome", ""),
                "Enrollment":       t.get("enrollment", ""),
                "Primary Endpoint": t.get("primary_endpoint", ""),
                "Hazard Ratio":     t.get("hazard_ratio", ""),
                "AE Grade3+ %":     t.get("adverse_events_grade3plus_pct", ""),
                "Indication":       ", ".join(row.get("indications", [])),
                "Sponsor":          row.get("sponsor", ""),
                "Hospitals":        ", ".join(row.get("hospitals", [])),
                "Researchers":      ", ".join(row.get("researchers", [])),
            })
        st.dataframe(trial_rows, use_container_width=True)
    else:
        st.warning("No trials found.")

    st.divider()

    # ── Step 3: Competitors ───────────────────────────────────────────────────
    st.markdown("### Step 3 — Competitive Landscape")
    competitors = state.get("competitors", [])
    if competitors:
        comp_cols = st.columns(min(len(competitors), 4))
        for i, comp in enumerate(competitors):
            with comp_cols[i % 4]:
                st.markdown(f"""
                <div class="metric-card">
                    <strong>{comp['competitor_name']}</strong><br>
                    <small>{comp.get('generic_name', '')}</small><br>
                    <span style="color:#1F4E79; font-size:0.8rem;">{comp.get('mechanism', 'N/A')}</span><br>
                    <span style="color:green; font-size:0.8rem;">{comp.get('approval_status', 'N/A')}</span><br>
                    <span style="color:gray; font-size:0.75rem;">{comp.get('relationship_type', '')}</span>
                </div>
                """, unsafe_allow_html=True)
    else:
        st.info("No direct competitors found.")

    st.divider()

    # ── Step 4: Outcome stats ─────────────────────────────────────────────────
    st.markdown("### Step 4 — Success / Failure Analysis")
    stats = state.get("outcome_stats", {})

    if stats.get("drug_stats"):
        s = stats["drug_stats"][0]
        total = s.get("total_trials") or 1
        pos   = s.get("positive_trials") or 0
        rate  = round((pos / total) * 100, 1)
        hr    = s.get("avg_hazard_ratio")
        ae    = s.get("avg_ae_rate")

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Total Trials", total)
        m2.metric("Positive Trials", f"{pos} ({rate}%)")
        m3.metric("Avg Hazard Ratio", round(hr, 3) if hr else "N/A")
        m4.metric("Avg AE Rate (G3+)", f"{round(ae, 1)}%" if ae else "N/A")

    if stats.get("competitor_stats"):
        st.markdown("**Competitor Comparison**")
        comp_stat_rows = []
        for cs in stats["competitor_stats"]:
            ct  = cs.get("total_trials") or 1
            cp  = cs.get("positive_trials") or 0
            csr = round((cp / ct) * 100, 1)
            hr  = cs.get("avg_hazard_ratio")
            ae  = cs.get("avg_ae_rate")
            comp_stat_rows.append({
                "Drug":            cs["drug"],
                "Total Trials":    ct,
                "Positive Trials": cp,
                "Success Rate":    f"{csr}%",
                "Avg HR":          round(hr, 3) if hr else "N/A",
                "Avg AE (G3+)":    f"{round(ae,1)}%" if ae else "N/A",
            })
        st.dataframe(comp_stat_rows, use_container_width=True)

    if stats.get("phase_breakdown"):
        st.markdown("**Phase Breakdown**")
        phase_rows = [
            {"Phase": r["phase"], "Outcome": r["outcome"], "Count": r["count"]}
            for r in stats["phase_breakdown"]
        ]
        st.dataframe(phase_rows, use_container_width=True)

    st.divider()

    # ── Step 5: Regulatory brief ──────────────────────────────────────────────
    st.markdown("### Step 5 — AI Regulatory Strategy Brief")
    brief = state.get("regulatory_brief", "")
    if brief:
        st.markdown(brief)
        st.download_button(
            label="Download Brief as .txt",
            data=brief,
            file_name=f"{drug_name.lower().replace(' ', '_')}_regulatory_brief.txt",
            mime="text/plain",
        )
    else:
        st.warning("No brief generated.")

elif run_button and not drug_name.strip():
    st.warning("Please enter a drug name.")

else:
    # Landing state
    st.info("Enter a drug name above and click Analyze to run the full 5-step pipeline.")

    st.markdown("### How it works")
    steps = [
        ("Step 1", "Validate drug name against Neo4j graph database"),
        ("Step 2", "Retrieve all clinical trials via multi-hop graph queries"),
        ("Step 3", "Map competitive landscape using COMPETES_WITH relationships"),
        ("Step 4", "Analyze success/failure rates, hazard ratios, and AE profiles"),
        ("Step 5", "Generate AI-powered regulatory strategy brief via Groq Llama 3.1"),
    ]
    for step, desc in steps:
        st.markdown(f"""
        <div class="step-card">
            <strong>{step}</strong> — {desc}
        </div>
        """, unsafe_allow_html=True)
