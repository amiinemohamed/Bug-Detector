"""CSV and PDF exports of an analysis. Callers must check ownership before exporting."""

from __future__ import annotations

import csv
import io
from abc import ABC, abstractmethod
from typing import Any

from django.conf import settings
from django.template.loader import render_to_string

from .models import Analysis, Prediction
from .services import METRIC_FIELDS, level_counts, ranked_predictions


class ExportError(Exception):
    """The export could not be produced (for example, WeasyPrint's system libraries are missing)."""


class UnsupportedFormat(ValueError):
    pass


class BaseExporter(ABC):
    content_type: str
    extension: str

    @abstractmethod
    def export(self, analysis: Analysis) -> bytes: ...


def _safe_cell(value: Any) -> Any:
    """Stop spreadsheet formula injection from attacker-controlled file names."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@"):
        return "'" + value
    return value


class CsvExporter(BaseExporter):
    content_type = "text/csv"
    extension = "csv"
    header = ("path", "level", "score", *METRIC_FIELDS)

    def export(self, analysis: Analysis) -> bytes:
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(self.header)
        for prediction in ranked_predictions(analysis):
            metrics = prediction.source_file.metrics
            writer.writerow(
                [
                    _safe_cell(prediction.source_file.path),
                    prediction.level,
                    prediction.score,
                    *(getattr(metrics, field) for field in METRIC_FIELDS),
                ]
            )
        return buffer.getvalue().encode("utf-8")


def report_context(analysis: Analysis) -> dict[str, Any]:
    predictions = list(ranked_predictions(analysis))
    return {
        "analysis": analysis,
        "project": analysis.project,
        "risk_counts": level_counts(ranked_predictions(analysis)),
        "high_risk": [p for p in predictions if p.level == Prediction.Level.HIGH],
        "predictions": predictions,
        "metric_fields": METRIC_FIELDS,
        "generated_at": analysis.completed_at,
    }


class PdfExporter(BaseExporter):
    content_type = "application/pdf"
    extension = "pdf"

    def export(self, analysis: Analysis) -> bytes:
        try:
            # Imported lazily: WeasyPrint needs native Pango/GObject libraries (present in Docker).
            from weasyprint import HTML
        except (ImportError, OSError) as exc:
            raise ExportError(f"PDF export is unavailable on this server: {exc}") from exc
        html = render_to_string("predictions/report.html", report_context(analysis))
        return HTML(string=html, base_url=str(settings.BASE_DIR)).write_pdf()


class ExporterFactory:
    _exporters: dict[str, type[BaseExporter]] = {"csv": CsvExporter, "pdf": PdfExporter}

    @classmethod
    def create(cls, fmt: str) -> BaseExporter:
        try:
            return cls._exporters[fmt.lower()]()
        except KeyError:
            raise UnsupportedFormat(fmt) from None

    @classmethod
    def formats(cls) -> tuple[str, ...]:
        return tuple(cls._exporters)
