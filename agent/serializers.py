from pathlib import PurePath
from urllib.parse import urlparse

from rest_framework import serializers

from agent.models import Repository, ResearchSession, ToolCallLog


def derive_repository_metadata(source: str) -> dict[str, str]:
    parsed = urlparse(source)
    if parsed.netloc.lower() == "github.com":
        path_parts = [part for part in parsed.path.strip("/").split("/") if part]
        if len(path_parts) >= 2:
            return {
                "name": f"{path_parts[0]}/{path_parts[1].removesuffix('.git')}",
                "source_type": Repository.SOURCE_GITHUB,
            }

    return {
        "name": PurePath(source.rstrip("/")).name or source,
        "source_type": Repository.SOURCE_LOCAL,
    }


class RepositorySerializer(serializers.ModelSerializer):
    file_count = serializers.SerializerMethodField()

    class Meta:
        model = Repository
        fields = [
            "id",
            "source",
            "source_type",
            "name",
            "default_branch",
            "local_path",
            "file_count",
            "last_analyzed",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "source_type",
            "name",
            "local_path",
            "file_count",
            "last_analyzed",
            "created_at",
        ]
        extra_kwargs = {
            "source": {"validators": []},
        }

    def create(self, validated_data):
        source = validated_data["source"]
        metadata = derive_repository_metadata(source)
        repository, _created = Repository.objects.get_or_create(
            source=source,
            defaults={
                **metadata,
                "default_branch": validated_data.get("default_branch", "main"),
            },
        )
        return repository

    def get_file_count(self, obj) -> int:
        return len(obj.file_tree or [])


class ToolCallLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = ToolCallLog
        fields = [
            "id",
            "tool_name",
            "tool_input",
            "tool_output",
            "file_path",
            "note",
            "sequence",
            "created_at",
        ]
        read_only_fields = fields


class ResearchSessionSerializer(serializers.ModelSerializer):
    repo_id = serializers.PrimaryKeyRelatedField(
        queryset=Repository.objects.all(), source="repo", write_only=True
    )
    tool_calls = ToolCallLogSerializer(many=True, read_only=True)

    class Meta:
        model = ResearchSession
        fields = [
            "id",
            "repo_id",
            "repo",
            "question",
            "final_answer",
            "status",
            "tool_calls_count",
            "token_usage",
            "error_message",
            "started_at",
            "completed_at",
            "tool_calls",
        ]
        read_only_fields = [
            "id",
            "repo",
            "final_answer",
            "status",
            "tool_calls_count",
            "token_usage",
            "error_message",
            "started_at",
            "completed_at",
            "tool_calls",
        ]


class ResearchRequestSerializer(serializers.Serializer):
    """Input for POST /api/research/"""
    source = serializers.CharField(
        help_text="GitHub URL or local path"
    )
    question = serializers.CharField(
        help_text="Natural language question about the codebase"
    )


class FollowUpRequestSerializer(serializers.Serializer):
    """Input for POST /api/research/{id}/followup/"""
    question = serializers.CharField(
        help_text="Follow-up question — repo is inferred from the session"
    )
