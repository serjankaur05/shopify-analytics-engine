"""Shopify Analytics Engine: entry point.

Three pages, registered explicitly so new pages show up without restarting the app:
  Dashboard      store KPIs, trends, products, customers, RFM segments
  Data Pipeline  how the numbers are produced and tested (Airflow, Fivetran, Snowflake, dbt)
  AI Copilot     the agent that answers questions about the data (Agent Framework, Azure AI Search, MCP)
"""
import streamlit as st

from ui import apply_theme

st.set_page_config(page_title="Shopify Analytics Engine", page_icon=":material/insights:", layout="wide")
apply_theme()

nav = st.navigation([
    st.Page("views/dashboard.py", title="Dashboard", icon=":material/insights:", default=True),
    st.Page("views/pipeline.py", title="Data Pipeline", icon=":material/account_tree:", url_path="pipeline"),
    st.Page("views/copilot.py", title="AI Copilot", icon=":material/smart_toy:", url_path="copilot"),
])
nav.run()
