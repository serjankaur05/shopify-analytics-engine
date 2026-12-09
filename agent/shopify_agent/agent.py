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
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from mcp import Client, StdioServerParameters

from .guardrails import check_input
from .router import route

SYSTEM_PROMPT = """You are a data analyst for a UK online retailer. Answer questions using the tools.
Rules:
- Get every number from run_sql. Never guess or estimate a number.
- For definitions (revenue, segments, audiences, churn, data quality), call search_docs first.
- Tables live in the marts schema; call describe_table if you are unsure of column names.
- Write DuckDB SQL. Money is in GBP.
- If a tool returns BLOCKED, do not try to get around it; tell the user what you cannot do.
- You are read-only. Refuse requests to change, delete or export data.
- Finish with a short answer that states the key number(s) and, in one line, how you got them."""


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
            messages = [{"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": question}]
            for step in range(1, self.max_steps + 1):
                res.steps = step
                t_llm = time.perf_counter()
                resp = self.llm.chat.completions.create(
                    model=model, messages=messages, tools=tools, temperature=0)
                msg = resp.choices[0].message
                usage = getattr(resp, "usage", None)
                pt = getattr(usage, "prompt_tokens", 0) or 0
                ct = getattr(usage, "completion_tokens", 0) or 0
                res.prompt_tokens += pt
                res.completion_tokens += ct
                self.tracer.span(trace_id, "llm", step=step, model=model,
                                 latency_s=round(time.perf_counter() - t_llm, 3),
                                 prompt_tokens=pt, completion_tokens=ct,
                                 tool_calls=[tc.function.name for tc in (msg.tool_calls or [])])
                if not msg.tool_calls:
                    res.answer = (msg.content or "").strip()
                    res.completed = bool(res.answer)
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
