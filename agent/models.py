from django.db import models


class Repository(models.Model):
    SOURCE_GITHUB = "github"
    SOURCE_LOCAL = "local"
    SOURCE_TYPE_CHOICES = [
        (SOURCE_GITHUB, "GitHub"),
        (SOURCE_LOCAL, "Local"),
    ]

    source = models.CharField(max_length=500, unique=True)
    source_type = models.CharField(max_length=20, choices=SOURCE_TYPE_CHOICES)
    name = models.CharField(max_length=255)
    default_branch = models.CharField(max_length=100, default="main")
    local_path = models.CharField(max_length=500, null=True, blank=True)
    file_tree = models.JSONField(default=list, blank=True)
    last_analyzed = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        verbose_name_plural = "repositories"

    def __str__(self) -> str:
        return self.name


class ResearchSession(models.Model):
    STATUS_PENDING = "pending"
    STATUS_RUNNING = "running"
    STATUS_COMPLETED = "completed"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_RUNNING, "Running"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_FAILED, "Failed"),
    ]

    repo = models.ForeignKey(
        Repository, related_name="sessions", on_delete=models.CASCADE
    )
    question = models.TextField()
    final_answer = models.TextField(null=True, blank=True)
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING
    )
    tool_calls_count = models.IntegerField(default=0)
    token_usage = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(null=True, blank=True)
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return self.question[:80]


class ToolCallLog(models.Model):
    session = models.ForeignKey(
        ResearchSession, related_name="tool_calls", on_delete=models.CASCADE
    )
    tool_name = models.CharField(max_length=100)
    tool_input = models.JSONField(default=dict, blank=True)
    tool_output = models.TextField()
    file_path = models.CharField(max_length=500, null=True, blank=True)
    note = models.TextField(null=True, blank=True)
    sequence = models.IntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sequence", "id"]

    def save(self, *args, **kwargs):
        if self.tool_output and len(self.tool_output) > 2000:
            self.tool_output = self.tool_output[:2000]
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.sequence}: {self.tool_name}"
