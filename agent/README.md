# Analytics agent: MCP tools, RAG, guardrails, model routing, evaluation

A tool-calling agent that answers business questions about the Shopify
warehouse built by this repo's ELT pipeline ("What share of revenue comes from
Champions?", "What does the win_back audience mean?"). It runs on open-source
models (Qwen2.5 1.5B and 3B through Ollama), and every answer is scored.

```
question ──► input guardrail ──► router (small / large model)
                                     │
                                     ▼
                         LLM (OpenAI-compatible API) ◄──┐
                                     │ tool calls       │ results
                                     ▼                  │
                    MCP server (stdio) ─────────────────┘
                     ├─ search_docs     Chroma vector DB over the knowledge base
                     ├─ list_tables     tables the caller's role may read
                     ├─ describe_table  columns and types
                     └─ run_sql         SQL guardrail ─► DuckDB warehouse (read-only)
every model call and tool call ──► JSONL trace (latency, tokens, tool status)
```

## Pieces

| File | What it does |
|---|---|
| `shopify_agent/server.py` | **MCP server** (MCP Python SDK) exposing four tools over stdio. Opens DuckDB read-only with external file and network access disabled. |
| `shopify_agent/guardrails.py` | **Input guard**: refuses destructive commands and instruction overrides before any model call. **SQL guard**: parses every query with sqlglot and allows one read-only `SELECT` over the caller's role's tables (analyst: all marts; marketing: audiences and monthly revenue). Blocks DDL/DML, multi-statement payloads, file readers like `read_csv`, `ATTACH`, `COPY`, `PRAGMA`, raw and staging tables, and caps results at 200 rows. |
| `shopify_agent/retrieval.py` | **RAG**: splits `knowledge/*.md` (metric definitions, RFM segments, audiences, data-quality notes, table docs) into sections, embeds them with `nomic-embed-text`, and stores them in **Chroma**. |
| `shopify_agent/router.py` | **Model routing**: rule-based complexity check (shares, growth, comparisons, exclusions, definitions) sends hard questions to the larger model and the rest to the smaller, faster one. |
| `shopify_agent/agent.py` | Agent loop: input guard, route, then up to 8 rounds of tool calls through an **MCP client**, with a **JSONL trace** of each model and tool call. Works with any OpenAI-compatible endpoint (Ollama, vLLM, OpenAI). |
| `eval/questions.yaml`, `eval/run_eval.py` | **Evaluation**: 27 questions (simple, complex, definition, guardrail). Numeric answers are checked against reference SQL on the same warehouse. Scores accuracy, **groundedness** (every number in the answer must come from a tool result, so made-up numbers count as hallucinations), tool errors, completion, guardrail pass rate, latency and tokens, per model and for the router. |
| `tests/test_agent.py` | 33 unit tests with no model: guardrails, retrieval, router, scoring, the MCP server, and the full agent loop driven by a scripted LLM. |

CI (`.github/workflows/agent.yml`) builds the warehouse with dbt, runs the unit
tests, starts Ollama on the runner's CPU, and runs the full evaluation. Results
are published to the `agent-results` branch.

## Run it locally

```bash
pip install -r pipeline/requirements.txt -r agent/requirements.txt
python pipeline/load_raw.py --target duckdb && (cd pipeline/dbt && dbt build --profiles-dir . --target dev)
ollama pull qwen2.5:1.5b && ollama pull qwen2.5:3b && ollama pull nomic-embed-text
cd agent
export DUCKDB_PATH=$PWD/../warehouse.duckdb
pytest tests
python eval/run_eval.py --models qwen2.5:1.5b qwen2.5:3b
```

## Results

Pending the first CI run.
