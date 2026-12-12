"""Analysis workflow: engine adapter, result validation, persistence and status transitions.

The engine contract is ``AnalysisService.run(repo_url_or_path: str) -> dict``. The class is
selected by ``settings.ANALYSIS_SERVICE_CLASS``; this module never imports the engine itself.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import math
import os
import re
import shutil
import socket
import stat
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from django.conf import settings
from django.db import transaction
from django.db.models import Count, QuerySet
from django.utils import timezone
from django.utils.module_loading import import_string

from apps.projects.models import Project

from .models import Analysis, FileMetrics, Prediction, SourceFile

logger = logging.getLogger(__name__)

MAX_ERROR_LENGTH = 2000
INT_METRICS = ("loc", "cc_max", "n_functions", "n_commits", "churn", "n_authors", "age_days", "n_fixes")
FLOAT_METRICS = ("cc_mean", "mi", "churn_rel")
METRIC_FIELDS = INT_METRICS + FLOAT_METRICS
MAX_PATH_LENGTH = 500


class AnalysisServiceError(Exception):
    """The engine could not produce a result (crash, missing file, unreachable repo...)."""


class InvalidAnalysisResult(ValueError):
    """The engine returned data that does not follow the contract."""


class MockAnalysisService:
    """Stand-in for the real engine: returns ``fake_data/fake_result.json``.

    It ignores its argument on purpose. Swap it for the real engine by setting
    ``ANALYSIS_SERVICE_CLASS`` (see README, "Replacing the mock engine").
    """

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path or settings.FAKE_RESULT_PATH)

    def run(self, repo_url_or_path: str) -> dict[str, Any]:
        try:
            with self.path.open(encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            raise AnalysisServiceError(f"Cannot load fake result {self.path}: {exc}") from exc


class RepositoryNotAllowed(ValueError):
    """The repository URL is not one we are willing to clone."""


REPO_SEGMENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def check_repo_url(url: str) -> None:
    """Accept only public http(s) repository URLs.

    Blocks local paths (the engine would read them directly), credentials in the URL,
    traversal segments in the path, and hosts that resolve to private or loopback addresses.
    """
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise RepositoryNotAllowed("Only http(s) repository URLs are allowed.")
    if parsed.username or parsed.password:
        raise RepositoryNotAllowed("Repository URLs must not contain credentials.")
    segments = [s for s in parsed.path.split("/") if s]
    if not segments or not all(REPO_SEGMENT.match(s) for s in segments):
        raise RepositoryNotAllowed("Repository URL path is not valid.")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        addresses = socket.getaddrinfo(parsed.hostname, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise RepositoryNotAllowed(f"Cannot resolve repository host {parsed.hostname!r}.") from exc
    # is_global is False for private, loopback, link-local, reserved and multicast addresses.
    if not all(ipaddress.ip_address(info[4][0]).is_global for info in addresses):
        raise RepositoryNotAllowed("Repository host resolves to a non-public address.")


def _remove_tree(path: Path) -> None:
    """Delete a clone. Git marks its object files read-only, which Windows refuses to delete."""

    def clear_readonly_and_retry(func, target, _exc_info):
        os.chmod(target, stat.S_IWRITE)
        func(target)

    try:
        shutil.rmtree(path, onerror=clear_readonly_and_retry)
    except OSError:
        logger.warning("Could not remove temporary clone %s.", path, exc_info=True)


class RealAnalysisService:
    """Runs the team's analysis engine (``core.services.AnalysisService``) on a public repository.

    Returns the engine's dict unchanged; ``save_result`` validates it against the contract.
    """

    def run(self, repo_url_or_path: str) -> dict:
        check_repo_url(repo_url_or_path)
        # Git must never stop to ask for a password inside the worker.
        os.environ.setdefault("GIT_TERMINAL_PROMPT", "0")
        root = Path(settings.ANALYSIS_WORKDIR)
        root.mkdir(parents=True, exist_ok=True)
        # A fresh directory per run: the engine reuses any clone it finds, so two projects
        # with the same repository name would otherwise share one clone.
        workdir = Path(tempfile.mkdtemp(dir=root))
        try:
            return self.analyse(repo_url_or_path, workdir)
        finally:
            _remove_tree(workdir)

    @staticmethod
    def analyse(source: str, workdir: Path) -> dict:
        """Invoke the engine entry point. ``source`` may be a local repository (tests only)."""
        # Imported lazily so the engine's heavy dependencies load only in real mode.
        from core.services import AnalysisService

        return AnalysisService(workdir=str(workdir)).run(source)


def get_analysis_service() -> Any:
    return import_string(settings.ANALYSIS_SERVICE_CLASS)()


# --- Validation -------------------------------------------------------------------------


def _label(where: str, key: str) -> str:
    return f"{where}.{key}" if where else key


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _int_field(data: dict, key: str, where: str, errors: list[str]) -> int | None:
    value = data.get(key)
    if _is_number(value) and value >= 0 and float(value).is_integer():
        return int(value)
    errors.append(f"{_label(where, key)}: must be a non-negative integer, got {value!r}")
    return None


def _float_field(
    data: dict, key: str, where: str, errors: list[str], low: float = -math.inf, high: float = math.inf
) -> float | None:
    value = data.get(key)
    if _is_number(value) and low <= value <= high:
        return float(value)
    errors.append(f"{_label(where, key)}: must be a number in [{low}, {high}], got {value!r}")
    return None


def _explanation(raw: Any, where: str, errors: list[str]) -> list[list[Any]]:
    if not isinstance(raw, list):
        errors.append(f"{where}.explanation: must be a list of [feature, value] pairs")
        return []
    pairs: list[list[Any]] = []
    for index, pair in enumerate(raw):
        if (
            isinstance(pair, (list, tuple))
            and len(pair) == 2
            and isinstance(pair[0], str)
            and _is_number(pair[1])
        ):
            pairs.append([pair[0], float(pair[1])])
        else:
            errors.append(f"{where}.explanation[{index}]: must be [feature_name, number]")
    return pairs


def _validate_file(item: Any, where: str, errors: list[str]) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        errors.append(f"{where}: must be an object")
        return None
    before = len(errors)

    path = item.get("path")
    if not isinstance(path, str) or not path.strip() or len(path) > MAX_PATH_LENGTH:
        errors.append(f"{where}.path: must be a non-empty string of at most {MAX_PATH_LENGTH} characters")

    metrics_raw = item.get("metrics")
    if not isinstance(metrics_raw, dict):
        errors.append(f"{where}.metrics: must be an object")
        metrics_raw = {}
    mwhere = f"{where}.metrics"
    metrics: dict[str, Any] = {key: _int_field(metrics_raw, key, mwhere, errors) for key in INT_METRICS}
    metrics["cc_mean"] = _float_field(metrics_raw, "cc_mean", mwhere, errors, low=0)
    metrics["mi"] = _float_field(metrics_raw, "mi", mwhere, errors)
    metrics["churn_rel"] = _float_field(metrics_raw, "churn_rel", mwhere, errors, low=0)

    score = _float_field(item, "score", where, errors, low=0.0, high=1.0)
    level = item.get("level")
    if level not in Prediction.Level.values:
        errors.append(f"{where}.level: must be one of {', '.join(Prediction.Level.values)}, got {level!r}")
    explanation = _explanation(item.get("explanation", []), where, errors)

    if len(errors) > before:
        return None
    return {"path": path, "metrics": metrics, "score": score, "level": level, "explanation": explanation}


def validate_result(raw: Any) -> dict[str, Any]:
    """Check an engine result against the contract and return a cleaned copy.

    Raises ``InvalidAnalysisResult`` listing every problem found (first 10), so nothing
    partial is ever saved.
    """
    if not isinstance(raw, dict):
        raise InvalidAnalysisResult("the result must be a JSON object")

    errors: list[str] = []
    n_commits = _int_field(raw, "n_commits", "", errors)
    n_files = _int_field(raw, "n_files", "", errors)
    files_raw = raw.get("files")
    if not isinstance(files_raw, list):
        errors.append("files: must be a list")
        files_raw = []

    files: list[dict[str, Any]] = []
    seen_paths: set[str] = set()
    for index, item in enumerate(files_raw):
        clean = _validate_file(item, f"files[{index}]", errors)
        if clean is None:
            continue
        if clean["path"] in seen_paths:
            errors.append(f"files[{index}].path: duplicate path {clean['path']!r}")
        seen_paths.add(clean["path"])
        files.append(clean)

    if n_files is not None and n_files != len(files_raw):
        errors.append(f"n_files: is {n_files} but files contains {len(files_raw)} entries")
    if errors:
        raise InvalidAnalysisResult("; ".join(errors[:10]))
    return {"n_commits": n_commits, "n_files": n_files, "files": files}


# --- Persistence ------------------------------------------------------------------------


@transaction.atomic
def save_result(analysis: Analysis, raw: Any) -> Analysis:
    """Validate the engine result and store files, metrics and predictions atomically."""
    data = validate_result(raw)
    analysis.n_commits = data["n_commits"]
    analysis.n_files = data["n_files"]
    analysis.save(update_fields=["n_commits", "n_files"])
    for item in data["files"]:
        source = SourceFile.objects.create(analysis=analysis, path=item["path"])
        FileMetrics.objects.create(source_file=source, **item["metrics"])
        Prediction.objects.create(
            source_file=source,
            score=item["score"],
            level=item["level"],
            explanation=item["explanation"],
        )
    return analysis


def create_analysis(project: Project) -> tuple[Analysis, bool]:
    """Return ``(analysis, created)``.

    If the project already has a pending or running analysis, that one is returned with
    ``created=False`` so duplicate analyses are never queued.
    """
    with transaction.atomic():
        # Serialises concurrent requests for the same project (no-op on SQLite).
        Project.objects.select_for_update().get(pk=project.pk)
        active = project.analyses.filter(status__in=Analysis.ACTIVE_STATUSES).first()
        if active is not None:
            return active, False
        return project.analyses.create(), True


def _describe(exc: BaseException) -> str:
    return (str(exc) or exc.__class__.__name__)[:MAX_ERROR_LENGTH]


def execute_analysis(analysis_id: int) -> Analysis:
    """Run one analysis end to end. Failures are recorded on the analysis, not raised."""
    # Atomic claim: only one worker can move a pending analysis to running.
    claimed = Analysis.objects.filter(pk=analysis_id, status=Analysis.Status.PENDING).update(
        status=Analysis.Status.RUNNING, started_at=timezone.now()
    )
    analysis = Analysis.objects.select_related("project").get(pk=analysis_id)
    if not claimed:
        logger.info("Analysis %s is %s; not running it again.", analysis_id, analysis.status)
        return analysis

    try:
        raw = get_analysis_service().run(analysis.project.repository_url)
        save_result(analysis, raw)
    except Exception as exc:  # any engine or data failure is stored on the analysis
        logger.exception("Analysis %s failed.", analysis.pk)
        analysis.status = Analysis.Status.FAILED
        analysis.error_message = _describe(exc)
    else:
        analysis.status = Analysis.Status.DONE
        analysis.error_message = ""
    analysis.completed_at = timezone.now()
    analysis.save(update_fields=["status", "error_message", "completed_at"])
    return analysis


# --- Queries ----------------------------------------------------------------------------


def ranked_predictions(analysis: Analysis) -> QuerySet[Prediction]:
    """All file predictions of an analysis, most dangerous first."""
    return (
        Prediction.objects.filter(source_file__analysis=analysis)
        .select_related("source_file", "source_file__metrics")
        .order_by("-score", "source_file__path")
    )


def level_counts(predictions: QuerySet[Prediction]) -> dict[str, int]:
    counts = dict.fromkeys(Prediction.Level.values, 0)
    # order_by() clears the ordering: otherwise Django adds it to GROUP BY and each file counts as its own group.
    for row in predictions.order_by().values("level").annotate(total=Count("id")):
        counts[row["level"]] = row["total"]
    return counts


def dashboard_stats(user) -> dict[str, Any]:
    analyses = Analysis.objects.filter(project__owner=user)
    done_predictions = Prediction.objects.filter(
        source_file__analysis__project__owner=user,
        source_file__analysis__status=Analysis.Status.DONE,
    )
    status_totals = dict.fromkeys(Analysis.Status.values, 0)
    for row in analyses.values("status").annotate(total=Count("id")):
        status_totals[row["status"]] = row["total"]

    risk = level_counts(done_predictions)
    return {
        "total_projects": Project.objects.filter(owner=user).count(),
        "total_analyses": analyses.count(),
        "total_files": done_predictions.count(),
        "high_risk_files": risk[Prediction.Level.HIGH],
        "status_totals": status_totals,
        "risk_counts": risk,
        "recent_analyses": analyses.select_related("project")[:5],
        "dangerous_files": done_predictions.select_related("source_file__analysis__project").order_by(
            "-score"
        )[:5],
    }
