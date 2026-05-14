import os
from pathlib import Path

from agent.backends.base import RepoBackend, is_noisy_path


class LocalBackend(RepoBackend):
    def get_full_tree(self) -> list[dict]:
        root = Path(self.repository.source).expanduser().resolve()
        if not root.exists() or not root.is_dir():
            raise ValueError(f"Local repository path does not exist: {root}")

        entries = []
        for current_root, dirnames, filenames in os.walk(root):
            dirnames[:] = [name for name in dirnames if not is_noisy_path(name)]
            for filename in filenames:
                full_path = Path(current_root) / filename
                relative_path = full_path.relative_to(root).as_posix()
                if is_noisy_path(relative_path) or self._is_binary(full_path):
                    continue
                entries.append(
                    {
                        "path": relative_path,
                        "type": "file",
                        "size": full_path.stat().st_size,
                    }
                )

        return sorted(entries, key=lambda item: item["path"])

    def read_file(self, path: str) -> str:
        file_path = self._safe_path(path)
        return file_path.read_text(encoding="utf-8", errors="replace")

    def search_code(
        self, query: str, file_paths: list[str] | None = None
    ) -> list[dict]:
        results = []
        target_paths = set(file_paths or [])
        for entry in self.repository.file_tree:
            if len(results) >= 10:
                break
            if target_paths and entry["path"] not in target_paths:
                continue
            try:
                content = self.read_file(entry["path"])
            except OSError:
                continue
            for line_number, line in enumerate(content.splitlines(), start=1):
                if query.lower() in line.lower():
                    results.append(
                        {
                            "path": entry["path"],
                            "line_number": line_number,
                            "line": line.strip(),
                        }
                    )
                    if len(results) >= 10:
                        break
        return results

    def _is_binary(self, path: Path) -> bool:
        try:
            with path.open("rb") as file:
                return b"\0" in file.read(1024)
        except OSError:
            return True

    def _safe_path(self, path: str) -> Path:
        root = Path(self.repository.source).expanduser().resolve()
        file_path = (root / path).resolve()
        if root not in file_path.parents and file_path != root:
            raise ValueError("File path must stay inside the repository.")
        if not file_path.is_file():
            raise FileNotFoundError(f"File not found: {path}")
        return file_path
