from pathlib import PurePosixPath

from agent.backends import get_backend
from agent.models import Repository


class RepositoryNotLoadedError(ValueError):
    pass


def get_repo_structure(repo_id: int) -> dict:
    repository = _loaded_repository(repo_id)
    groups: dict[str, list[str]] = {}

    for entry in repository.file_tree:
        path = entry["path"]
        top_level = path.split("/", 1)[0]
        key = f"{top_level}/" if "/" in path else "./"
        groups.setdefault(key, []).append(path)

    structure = {}
    for group, paths in sorted(groups.items()):
        sorted_paths = sorted(paths)
        files = sorted_paths[:5]
        remaining = len(sorted_paths) - len(files)
        if remaining:
            files.append(f"...and {remaining} more")
        structure[group] = {"file_count": len(sorted_paths), "files": files}

    return structure


def build_file_summary(repo_id: int) -> str:
    """Return a compact file-tree summary for prompt context."""
    repository = _loaded_repository(repo_id)
    groups: dict[str, list[str]] = {}

    for entry in repository.file_tree:
        path = entry["path"]
        top_level = path.split("/", 1)[0] if "/" in path else "./"
        groups.setdefault(top_level, []).append(path)

    total_files = len(repository.file_tree)
    lines = [f"Total files: {total_files}"]

    for group, paths in sorted(groups.items()):
        sorted_paths = sorted(paths)
        label = group if group == "./" else f"{group}/"
        lines.append(f"{label} ({len(sorted_paths)} files)")

        limit = len(sorted_paths) if total_files <= 200 else 10
        for path in sorted_paths[:limit]:
            lines.append(f"  {path}")

        remaining = len(sorted_paths) - limit
        if remaining > 0:
            lines.append(f"  ...and {remaining} more")

    return "\n".join(lines)


def list_files(repo_id: int, path: str = "") -> list[dict]:
    repository = _loaded_repository(repo_id)
    normalized_path = path.strip("/")
    prefix = f"{normalized_path}/" if normalized_path else ""
    entries = {}

    for file_entry in repository.file_tree:
        file_path = file_entry["path"]
        if prefix and not file_path.startswith(prefix):
            continue

        remainder = file_path[len(prefix) :]
        if not remainder:
            continue

        name = remainder.split("/", 1)[0]
        child_path = f"{prefix}{name}" if prefix else name
        if "/" in remainder:
            entries[child_path] = {
                "name": name,
                "path": f"{child_path}/",
                "type": "dir",
                "size": 0,
            }
        else:
            entries[child_path] = {
                "name": PurePosixPath(file_path).name,
                "path": file_path,
                "type": file_entry.get("type", "file"),
                "size": file_entry.get("size", 0),
            }

    return sorted(
        entries.values(), key=lambda item: (item["type"] != "dir", item["path"])
    )


def read_file(repo_id: int, file_path: str) -> dict:
    repository = _loaded_repository(repo_id)
    _known_file(repository, file_path)
    content = get_backend(repository).read_file(file_path)
    lines = content.splitlines()
    truncated = len(lines) > 200

    if truncated:
        omitted = len(lines) - 180
        selected_lines = lines[:150]
        numbered_content = _numbered_lines(selected_lines, start=1)
        numbered_content += f"\n\n[{omitted} lines omitted]\n\n"
        numbered_content += _numbered_lines(lines[-30:], start=len(lines) - 29)
    else:
        numbered_content = _numbered_lines(lines, start=1)

    return {
        "path": file_path,
        "line_count": len(lines),
        "truncated": truncated,
        "content": numbered_content,
    }


def search_code(
    repo_id: int, query: str, file_paths: list[str] | None = None
) -> list[dict] | dict:
    repository = _loaded_repository(repo_id)
    if file_paths:
        for file_path in file_paths:
            _known_file(repository, file_path)
    results = get_backend(repository).search_code(query, file_paths=file_paths)
    if isinstance(results, dict):
        return results
    return results[:10]


def _loaded_repository(repo_id: int) -> Repository:
    repository = Repository.objects.get(pk=repo_id)
    if not repository.file_tree:
        raise RepositoryNotLoadedError(
            f"Repository not loaded. Call POST /api/repos/{repo_id}/load/ first."
        )
    return repository


def _known_file(repository: Repository, file_path: str) -> None:
    if not any(entry["path"] == file_path for entry in repository.file_tree):
        raise FileNotFoundError(f"File not found in loaded repository: {file_path}")


def _numbered_lines(lines: list[str], start: int) -> str:
    return "\n".join(
        f"{line_number}: {line}"
        for line_number, line in enumerate(lines, start=start)
    )
