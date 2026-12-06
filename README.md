# Bug Predictor

Web application that ranks the Python source files of a Git repository by how likely they are to contain bugs. For each file it shows a risk score in [0, 1], a level (`FAIBLE` / `MOYEN` / `ELEVE`), the metrics behind it, and the three features that contributed most (SHAP values from the trained model).

The repository has two parts:

- **Django application** (`apps/`, `config/`, `templates/`): accounts, projects, dashboard, REST API, Celery workflow, CSV/PDF exports, Docker and CI.
- **Analysis engine** (`core/`): mines Git history, computes code and process metrics, runs the trained model and SHAP. Written by the analysis team; the Django app calls it through one adapter.

**Two modes, clearly separated:**

| Mode | `ANALYSIS_SERVICE_CLASS` | What the results are |
|---|---|---|
| **Real** (default) | `apps.predictions.services.RealAnalysisService` | Computed from the repository you submit, by the trained model in `ml_models/`. |
| **Mock** (demo, tests) | `apps.predictions.services.MockAnalysisService` | Always the same fake data from `fake_data/fake_result.json`, whatever repository you submit. The UI shows a "Demo mode" banner. |

---

## Contents

- [Architecture](#architecture)
- [Engine integration](#engine-integration)
- [Security of repository analysis](#security-of-repository-analysis)
- [Dependencies](#dependencies)
- [Model and checkpoint requirements](#model-and-checkpoint-requirements)
- [Environment variables](#environment-variables)
- [Running Django and Celery](#running-django-and-celery)
- [Running a real analysis](#running-a-real-analysis)
- [Switching between real and mock mode](#switching-between-real-and-mock-mode)
- [Docker](#docker)
- [REST API](#rest-api)
- [Testing](#testing)
- [GitHub Actions](#github-actions)
- [Known limitations](#known-limitations)

---

## Architecture

```
bug-predictor/
├── core/                        Analysis engine (team code, no Django imports)
│   ├── services.py              AnalysisService.run(repo) -> dict   <- the entry point Django calls
│   ├── mining/git_miner.py      Clone/open a repo, read commits (one `git log --numstat` call)
│   ├── metrics/                 Code metrics (Radon) and process metrics (churn, authors, fixes, age)
│   ├── ml/                      Features, dataset, training, RiskPredictor (score, level, SHAP), registry
│   └── mining/szz.py            Simplified SZZ labelling (used for training)
├── ml_models/                   Trained model (best_model.joblib) and its metrics.json
├── config/                      Django settings, URLs, Celery app
├── apps/
│   ├── accounts/                Registration, login/logout, profile, password change
│   ├── projects/                Project model, owner-scoped views, submit_project_analysis service
│   ├── predictions/
│   │   ├── models.py            Analysis, SourceFile, FileMetrics, Prediction
│   │   ├── services.py          Engine adapters, URL checks, validation, persistence, queries
│   │   ├── tasks.py             Celery task (thin) and on-commit enqueueing
│   │   ├── exporters.py         CSV and PDF exporters + ExporterFactory
│   │   └── views.py             Dashboard, analysis pages, file detail, export
│   └── api/                     Django REST Framework serializers, views, URLs
├── tests/
│   ├── test_*.py                Django test suite (`manage.py test tests`)
│   ├── test_real_engine.py      Runs the real engine on a controlled Git repository
│   └── unit/                    Engine test suite (pytest), written by the analysis team
├── fake_data/fake_result.json   Demo data for mock mode only
└── Dockerfile · docker-compose.yml · .github/workflows/ci.yml
```

**Layers:** views and API endpoints only check ownership and call services. `apps/predictions/services.py` is the only Django module that calls the engine, through `ANALYSIS_SERVICE_CLASS`. Celery tasks only call services, so the business logic runs without a broker. The engine never imports Django.

**Data model:** `Project` (owner, repository URL) → `Analysis` (status `pending` / `running` / `done` / `failed`) → `SourceFile` (one per analysed file, path unique per analysis) → `FileMetrics` and `Prediction` (one-to-one with the file). Nothing is stored twice.

**Analysis lifecycle**

1. A user submits a repository URL (web form, "Run analysis", or `POST /api/analyses/`).
2. `create_analysis()` returns the pending or running analysis if one exists, so duplicates are never queued.
3. The Celery task is queued after the transaction commits.
4. The task claims the analysis atomically (`pending → running`) and calls the engine.
5. The result is validated against the contract and stored in one transaction: files, metrics, predictions and SHAP explanations.
6. Status becomes `done`. Any exception (unsafe URL, clone failure, engine error, invalid output, time limit) makes it `failed` with a message, and nothing partial is kept.

## Engine integration

The Django side depends on one contract, `AnalysisService.run(repo_url_or_path) -> dict`, which the engine already implements:

```json
{
  "n_commits": 5566,
  "n_files": 83,
  "files": [
    {
      "path": "src/flask/sansio/app.py",
      "metrics": {"loc": "...", "cc_mean": "...", "cc_max": "...", "n_functions": "...", "mi": "...",
                  "n_commits": "...", "churn": "...", "churn_rel": "...", "n_authors": "...",
                  "age_days": "...", "n_fixes": "..."},
      "score": 0.8155,
      "level": "ELEVE",
      "explanation": [["n_authors", 0.3332], ["n_commits", 0.1239], ["age_days", -0.0668]]
    }
  ]
}
```

The example above is an abbreviated real result for `pallets/flask` (metrics elided; the explanation shows a negative value, which lowers the risk). The full output was validated against the contract.

- `score` is the calibrated probability from the model (rounded to 4 decimals).
- `level` is `ELEVE` at or above the model's F1-optimal threshold, `MOYEN` at half of it or above, otherwise `FAIBLE`. The Django contract uses the same three names.
- `explanation` holds the three features with the largest absolute SHAP contribution, as `[feature, value]`. Values can be negative (they lower the risk). The application shows them as provided and never recomputes them.
- The output matched the Django contract without any conversion. `validate_result()` still checks every field before anything is saved.

**What `RealAnalysisService` does** (`apps/predictions/services.py`):

1. `check_repo_url()`: accepts only public `http(s)` URLs (see [Security](#security-of-repository-analysis)).
2. Sets `GIT_TERMINAL_PROMPT=0` so Git never waits for a password in the worker.
3. Creates a fresh temporary directory under `ANALYSIS_WORKDIR` for this run.
4. Calls `core.services.AnalysisService(workdir=...).run(url)`. The engine is imported lazily, so the Mock mode does not load it.
5. Returns the engine's dictionary unchanged. Validation and persistence happen in `save_result()`.
6. Deletes the temporary directory in every case. Read-only Git object files are handled, because Windows refuses to delete them otherwise.

`MockAnalysisService` keeps the same interface and reads `fake_data/fake_result.json`. The test suite uses it where no engine run is needed.

## Security of repository analysis

Repository URLs come from users, so the engine is only reached for URLs that pass these checks:

| Threat | Protection |
|---|---|
| Arbitrary local files read through the engine (the engine accepts an existing local path as-is) | Only `http`/`https` URLs are passed on. Local paths, `file://`, and SSH remotes are rejected before the engine is called. |
| Path traversal through the clone directory name | Each path segment must match `[A-Za-z0-9][A-Za-z0-9._-]*`, so `..` and separators are rejected. |
| Shell injection | No shell is used anywhere. The engine calls Git with argument lists. |
| Internal network access (SSRF) | The host is resolved, and the request is refused if any address is not public (private, loopback, link-local, reserved). IP literals such as `http://10.0.0.5/…` are refused the same way. |
| Credentials leaking into logs or errors | URLs containing user or password parts are rejected. Git is run with `GIT_TERMINAL_PROMPT=0`, so no prompt can ask for a password. |
| Two users sharing a clone (private code leakage) | Each run clones into its own temporary directory, which is deleted afterwards. The engine's "reuse an existing clone" path is never hit. |
| Runaway analyses | A soft time limit (`ANALYSIS_TIME_LIMIT`, default 1800 s) raises inside the task, which marks the analysis `failed`. |

The secrets rule holds: logs and API responses contain the analysis error message only, never a URL with credentials (those are rejected before anything is logged).

## Dependencies

- **Python 3.12** (Docker). Local development was verified on Python 3.10.
- **System:** `git` (the engine clones with it), and the Pango libraries for WeasyPrint (PDF export). Both are installed in the Docker image.
- **Python packages:** `requirements.txt` contains the web stack and the engine's pinned packages (GitPython, Radon, pandas, NumPy, scikit-learn, XGBoost, imbalanced-learn, SHAP, joblib). `requirements-dev.txt` adds coverage and pytest.
- `pydriller` (an optional, slower backend in the engine's original requirements) is not installed; the engine does not use it.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
```

## Model and checkpoint requirements

- The model is **committed** at `ml_models/best_model.joblib` (about 15 KB) with `ml_models/metrics.json` and `ml_models/model_comparison.md`. The selected model is logistic regression, trained on 7,017 file-level rows from twelve Python repositories (click, flask, httpx, itsdangerous, jinja, mypy, pytest, requests, rich, scrapy, tornado, werkzeug) with a 365-day bug-fix horizon. Held-out test results: F1 0.7182, ROC-AUC 0.8434; the level threshold is 0.3063. The file is a serialised scikit-learn object, so **load it only with the library versions pinned in `requirements.txt`** (scikit-learn 1.7.2, numpy 2.2.6, xgboost 3.2.0, shap 0.49.1, joblib 1.6.0).
- Path override: `BUG_PREDICTOR_MODEL=/path/to/model.joblib`.
- Retraining is not needed to run the application. The engine's final training script is `scripts/train_final.py` (it reads dataset parts that `scripts/build_dataset.py` builds from local clones); it is not part of the web workflow.
- Speed: one analysis of `pallets/flask` (5,566 commits, 83 files) took about 16 seconds wall-clock on the development machine, including the clone. No GPU is used. Memory use was not measured.

## Environment variables

Configuration comes only from environment variables. `.env.example` lists them all.

| Variable | Default | Purpose |
|---|---|---|
| `DJANGO_SECRET_KEY` | — | Required unless `DJANGO_DEBUG=1` (then a random per-process key is used). |
| `DJANGO_DEBUG` | `0` | `1` for local development only. |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | — | Comma-separated origins. |
| `DJANGO_SECURE_COOKIES` | `0` | `1` sends cookies only over HTTPS. |
| `DJANGO_SECURE_PROXY_SSL_HEADER` | `0` | `1` behind a TLS-terminating proxy. |
| `POSTGRES_HOST` (+ `POSTGRES_DB/USER/PASSWORD/PORT`) | — | PostgreSQL when set; SQLite otherwise. |
| `CELERY_BROKER_URL` | `redis://localhost:6379/0` | Redis broker. |
| `CELERY_TASK_ALWAYS_EAGER` | `0` | `1` runs analyses inline (no worker). Always on during tests. |
| `ANALYSIS_SERVICE_CLASS` | `apps.predictions.services.MockAnalysisService` in code; `RealAnalysisService` in `.env.example` | Which engine adapter runs. |
| `ANALYSIS_WORKDIR` | `data/repos` (inside the project) | Parent of the per-run clone directories. |
| `ANALYSIS_TIME_LIMIT` | `1800` | Seconds before a running analysis is stopped. |
| `BUG_PREDICTOR_MODEL` | `ml_models/best_model.joblib` | Trained model file read by the engine. |
| `LOG_LEVEL` | `INFO` | Root log level. |

Note that the code default for `ANALYSIS_SERVICE_CLASS` is still the mock, so tests and local runs without a `.env` file never clone repositories by accident. `.env.example` sets the real adapter for deployments.

## Running Django and Celery

```bash
export DJANGO_DEBUG=1                      # local development only
python manage.py migrate
python manage.py runserver                 # http://127.0.0.1:8000/
```

Celery (needs Redis; without Redis set `CELERY_TASK_ALWAYS_EAGER=1` and analyses run inside the request):

```bash
docker run -d -p 6379:6379 redis:7-alpine
export ANALYSIS_SERVICE_CLASS=apps.predictions.services.RealAnalysisService
celery -A config worker --loglevel=INFO
```

Health check: `/health/` returns `{"status": "ok"}`.

## Running a real analysis

1. Start the server and worker as above (real mode).
2. Create a project with a public repository URL, for example `https://github.com/pallets/flask`, from **Projects → New project**. Saving starts the first analysis.
3. Watch the status on the analysis page (it refreshes until done), then open the file table: files are sorted by risk, and each file page shows its metrics and SHAP factors.

Through the API (token from `python manage.py drf_create_token <user>`):

```bash
curl -H "Authorization: Token $TOKEN" -H "Content-Type: application/json" \
     -d '{"project": 1}' http://127.0.0.1:8000/api/analyses/        # 202 queued, 409 if already running
curl -H "Authorization: Token $TOKEN" http://127.0.0.1:8000/api/analyses/1/
curl -H "Authorization: Token $TOKEN" http://127.0.0.1:8000/api/analyses/1/predictions/
```

Run the engine on a repository without Django (useful for debugging):

```bash
python -c "from core.services import AnalysisService; import json; print(json.dumps(AnalysisService().run('https://github.com/pallets/flask'), indent=1)[:800])"
```

Note: this direct call skips the URL checks in `RealAnalysisService`. Use it only on repositories you trust.

## Switching between real and mock mode

- **Real:** `ANALYSIS_SERVICE_CLASS=apps.predictions.services.RealAnalysisService` (the `.env.example` default). Results are computed from the repository.
- **Mock:** `ANALYSIS_SERVICE_CLASS=apps.predictions.services.MockAnalysisService`. Every analysis returns the same fake data. The UI shows **Demo mode: results come from fake data** in the footer, and the results are not predictions about the repository.

Restart the web process and the worker after changing this value.

## Docker

Services: `web` (migrates, then Gunicorn), `worker` (Celery), `redis`, `db` (PostgreSQL 16, volume `postgres_data`).

```bash
cp .env.example .env                 # set DJANGO_SECRET_KEY and POSTGRES_PASSWORD
docker compose up --build -d
docker compose ps                    # all healthy/running
docker compose exec web python manage.py createsuperuser
docker compose down                  # keeps the database volume
```

The image includes `git`, the Pango libraries, and the engine with its model. It is large (several hundred MB, mostly XGBoost, SHAP and scikit-learn). Clones are created under `/app/data/repos` inside the worker container and removed after each run.

## REST API

All endpoints need authentication (`Authorization: Token <key>` or a browser session).

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/projects/` | The user's projects. |
| `GET` | `/api/analyses/` | The user's analyses. |
| `POST` | `/api/analyses/` | Body `{"project": <id>}`. `202` queued; `409` already pending or running; `400` project not yours. |
| `GET` | `/api/analyses/{id}/` | Status, counts, error message. `404` if not yours. |
| `GET` | `/api/analyses/{id}/predictions/` | Files with metrics, score, level, explanation, most dangerous first. |

Exports (owner only, completed analyses): `/analyses/{id}/export/csv/` and `/analyses/{id}/export/pdf/`.

## Testing

Full suite in Docker (isolated test database; does not read `.env`):

```bash
docker compose --env-file .env.test -f docker-compose.yml -f docker-compose.test.yml run --rm test
```

Without Docker (needs `requirements-dev.txt` installed; uses the mock engine by default):

```bash
coverage run manage.py test tests --verbosity 2   # Django suite (includes the real-engine tests)
coverage report                                  # fails below 70%
pytest tests/unit -q                             # engine test suite (teammate's)
```

- `tests/test_real_engine.py` runs the **actual engine** (`core.services.AnalysisService`) on a 4-commit Git repository created by the test, with the trained model and SHAP. It also checks the URL rules, DNS-based blocking (stubbed, so no network is used), temporary-directory cleanup, and failures (empty repository, unsafe URL).
- The Django suite uses the mock by default and needs no network; the real-engine tests use local repositories, so they are offline too. The full Django run took about 45 seconds on the development machine.
- Engine tests and Django tests run in separate commands. The engine tests use pytest; the Django runner also imports them, so run `manage.py test` in an environment with `requirements-dev.txt` installed.
- The PDF test is skipped when WeasyPrint's native libraries are missing (it runs in Docker and CI).

## GitHub Actions

`.github/workflows/ci.yml` runs on pushes to `develop`, `main` and `feature/**`, and on pull requests to `develop` and `main`:

1. Installs `git`, the WeasyPrint libraries and `requirements-dev.txt`.
2. `manage.py check`, `makemigrations --check --dry-run`, `migrate`.
3. Django tests under `coverage`, with the 70% threshold.
4. Engine tests (`pytest tests/unit`).
5. A second job validates `docker-compose.yml` and builds the image.

CI does not run the real engine on the public internet; the real-engine tests use a local repository.

## Known limitations

- **No size cap on clones.** A very large repository is cloned in full and can exhaust disk space; only the time limit bounds the work. Mitigation for production: disk quotas and a larger `ANALYSIS_TIME_LIMIT` only where needed.
- **Time limit is soft.** The task is stopped inside Python, so a Git subprocess may keep running briefly. If a worker process is killed (crash, host restart) during a run, the analysis stays `running`; there is no recovery job yet.
- **DNS rebinding and redirects.** The host check resolves the name once, and Git resolves it again when cloning; a server that redirects to an internal address is followed by Git. Egress firewalls on the worker are the complete fix.
- **Public repositories only.** Private repositories cannot be cloned (no credentials are accepted, by design).
- **Every analysis clones from scratch.** Repeated analyses of the same large repository are slower than they could be.
- **Level names are a contract.** `FAIBLE`, `MOYEN`, `ELEVE` are used by both sides; a change in the engine must be agreed with the Django side.
- **The model is a snapshot.** Predictions reflect the twelve training repositories. They are estimates of risk, not proof of bugs.
- **Web UI and API are not rate-limited.** Each analysis costs about 20 seconds of CPU on the worker.
- **Local paths are not exposed.** `Project.local_path` exists in the database but no user interface or API uses it.
- CDN assets (Bootstrap, Chart.js) load without Subresource Integrity hashes.
- Root-level `fake_result.json` (from the engine) and `fake_data/fake_result.json` (Django) are two copies of the same demo; they are not linked.
