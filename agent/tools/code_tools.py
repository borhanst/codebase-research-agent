from pathlib import PurePosixPath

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


def _loaded_repository(repo_id: int) -> Repository:
    repository = Repository.objects.get(pk=repo_id)
    if not repository.file_tree:
        raise RepositoryNotLoadedError(
            f"Repository not loaded. Call POST /api/repos/{repo_id}/load/ first."
        )
    return repository
