from agent.models import ResearchSession, ToolCallLog


def get_previous_findings(session: ResearchSession) -> str:
    findings = (
        ToolCallLog.objects.select_related("session")
        .filter(
            session__repo_id=session.repo_id,
            tool_name="save_finding",
        )
        .exclude(session=session)
        .order_by("session_id", "sequence")
    )

    if not findings:
        return "No previous research found for this repo. Starting fresh exploration."

    session_count = findings.values("session_id").distinct().count()
    lines = [f"Found {session_count} prior session(s) on this repo.", ""]
    current_session_id = None
    for finding in findings:
        if finding.session_id != current_session_id:
            current_session_id = finding.session_id
            lines.append(f'Session: "{finding.session.question}"')
        file_path = finding.file_path or "general"
        note = finding.note or finding.tool_output
        lines.append(f"  {file_path} - {note}")

    lines.extend(
        [
            "",
            (
                "Note: Use these findings before exploring files - "
                "avoid re-reading known locations."
            ),
        ]
    )
    return "\n".join(lines)


def save_finding(session: ResearchSession, file_path: str, note: str) -> ToolCallLog:
    return create_tool_log(
        session=session,
        tool_name="save_finding",
        tool_input={"file_path": file_path, "note": note},
        tool_output=note,
        file_path=file_path,
        note=note,
    )


def list_past_sessions(session: ResearchSession) -> str:
    sessions = (
        ResearchSession.objects.filter(repo_id=session.repo_id)
        .exclude(pk=session.pk)
        .order_by("id")
    )
    if not sessions:
        return "No past sessions found for this repo."

    return "\n".join(
        f"{past_session.id}: {past_session.question} [{past_session.status}]"
        for past_session in sessions
    )


def create_tool_log(
    session: ResearchSession,
    tool_name: str,
    tool_input: dict,
    tool_output: str,
    file_path: str | None = None,
    note: str | None = None,
) -> ToolCallLog:
    sequence = ToolCallLog.objects.filter(session=session).count() + 1
    log = ToolCallLog.objects.create(
        session=session,
        tool_name=tool_name,
        tool_input=tool_input,
        tool_output=tool_output,
        file_path=file_path,
        note=note,
        sequence=sequence,
    )
    session.tool_calls_count = ToolCallLog.objects.filter(session=session).count()
    session.save(update_fields=["tool_calls_count"])
    return log
