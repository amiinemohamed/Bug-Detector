from rest_framework import serializers

from apps.predictions.models import Analysis, FileMetrics, Prediction
from apps.predictions.services import METRIC_FIELDS
from apps.projects.models import Project


class ProjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = Project
        fields = ("id", "name", "repository_url", "description", "created_at")
        read_only_fields = fields


class AnalysisSerializer(serializers.ModelSerializer):
    class Meta:
        model = Analysis
        fields = (
            "id",
            "project",
            "status",
            "n_commits",
            "n_files",
            "error_message",
            "started_at",
            "completed_at",
            "created_at",
        )
        read_only_fields = fields


class AnalysisCreateSerializer(serializers.Serializer):
    project = serializers.PrimaryKeyRelatedField(queryset=Project.objects.none())

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        if request is not None and request.user.is_authenticated:
            # Other users' projects are "invalid choices", so their existence is not revealed.
            self.fields["project"].queryset = Project.objects.filter(owner=request.user)


class FileMetricsSerializer(serializers.ModelSerializer):
    class Meta:
        model = FileMetrics
        fields = METRIC_FIELDS


class PredictionSerializer(serializers.ModelSerializer):
    path = serializers.CharField(source="source_file.path", read_only=True)
    source_file_id = serializers.IntegerField(source="source_file.id", read_only=True)
    metrics = FileMetricsSerializer(source="source_file.metrics", read_only=True)

    class Meta:
        model = Prediction
        fields = ("source_file_id", "path", "score", "level", "explanation", "metrics")
        read_only_fields = fields
