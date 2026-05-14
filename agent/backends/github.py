import os
from urllib.parse import urlparse

import requests

from agent.backends.base import RepoBackend, is_noisy_path


class GitHubBackend(RepoBackend):
    def get_full_tree(self) -> list[dict]:
        owner, repo = self._owner_repo()
        url = (
            f"https://api.github.com/repos/{owner}/{repo}/git/trees/"
            f"{self.repository.default_branch}?recursive=1"
        )
        headers = {"Accept": "application/vnd.github+json"}
        token = os.getenv("GITHUB_TOKEN")
        if token:
            headers["Authorization"] = f"Bearer {token}"

        response = requests.get(url, headers=headers, timeout=30)
        response.raise_for_status()
        tree = response.json().get("tree", [])

        return [
            {"path": item["path"], "type": "file", "size": item.get("size", 0)}
            for item in tree
            if item.get("type") == "blob" and not is_noisy_path(item["path"])
        ]

    def read_file(self, path: str) -> str:
        raise NotImplementedError("read_file is added in Slice 5")

    def search_code(self, query: str) -> list[dict]:
        raise NotImplementedError("search_code is added in Slice 5")

    def _owner_repo(self) -> tuple[str, str]:
        parsed = urlparse(self.repository.source)
        parts = [part for part in parsed.path.strip("/").split("/") if part]
        if len(parts) < 2:
            raise ValueError("GitHub source must include owner and repository name")
        return parts[0], parts[1].removesuffix(".git")
