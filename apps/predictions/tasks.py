import logging

from celery import shared_task
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import Analysis
from .services import execute_analysis

logger = logging.getLogger(__name__)


# Soft limit: SoftTimeLimitExceeded is raised inside execute_analysis, which marks the run failed.
@shared_task(name="predictions.run_analysis", soft_time_limit=settings.ANALYSIS_TIME_LIMIT)
def run_analysis(analysis_id: int) -> str:
    return execute_analysis(analysis_id).status


def enqueue_analysis(analysis: Analysis) -> None:
    """Queue the analysis once the surrounding transaction has committed."""

    def _queue() -> None:
        try:
            run_analysis.delay(analysis.pk)
        except Exception as exc:  # e.g. Redis unreachable: fail visibly instead of hanging
            logger.exception("Could not queue analysis %s.", analysis.pk)
            Analysis.objects.filter(pk=analysis.pk, status=Analysis.Status.PENDING).update(
                status=Analysis.Status.FAILED,
                error_message=f"Could not queue analysis: {exc}"[:2000],
                completed_at=timezone.now(),
            )

    transaction.on_commit(_queue)
