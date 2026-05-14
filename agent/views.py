from django.http import JsonResponse
from rest_framework import generics

from agent.models import Repository
from agent.serializers import RepositorySerializer


def health_check(request):
    return JsonResponse({"status": "ok"})


class RepositoryListCreateView(generics.ListCreateAPIView):
    queryset = Repository.objects.all()
    serializer_class = RepositorySerializer


class RepositoryDetailView(generics.RetrieveAPIView):
    queryset = Repository.objects.all()
    serializer_class = RepositorySerializer
