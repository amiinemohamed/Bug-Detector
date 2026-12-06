from django.conf import settings


def engine_status(request):
    """Lets templates warn that results come from the fake engine."""
    return {"mock_engine": settings.ANALYSIS_SERVICE_CLASS.endswith("MockAnalysisService")}
