# Codebase Research Agent

Django REST API that registers repositories, loads their source tree, lets callers browse/read/search files, and runs a synchronous LangGraph-style research agent that answers questions with persisted tool-call logs.

## Quick Start

Install `uv`:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Set up the project:

```bash
uv sync
cp .env.example .env
uv run python manage.py migrate
uv run python manage.py runserver
```

Set `ANTHROPIC_API_KEY` in `.env` before running research sessions or `seed_demo`.

Health check:

```bash
curl http://localhost:8000/api/health/
```

Expected response:

```json
{"status": "ok"}
```

## Common Commands

```bash
uv sync
uv run python manage.py migrate
uv run python manage.py runserver
uv run python manage.py seed_demo
uv run python manage.py shell
uv run ruff check .
```

## Architecture

```text
HTTP API
  -> DRF views
  -> Repository / ResearchSession / ToolCallLog models
  -> Backend factory
       -> LocalBackend for local paths
       -> GitHubBackend clones once into .storage/repos/<hash>/
          -> delegates file operations to LocalBackend
  -> Agent runner
       -> get_previous_findings
       -> get_repo_structure
       -> search_code
       -> read_file
       -> save_finding
       -> final answer
```

GitHub repositories are cloned locally with `git clone --depth=1`, so file listing, reading, and searching do not require a GitHub token.

## API Examples

Register a repository:

```bash
curl -X POST http://localhost:8000/api/repos/ \
  -H "Content-Type: application/json" \
  -d '{"source": "https://github.com/encode/httpx"}'
```

Register a local repository:

```bash
curl -X POST http://localhost:8000/api/repos/ \
  -H "Content-Type: application/json" \
  -d '{"source": "/home/user/myproject"}'
```

List repositories:

```bash
curl http://localhost:8000/api/repos/
```

Load a repository tree:

```bash
curl -X POST http://localhost:8000/api/repos/1/load/
```

Browse summarized structure:

```bash
curl http://localhost:8000/api/repos/1/structure/
```

List one directory level:

```bash
curl "http://localhost:8000/api/repos/1/files/?path=httpx/"
```

Read a file with line numbers and truncation:

```bash
curl "http://localhost:8000/api/repos/1/file/?path=httpx/_client.py"
```

Search code:

```bash
curl "http://localhost:8000/api/repos/1/search/?q=RetryPolicy"
```

Create a pending session for an existing repo without running the agent:

```bash
curl -X POST http://localhost:8000/api/sessions/ \
  -H "Content-Type: application/json" \
  -d '{"repo_id": 1, "question": "How does retry logic work?"}'
```

Run a full research session from a source URL or path:

```bash
curl -X POST http://localhost:8000/api/sessions/ \
  -H "Content-Type: application/json" \
  -d '{"source": "https://github.com/encode/httpx", "question": "How does retry logic work?"}'
```

Session detail with ordered tool calls:

```bash
curl http://localhost:8000/api/sessions/1/
```

List sessions for one repo:

```bash
curl http://localhost:8000/api/repos/1/sessions/
```

## Demo Data

`seed_demo` registers `encode/httpx`, loads its file tree, and runs two research questions. It is idempotent.

```bash
uv run python manage.py seed_demo
```

Then inspect results:

```bash
curl http://localhost:8000/api/repos/
curl http://localhost:8000/api/sessions/
curl http://localhost:8000/api/sessions/2/
```

## Notes

- Runtime database defaults to SQLite at `db.sqlite3`.
- Cloned GitHub repositories are stored under `.storage/repos/` and ignored by git.
- The agent runs synchronously inside the request, so long repository loads or LLM calls block the HTTP response.
- Large file reads are capped: first 150 lines, omission note, last 30 lines.
