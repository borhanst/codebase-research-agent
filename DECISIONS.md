# Decisions

## Architecture Overview

The project is a Django REST Framework API with three central records: `Repository`, `ResearchSession`, and `ToolCallLog`. `Repository` owns source-level data such as the original URL/path, source type, cached file tree, and analysis timestamp. `ResearchSession` owns one user question, the final answer, status lifecycle, token usage, and error state. `ToolCallLog` records the ordered trail of every tool call the agent made while answering a question.

```text
Client -> DRF API -> Django models
              |          |
              |          -> ToolCallLog ordered reasoning trail
              -> backend factory
                    -> LocalBackend
                    -> GitHubBackend -> local clone -> LocalBackend
              -> synchronous agent runner -> Claude via LangChain
```

GitHub repositories are cloned once into `.storage/repos/<hash>/`. After that, GitHub and local repositories use the same local file operations for tree listing, file reads, and search. This removes GitHub token requirements and keeps the code tools consistent across source types.

## ToolCallLog As The Single Audit Table

The project uses one `ToolCallLog` table instead of separate `Finding` and `ToolCall` tables. A saved finding is not a different kind of fact store; it is an agent tool call with durable output, file context, and a sequence number. Keeping both regular calls and saved findings in one ordered table preserves the exact reasoning timeline and avoids joining two audit streams later. It also makes prior findings easy to retrieve by filtering `tool_name="save_finding"` for earlier sessions on the same repository.

## Repository-Level File Tree Cache

`file_tree` is cached on `Repository` because it describes the repository state, not an individual research session. Multiple questions against the same repo should reuse one loaded tree. This avoids repeated filesystem walks or GitHub clones and lets browse/read/search endpoints be tested before the agent exists. The trade-off is staleness: reloading a repository is explicit via `POST /api/repos/{id}/load/`, which refreshes `last_analyzed`.

## Synchronous Execution

The agent runs synchronously inside `POST /api/sessions/`. This is simple, transparent, and suitable for a small evaluator/demo project because the returned response includes the completed answer and tool calls immediately. In production, this should move to a background worker such as Celery, Dramatiq, or a managed queue. The API would create a pending session, enqueue work, return `202 Accepted`, and clients would poll or subscribe to session updates.

## File Truncation Strategy

`read_file` always returns line numbers so final answers can cite file paths and specific lines. Files up to 200 lines are returned fully. Larger files return the first 150 lines, an omission note, and the final 30 lines. This preserves imports, declarations, and tail-end context while protecting the LLM context window from accidental full-file dumps.

## Natural-Language Research Planning

The agent receives a compact repository file-tree summary in its initial context and must call `plan_research` before searching. That planning step converts a natural-language question into likely file paths and specific symbols or keywords. `search_code` remains deterministic: it searches exact terms and can optionally restrict results to planned `file_paths`. This keeps grep-style search simple while letting the LLM use repository structure to avoid useless searches like matching the full sentence `how does agent create function work`.

## Stopping Conditions

The agent has three stopping conditions. First, natural completion happens when the model returns an answer with no tool calls. Second, `AGENT_MAX_TOOL_CALLS` prevents infinite loops and runaway cost. Third, tool errors are converted into string outputs where possible, so one bad file path or search failure does not crash the entire reasoning loop. Sessions are always moved to `completed` or `failed`, never left at `running` intentionally.

## If There Were More Time

The next improvements would be background execution, pagination for list endpoints, stronger tests around real LLM behavior, better Git clone update semantics, and PostgreSQL configuration support. Authentication and multi-user permissions are intentionally absent because the goal is evaluating the code research flow, not building a hosted product.

## AI Tool Usage

My workflow was context-first, not prompt-first.

Before writing any code I spent significant time brainstorming with Claude —
sharing the job requirements, discussing architecture trade-offs, debating
schema decisions, and working through the agent design. By the time we wrote
any code, the LLM had complete context about what we were building and why.

From that shared context we generated a vertical slice plan — one testable
feature at a time. Each slice was small enough that when I gave it to the
LLM with full project context, the generated code fit correctly into the
existing structure without major surgery.

Roughly 90% of the code was AI-generated. The 10% I wrote manually or
directed very specifically:
- The system prompt ordering — I iterated on this myself because the LLM
  kept producing generic prompts that didn't enforce the right tool call order
- The plan_research tool design — I described the exact behavior I wanted
  and reviewed the output closely because this was the core insight of the agent
- The backend abstraction decision — I made the call to use an ABC with a
  factory, the LLM implemented it once I specified the pattern
- The stopping conditions — I specified all three layers explicitly rather
  than accepting the LLM's first attempt which only had one

Where AI helped most:
- Django/DRF boilerplate — serializers, admin, URL patterns, migrations
- LangGraph graph wiring — the node/edge structure once state was defined
- LocalBackend file operations — grep parsing, os.walk filtering

Where it needed correction:
- Initial LangGraph attempt used ToolMessage incorrectly — caught during
  testing and fixed manually
- First version of search_code returned full file contents instead of
  snippets — I specified the -A/-B grep flags explicitly
- The seed_demo command initially didn't check for existing records —
  idempotency was something I caught and directed the fix for

The key insight: LLMs write better code when they have complete context.
Spending time on architecture and planning before coding meant the generated
code needed fewer corrections than if I had just prompted slice by slice
without shared context.
