from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.projects.models import Project


class Analysis(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        RUNNING = "running", "Running"
        DONE = "done", "Done"
        FAILED = "failed", "Failed"

    ACTIVE_STATUSES = (Status.PENDING, Status.RUNNING)

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="analyses")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    n_commits = models.PositiveIntegerField(null=True, blank=True)
    n_files = models.PositiveIntegerField(null=True, blank=True)
    error_message = models.TextField(blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["project", "status"]),
            models.Index(fields=["created_at"]),
        ]

    def __str__(self) -> str:
        return f"Analysis #{self.pk} ({self.project})"

    @property
    def is_active(self) -> bool:
        return self.status in self.ACTIVE_STATUSES

    @property
    def status_badge_class(self) -> str:
        return {
            self.Status.PENDING: "secondary",
            self.Status.RUNNING: "info",
            self.Status.DONE: "success",
            self.Status.FAILED: "danger",
        }[self.status]


class SourceFile(models.Model):
    analysis = models.ForeignKey(Analysis, on_delete=models.CASCADE, related_name="files")
    path = models.CharField(max_length=500)

    class Meta:
        ordering = ["path"]
        constraints = [
            models.UniqueConstraint(fields=["analysis", "path"], name="unique_path_per_analysis"),
        ]

    def __str__(self) -> str:
        return self.path


class FileMetrics(models.Model):
    source_file = models.OneToOneField(SourceFile, on_delete=models.CASCADE, related_name="metrics")
    loc = models.PositiveIntegerField()
    cc_mean = models.FloatField(validators=[MinValueValidator(0)])
    cc_max = models.PositiveIntegerField()
    n_functions = models.PositiveIntegerField()
    mi = models.FloatField()
    n_commits = models.PositiveIntegerField()
    churn = models.PositiveIntegerField()
    churn_rel = models.FloatField(validators=[MinValueValidator(0)])
    n_authors = models.PositiveIntegerField()
    age_days = models.PositiveIntegerField()
    n_fixes = models.PositiveIntegerField()

    def __str__(self) -> str:
        return f"Metrics for {self.source_file}"


class Prediction(models.Model):
    class Level(models.TextChoices):
        LOW = "FAIBLE", "Low"
        MEDIUM = "MOYEN", "Medium"
        HIGH = "ELEVE", "High"

    source_file = models.OneToOneField(SourceFile, on_delete=models.CASCADE, related_name="prediction")
    score = models.FloatField(validators=[MinValueValidator(0.0), MaxValueValidator(1.0)])
    level = models.CharField(max_length=10, choices=Level.choices)
    # Ordered list of [feature_name, contribution] pairs, as produced by the engine (SHAP values).
    explanation = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-score"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(score__gte=0.0, score__lte=1.0), name="score_between_0_and_1"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.source_file}: {self.score:.2f} ({self.level})"

    @property
    def top_factors(self) -> list[tuple[str, float]]:
        """The three features with the largest absolute contribution."""
        pairs = [(str(name), float(value)) for name, value in self.explanation]
        return sorted(pairs, key=lambda pair: abs(pair[1]), reverse=True)[:3]

    @property
    def badge_class(self) -> str:
        return {
            self.Level.HIGH: "danger",
            self.Level.MEDIUM: "warning",
            self.Level.LOW: "success",
        }[self.level]
