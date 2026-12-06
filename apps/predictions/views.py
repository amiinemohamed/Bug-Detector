from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from .exporters import ExporterFactory, ExportError, UnsupportedFormat
from .models import Analysis, Prediction, SourceFile
from .services import dashboard_stats, level_counts, ranked_predictions


@login_required
def dashboard(request):
    return render(request, "predictions/dashboard.html", dashboard_stats(request.user))


@login_required
def analysis_list(request):
    analyses = Analysis.objects.filter(project__owner=request.user).select_related("project")
    page = Paginator(analyses, 20).get_page(request.GET.get("page"))
    return render(request, "predictions/analysis_list.html", {"page_obj": page})


@login_required
def analysis_detail(request, pk: int):
    analysis = get_object_or_404(
        Analysis.objects.select_related("project"), pk=pk, project__owner=request.user
    )
    predictions = ranked_predictions(analysis)
    query = request.GET.get("q", "").strip()
    level = request.GET.get("level", "")
    if query:
        predictions = predictions.filter(source_file__path__icontains=query)
    if level in Prediction.Level.values:
        predictions = predictions.filter(level=level)

    context = {
        "analysis": analysis,
        "page_obj": Paginator(predictions, 25).get_page(request.GET.get("page")),
        "query": query,
        "level": level,
        "levels": Prediction.Level,
        "risk_counts": level_counts(ranked_predictions(analysis)),
    }
    return render(request, "predictions/analysis_detail.html", context)


@login_required
def file_detail(request, pk: int, file_pk: int):
    source = get_object_or_404(
        SourceFile.objects.select_related("analysis__project", "metrics", "prediction"),
        pk=file_pk,
        analysis_id=pk,
        analysis__project__owner=request.user,
    )
    prediction = source.prediction
    explanation = prediction.explanation
    context = {
        "source": source,
        "analysis": source.analysis,
        "prediction": prediction,
        "metrics": source.metrics,
        "top_factors": prediction.top_factors,
        # Engine-provided contributions, shown as given (not recomputed here).
        "explanation_labels": [name for name, _ in explanation],
        "explanation_values": [value for _, value in explanation],
    }
    return render(request, "predictions/file_detail.html", context)


@login_required
def export_analysis(request, pk: int, fmt: str):
    analysis = get_object_or_404(
        Analysis.objects.select_related("project"), pk=pk, project__owner=request.user
    )
    try:
        exporter = ExporterFactory.create(fmt)
    except UnsupportedFormat:
        raise Http404("Unsupported export format.") from None
    if analysis.status != Analysis.Status.DONE:
        messages.error(request, "Only completed analyses can be exported.")
        return redirect("analysis_detail", pk=pk)
    try:
        content = exporter.export(analysis)
    except ExportError as exc:
        messages.error(request, str(exc))
        return redirect("analysis_detail", pk=pk)

    response = HttpResponse(content, content_type=exporter.content_type)
    response["Content-Disposition"] = f'attachment; filename="analysis-{analysis.pk}.{exporter.extension}"'
    return response
