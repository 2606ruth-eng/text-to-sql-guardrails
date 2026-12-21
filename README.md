# Text-to-SQL with Guardrails

Ask an e-commerce database questions in plain English. The interesting
part is not generating SQL, it is making sure generated SQL can never
hurt you: every query passes deterministic guardrails before it runs.

```python
from text_to_sql import ask

sql, columns, rows = ask("Top 3 products by revenue")
# SELECT p.name, ROUND(SUM(oi.quantity * oi.unit_price), 2) AS revenue
# FROM order_items oi JOIN products p ON p.id = oi.product_id
# GROUP BY p.name ORDER BY revenue DESC LIMIT 3
```

## Architecture

```
question ──> generator ──> guardrails ──> SQLite (timeout) ──> rows
              rule-based     SELECT only     progress-handler
              or LLM         allow-list      deadline abort
                             row cap
```

- **Generator** (`engine.py`): a deterministic rule-based engine covers
  common analytics shapes (counts, revenue, funnels by status/country/
  category, top-N, low stock) with no API key. An optional
  `LLMGenerator` talks to any OpenAI-compatible endpoint using
  `TEXT_TO_SQL_API_KEY` from the environment. Both are untrusted.
- **Guardrails** (`guardrails.py`): single statement, `SELECT` only,
  blocked keywords (`DROP`, `DELETE`, `UPDATE`, `UNION`, `PRAGMA`, ...),
  table allow-list (`customers`, `products`, `orders`, `order_items`),
  enforced `LIMIT` (default 100, max 1000). Violations raise before
  anything executes.
- **Execution** (`db.py`): in-memory SQLite sample data, hard
  wall-clock timeout via SQLite's progress handler.

The design point: the model proposes, deterministic code disposes.
Swapping the rule engine for an LLM changes answer coverage, never
the safety properties.

## Evaluation

Execution accuracy, not string match: generated SQL and expected SQL
both run, and equal result sets count as correct.

```
$ python eval/run_eval.py
...
Execution accuracy: 24/24 = 100.0%
```

24 questions in `eval/questions.json`, from counts to joins and
monthly revenue. 100% is expected for the rule engine on its own
question shapes; the harness exists so an LLM generator can be
measured on exactly the same set, where the number will be honest.

## Tests

```
$ pip install pytest
$ pytest -q        # 17 passed
```

Tests cover guardrail rejections (injection-style multi-statements,
`UNION` exfiltration, unknown tables, oversized limits) and
end-to-end questions.

## Run it

Python 3.10+, standard library only.

```bash
PYTHONPATH=src python -c "from text_to_sql import ask; print(ask('How many customers are from Israel?'))"
```

## Limitations

- The rule engine covers a fixed set of question shapes and says so
  (`UnsupportedQuestion`) instead of guessing.
- Guardrails are lexical, not a full SQL parser; for production use,
  pair them with a read-only database user and a real parser.
- Sample data is small and deterministic by design, so evaluation
  numbers are reproducible.

## License

MIT
