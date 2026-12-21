"""Execution-accuracy evaluation.

For each question, generate SQL, pass it through the guardrails, run
it, and compare the result set with the expected query's result set.
Exact string match of SQL is not required; equal answers count.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from text_to_sql import RuleBasedGenerator, build_db, run_query, validate  # noqa: E402


def _normalise(rows):
    return sorted(rows, key=lambda r: tuple(str(x) for x in r))


def main() -> int:
    questions = json.loads((Path(__file__).parent / "questions.json").read_text())
    generator = RuleBasedGenerator()
    conn = build_db()
    passed = 0
    for item in questions:
        try:
            validated = validate(generator.generate(item["question"]))
            _, got = run_query(conn, validated.sql)
            _, expected = run_query(conn, item["expected_sql"])
            ok = _normalise(got) == _normalise(expected)
        except Exception as exc:  # report, do not crash the whole run
            ok, validated = False, None
            print(f"FAIL {item['question']} ({exc})")
        if ok:
            passed += 1
            print(f"PASS {item['question']}")
        elif validated is not None:
            print(f"FAIL {item['question']}\n     generated: {validated.sql}")
    total = len(questions)
    print(f"\nExecution accuracy: {passed}/{total} = {passed / total:.1%}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
