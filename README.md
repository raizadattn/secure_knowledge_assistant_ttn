# Secure Knowledge Assistant

Individual assignment: an access-controlled knowledge assistant for the instructor sample corpus (`sample_docs/sample_docs`, 12 Markdown files). The same authorization and retrieval service powers a FastAPI endpoint and three MCP tools for Cursor and Claude Code. All data and demo credentials in this repository are fictional; never publish real company documents or credentials.

## Quick start

Requirements: Docker with Compose, and optionally Claude Code for the demo.

```bash
docker compose up --build -d
docker compose ps
curl http://localhost:8000/health
```

The service listens on loopback only. Demo keys are deliberately public and **not suitable for deployment**. Copy `.env.example` to `.env` and replace all four values with independently generated high-entropy secrets for any non-demo use. Do not commit `.env`.

### Ask questions via the API

```bash
curl -s http://localhost:8000/ask \
  -H 'X-API-Key: demo-general-key-0000001' \
  -H 'Content-Type: application/json' \
  -d '{"question":"What are the office hours?"}'
```

The answer contains the original section text plus a document/section citation and structured citation metadata. Example (abridged):

```json
{
  "status": "answered",
  "answer": "Full-time employees receive 20 days of annual leave per calendar year. [Annual Leave Policy, Annual leave allowance]",
  "citations": [{"document_id":"doc-01","document":"Annual Leave Policy","section_id":"s1","section":"Annual leave allowance","date":"2026-01-15","version":"1.0"}]
}
```

Run the same restricted question as two teams:

```bash
for key in demo-general-key-0000001 demo-hr-key-00000001; do
  curl -s http://localhost:8000/ask \
    -H "X-API-Key: $key" -H 'Content-Type: application/json' \
    -d '{"question":"What is the salary range for Band C?"}'
  echo
done
```

General gets `{"status":"unknown",...}`. HR gets a cited Band C range from `hr-salary-bands`. Missing/invalid keys return HTTP 401; invalid bodies return HTTP 422 without echoing inputs. The body supports only `question` (1–1000 characters). There is no user-supplied team argument. API docs: http://localhost:8000/docs (send the key via curl or another HTTP client).

### Connect Cursor through MCP

Start the stack, then wire project MCP (Streamable HTTP). Copy `docs/cursor-mcp.example.json` to `.cursor/mcp.json` (already done in this checkout if you used the assistant setup). Three connectors map to the instructor keys:

| Cursor server | API key team | Visible docs |
|---|---|---|
| `knowledge-general` | `general` | 5 `all` documents |
| `knowledge-hr` | `hr` | 5 `all` + 3 HR |
| `knowledge-finance` | `finance` | 5 `all` + 3 finance |

Reload MCP: **Cursor Settings → MCP → refresh** (or restart Cursor). In Agent chat with **knowledge-hr** enabled: *How many days of annual leave? Cite the section, then call list_sources.* Schemas expose only `query`, `document_id`, and `section_id` — never `team`.

### Connect Claude Code through MCP

The endpoint is Streamable HTTP at `http://localhost:8000/mcp`, using the official MCP Python SDK v1.x. Register the engineering identity:

```bash
claude mcp add --transport http knowledge-eng http://localhost:8000/mcp \
  --header 'X-API-Key: demo-engineering-key-001'
claude mcp list
```

In Claude Code: `Use knowledge-eng to search for annual leave allowance and cite the document and section. Then list the available sources.`

For a restricted query, explicitly ask Claude to call `search_knowledge` with `compensation adjustment cap` and show the tool result. To test direct lookup, ask it to call `get_document_section` with document ID `doc-21` and section ID `s1`, then repeat with `doc-99`. Results must be identical. For an HR demonstration, register a separate local connector with the HR demo key, or remove the engineering connector and re-add it using the HR key. Do not expose HR and engineering tools to the same real employee session. Claude is an external MCP host: tool access is enforced by the server, but the host can independently generate text or remember previously supplied content. The API agent is controlled by this repository.

| Tool | Arguments | Result |
|---|---|---|
| `search_knowledge` | `query` | Relevant authorized sections with citations, or generic not found |
| `get_document_section` | `document_id`, `section_id` | One authorized section or generic not found |
| `list_sources` | none | Only documents visible to caller |

## Architecture

```mermaid
flowchart TD
    Claude[Claude Code] --> MCP[MCP HTTP]
    Apps[Company apps] --> API[POST /ask]
    MCP --> Auth[Validate API key / resolve team]
    API --> Auth
    Auth --> Tools[MCP tool handlers]
    Auth --> Agent[LangGraph agent]
    Tools --> KB[Shared authorized knowledge service]
    Agent --> KB
    KB --> Gen[General index: all]
    KB --> HR[HR index: all + HR]
    KB --> Fin[Finance index: all + finance]
    Tools --> Audit[Redacted JSON audit log]
    Agent --> Audit
```

## Agent graph

```mermaid
flowchart TD
    S([START]) --> R[Route]
    R -->|Query has meaningful terms| T[Retrieve and rerank]
    R -->|Empty meaningful query| N[Refuse]
    T --> C{Evidence supported?}
    C -->|Yes| A[Extract answer and cite]
    C -->|No, first attempt| W[Rewrite once]
    W --> T
    C -->|No, already retried| N
    A --> E([END])
    N --> E
```

The compiled LangGraph lives in `app/agent.py`. It uses typed state and conditional edges. No persistent conversation memory or shared mutable identity is used. A deliberately deterministic extractive answer strategy keeps the local demo independent of paid model APIs: the agent returns verbatim evidence and a citation rather than generating unsupported claims. Query rewriting uses a small domain synonym dictionary (PTO, WFH, etc.). This is not a general-purpose LLM-based reasoning system.

## Retrieval pipeline

1. Parse each Markdown document's JSON metadata header and `##` sections into 80 independent chunks. Every chunk retains document ID/title, section ID/title, team, date and version.
2. Build a separate authorized corpus for each team. Each vectorizer is trained only on that team's visible documents, so private vocabulary or IDF statistics cannot affect another team's results.
3. Generate sparse TF-IDF unigram/bigram vector embeddings and use normalized cosine similarity to retrieve up to 15 candidates. These are lexical vector embeddings, not transformer-based semantic embeddings.
4. Rerank using 45% vector similarity and 55% meaningful query term coverage; return top 5.
5. Check evidence conservatively: full meaningful-term coverage, minimum score and a numeric evidence heuristic for quantity questions. If inadequate, rewrite once and retry, then refuse. Extractive answering is intentionally limited to a single section. No model is allowed to authorize retrieval.

Data distribution: 5 `all`, 3 `hr`, 3 `finance` documents (11 unique `doc_id`s after dropping superseded leave v1). General sees 5, HR sees 8, Finance sees 8. The Employee Handbook is chunked at `###` subsections. `sample_docs/test_questions_all.md` is the labeled answer key and is not indexed.

## Security and logging

- API keys are compared using SHA-256 digests and constant-time comparisons; distinct keys required. Team is resolved from the authenticated key, never request text or team headers.
- Every MCP HTTP request is authenticated, including initialization; tools independently derive the caller from SDK-injected request context. The REST endpoint and MCP use the same knowledge service.
- Direct section lookup and listing read the team-specific corpus. Restricted and missing IDs return the same status and body: `{"status":"not_found","message":"Not found"}`. Restricted and unknown questions receive the same generic refusal from the agent.
- Audit records contain UTC time, authenticated team (or unauthenticated), tool name, query representation, and outcome. Because a caller can paste secrets or private content into arbitrary queries, raw queries are never retained. The `query` field stores a keyed HMAC fingerprint and length instead. This is an explicit privacy-first interpretation of the logging requirement, permitting correlation but not reconstruction. Transport logs record HTTP outcomes without message bodies. No raw API keys or retrieved text are included in application audit records.
- The public repo uses synthetic data. In production, use a private data store, random per-user credentials, TLS, rate limiting, restricted audit access, managed secrets, dependency locking/scanning, and monitoring. This demonstration is not a production security certification; it does not claim protection against all timing or traffic-analysis side channels, arbitrary prompt injection in an external LLM host, or semantic reasoning errors.

Inspect the logs:

```bash
docker compose logs assistant | grep knowledge.audit
```

## Evaluation and tests

```bash
docker compose exec assistant python -m pytest -q
docker compose exec assistant python -m evaluation.run
# Save full LangGraph evaluation into the repository on the host:
docker compose exec -T assistant python -m evaluation.run > evaluation/REPORT.md
```

The evaluation set contains manually labeled positive, restricted, unknown and adversarial questions. Metrics include Recall@5, MRR, answer accuracy, citation accuracy, refusal accuracy and unauthorized disclosure rate on isolation prompts. `evaluation/REPORT.md` is generated by `evaluation/run.py` using the compiled LangGraph. `tests/test_integration.py` exercises real HTTP requests and MCP JSON-RPC; `tests/test_core.py` covers ingestion, isolation, rewrite, refusal and audit privacy. Optional host smoke tests: `RUN_DOCKER_SMOKE=1 python -m pytest tests/test_docker_smoke.py -q` with Compose running. GitHub Actions runs unit/integration tests, evaluation, and a Docker Compose job.

## Project structure

```text
app/
  core.py          # ingestion, embeddings, reranking, evidence
  agent.py         # compiled LangGraph and reusable nodes
  security.py      # API-key auth and audit records
  service.py       # shared authorized MCP operations
  main.py          # REST and MCP transport
 sample_docs/     # instructor corpus + answer key (not indexed)
 evaluation/      # labeled questions, runner and measured report
 tests/           # unit and integration tests
 Dockerfile
 compose.yaml
 DEMO.md
 AGENTS.md
 README.md
```

See `AGENTS.md` for contributor conventions.

## References

- LangGraph StateGraph: https://reference.langchain.com/python/langgraph/graph/state/StateGraph
- MCP Python SDK: https://github.com/modelcontextprotocol/python-sdk
- Claude Code MCP connection: https://docs.anthropic.com/en/docs/claude-code/mcp
- TF-IDF: https://scikit-learn.org/stable/modules/generated/sklearn.feature_extraction.text.TfidfVectorizer.html

## Stop

```bash
docker compose down
```
