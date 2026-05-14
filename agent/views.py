import os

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
    RepositorySerializer,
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
        try:
            return Response(search_code(pk, query))
        except Repository.DoesNotExist:
            return Response(
                {"error": "Repository not found."}, status=status.HTTP_404_NOT_FOUND
            )
        except (OSError, RequestException, ValueError, RepositoryNotLoadedError) as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class ResearchSessionListCreateView(generics.ListCreateAPIView):
    serializer_class = ResearchSessionSerializer

    def get_queryset(self):
        queryset = ResearchSession.objects.prefetch_related("tool_calls")
        repo_id = self.request.query_params.get("repo_id")
        if repo_id:
            queryset = queryset.filter(repo_id=repo_id)
        return queryset

    def create(self, request, *args, **kwargs):
        if "source" not in request.data:
            return super().create(request, *args, **kwargs)

        if not request.data.get("question"):
            return Response(
                {"error": "Missing required field: question"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not request.data.get("source"):
            return Response(
                {"error": "Missing required field: source"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not os.getenv("ANTHROPIC_API_KEY"):
            return Response(
                {"error": "ANTHROPIC_API_KEY is not configured"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        metadata = derive_repository_metadata(request.data["source"])
        repository, _created = Repository.objects.get_or_create(
            source=request.data["source"],
            defaults=metadata,
        )
        if not repository.file_tree:
            try:
                file_tree = get_backend(repository).get_full_tree()
            except (OSError, RequestException, ValueError) as exc:
                return Response(
                    {"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST
                )
            repository.file_tree = file_tree
            repository.last_analyzed = timezone.now()
            repository.save(update_fields=["file_tree", "last_analyzed"])

        session = ResearchSession.objects.create(
            repo=repository,
            question=request.data["question"],
            status=ResearchSession.STATUS_PENDING,
        )
        run_research_agent(session.id)
        serializer = self.get_serializer(
            ResearchSession.objects.prefetch_related("tool_calls").get(pk=session.id)
        )
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ResearchSessionDetailView(generics.RetrieveAPIView):
    queryset = ResearchSession.objects.prefetch_related("tool_calls")
    serializer_class = ResearchSessionSerializer


class RepositorySessionsView(generics.ListAPIView):
    serializer_class = ResearchSessionSerializer

    def get_queryset(self):
        return (
            ResearchSession.objects.filter(repo_id=self.kwargs["pk"])
            .prefetch_related("tool_calls")
        )
