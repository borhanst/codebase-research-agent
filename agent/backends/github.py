import hashlib
import subprocess
from pathlib import Path
from types import SimpleNamespace

from django.conf import settings

from agent.backends.base import RepoBackend
from agent.backends.local import LocalBackend


class GitHubBackend(RepoBackend):
    def __init__(self, repository):
        super().__init__(repository)
        repo_hash = hashlib.md5(repository.source.encode(), usedforsecurity=False)
        self.clone_dir = Path(settings.REPO_STORAGE_DIR) / repo_hash.hexdigest()

    def ensure_cloned(self) -> Path:
        if self.clone_dir.is_dir():
            return self.clone_dir

        self.clone_dir.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["git", "clone", "--depth=1", self.repository.source, str(self.clone_dir)],
            check=True,
            capture_output=True,
            text=True,
        )
        return self.clone_dir

    def get_full_tree(self) -> list[dict]:
        self.ensure_cloned()
        return self._local_backend().get_full_tree()

    def list_files(self, path: str = "") -> list[dict]:
        self.ensure_cloned()
        return self._local_backend().list_files(path)

    def read_file(self, path: str) -> str:
        self.ensure_cloned()
        return self._local_backend().read_file(path)

    def search_code(
        self, query: str, file_paths: list[str] | None = None
    ) -> list[dict]:
        self.ensure_cloned()
        return self._local_backend().search_code(query, file_paths=file_paths)

    def _local_backend(self) -> LocalBackend:
        local_repository = SimpleNamespace(
            source=str(self.clone_dir),
            file_tree=self.repository.file_tree,
        )
        return LocalBackend(local_repository)
