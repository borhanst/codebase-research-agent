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
        owner, repo = self._owner_repo()
        url = (
            f"https://raw.githubusercontent.com/{owner}/{repo}/"
            f"{self.repository.default_branch}/{path}"
        )
        response = requests.get(url, headers=self._headers(), timeout=30)
        response.raise_for_status()
        return response.text

    def search_code(self, query: str) -> list[dict] | dict:
        token = os.getenv("GITHUB_TOKEN")
        if not token:
            return {
                "error": (
                    "GitHub token required for code search. "
                    "Set GITHUB_TOKEN in .env."
                )
            }

        owner, repo = self._owner_repo()
        response = requests.get(
            "https://api.github.com/search/code",
            headers=self._headers(),
            params={"q": f"{query} repo:{owner}/{repo}"},
            timeout=30,
        )
        response.raise_for_status()

        results = []
        for item in response.json().get("items", []):
            if len(results) >= 10:
                break
            remaining = 10 - len(results)
            results.extend(self._matches_in_file(item["path"], query, remaining))
        return results[:10]

    def _owner_repo(self) -> tuple[str, str]:
        parsed = urlparse(self.repository.source)
        parts = [part for part in parsed.path.strip("/").split("/") if part]
        if len(parts) < 2:
            raise ValueError("GitHub source must include owner and repository name")
        return parts[0], parts[1].removesuffix(".git")

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/vnd.github+json"}
        token = os.getenv("GITHUB_TOKEN")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def _matches_in_file(self, path: str, query: str, limit: int) -> list[dict]:
        matches = []
        try:
            content = self.read_file(path)
        except requests.RequestException:
            return matches

        for line_number, line in enumerate(content.splitlines(), start=1):
            if query.lower() in line.lower():
                matches.append(
                    {"path": path, "line_number": line_number, "line": line.strip()}
                )
                if len(matches) >= limit:
                    break
        return matches
