from django.urls import path

from agent.views import (
    RepositoryDetailView,
    RepositoryFilesView,
    RepositoryFileView,
    RepositoryListCreateView,
    RepositoryLoadView,
    RepositorySearchView,
    RepositorySessionsView,
    RepositoryStructureView,
    ResearchDetailView,
    ResearchFollowUpView,
    ResearchView,
    health_check,
)

urlpatterns = [
    path("health/", health_check, name="health-check"),
    # User-facing research endpoints
    path(
        "research/",
        ResearchView.as_view(),
        name="research",
    ),
    path(
        "research/<int:pk>/",
        ResearchDetailView.as_view(),
        name="research-detail",
    ),
    path(
        "research/<int:pk>/followup/",
        ResearchFollowUpView.as_view(),
        name="research-followup",
    ),
    # Internal / admin only endpoints (keep for debugging/admin use)
    path("repos/", RepositoryListCreateView.as_view(), name="repository-list"),
    path("repos/<int:pk>/", RepositoryDetailView.as_view(), name="repository-detail"),
    path("repos/<int:pk>/load/", RepositoryLoadView.as_view(), name="repository-load"),
    path(
        "repos/<int:pk>/structure/",
        RepositoryStructureView.as_view(),
        name="repository-structure",
    ),
    path(
        "repos/<int:pk>/files/",
        RepositoryFilesView.as_view(),
        name="repository-files",
    ),
    path("repos/<int:pk>/file/", RepositoryFileView.as_view(), name="repository-file"),
    path(
        "repos/<int:pk>/search/",
        RepositorySearchView.as_view(),
        name="repository-search",
    ),
    path(
        "repos/<int:pk>/sessions/",
        RepositorySessionsView.as_view(),
        name="repository-sessions",
    ),
]
