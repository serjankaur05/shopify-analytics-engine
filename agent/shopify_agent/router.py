"""Model routing: send easy questions to a small model and hard ones to a larger one.

A question is "complex" when it needs more than one lookup: comparisons,
shares and percentages, growth between periods, rankings with filters, or
business definitions that must be checked in the docs first. Everything else
(a single count, total or lookup) goes to the small model, which is faster.
The router is a transparent rule set, so a routing decision can be explained.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

COMPLEX_PATTERNS = [
    r"\b(share|percent|percentage|proportion|ratio|%)\b",
    r"\b(growth|grew|change|increase|decrease|compared?|versus|vs\.?|difference|higher|lower)\b",
    r"\b(between|from \w+ \d{4} to)\b",
    r"\b(excluding|except|other than|non-)\b",
    r"\b(why|explain|what counts|definition|define|mean|means)\b",
    r"\b(repeat|churn|churned|retention|segment|segments|audience|audiences)\b.*\b(revenue|value|average|share)\b",
    r"\b(each|per|by)\b.*\b(and|then)\b",
]


@dataclass
class Route:
    model: str
    tier: str
    reasons: list[str]


def models() -> dict[str, str]:
    return {"small": os.environ.get("SMALL_MODEL", "qwen2.5:1.5b"),
            "large": os.environ.get("LARGE_MODEL", "qwen2.5:3b")}


def route(question: str) -> Route:
    q = question.lower()
    reasons = [p for p in COMPLEX_PATTERNS if re.search(p, q)]
    if len(q.split()) > 22:
        reasons.append("long question")
    tier = "large" if reasons else "small"
    return Route(models()[tier], tier, reasons)
