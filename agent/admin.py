from django.contrib import admin

from agent.models import Repository


@admin.register(Repository)
class RepositoryAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "name",
        "source_type",
        "source",
        "default_branch",
        "created_at",
    ]
    list_filter = ["source_type", "created_at"]
    search_fields = ["name", "source"]
