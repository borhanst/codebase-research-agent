from django.contrib import admin

from agent.models import Repository, ResearchSession, ToolCallLog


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


class ToolCallLogInline(admin.TabularInline):
    model = ToolCallLog
    extra = 0
    readonly_fields = ["created_at"]


@admin.register(ResearchSession)
class ResearchSessionAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "repo",
        "status",
        "tool_calls_count",
        "started_at",
        "completed_at",
    ]
    list_filter = ["status", "started_at"]
    search_fields = ["question", "final_answer", "repo__name"]
    inlines = [ToolCallLogInline]


@admin.register(ToolCallLog)
class ToolCallLogAdmin(admin.ModelAdmin):
    list_display = ["id", "session", "sequence", "tool_name", "file_path"]
    list_filter = ["tool_name", "created_at"]
    search_fields = ["tool_name", "tool_output", "note", "file_path"]
