from django.urls import path

from . import views

urlpatterns = [
    path("projects/", views.ProjectListAPIView.as_view(), name="api-projects"),
    path("analyses/", views.AnalysisListCreateAPIView.as_view(), name="api-analyses"),
    path("analyses/<int:pk>/", views.AnalysisDetailAPIView.as_view(), name="api-analysis-detail"),
    path(
        "analyses/<int:pk>/predictions/",
        views.AnalysisPredictionsAPIView.as_view(),
        name="api-analysis-predictions",
    ),
]
