from abc import ABC, abstractmethod

NOISY_DIRS = {".git", "__pycache__", "node_modules", "venv", ".venv"}


class RepoBackend(ABC):
    def __init__(self, repository):
        self.repository = repository

    @abstractmethod
    def get_full_tree(self) -> list[dict]:
        raise NotImplementedError

    def list_files(self, path: str = "") -> list[dict]:
        return [
            entry
            for entry in self.get_full_tree()
            if entry["path"].startswith(path.strip("/"))
        ]

    @abstractmethod
    def read_file(self, path: str) -> str:
        raise NotImplementedError

    @abstractmethod
    def search_code(
        self, query: str, file_paths: list[str] | None = None
    ) -> list[dict]:
        raise NotImplementedError


def is_noisy_path(path: str) -> bool:
    return any(part in NOISY_DIRS for part in path.split("/"))
