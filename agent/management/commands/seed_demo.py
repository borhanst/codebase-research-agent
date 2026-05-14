import os

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from agent.agent import run_research_agent
from agent.backends import get_backend
from agent.models import Repository, ResearchSession
from agent.serializers import derive_repository_metadata

DEMO_SOURCE = "https://github.com/encode/httpx"
DEMO_QUESTIONS = [
    "How does retry logic work?",
    "Where is connection pooling implemented?",
]


class Command(BaseCommand):
    help = "Create demo repository and research sessions."

    def handle(self, *args, **options):
        if not os.getenv("ANTHROPIC_API_KEY"):
            raise CommandError("ANTHROPIC_API_KEY is not configured")

        self.stdout.write("Registering encode/httpx...")
        repository = self._get_or_create_repository()
        self._load_repository(repository)

        for index, question in enumerate(DEMO_QUESTIONS, start=1):
            session = self._get_or_create_session(repository, question)
            if session.status == ResearchSession.STATUS_COMPLETED:
                self.stdout.write(
                    f'Session {index}: "{question}" already completed '
                    f"({session.tool_calls_count} tool calls)"
                )
                continue

            self.stdout.write(f'Running session {index}: "{question}"...')
            run_research_agent(session.id)
            session.refresh_from_db()
            self.stdout.write(
                f"Session {index}: {session.status} "
                f"({session.tool_calls_count} tool calls)"
            )

        self.stdout.write("Done. View results at GET /api/sessions/")

    def _get_or_create_repository(self) -> Repository:
        metadata = derive_repository_metadata(DEMO_SOURCE)
        repository, _created = Repository.objects.get_or_create(
            source=DEMO_SOURCE,
            defaults=metadata,
        )
        return repository

    def _load_repository(self, repository: Repository) -> None:
        if repository.file_tree:
            self.stdout.write(
                f"File tree already loaded ({len(repository.file_tree)} files)."
            )
            return

        backend = get_backend(repository)
        file_tree = backend.get_full_tree()
        repository.file_tree = file_tree
        repository.last_analyzed = timezone.now()
        update_fields = ["file_tree", "last_analyzed"]
        clone_dir = getattr(backend, "clone_dir", None)
        if clone_dir:
            repository.local_path = str(clone_dir)
            update_fields.append("local_path")
        repository.save(update_fields=update_fields)
        self.stdout.write(f"Loading file tree ({len(file_tree)} files)...")

    def _get_or_create_session(
        self, repository: Repository, question: str
    ) -> ResearchSession:
        session, _created = ResearchSession.objects.get_or_create(
            repo=repository,
            question=question,
            defaults={"status": ResearchSession.STATUS_PENDING},
        )
        return session
