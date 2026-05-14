from django.urls import path

from agent.views import RepositoryDetailView, RepositoryListCreateView, health_check

urlpatterns = [
    path("health/", health_check, name="health-check"),
    path("repos/", RepositoryListCreateView.as_view(), name="repository-list"),
    path("repos/<int:pk>/", RepositoryDetailView.as_view(), name="repository-detail"),
]
