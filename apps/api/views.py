from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.request import Request
from rest_framework.response import Response

from apps.predictions.models import Analysis
from apps.predictions.services import ranked_predictions
from apps.projects.models import Project
from apps.projects.services import submit_project_analysis

from .serializers import (
    AnalysisCreateSerializer,
    AnalysisSerializer,
    PredictionSerializer,
    ProjectSerializer,
)


class ProjectListAPIView(generics.ListAPIView):
    serializer_class = ProjectSerializer

    def get_queryset(self):
        return Project.objects.filter(owner=self.request.user)


class AnalysisListCreateAPIView(generics.ListCreateAPIView):
    def get_queryset(self):
        return Analysis.objects.filter(project__owner=self.request.user).select_related("project")

    def get_serializer_class(self):
        return AnalysisCreateSerializer if self.request.method == "POST" else AnalysisSerializer

    def create(self, request: Request, *args, **kwargs) -> Response:
        input_serializer = AnalysisCreateSerializer(data=request.data, context={"request": request})
        input_serializer.is_valid(raise_exception=True)
        analysis, created = submit_project_analysis(input_serializer.validated_data["project"])
        analysis.refresh_from_db()  # the task may already have run (eager mode)
        body = AnalysisSerializer(analysis).data
        if created:
            return Response(body, status=status.HTTP_202_ACCEPTED)
        return Response(
            {"detail": "An analysis for this project is already pending or running.", "analysis": body},
            status=status.HTTP_409_CONFLICT,
        )


class AnalysisDetailAPIView(generics.RetrieveAPIView):
    serializer_class = AnalysisSerializer

    def get_queryset(self):
        return Analysis.objects.filter(project__owner=self.request.user)


class AnalysisPredictionsAPIView(generics.ListAPIView):
    serializer_class = PredictionSerializer

    def get_queryset(self):
        analysis = get_object_or_404(Analysis, pk=self.kwargs["pk"], project__owner=self.request.user)
        return ranked_predictions(analysis)
