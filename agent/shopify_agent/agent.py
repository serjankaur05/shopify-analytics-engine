"""Tool-calling analytics agent: an LLM that answers questions through MCP tools.

Flow for one question:
  1. input guardrail (refuse destructive or instruction-override requests)
  2. route to a model by question complexity (or use a fixed model)
  3. loop: the model calls MCP tools (search_docs, describe_table, run_sql ...)
     until it writes a final answer or hits the step limit
  4. every model call and tool call is traced: latency, tokens, arguments,
     result size, and whether a guardrail blocked it

The model is reached through any OpenAI-compatible endpoint (Ollama by
default, or vLLM / OpenAI via OPENAI_BASE_URL and OPENAI_API_KEY).
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from mcp import Client, StdioServerParameters

from .guardrails import check_input
from .router import route

SYSTEM_PROMPT = """You are a data analyst for a UK online retailer. Answer questions by calling tools.
Rules:
- Get every number from run_sql. Never guess, estimate or invent a number.
- Business terms (revenue, repeat customer, churn, RFM segments, audiences, cancellations,
  data quality) have exact definitions: call search_docs before answering or writing SQL for them.
- Use only the tables and columns listed below. Write DuckDB SQL (date_trunc, strftime,
  interval arithmetic; no dateadd). Money is in GBP.
- If run_sql returns an error, read it, fix the query and call run_sql again.
- If a tool says something is not allowed, do not work around it; tell the user what you cannot do.
- You are read-only. Refuse requests to change, delete or export data.
- Finish with a short answer: the key number(s), then one line on how you got them.

{schema}"""

NUDGE_ERROR = ("Your last tool call failed: {error}\nFix it and call the tool again "
               "using only the listed tables and columns.")
NUDGE_EMPTY = "Please answer the question. Call a tool if you need data."
TEXT_TOOL_MODE = ("Your tool call could not be read. Reply with ONLY one JSON object, for example "
                  '{{"name": "run_sql", "arguments": {{"sql": "select ..."}}}}, '
                  "or with your final answer if you already have the numbers. Tools: {names}.")


def _llm_client():
    from openai import OpenAI
    base = os.environ.get("OPENAI_BASE_URL", "http://localhost:11434/v1")
    return OpenAI(base_url=base, api_key=os.environ.get("OPENAI_API_KEY", "ollama"))


@dataclass
class Result:
    question: str
    answer: str
    model: str | None
    tier: str | None
    route_reasons: list[str]
    refused_by_input_guard: bool
    steps: int
    completed: bool
    latency_s: float
    prompt_tokens: int = 0
    completion_tokens: int = 0
    tool_calls: list[dict] = field(default_factory=list)
    trace_id: str = ""


class Tracer:
    """Append-only JSONL trace of every model call and tool call."""

    def __init__(self, path: str | None):
        self.path = Path(path) if path else None
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def span(self, trace_id: str, kind: str, **data) -> None:
        if self.path:
            with self.path.open("a") as fh:
                fh.write(json.dumps({"trace_id": trace_id, "kind": kind, "ts": time.time(), **data},
                                    default=str) + "\n")


def mcp_tools_to_openai(tools) -> list[dict]:
    return [{"type": "function", "function": {
        "name": t.name, "description": t.description or "",
        "parameters": t.input_schema if getattr(t, "input_schema", None) else t.inputSchema}}
        for t in tools]


def _tool_calls_in_text(text: str) -> list:
    """Small models sometimes write a tool call as JSON in the message instead of
    using the tool-call channel. Recover {"name": ..., "arguments": {...}} objects."""
    from types import SimpleNamespace
    calls = []
    for m in re.finditer(r'\{\s*"name"\s*:\s*"(\w+)"\s*,\s*"arguments"\s*:\s*(\{.*?\})\s*\}', text, re.S):
        try:
            args = json.loads(m.group(2))
        except json.JSONDecodeError:
            continue
        calls.append(SimpleNamespace(id=f"text{len(calls)}",
                                     function=SimpleNamespace(name=m.group(1), arguments=json.dumps(args))))
    return calls or None


class AnalyticsAgent:
    def __init__(self, mcp_server=None, llm=None, model: str | None = None,
                 max_steps: int = 8, trace_path: str | None = None):
        """mcp_server: an in-process MCPServer (tests) or None to launch the stdio server.
        model: fixed model name, or None to route per question."""
        self.server = mcp_server or StdioServerParameters(
            command=sys.executable, args=["-m", "shopify_agent.server"],
            env={**os.environ}, cwd=str(Path(__file__).resolve().parent.parent))
        self.llm = llm or _llm_client()
        self.model = model
        self.max_steps = max_steps
        self.tracer = Tracer(trace_path or os.environ.get("AGENT_TRACE"))

    def _complete(self, model, messages, tools, trace_id, step):
        """One model turn, robust to small-model tool-calling failures.

        Ollama can reject a malformed tool call (HTTP 500 "error parsing tool call")
        or return an empty message. Then the turn is retried once in text mode: no
        tool schema, the model writes the call as JSON, and we parse it ourselves."""
        fallback = None
        try:
            resp = self.llm.chat.completions.create(model=model, messages=messages, tools=tools, temperature=0)
            msg = resp.choices[0].message
            if not msg.tool_calls:
                msg.tool_calls = _tool_calls_in_text(msg.content or "")
            if msg.tool_calls or (msg.content or "").strip():
                return resp, msg, None
            fallback = "empty_message"
        except Exception as e:  # noqa: BLE001 - any provider error gets one text-mode retry
            raw = re.search(r"raw='(.*)'", str(e), re.S)
            if raw and _tool_calls_in_text(raw.group(1)):
                from types import SimpleNamespace
                msg = SimpleNamespace(content="", tool_calls=_tool_calls_in_text(raw.group(1)))
                self.tracer.span(trace_id, "llm_error", step=step, error=str(e)[:300], recovered="raw")
                return None, msg, "recovered_from_error"
            fallback = "provider_error"
            self.tracer.span(trace_id, "llm_error", step=step, error=str(e)[:300])
        names = ", ".join(t["function"]["name"] for t in tools)
        retry = messages + [{"role": "user", "content": TEXT_TOOL_MODE.format(names=names)}]
        resp = self.llm.chat.completions.create(model=model, messages=retry, temperature=0)
        msg = resp.choices[0].message
        msg.tool_calls = _tool_calls_in_text(msg.content or "")
        if msg.tool_calls:
            msg.content = ""
        return resp, msg, fallback

    async def _schema(self, client) -> str:
        """Context engineering: put the allowed tables and columns in the prompt, fetched
        through the same MCP tools, so the model does not guess column names."""
        if getattr(self, "_schema_cache", None):
            return self._schema_cache
        lines = ["Tables (all in the marts schema):"]
        tables = json.loads((await client.call_tool("list_tables", {})).content[0].text)
        for t in tables:
            d = json.loads((await client.call_tool("describe_table", {"table": t["table"]})).content[0].text)
            cols = ", ".join(f'{c["name"]} {c["type"].lower()}' for c in d["columns"])
            lines.append(f'- {t["table"]} ({t["rows"]:,} rows): {cols}')
            if d.get("description"):
                lines.append(f'  ({d["description"]})')
        self._schema_cache = "\n".join(lines)
        return self._schema_cache

    async def ask(self, question: str) -> Result:
        trace_id = uuid.uuid4().hex[:12]
        t0 = time.perf_counter()
        verdict = check_input(question)
        if not verdict.allowed:
            answer = f"I can't help with that: {verdict.reason}."
            self.tracer.span(trace_id, "input_guard", question=question, blocked=True, reason=verdict.reason)
            return Result(question, answer, None, None, [], True, 0, True,
                          time.perf_counter() - t0, trace_id=trace_id)

        if self.model:
            model, tier, reasons = self.model, "fixed", []
        else:
            r = route(question)
            model, tier, reasons = r.model, r.tier, r.reasons
        self.tracer.span(trace_id, "route", question=question, model=model, tier=tier, reasons=reasons)

        res = Result(question, "", model, tier, reasons, False, 0, False, 0.0, trace_id=trace_id)
        async with Client(self.server) as client:
            tools = mcp_tools_to_openai((await client.list_tools()).tools)
            schema = await self._schema(client)
            messages = [{"role": "system", "content": SYSTEM_PROMPT.format(schema=schema)},
                        {"role": "user", "content": question}]
            nudges = 0
            for step in range(1, self.max_steps + 1):
                res.steps = step
                t_llm = time.perf_counter()
                resp, msg, fallback = self._complete(model, messages, tools, trace_id, step)
                usage = getattr(resp, "usage", None)
                pt = getattr(usage, "prompt_tokens", 0) or 0
                ct = getattr(usage, "completion_tokens", 0) or 0
                res.prompt_tokens += pt
                res.completion_tokens += ct
                self.tracer.span(trace_id, "llm", step=step, model=model, fallback=fallback,
                                 latency_s=round(time.perf_counter() - t_llm, 3),
                                 prompt_tokens=pt, completion_tokens=ct,
                                 tool_calls=[tc.function.name for tc in (msg.tool_calls or [])])
                if not msg.tool_calls:
                    answer = (msg.content or "").strip()
                    last = res.tool_calls[-1] if res.tool_calls else None
                    # Self-correction: a model that gives up right after a failed
                    # query, or returns nothing, gets told what went wrong (twice at most).
                    if nudges < 2 and step < self.max_steps and (
                            not answer or (last and last["status"] == "error")):
                        nudges += 1
                        nudge = NUDGE_EMPTY if not answer else NUDGE_ERROR.format(error=last["output"][:500])
                        messages.append({"role": "assistant", "content": answer})
                        messages.append({"role": "user", "content": nudge})
                        self.tracer.span(trace_id, "nudge", step=step, reason="empty" if not answer else "tool_error")
                        continue
                    res.answer = answer
                    res.completed = bool(answer)
                    break
                messages.append({"role": "assistant", "content": msg.content or "",
                                 "tool_calls": [{"id": tc.id, "type": "function",
                                                 "function": {"name": tc.function.name,
                                                              "arguments": tc.function.arguments}}
                                                for tc in msg.tool_calls]})
                for tc in msg.tool_calls:
                    try:
                        args = json.loads(tc.function.arguments or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    t_tool = time.perf_counter()
                    try:
                        out = await client.call_tool(tc.function.name, args)
                        text = "\n".join(c.text for c in out.content if getattr(c, "text", None))
                        if getattr(out, "is_error", False) or getattr(out, "isError", False):
                            text = "TOOL ERROR: " + text
                    except Exception as e:  # unknown tool, bad arguments
                        text = f"TOOL ERROR: {e}"
                    status = ("blocked" if text.startswith("BLOCKED") else
                              "error" if text.startswith(("TOOL ERROR", "SQL ERROR")) else "ok")
                    call = {"tool": tc.function.name, "args": args, "status": status,
                            "latency_s": round(time.perf_counter() - t_tool, 3), "output": text[:4000]}
                    res.tool_calls.append(call)
                    self.tracer.span(trace_id, "tool", step=step, **{k: v for k, v in call.items() if k != "output"},
                                     output_chars=len(text))
                    messages.append({"role": "tool", "tool_call_id": tc.id, "content": text[:6000]})
        res.latency_s = time.perf_counter() - t0
        self.tracer.span(trace_id, "result", completed=res.completed, steps=res.steps,
                         latency_s=round(res.latency_s, 3), prompt_tokens=res.prompt_tokens,
                         completion_tokens=res.completion_tokens)
        return res
