Shopify Ops Copilot on Azure
============================

The same Shopify analytics agent as agent/, rebuilt on Microsoft's agent stack:

  - Microsoft Agent Framework (C#/.NET 10): a planner agent that calls two worker agents
    as tools, a SQL analyst and a docs researcher
  - Azure OpenAI models hosted in a Microsoft Foundry resource
  - Azure AI Search: hybrid keyword + vector search over the knowledge base
  - Model Context Protocol: the C# agent reuses the existing Python MCP server
    (agent/shopify_agent/server.py) for list_tables, describe_table and run_sql
  - Human-in-the-loop approval: any query that returns individual customers pauses
    and asks a person before it runs; aggregates run straight away
  - Defence in depth: the Python server still blocks anything that is not a
    read-only SELECT, even after approval

How a question flows
--------------------
  you -> planner
           |- docs_researcher -> search_docs -> Azure AI Search (hybrid)
           '- sql_analyst -> list_tables / describe_table / run_sql -> MCP (stdio) -> DuckDB warehouse
                                                         '- approval gate for customer-level rows

Layout
------
  src/ShopifyCopilot/          the C# copilot (Program.cs, CopilotAgents.cs, GatedSql.cs, DocsSearch.cs)
  tests/ShopifyCopilot.Tests/  xUnit tests, including a smoke test that starts the real
                               Python MCP server and calls it from C#
  indexer/index_docs.py        loads agent/knowledge/*.txt into Azure AI Search with embeddings
  setup/azure_setup.sh         creates the Azure resources with the Azure CLI

Run it
------
  1. Install the .NET 10 SDK, Python 3.12 and the Azure CLI; then `az login`.
  2. Build the warehouse once (from the repo root):
       pip install -r pipeline/requirements.txt -r agent/requirements.txt
       python pipeline/load_raw.py --target duckdb
       cd pipeline/dbt && dbt build --profiles-dir . --target dev && cd ../..
  3. Create the Azure resources and copy the exports it prints:
       bash azure-copilot/setup/azure_setup.sh
  4. Load the knowledge base into Azure AI Search:
       pip install -r azure-copilot/indexer/requirements.txt
       python azure-copilot/indexer/index_docs.py
  5. Start the copilot:
       export DUCKDB_PATH=$PWD/warehouse.duckdb AGENT_DIR=$PWD/agent
       dotnet run --project azure-copilot/src/ShopifyCopilot

Tests
-----
  dotnet test azure-copilot/tests/ShopifyCopilot.Tests
  cd azure-copilot/indexer && pytest
  CI (.github/workflows/azure-copilot.yml) builds the warehouse and runs the C#/Python
  MCP smoke test too. No Azure account is needed for the tests.

Cost
----
  Azure AI Search runs on the free tier. Model calls use your Azure for Students credit.
  Delete everything when you are done:  az group delete -n shopify-copilot-rg

Next steps
----------
  - Host the planner in Microsoft Foundry Agent Service
  - Run agent/eval/questions.yaml against this copilot and compare with the
    open-source models (44% -> 70% baseline)
  - Azure AI Content Safety and prompt-injection tests
  - A React chat UI deployed to Azure Container Apps with GitHub Actions
