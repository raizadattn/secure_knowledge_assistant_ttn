# Development conventions

## Scope

Keep changes aligned with the assignment: one Python service, instructor `sample_docs/sample_docs` corpus, no extra databases or paid APIs. Never index `sample_docs/test_questions_all.md`.

## Layout

- `app/core.py` — document ingestion, team-isolated indexes, retrieval, reranking, evidence checks.
- `app/agent.py` — LangGraph `StateGraph` only; nodes must not accept caller identity from the question text.
- `app/service.py` — shared authorized operations for REST and MCP.
- `app/security.py` — API key auth and audit logging.
- `app/main.py` — FastAPI, MCP Streamable HTTP, ASGI auth gate.

## Security rules

- Team identity comes only from `X-API-Key` via `Auth.resolve`.
- Never add a `team` field to request bodies, MCP tool arguments, or graph state from client input.
- Restricted and missing resources return identical `not_found` payloads.
- Audit logs: outcome, tool, team, HMAC query fingerprint — never raw queries, keys, or document text.

## Retrieval changes

- Train or fit embeddings per team on that team's visible corpus only.
- Enforce authorization before returning candidates from `Knowledge.search` / `get` / `sources`.
- Prefer conservative `sufficient()` checks over false positives.

## Testing

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q
python -m evaluation.run --output evaluation/REPORT.md
docker compose up --build -d
docker compose exec -T assistant python -m pytest -q
```

Update `evaluation/REPORT.md` with real numbers after logic changes; do not fabricate metrics.

## Style

- Python 3.12, minimal dependencies, match existing compact module style in `app/`.
- No commits of `.env` or real credentials.