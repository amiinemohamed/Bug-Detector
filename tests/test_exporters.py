import csv
import io
import unittest
from unittest import mock

from django.test import TestCase
from django.urls import reverse

from apps.predictions.exporters import (
    CsvExporter,
    ExporterFactory,
    ExportError,
    PdfExporter,
    UnsupportedFormat,
)
from apps.predictions.models import Analysis, FileMetrics, Prediction, SourceFile

from .helpers import make_done_analysis, make_project, make_user


def _weasyprint_loads() -> bool:
    """WeasyPrint needs native Pango libraries; they exist in Docker and CI but not on every laptop."""
    try:
        from weasyprint import HTML  # noqa: F401
    except (ImportError, OSError):
        return False
    return True


WEASYPRINT_AVAILABLE = _weasyprint_loads()


class ExporterFactoryTests(TestCase):
    def test_known_formats_are_created(self):
        self.assertIsInstance(ExporterFactory.create("csv"), CsvExporter)
        self.assertIsInstance(ExporterFactory.create("PDF"), PdfExporter)
        self.assertEqual(set(ExporterFactory.formats()), {"csv", "pdf"})

    def test_unknown_format_raises(self):
        with self.assertRaises(UnsupportedFormat):
            ExporterFactory.create("xlsx")


class CsvExportTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.analysis = make_done_analysis(make_project(self.user))

    def test_csv_has_header_and_one_row_per_file_most_dangerous_first(self):
        content = CsvExporter().export(self.analysis).decode("utf-8")
        rows = list(csv.reader(io.StringIO(content)))
        self.assertEqual(rows[0][:3], ["path", "level", "score"])
        self.assertIn("loc", rows[0])
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[1][0], "flask/app.py")
        self.assertEqual(rows[1][1], "ELEVE")

    def test_formula_like_paths_are_neutralised(self):
        SourceFile.objects.create(analysis=self.analysis, path='=HYPERLINK("x")')
        analysis_file = SourceFile.objects.get(path='=HYPERLINK("x")')
        # Attach metrics and a prediction so the exporter can include the row.
        FileMetrics.objects.create(
            source_file=analysis_file,
            loc=1,
            cc_mean=1,
            cc_max=1,
            n_functions=0,
            mi=1,
            n_commits=0,
            churn=0,
            churn_rel=0,
            n_authors=0,
            age_days=0,
            n_fixes=0,
        )

        Prediction.objects.create(source_file=analysis_file, score=0.01, level="FAIBLE")
        content = CsvExporter().export(self.analysis).decode("utf-8")
        self.assertIn("'=HYPERLINK", content)


class ExportViewTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.client.force_login(self.user)
        self.analysis = make_done_analysis(make_project(self.user))

    def test_csv_download(self):
        response = self.client.get(reverse("analysis_export", args=[self.analysis.pk, "csv"]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv")
        self.assertIn(f"analysis-{self.analysis.pk}.csv", response["Content-Disposition"])
        self.assertIn(b"flask/app.py", response.content)

    def test_unknown_format_is_404(self):
        response = self.client.get(reverse("analysis_export", args=[self.analysis.pk, "xlsx"]))
        self.assertEqual(response.status_code, 404)

    def test_pending_analysis_cannot_be_exported(self):
        pending = Analysis.objects.create(project=self.analysis.project)
        response = self.client.get(reverse("analysis_export", args=[pending.pk, "csv"]))
        self.assertRedirects(response, reverse("analysis_detail", args=[pending.pk]))

    def test_other_users_cannot_export(self):
        self.client.force_login(make_user("eve"))
        response = self.client.get(reverse("analysis_export", args=[self.analysis.pk, "csv"]))
        self.assertEqual(response.status_code, 404)

    def test_anonymous_users_cannot_export(self):
        self.client.logout()
        response = self.client.get(reverse("analysis_export", args=[self.analysis.pk, "csv"]))
        self.assertEqual(response.status_code, 302)

    def test_pdf_export_reports_missing_libraries_instead_of_crashing(self):
        with mock.patch("apps.predictions.exporters.PdfExporter.export", side_effect=ExportError("no pango")):
            response = self.client.get(
                reverse("analysis_export", args=[self.analysis.pk, "pdf"]), follow=True
            )
        self.assertContains(response, "no pango")


class PdfExportTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.analysis = make_done_analysis(make_project(self.user))

    @mock.patch("apps.predictions.exporters.PdfExporter.export", return_value=b"%PDF-1.7 fake")
    def test_pdf_view_returns_pdf_content_type(self, _export):
        self.client.force_login(self.user)
        response = self.client.get(reverse("analysis_export", args=[self.analysis.pk, "pdf"]))
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn(f"analysis-{self.analysis.pk}.pdf", response["Content-Disposition"])

    @mock.patch.dict("sys.modules", {"weasyprint": None})
    def test_missing_weasyprint_raises_export_error(self):
        with self.assertRaises(ExportError):
            PdfExporter().export(self.analysis)

    @unittest.skipUnless(
        WEASYPRINT_AVAILABLE, "WeasyPrint native libraries are not installed here; runs in Docker/CI"
    )
    def test_real_pdf_is_generated(self):
        content = PdfExporter().export(self.analysis)
        self.assertTrue(content.startswith(b"%PDF"))
        self.assertIn(b"%%EOF", content[-64:])
