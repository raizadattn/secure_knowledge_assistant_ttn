# Screen recording: 4–5 minutes

Run Docker, integration tests and the full evaluation before recording. Use only the demo keys and synthetic data. Show terminal and README; avoid displaying real secrets or accounts.

| Time | Show | Say |
|---|---|---|
| 0:00–0:35 | Public GitHub repo, README graph, documents directory | "This assistant answers employee questions from 40 synthetic documents. It supports REST and MCP, with server-side authorization." |
| 0:35–1:05 | `docker compose ps`, `/health`, `app/core.py` | "Documents are split by section; metadata includes team, date and version. Each team gets an isolated vector index; results are reranked." |
| 1:05–1:45 | Engineering `/ask`: PTO allowance, then compensation cap | "The first query is rewritten once and answered with a citation. Engineering cannot see the HR answer, so the system says it doesn't know." |
| 1:45–2:15 | Same compensation query with HR key; unknown question; no key (401) | "The same question gets a cited answer when HR authenticates. Missing and restricted evidence produce the same refusal." |
| 1:45–2:15 | Cursor MCP connected (`docs/cursor-mcp.example.json`); call `search_knowledge` and `list_sources` | "Cursor uses the same Streamable HTTP endpoint and API key header as Claude Code." |
| 2:15–3:10 | Claude Code connected to engineering MCP; call all three tools; compare doc-21 with doc-99 | "The tool schema has no team argument. All three tools share the same authorization service. Restricted and nonexistent sections return exactly the same response." |
| 3:10–3:45 | LangGraph diagram and `app/agent.py`; audit logs | "The graph retrieves, checks evidence, rewrites once, then answers or refuses. Logs store a redacted query fingerprint, not raw credentials or private content." |
| 3:45–4:25 | `python -m pytest -q` in Docker and full evaluation report | "These are actual measured metrics from the synthetic evaluation set. The conservative lexical approach sometimes refuses valid paraphrases, which is a tradeoff for fewer unsupported answers." |
| 4:25–4:45 | Repo link and summary | "Both interfaces are Docker-packaged. The security boundary is server code, not a prompt." |

Do not claim a metric or successful integration if your actual run differs. If needed, explain the observed failure honestly.
