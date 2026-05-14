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
