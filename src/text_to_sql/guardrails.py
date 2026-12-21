"""SQL guardrails: validate a generated query before it ever runs.

The model (rule-based or an LLM) proposes SQL. This module is the
deterministic gatekeeper: only a single read-only SELECT over an
allow-listed set of tables may pass, always with a row cap.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

ALLOWED_TABLES = frozenset({"customers", "products", "orders", "order_items"})

BLOCKED_KEYWORDS = frozenset(
    {
        "insert", "update", "delete", "drop", "alter", "create", "replace",
        "truncate", "attach", "detach", "pragma", "vacuum", "reindex",
        "grant", "revoke", "union", "into",
    }
)

DEFAULT_LIMIT = 100
MAX_LIMIT = 1000


class GuardrailError(ValueError):
    """Raised when a query violates a guardrail."""


@dataclass(frozen=True)
class ValidatedQuery:
    """A query that passed every guardrail, ready to execute."""

    sql: str
    tables: tuple[str, ...]
    limit: int


def _strip_comments(sql: str) -> str:
    sql = re.sub(r"--[^\n]*", " ", sql)
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    return sql


def validate(sql: str, *, default_limit: int = DEFAULT_LIMIT) -> ValidatedQuery:
    """Validate ``sql`` and return it with an enforced LIMIT.

    Raises:
        GuardrailError: if the query is not a single read-only SELECT
            over allow-listed tables.
    """
    if not sql or not sql.strip():
        raise GuardrailError("empty query")

    cleaned = _strip_comments(sql).strip().rstrip(";").strip()
    if ";" in cleaned:
        raise GuardrailError("multiple statements are not allowed")

    lowered = cleaned.lower()
    if not lowered.startswith("select"):
        raise GuardrailError("only SELECT queries are allowed")

    words = re.findall(r"[a-z_]+", lowered)
    blocked = BLOCKED_KEYWORDS.intersection(words)
    if blocked:
        raise GuardrailError(f"blocked keyword(s): {', '.join(sorted(blocked))}")

    # Every table referenced after FROM/JOIN must be allow-listed.
    tables = re.findall(r"\b(?:from|join)\s+([a-z_][a-z0-9_]*)", lowered)
    if not tables:
        raise GuardrailError("query references no table")
    unknown = [t for t in tables if t not in ALLOWED_TABLES]
    if unknown:
        raise GuardrailError(f"table(s) not allowed: {', '.join(sorted(set(unknown)))}")

    limit_match = re.search(r"\blimit\s+(\d+)\s*$", lowered)
    if limit_match:
        limit = int(limit_match.group(1))
        if limit > MAX_LIMIT:
            raise GuardrailError(f"LIMIT {limit} exceeds maximum {MAX_LIMIT}")
        final_sql = cleaned
    else:
        limit = default_limit
        final_sql = f"{cleaned} LIMIT {limit}"

    return ValidatedQuery(sql=final_sql, tables=tuple(dict.fromkeys(tables)), limit=limit)
