from apps.predictions.models import Analysis
from apps.predictions.services import create_analysis
from apps.predictions.tasks import enqueue_analysis

from .models import Project


def submit_project_analysis(project: Project) -> tuple[Analysis, bool]:
    """Start an analysis for a project unless one is already pending or running.

    Returns (analysis, created). Used by the web views and the REST API alike.
    """
    analysis, created = create_analysis(project)
    if created:
        enqueue_analysis(analysis)
    return analysis, created
