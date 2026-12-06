from django.conf import settings
from django.core.validators import URLValidator
from django.db import models
from django.urls import reverse


class Project(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="projects")
    name = models.CharField(max_length=120)
    repository_url = models.URLField(max_length=500, validators=[URLValidator(schemes=["http", "https"])])
    # Reserved for a local checkout once the engine supports it; not exposed in forms
    # because letting web users point the engine at arbitrary server paths is unsafe.
    local_path = models.CharField(max_length=500, blank=True)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["owner", "name"], name="unique_project_name_per_owner"),
        ]
        indexes = [models.Index(fields=["owner", "created_at"])]

    def __str__(self) -> str:
        return self.name

    def get_absolute_url(self) -> str:
        return reverse("project_detail", args=[self.pk])
