from agent.backends.github import GitHubBackend
from agent.backends.local import LocalBackend
from agent.models import Repository


def get_backend(repository: Repository):
    if repository.source_type == Repository.SOURCE_GITHUB:
        return GitHubBackend(repository)
    return LocalBackend(repository)
