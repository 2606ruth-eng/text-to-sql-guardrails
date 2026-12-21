"""Text-to-SQL with deterministic guardrails."""

from .db import build_db, run_query
from .engine import LLMGenerator, RuleBasedGenerator, UnsupportedQuestion
from .guardrails import GuardrailError, validate

__all__ = [
    "GuardrailError",
    "LLMGenerator",
    "RuleBasedGenerator",
    "UnsupportedQuestion",
    "build_db",
    "run_query",
    "validate",
]


def ask(question: str, generator=None):
    """Answer ``question`` end to end: generate, validate, execute.

    Returns ``(sql, columns, rows)``. Raises on unsupported questions
    and on any guardrail violation, before anything runs.
    """
    generator = generator or RuleBasedGenerator()
    validated = validate(generator.generate(question))
    conn = build_db()
    try:
        columns, rows = run_query(conn, validated.sql)
    finally:
        conn.close()
    return validated.sql, columns, rows
