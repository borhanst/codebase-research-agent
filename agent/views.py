from django.http import JsonResponse
from django.utils import timezone
from requests import RequestException
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from agent.agent import run_research_agent
from agent.backends import get_backend
from agent.models import Repository, ResearchSession
from agent.serializers import (
    FollowUpRequestSerializer,
    RepositorySerializer,
    ResearchRequestSerializer,
    ResearchSessionSerializer,
    derive_repository_metadata,
)
from agent.tools.code_tools import (
    RepositoryNotLoadedError,
    get_repo_structure,
    list_files,
    read_file,
    search_code,
)


def health_check(request):
    return JsonResponse({"status": "ok"})


class ResearchView(generics.GenericAPIView):
    """
    POST /api/research/
    User sends repo source + question. Everything else is automatic.
    """

    serializer_class = ResearchRequestSerializer

    def get_queryset(self):
        queryset = ResearchSession.objects.select_related("repo").prefetch_related(
            "tool_calls"
        )
        source = self.request.query_params.get("source")
        if source:
            queryset = queryset.filter(repo__source=source)
        return queryset

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        source = serializer.validated_data["source"]
        question = serializer.validated_data["question"]

        # Get or create repo — user never calls this separately
        repo, _created = Repository.objects.get_or_create(
            source=source,
            defaults=derive_repository_metadata(source),
        )

        # Auto-load if not loaded yet — transparent to user
        if not repo.file_tree:
            try:
                backend = get_backend(repo)
                repo.file_tree = backend.get_full_tree()
                repo.last_analyzed = timezone.now()
                repo.save(update_fields=["file_tree", "last_analyzed"])
            except Exception as e:
                return Response(
                    {"error": f"Could not load repository: {e}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        # Create session and run agent
        session = ResearchSession.objects.create(repo=repo, question=question)

        try:
            run_research_agent(session.id)
        except Exception as e:
            return Response(
                {"error": str(e), "session_id": session.id},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        
        session.refresh_from_db()
        return Response(
            ResearchSessionSerializer(session).data,
            status=status.HTTP_201_CREATED,
        )

    def get(self, request):
        # List sessions, optionally filtered by source
        serializer = ResearchSessionSerializer(self.get_queryset(), many=True)
        return Response(serializer.data)


class ResearchDetailView(APIView):
    """
    GET  /api/research/{id}/       get session result
    """

    def get(self, request, pk):
        try:
            session = ResearchSession.objects.select_related("repo").get(pk=pk)
        except ResearchSession.DoesNotExist:
            return Response(
                {"error": "Session not found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(ResearchSessionSerializer(session).data)


class ResearchFollowUpView(generics.GenericAPIView):
    """
    POST /api/research/{id}/followup/
    Follow-up question on same repo — no URL needed.
    """

    serializer_class = FollowUpRequestSerializer

    def post(self, request, pk):
        # Get original session to find the repo
        try:
            original = ResearchSession.objects.select_related("repo").get(pk=pk)
        except ResearchSession.DoesNotExist:
            return Response(
                {"error": "Session not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        question = serializer.validated_data["question"]

        # Same repo, new session — no URL needed
        session = ResearchSession.objects.create(
            repo=original.repo,
            question=question,
        )

        try:
            run_research_agent(session.id)
        except Exception as e:
            return Response(
                {"error": str(e), "session_id": session.id},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        session.refresh_from_db()
        return Response(
            ResearchSessionSerializer(session).data,
            status=status.HTTP_201_CREATED,
        )


# Internal / admin only endpoints (keep for debugging/admin use)
class RepositoryListCreateView(generics.ListCreateAPIView):
    queryset = Repository.objects.all()
    serializer_class = RepositorySerializer


class RepositoryDetailView(generics.RetrieveAPIView):
    queryset = Repository.objects.all()
    serializer_class = RepositorySerializer


class RepositoryLoadView(APIView):
    def post(self, request, pk):
        repository = generics.get_object_or_404(Repository, pk=pk)
        backend = get_backend(repository)
        try:
            file_tree = backend.get_full_tree()
        except (OSError, RequestException, ValueError) as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        repository.file_tree = file_tree
        repository.last_analyzed = timezone.now()
        update_fields = ["file_tree", "last_analyzed"]
        if repository.source_type == Repository.SOURCE_LOCAL:
            repository.local_path = repository.source
            update_fields.append("local_path")
        repository.save(update_fields=update_fields)

        return Response(
            {
                "status": "loaded",
                "file_count": len(file_tree),
                "last_analyzed": repository.last_analyzed,
            },
            status=status.HTTP_200_OK,
        )


class RepositoryStructureView(APIView):
    def get(self, request, pk):
        try:
            return Response(get_repo_structure(pk))
        except Repository.DoesNotExist:
            return Response(
                {"error": "Repository not found."}, status=status.HTTP_404_NOT_FOUND
            )
        except RepositoryNotLoadedError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class RepositoryFilesView(APIView):
    def get(self, request, pk):
        try:
            return Response(list_files(pk, request.query_params.get("path", "")))
        except Repository.DoesNotExist:
            return Response(
                {"error": "Repository not found."}, status=status.HTTP_404_NOT_FOUND
            )
        except RepositoryNotLoadedError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class RepositoryFileView(APIView):
    def get(self, request, pk):
        file_path = request.query_params.get("path")
        if not file_path:
            return Response({"error": "Missing required query param: path"}, status=400)
        try:
            return Response(read_file(pk, file_path))
        except Repository.DoesNotExist:
            return Response(
                {"error": "Repository not found."}, status=status.HTTP_404_NOT_FOUND
            )
        except (FileNotFoundError, ValueError, RepositoryNotLoadedError) as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except RequestException as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class RepositorySearchView(APIView):
    def get(self, request, pk):
        query = request.query_params.get("q")
        if not query:
            return Response({"error": "Missing required query param: q"}, status=400)
        file_paths = request.query_params.getlist("file_path")
        if not file_paths:
            file_paths_param = request.query_params.get("file_paths")
            file_paths = (
                [path.strip() for path in file_paths_param.split(",") if path.strip()]
                if file_paths_param
                else None
            )
        try:
            return Response(search_code(pk, query, file_paths=file_paths))
        except Repository.DoesNotExist:
            return Response(
                {"error": "Repository not found."}, status=status.HTTP_404_NOT_FOUND
            )
        except (OSError, RequestException, ValueError, RepositoryNotLoadedError) as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class RepositorySessionsView(generics.ListAPIView):
    serializer_class = ResearchSessionSerializer

    def get_queryset(self):
        return (
            ResearchSession.objects.filter(repo_id=self.kwargs["pk"])
            .prefetch_related("tool_calls")
        )
