# Codebase Research Agent — Project Plan

## Done

- [x] Slice 1: Project Bootstrap And Health Check
- [~] Slice 2: Register And Retrieve A Repository  # Now internal/admin-only
- [~] Slice 3: Load Repository Source Code        # Load endpoint removed; auto-load on first use
- [x] Slice 4: Browse Repository Files Via API
- [x] Slice 5: Read And Search Files Via API
- [~] Slice 6: Create And Retrieve A Research Session  # Wrapped in research endpoint
- [x] Slice 7: Agent Answers A Question With Tool Calls Logged
- [x] Slice 8: Agent Reads And Writes Previous Findings
- [x] Slice 9: Sample Data Command
- [x] Slice 10: README And DECISIONS.md

Rule: After completing any slice, add it to Done as a single checked line with no
implementation details.

---

## Default Decisions

| Area | Decision |
|---|---|
| Framework | Django + Django REST Framework |
| Database | SQLite by default, PostgreSQL-ready via env |
| Agent orchestration | LangGraph ReAct loop |
| LLM | Claude claude-sonnet-4-20250514 via LangChain Anthropic |
| LLM (Alternative) | OpenAI gpt-4o via LangChain OpenAI |
| LLM Provider Selection | Via LLM_PROVIDER env var (anthropic/openai) + LLM_API_KEY |
| Repo sources | GitHub URL (API) or local path (filesystem) |
| Execution | Synchronous — agent runs inside the request |
| Dependency management | `uv` + `pyproject.toml` |
| **User Workflow** | **Single request: POST /api/research/ with {"source": "<url>", "question": "<text>"}** |
| **Follow-ups** | **POST /api/research/{session_id}/followup/ with {"question": "<text>"}** |

---

## Common Commands

```bash
uv sync                                        # install / sync all dependencies
uv add <package>                               # add runtime dependency
uv add --dev <package>                         # add dev-only dependency
uv run python manage.py runserver              # start dev server
uv run python manage.py makemigrations         # generate migrations
uv run python manage.py migrate                # apply migrations
uv run python manage.py seed_demo              # create sample records
uv run python manage.py shell                  # Django shell
uv run pytest tests/ -v                        # run tests
uv run ruff check .                            # lint
```

> Never edit `uv.lock` manually. Never maintain a `requirements.txt`.

---

## Project Structure

```
codebase-agent/
  manage.py
  pyproject.toml
  uv.lock
  .env.example
  .gitignore
  README.md
  DECISIONS.md
  PROJECT_PLAN.md
  config/
    __init__.py
    settings.py
    urls.py
  agent/
    __init__.py
    models.py
    serializers.py
    views.py
    urls.py
    admin.py
    agent.py           # LangGraph graph, state, nodes
    backends/
      __init__.py      # get_backend() factory
      base.py          # RepoBackend ABC
      github.py        # GitHub API backend
      local.py         # Local filesystem backend
    tools/
      __init__.py
      code_tools.py    # list_files, read_file, search_code, get_repo_structure
      db_tools.py      # save_finding, get_previous_findings, list_past_sessions
    management/
      commands/
        seed_demo.py
  tests/
    test_backends.py
```

---

## Slices

---

### Slice 1 — Project Bootstrap And Health Check

**Depends on:** nothing

**Goal:** Runnable Django project. One endpoint. Proves the stack works before
writing any real code.

**What to build:**
- `uv init` + add all dependencies to `pyproject.toml`
- Django project scaffold (`config/`) + `agent` app skeleton
- `GET /api/health/` returning `{"status": "ok"}`
- `.env.example` with all expected keys documented

**What you can test after this slice:**
```bash
uv sync
uv run python manage.py runserver

curl http://localhost:8000/api/health/
→ {"status": "ok"}
```

**Acceptance:**
- Server starts with no errors
- Health endpoint returns 200
- No model, no agent logic yet

---

### Slice 2 — Register And Retrieve A Repository

**Depends on:** Slice 1

**Goal:** Persist a repository record. **This is now an internal/admin-only operation** — users no longer interact with repo registration directly.

**What to build:**

`Repository` model (first migration):
```
source          CharField unique    GitHub URL or local path
source_type     CharField           "github" or "local"
name            CharField           derived from source automatically
default_branch  CharField           default "main"
created_at      DateTimeField auto
```

Endpoints:
```
POST /api/repos/        register a repo (get-or-create on source)
GET  /api/repos/        list all repos
GET  /api/repos/{id}/   retrieve one repo
```

- Derive `name` and `source_type` from the source string in the serializer
- Duplicate source returns the existing record, not a 400
- Register model in `admin.py`

**Note:** While the underlying Repository model and registration logic still exist, the explicit `/api/repos/` endpoints are now intended for internal/admin use only. User-facing repo registration happens automatically via the research endpoint.

**What you can test after this slice:**
```bash
# Register a GitHub repo (internal verification)
curl -X POST http://localhost:8000/api/repos/ \
  -H "Content-Type: application/json" \
  -d '{"source": "https://github.com/encode/httpx"}'
→ {"id": 1, "source": "https://github.com/encode/httpx", "name": "encode/httpx", "source_type": "github"}

# Register a local path (internal verification)
curl -X POST http://localhost:8000/api/repos/ \
  -d '{"source": "/home/user/myproject"}'
→ {"id": 2, "name": "myproject", "source_type": "local"}

# Duplicate — returns existing record (internal verification)
curl -X POST http://localhost:8000/api/repos/ \
  -d '{"source": "https://github.com/encode/httpx"}'
→ {"id": 1, ...}   ← same id, not a new record

# List (internal verification)
curl http://localhost:8000/api/repos/
→ [{"id": 1, ...}, {"id": 2, ...}]
```

**Acceptance:**
- Both GitHub URL and local path register correctly
- No duplicate records for the same source
- Admin shows the model

---

### Slice 3 — Load Repository Source Code

**Depends on:** Slice 2

**Goal:** **Remove explicit load endpoint** — repository loading now happens automatically on first use. The backend abstraction still proves GitHub API + local filesystem both work.

**What to build:**

Add fields to `Repository` (new migration):
```
local_path      CharField nullable   where cloned source lives
file_tree       JSONField default=[] cached flat file list
last_analyzed   DateTimeField nullable
```

Backend abstraction:
- `backends/base.py` — `RepoBackend` ABC: `get_full_tree()`, `list_files()`, `read_file()`, `search_code()`
- `backends/github.py` — `GitHubBackend`: GitHub Trees API (one API call → full tree)
- `backends/local.py` — `LocalBackend`: `git ls-files` or `os.walk`
- `backends/__init__.py` — `get_backend(source)` factory

**Load endpoint removed:** Loading is now automatic in the research endpoint:
- When a research request specifies a source, check if `repo.file_tree` is empty
- If empty, auto-load using backend (clone/index for GitHub, os.walk for local)
- Update `repo.file_tree` and `repo.last_analyzed`

Each file entry in `file_tree`:
```json
{"path": "httpx/client.py", "type": "file", "size": 12400}
```

**What you can test after this slice:**
```bash
# The explicit load endpoint no longer exists (should return 404)
curl -X POST http://localhost:8000/api/repos/1/load/
→ 404 Not Found

# Instead, test automatic loading via research endpoint:
curl -X POST http://localhost:8000/api/research/ \
  -d '{"source": "https://github.com/encode/httpx", "question": "test"}'
→ {"status": "completed", ...}  # Should auto-load and complete research

# Load a local path (no token needed) via research:
curl -X POST http://localhost:8000/api/research/ \
  -d '{"source": "/tmp/testrepo", "question": "test"}'
→ {"status": "completed", ...}  # Should auto-load and complete research

# Retrieve repo — shows file_count and last_analyzed (after first research)
curl http://localhost:8000/api/repos/1/
→ {"id": 1, ..., "file_count": 214, "last_analyzed": "2025-..."}

# Subsequent research for same repo skips loading (uses cached file_tree)
```

**Acceptance:**
- No explicit load endpoint exists (returns 404)
- First research request for a repo triggers automatic loading
- Subsequent requests for same repo skip loading (uses cached file_tree)
- Both backends produce `{path, type, size}` dicts with consistent shape
- `file_tree` stored on the `Repository` record after load
- `.git`, `__pycache__`, binary files excluded from tree

---

### Slice 4 — Browse Repository Files Via API

**Depends on:** Slice 3

**Goal:** Expose file browsing as testable API endpoints before the agent exists.
Proves code exploration tools work correctly and return agent-safe output sizes.

**What to build:**

Code tools — plain Python functions, no LLM:
```python
get_repo_structure(repo_id)       # summarized folder tree, max 5 files shown per folder
list_files(repo_id, path="")      # one directory level from file_tree cache
```

Endpoints:
```
GET /api/repos/{id}/structure/          high-level folder summary
GET /api/repos/{id}/files/?path=httpx/  list one directory
```

- Both read from `repo.file_tree` JSON — no filesystem or API calls
- `get_repo_structure` groups by top-level folder, shows 5 files max + "...and N more"
- Return `400` with a clear message if repo has not been loaded yet

**What you can test after this slice:**
```bash
# High-level structure — never raw file dump
curl http://localhost:8000/api/repos/1/structure/
→ {
    "httpx/": {"file_count": 23, "files": ["httpx/client.py", "httpx/_config.py", "...and 21 more"]},
    "tests/": {"file_count": 41, "files": ["tests/test_client.py", "...and 40 more"]},
    "docs/":  {"file_count": 12, "files": ["docs/index.md", "...and 11 more"]}
  }

# List one directory
curl "http://localhost:8000/api/repos/1/files/?path=httpx/"
→ [
    {"name": "client.py",  "path": "httpx/client.py",  "type": "file", "size": 12400},
    {"name": "_config.py", "path": "httpx/_config.py", "type": "file", "size": 3200},
    {"name": "_retry.py",  "path": "httpx/_retry.py",  "type": "file", "size": 1800}
  ]

# Unloaded repo
curl http://localhost:8000/api/repos/99/structure/
→ 400 {"error": "Repository not loaded. Call POST /api/repos/99/load/ first."}
```

**Acceptance:**
- Structure endpoint always returns summarized output, never a raw flat list
- Files endpoint returns one level only, not recursive
- Both endpoints use `file_tree` cache — no GitHub API calls
- Unloaded repo returns a clear 400, not a 500

---

### Slice 5 — Read And Search Files Via API

**Depends on:** Slice 4

**Goal:** The agent needs to read files and search code. Test these as standalone
endpoints before wiring the agent. Proves truncation and search work correctly.

**What to build:**

Code tools:
```python
read_file(repo_id, file_path)     # file contents, truncated to 200 lines max
search_code(repo_id, query)       # keyword/symbol search, capped at 10 results
```

Endpoints:
```
GET /api/repos/{id}/file/?path=httpx/_retry.py    read a file
GET /api/repos/{id}/search/?q=RetryPolicy         search code
```

Truncation in `read_file`:
- ≤ 200 lines → return full content with line numbers
- > 200 lines → first 150 lines + omission note + last 30 lines
- Always include line numbers so the agent can cite them in answers

`search_code` behavior:
- `GitHubBackend` → GitHub Code Search API (requires `GITHUB_TOKEN`)
- `LocalBackend` → `grep -rn` across the local directory
- Cap at 10 results: `[{path, line_number, line}]`
- No token for GitHub search → return structured error message, not an exception

**What you can test after this slice:**
```bash
# Read a small file — full content with line numbers
curl "http://localhost:8000/api/repos/1/file/?path=httpx/_version.py"
→ {"path": "httpx/_version.py", "line_count": 3, "truncated": false,
   "content": "1: __version__ = \"0.27.0\"\n2: \n3: "}

# Read a large file — truncated
curl "http://localhost:8000/api/repos/1/file/?path=httpx/client.py"
→ {"path": "httpx/client.py", "line_count": 1842, "truncated": true,
   "content": "1: import ssl\n2: ...\n150: ...\n\n[1662 lines omitted]\n\n1813: ..."}

# Search code
curl "http://localhost:8000/api/repos/1/search/?q=RetryPolicy"
→ [
    {"path": "httpx/_retry.py",  "line_number": 42,  "line": "class RetryPolicy:"},
    {"path": "httpx/client.py",  "line_number": 891, "line": "    retry = RetryPolicy()"},
    {"path": "tests/test_retry.py", "line_number": 8, "line": "from httpx._retry import RetryPolicy"}
  ]

# Search without GitHub token
curl "http://localhost:8000/api/repos/1/search/?q=anything"
→ {"error": "GitHub token required for code search. Set GITHUB_TOKEN in .env."}
```

**Acceptance:**
- Large file read is always truncated — never dumps full file into context
- Line numbers present in all read_file responses
- Search capped at 10 results
- Missing token returns a structured error, not a crash or empty list

---

### Slice 6 — Create And Retrieve A Research Session

**Depends on:** Slice 2 (Repository model)

**Goal:** Session creation is now wrapped in the research endpoint. The core modeling (sessions, tool logs) remains testable before the agent exists — creating a session just saves it as `pending`.

**What to build:**

`ResearchSession` model (new migration):
```
repo              FK → Repository
question          TextField
final_answer      TextField nullable
status            CharField           pending / running / completed / failed
tool_calls_count  IntegerField        default 0
token_usage       JSONField           {input_tokens, output_tokens}  default {}
error_message     TextField nullable
started_at        DateTimeField auto
completed_at      DateTimeField nullable
```

`ToolCallLog` model (same migration):
```
session           FK → ResearchSession related_name="tool_calls"
tool_name         CharField
tool_input        JSONField
tool_output       TextField           truncated to 2000 chars in DB
file_path         CharField nullable
note              TextField nullable  agent's observation about this call
sequence          IntegerField        order within session — not created_at
created_at        DateTimeField auto
```

**Endpoints:** (Note: Session creation is now internal; user-facing endpoints are below)
```
# INTERNAL/ADMIN ONLY:
POST /api/sessions/              create session — status=pending, no agent yet
GET  /api/sessions/              list, filter by ?repo_id=
GET  /api/sessions/{id}/         detail with tool_calls[] included
GET  /api/repos/{id}/sessions/   all sessions for a repo

# USER-FACING (new):
POST /api/research/              start research — source + question together
GET  /api/research/{id}/         get session result
POST /api/research/{id}/followup/ ask follow-up — no URL needed
GET  /api/research/?source=<url> list past sessions for a repo
```

`POST /api/sessions/` request (internal):
```json
{"repo_id": 1, "question": "How does retry logic work?"}
```

Register both models in `admin.py` with `ToolCallLog` as inline on `ResearchSession`.

**What you can test after this slice:**
```bash
# Internal session creation still works:
curl -X POST http://localhost:8000/api/sessions/ \
  -d '{"repo_id": 1, "question": "How does retry logic work?"}'
→ {"id": 1, "status": "pending", "question": "...", "final_answer": null,
   "tool_calls_count": 0, "tool_calls": []}

# Retrieve internal session
curl http://localhost:8000/api/sessions/1/
→ {"id": 1, "status": "pending", "tool_calls": [], ...}

# List all sessions for a repo (internal)
curl http://localhost:8000/api/repos/1/sessions/
→ [{"id": 1, "status": "pending", ...}]

# Admin — ResearchSession with inline ToolCallLog (empty for now)

# NEW: User-facing research endpoint (replaces above workflow):
curl -X POST http://localhost:8000/api/research/ \
  -d '{"source": "https://github.com/encode/httpx", "question": "How does retry logic work?"}'
→ {"id": 1, "status": "completed", "final_answer": "...", ...}

# Follow-up without URL:
curl -X POST http://localhost:8000/api/research/1/followup/ \
  -d '{"question": "What backoff strategies are supported?"}'
→ {"id": 2, "status": "completed", ...}
```

**Acceptance:**
- POST /api/research/ with source+question returns completed session
- POST /api/research/{id}/followup/ with question works (no source needed)
- GET /api/research/?source=<url> lists sessions for that repo
- Internal session endpoints still functional for admin/testing
- `tool_calls` is `[]` on a new session — not `null`
- `sequence` field present on `ToolCallLog` model
- Admin shows `ToolCallLog` as inline under `ResearchSession`
- Attempting to create a session for a non-existent repo returns 400

---

### Slice 7 — Agent Answers A Question With Tool Calls Logged

**Depends on:** Slice 5 (code tools), Slice 6 (session + log models)

**Goal:** Wire everything together. One POST runs the full LangGraph loop and
returns a real answer with file citations and a logged reasoning trail.

**What to build:**

LangGraph agent (`agent/agent.py`):

State:
```python
class AgentState(TypedDict):
    session_id: int
    repo_source: str
    question: str
    messages: list[BaseMessage]   # full conversation history passed each iteration
    tool_calls_count: int
    max_tool_calls: int           # settings.AGENT_MAX_TOOL_CALLS, default 20
```

Graph:
```
START → llm_node → should_continue?
                       ↓ yes → tool_node → llm_node (loop)
                       ↓ no  → END
```

Three stopping conditions:
1. Natural — LLM returns a message with no tool calls
2. Hard cap — `tool_calls_count >= max_tool_calls`
3. Error resilience — tool errors return a string result, not an exception

Tool node behavior:
- Executes each tool call from the LLM message
- Creates a `ToolCallLog` record for every call (except `save_finding` which logs itself)
- Truncates `tool_output` to 2000 chars before storing in DB
- Increments `tool_calls_count` on the session

Update `POST /api/sessions/` to accept `source` and run the agent:
```json
{"source": "https://github.com/encode/httpx", "question": "How does retry logic work?"}
```
- Get-or-create `Repository` from source
- Auto-load repo if `file_tree` is empty
- Create session, run agent, return completed session

System prompt tool ordering:
```
1. get_previous_findings  ← always first — check prior research
2. get_repo_structure     ← understand codebase layout
3. search_code            ← locate relevant files before reading
4. read_file              ← only files search confirmed relevant
5. save_finding           ← log discoveries as they happen, not at the end
6. final answer           ← must cite specific file paths and line numbers
```

Token usage: capture from LLM response metadata → store in `session.token_usage`.

**What you can test after this slice:**
```bash
# Full end-to-end research
curl -X POST http://localhost:8000/api/sessions/ \
  -d '{"source": "https://github.com/encode/httpx", "question": "How does retry logic work?"}'

→ {
    "id": 1,
    "status": "completed",
    "final_answer": "Retry logic is implemented in httpx/_retry.py. The RetryPolicy class at line 42...",
    "tool_calls_count": 8,
    "token_usage": {"input_tokens": 14200, "output_tokens": 820},
    "tool_calls": [
      {"sequence": 1, "tool_name": "get_previous_findings", ...},
      {"sequence": 2, "tool_name": "get_repo_structure", ...},
      {"sequence": 3, "tool_name": "search_code", "tool_input": {"query": "retry"}, ...},
      {"sequence": 4, "tool_name": "read_file", "tool_input": {"file_path": "httpx/_retry.py"}, ...},
      {"sequence": 5, "tool_name": "save_finding", "file_path": "httpx/_retry.py", "note": "RetryPolicy at line 42..."},
      ...
    ]
  }

# Failed session — bad API key
→ {"id": 2, "status": "failed", "error_message": "Authentication error: invalid API key"}

# Missing ANTHROPIC_API_KEY entirely
→ 500 {"error": "ANTHROPIC_API_KEY is not configured"}
```

**Acceptance:**
- Tool calls appear in `sequence` order starting from 1
- `final_answer` includes specific file paths and line numbers
- `status` is always `completed` or `failed` — never stuck at `running`
- Agent never exceeds `AGENT_MAX_TOOL_CALLS`
- Token usage stored on session

---

### Slice 8 — Agent Reads And Writes Previous Findings

**Depends on:** Slice 7

**Goal:** Make DB interaction meaningful — prior research changes agent behavior,
not just gets logged. This is what separates the DB integration from being
an afterthought.

**What to build:**

DB tools (`agent/tools/db_tools.py`):
```python
get_previous_findings()        # query ToolCallLog for save_finding calls on this repo
save_finding(file_path, note)  # write ToolCallLog with tool_name="save_finding"
list_past_sessions()           # list ResearchSession records for this repo
```

`get_previous_findings` return format — structured for the LLM:
```
Found 2 prior session(s) on this repo.

Session: "How does retry logic work?"
  httpx/_retry.py — RetryPolicy class at line 42 handles backoff strategy
  httpx/_client.py — send() at line 891 invokes retry policy

Note: Use these findings before exploring files — avoid re-reading known locations.
```

If no prior research:
```
No previous research found for this repo. Starting fresh exploration.
```

The system prompt already enforces `get_previous_findings` as call #1.
Verify this by checking `sequence=1` in every session's tool call log.

**What you can test after this slice:**
```bash
# First session — no prior findings
POST /api/sessions/ {"source": "...", "question": "How does retry logic work?"}
→ tool_calls[0].tool_name == "get_previous_findings"
→ tool_calls[0].tool_output contains "No previous research found"
→ agent explores files (7-10 tool calls)

# Second session — different but related question
POST /api/sessions/ {"source": "...", "question": "What backoff strategies are supported?"}
→ tool_calls[0].tool_name == "get_previous_findings"
→ tool_calls[0].tool_output contains findings from first session
→ agent uses fewer tool calls because relevant files already known (4-6 calls)

# Verify improvement
GET /api/sessions/1/ → tool_calls_count: 9
GET /api/sessions/2/ → tool_calls_count: 5   ← fewer because prior findings helped

# save_finding appears mid-session, not just at the end
GET /api/sessions/1/
→ tool_calls includes save_finding at sequence 5 or 6, not just the last call
```

**Acceptance:**
- `get_previous_findings` is always `sequence=1`
- Second session on same repo shows prior findings in tool output
- `save_finding` calls appear during research, not only at the end
- Second session's `tool_calls_count` is typically lower than first session

---

### Slice 9 — Sample Data Command

**Depends on:** Slice 8

**Goal:** Evaluator can review real DB records without running the agent themselves.

**What to build:**

```bash
uv run python manage.py seed_demo
```

- Registers `https://github.com/encode/httpx`
- Loads the repo file tree
- Runs the agent with two questions:
  - "How does retry logic work?"
  - "Where is connection pooling implemented?"
- Command is idempotent — checks for existing records before creating
- Prints progress and a summary at the end

**What you can test after this slice:**
```bash
uv run python manage.py seed_demo
# Output:
# Registering encode/httpx...
# Loading file tree (214 files)...
# Running session 1: "How does retry logic work?"  → completed (8 tool calls)
# Running session 2: "Where is connection pooling implemented?" → completed (5 tool calls)
# Done. View results at GET /api/sessions/

curl http://localhost:8000/api/repos/
→ [{"id": 1, "name": "encode/httpx", "last_analyzed": "2025-..."}]

curl http://localhost:8000/api/sessions/
→ two completed sessions with answers

curl http://localhost:8000/api/sessions/2/
→ tool_calls[0].tool_output shows findings from session 1
```

**Acceptance:**
- Two completed sessions with real answers in the DB after running seed
- Tool call logs show the reasoning trail in sequence order
- Session 2's `get_previous_findings` output contains findings from session 1
- Running seed twice does not create duplicate records

---

### Slice 10 — README And DECISIONS.md

**Depends on:** all previous slices

**Goal:** A reviewer can clone the repo, follow the README, and run a live research
session in under 5 minutes.

**README covers:**
- Install `uv` (one-liner install command)
- `uv sync` → `.env` setup → `migrate` → `runserver`
- All API endpoints with example curl commands
- How to run `seed_demo`
- Architecture diagram
- Common commands reference

**DECISIONS.md covers (500–800 words):**
- Architecture overview with diagram
- Why one `ToolCallLog` table instead of separate `Finding` + `ToolCall` tables
- Why `file_tree` is cached on `Repository` (repo-level data, not per-session)
- Sync vs async trade-off and production upgrade path
- File truncation strategy — how it handles context window limits
- Three stopping conditions and why all three are needed
- What would change with more time
- How AI tools were used during development — honest account

**Final verification checklist:**
- [ ] `uv sync` works from a clean clone with no prior setup
- [ ] `uv run python manage.py migrate` runs clean from scratch
- [ ] `uv run python manage.py seed_demo` creates real records
- [ ] `POST /api/sessions/` with a GitHub URL returns a complete answer with file citations
- [ ] `POST /api/sessions/` with a local path returns a complete answer
- [ ] `GET /api/sessions/{id}/` shows tool calls in sequence order
- [ ] Second session on same repo — `get_previous_findings` contains prior findings
- [ ] Missing `ANTHROPIC_API_KEY` returns a clear error, not a 500
- [ ] README works from scratch with no prior knowledge of the project

---

## What To Build Well vs Leave Rough

| Build well | Leave rough |
|---|---|
| Agent tool design and system prompt | Error handling on every edge case |
| `get_previous_findings` as first call | Authentication |
| File truncation in `read_file` | Frontend |
| `sequence` field on `ToolCallLog` | Pagination on list endpoints |
| Token usage tracking | Celery / async execution |
| README and DECISIONS.md | Comprehensive test coverage |
