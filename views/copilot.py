"""AI Copilot page: the agent that answers questions about this store's data.

Two builds of the same agent are described here: the Azure version (C#, Microsoft
Agent Framework, Foundry, Azure AI Search) and the original open-source version
(Python, Ollama) that it was rebuilt from. Nothing on this page calls a model, so it
costs nothing to view; every figure comes from the linked code and CI runs.
"""
import os
import sys

import pandas as pd
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ui import REPO, card, footer, page_header, section

AZURE_CODE = f"{REPO}/tree/main/azure-copilot"
AZURE_CI = f"{REPO}/actions/workflows/azure-copilot.yml"
AGENT_CODE = f"{REPO}/tree/main/agent"

# ── Header ──
page_header(
    "Ask the data",
    "AI Copilot",
    "An agent that answers plain-English questions about this store, such as revenue by year, what counts as a VIP "
    "customer, or which segment is shrinking. It looks up definitions, writes and runs SQL on the warehouse, and asks "
    f"a person before it pulls out individual customers. <a href='{AZURE_CODE}'>Code on GitHub</a>",
)

c1, c2, c3, c4 = st.columns(4)
c1.markdown(card("Agent framework", "Agent Framework", "Microsoft Agent Framework · C# / .NET 10 · planner + 2 workers"),
            unsafe_allow_html=True)
c2.markdown(card("Models", "Azure OpenAI", "gpt-4.1-mini (chat) · text-embedding-3-small, in Microsoft Foundry"),
            unsafe_allow_html=True)
c3.markdown(card("Knowledge base", "Azure AI Search", "16 definition sections · hybrid keyword + vector search"),
            unsafe_allow_html=True)
c4.markdown(card("Tests in CI", "16 C# · 4 Python", "includes a live C# → Python MCP round trip", "ok"),
            unsafe_allow_html=True)

# ── How it works ──
section("How a question is answered", "Planner and Workers")

st.graphviz_chart("""
digraph {
  rankdir=TB; bgcolor="transparent"; nodesep=0.5; ranksep=0.45;
  node [shape=box, style="rounded,filled", fillcolor="#0c1c28", color="#2a4a5e", fontcolor="#e6f1f5", fontname="Archivo", fontsize=13, margin="0.2,0.08"];
  edge [color="#6c8796", fontname="Archivo", fontsize=11, fontcolor="#8aa3b1"];
  you [label="Your question", fillcolor="#0f3440", color="#7fe7f2"];
  planner [label="Planner agent\\nplans the steps", fillcolor="#0f3440", color="#7fe7f2"];
  docs [label="Docs researcher"];
  sql [label="SQL analyst"];
  search [label="Azure AI Search\\nhybrid search"];
  mcp [label="MCP server (Python)\\nlist_tables · describe_table · run_sql"];
  gate [label="Approval gate\\ncustomer-level rows?", fillcolor="#3a2a1c", color="#e8857a"];
  wh [label="DuckDB warehouse\\nsame dbt models as Snowflake"];
  you -> planner;
  planner -> docs [label="definitions"];
  planner -> sql [label="numbers"];
  docs -> search;
  sql -> gate [label="run_sql"];
  gate -> mcp [label="approved or aggregate"];
  sql -> mcp [label="schema"];
  mcp -> wh [label="read-only"];
}
""", width="content")

st.markdown("""
<p class='note'>The <b>planner</b> breaks a question into steps and hands them to two worker agents, which it calls as tools.
The <b>docs researcher</b> looks up business definitions ("what counts as revenue?") in Azure AI Search, so the agent
grounds terms instead of guessing. The <b>SQL analyst</b> inspects the tables and writes DuckDB SQL through the
project's existing <b>Model Context Protocol</b> server: the C# agent starts the Python server and uses its tools,
so the same tools serve both builds.</p>
""", unsafe_allow_html=True)

# ── Safety ──
section("Guardrails", "Human in the Loop")

g1, g2 = st.columns(2)
g1.markdown(card(
    "Approval gate (C#)", "Asks first for customer rows",
    "Queries that list customer IDs or use SELECT * on customer tables pause for a person's yes or no. "
    "Counts, sums and averages run straight away.", "warn"), unsafe_allow_html=True)
g2.markdown(card(
    "SQL guardrail (Python MCP server)", "Read-only, always",
    "Anything that is not a single SELECT is blocked, even after approval: no writes, no file or network access "
    "from SQL, and each role only sees its own tables.", "ok"), unsafe_allow_html=True)

st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)
gate = pd.DataFrame([
    ["select count(*) from marts.dim_customers", "runs", "aggregate"],
    ["select segment, count(*), avg(monetary) from marts.customer_rfm group by segment", "runs", "aggregate"],
    ["select customer_id, lifetime_value from marts.dim_customers order by 2 desc limit 10", "asks first",
     "returns individual customers"],
    ["select * from marts.customer_rfm", "asks first", "returns individual customers"],
    ["delete from marts.fct_orders", "blocked", "not a read-only SELECT"],
], columns=["Query the agent writes", "What happens", "Why"])
st.dataframe(gate, width="stretch", hide_index=True)
st.markdown(f"<p class='note'>Each row above is a test case in CI. <a href='{AZURE_CI}'>Test runs</a></p>",
            unsafe_allow_html=True)

# ── Two builds ──
section("Same agent, two stacks", "Azure vs Open Source")

builds = pd.DataFrame([
    ["Language", "C# / .NET 10", "Python"],
    ["Agent framework", "Microsoft Agent Framework (planner + workers)", "Hand-written tool-calling loop"],
    ["Models", "Azure OpenAI in Microsoft Foundry", "Qwen2.5 1.5B / 3B / 7B on Ollama (runs on CPU)"],
    ["Knowledge search", "Azure AI Search, hybrid keyword + vector", "Chroma vector database"],
    ["Tools", "Same MCP server, reused over stdio", "MCP server"],
    ["Measured result", "Running end to end on Azure; evaluation next",
     "Accuracy raised from 44% to 70% on the eval set; routing hit 74% at 3.9× faster median responses"],
], columns=["", "Azure build", "Open-source build"])
st.dataframe(builds, width="stretch", hide_index=True)

st.markdown(f"""
<p class='note'>The open-source build came first and set the evaluation baseline. The Azure build reuses its MCP server
and knowledge base and adds a planner/worker design and the approval gate.
<a href='{AZURE_CODE}'>Azure build</a> · <a href='{AGENT_CODE}'>Open-source build</a></p>
""", unsafe_allow_html=True)

footer()
