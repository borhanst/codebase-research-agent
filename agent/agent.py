import json
import os
from typing import Any, TypedDict

from django.conf import settings
from django.utils import timezone
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool

from agent.models import ResearchSession, ToolCallLog
from agent.tools import code_tools


class AgentState(TypedDict):
    session_id: int
    repo_source: str
    question: str
    messages: list
    tool_calls_count: int
    max_tool_calls: int


SYSTEM_PROMPT = """You are a codebase research agent.

Tool order:
1. get_previous_findings - always call this first to check prior research.
2. get_repo_structure - understand codebase layout.
3. search_code - locate relevant files before reading.
4. read_file - only read files search confirmed relevant.
5. save_finding - log discoveries as they happen, not only at the end.
6. final answer - cite specific file paths and line numbers.

Keep exploring until you can answer with concrete file citations.
"""


def run_research_agent(session_id: int) -> ResearchSession:
    session = ResearchSession.objects.select_related("repo").get(pk=session_id)
    session.status = ResearchSession.STATUS_RUNNING
    session.save(update_fields=["status"])

    try:
        llm = ChatAnthropic(
            model="claude-sonnet-4-20250514",
            api_key=os.getenv("ANTHROPIC_API_KEY"),
        ).bind_tools(_build_tools(session))

        state: AgentState = {
            "session_id": session.id,
            "repo_source": session.repo.source,
            "question": session.question,
            "messages": [
                SystemMessage(content=SYSTEM_PROMPT),
                HumanMessage(content=session.question),
            ],
            "tool_calls_count": 0,
            "max_tool_calls": settings.AGENT_MAX_TOOL_CALLS,
        }

        while state["tool_calls_count"] < state["max_tool_calls"]:
            response = llm.invoke(state["messages"])
            state["messages"].append(response)
            _merge_token_usage(session, response)

            tool_calls = getattr(response, "tool_calls", None) or []
            if not tool_calls:
                _complete_session(session, str(response.content))
                return session

            for tool_call in tool_calls:
                if state["tool_calls_count"] >= state["max_tool_calls"]:
                    break
                output = _execute_tool_call(session, tool_call)
                state["tool_calls_count"] += 1
                state["messages"].append(
                    ToolMessage(content=output, tool_call_id=tool_call["id"])
                )

        _complete_session(
            session,
            "Stopped after reaching AGENT_MAX_TOOL_CALLS. Partial research is logged.",
        )
    except Exception as exc:
        session.status = ResearchSession.STATUS_FAILED
        session.error_message = str(exc)
        session.completed_at = timezone.now()
        session.save(update_fields=["status", "error_message", "completed_at"])

    return session


def _build_tools(session: ResearchSession):
    repo_id = session.repo_id

    @tool
    def get_previous_findings() -> str:
        """Return previous saved findings for this repository."""
        return "No previous research found for this repo. Starting fresh exploration."

    @tool
    def get_repo_structure() -> str:
        """Return a summarized repository folder structure."""
        return json.dumps(code_tools.get_repo_structure(repo_id))

    @tool
    def search_code(query: str) -> str:
        """Search code for a keyword or symbol."""
        return json.dumps(code_tools.search_code(repo_id, query))

    @tool
    def read_file(file_path: str) -> str:
        """Read a repository file with line numbers and truncation."""
        return json.dumps(code_tools.read_file(repo_id, file_path))

    @tool
    def save_finding(file_path: str, note: str) -> str:
        """Save a useful finding about a file during research."""
        _create_tool_log(
            session,
            "save_finding",
            {"file_path": file_path, "note": note},
            note,
            file_path=file_path,
            note=note,
        )
        return "Finding saved."

    return [
        get_previous_findings,
        get_repo_structure,
        search_code,
        read_file,
        save_finding,
    ]


def _execute_tool_call(session: ResearchSession, tool_call: dict[str, Any]) -> str:
    name = tool_call["name"]
    args = tool_call.get("args") or {}
    tool_by_name = {tool.name: tool for tool in _build_tools(session)}

    try:
        output = str(tool_by_name[name].invoke(args))
    except Exception as exc:
        output = f"Tool error: {exc}"

    if name != "save_finding":
        _create_tool_log(session, name, args, output, file_path=args.get("file_path"))

    session.tool_calls_count = ToolCallLog.objects.filter(session=session).count()
    session.save(update_fields=["tool_calls_count"])
    return output


def _create_tool_log(
    session: ResearchSession,
    tool_name: str,
    tool_input: dict,
    tool_output: str,
    file_path: str | None = None,
    note: str | None = None,
) -> ToolCallLog:
    sequence = ToolCallLog.objects.filter(session=session).count() + 1
    return ToolCallLog.objects.create(
        session=session,
        tool_name=tool_name,
        tool_input=tool_input,
        tool_output=tool_output,
        file_path=file_path,
        note=note,
        sequence=sequence,
    )


def _complete_session(session: ResearchSession, final_answer: str) -> None:
    session.status = ResearchSession.STATUS_COMPLETED
    session.final_answer = final_answer
    session.completed_at = timezone.now()
    session.save(update_fields=["status", "final_answer", "completed_at"])


def _merge_token_usage(session: ResearchSession, response) -> None:
    usage = getattr(response, "usage_metadata", None) or {}
    if not usage:
        return

    token_usage = session.token_usage or {}
    token_usage["input_tokens"] = token_usage.get("input_tokens", 0) + usage.get(
        "input_tokens", 0
    )
    token_usage["output_tokens"] = token_usage.get("output_tokens", 0) + usage.get(
        "output_tokens", 0
    )
    session.token_usage = token_usage
    session.save(update_fields=["token_usage"])
