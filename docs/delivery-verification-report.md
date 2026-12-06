# Delivery verification report: Bug Predictor

Date: 2026-12-06. Commit checked: `480b79b` on `origin/main`.
Environment: Docker Compose stack (web, worker, redis, postgres) on Windows; host Python `.venv` for the host test run.

Status key: **PASS** = directly executed and verified. **FAIL** = executed and failed. **BLOCKED** = could not execute, with the limitation stated. **NOT VERIFIED** = not executed.

---

## Summary

| # | Check | Status |
|---|---|---|
| 1 | GitHub Actions CI: run #6 on `480b79b`, and run `47688046722` on `a40fbea` (main) | **PASS**, user-provided evidence; job results not independently verified (see §1) |
| 2 | PDF export inside Docker | **PASS** |
| 3 | Skipped exporter test | **PASS** (explained; runs and passes in Docker) |
| 4 | Real Celery analysis of `pallets/flask` | **PASS** |
| 5 | PostgreSQL persistence and risk consistency | **PASS** |
| — | Full test suite inside Docker, with the real `.env` (before the fix) | **FAIL** (6 failures, 1 error; cause below) |
| — | Full test suite inside Docker, mock engine forced (before the fix) | **FAIL** (1 error: `pytest` not installed in the runtime image) |
| — | Full test suite inside Docker, isolated test config (after the fix) | **PASS** (Django: 141 tests OK; pytest: 29 passed; exit 0; see §8) |
| — | GitHub Actions CI for `480b79b` (run #6) | **PASS** (see §1) |
| — | Analyses #1 and #2 (previously unexplained) | **Explained** (real engine; the repository has no `.py` files; see §8) |

The earlier checks in this table were run before the test-configuration fix in §8. No application code, model, or threshold was changed in this run. No commit or push was made.

---

## 0. Git synchronization (final audit, 2026-12-06, read-only)

| Item | Actual state (command output) |
|---|---|
| Local branch with the tested work | `test/docker-test-env` |
| Local HEAD | `a40fbeacc0bc0bc0494ed007064752c424187864` (`test: isolate Docker test environment and fix test dependencies`) |
| Remote `origin/main` (after `git fetch origin`) | `a40fbeacc0bc0bc0494ed007064752c424187864` |
| Local `main` | `480b79b`, **behind `origin/main` by 1 commit** (`git branch -avv`). Not used for this work. |
| Synchronized (HEAD = origin/main) | **Yes** |
| `a40fbea` on remote main | **Yes** (`git ls-remote origin refs/heads/main`) |
| Other local branch | `fix/ci-compose-env` at `41280e4`, local only, not pushed (the earlier CI-fix commit was cherry-picked to `main` as `480b79b`) |
| Tracked working-tree changes | **None** (`git status --short` shows only untracked files) |
| Untracked files | `docs/delivery-verification-report.md`, `docs/haytam-django-delivery-report.md`, `docs/task-report.md`. All three are present. Not committed. |

Note: `docs/delivery-verification-report.md` is untracked, so `git diff` shows nothing for it. Its changes in this audit are listed in §10.

---

## 1. GitHub Actions CI: PASS (user-provided evidence)

### Run `47688046722` on `a40fbea` (latest, final audit)

Supplied by the user. I could not open this run from this environment: the run page and the API both return 404 without sign-in, `gh` is not installed, and no token is set. The job results below are therefore **not independently verified**.

| Field | Value (user-provided) |
|---|---|
| Run ID | `47688046722` |
| Run URL | https://github.com/amiinemohamed/Bug-Detector/actions/runs/47688046722 |
| Repository | `amiinemohamed/Bug-Detector` |
| Branch | `main` |
| Commit | `a40fbeacc0bc0bc0494ed007064752c424187864` (matches local HEAD and `origin/main`) |
| Trigger | push |
| Overall conclusion | **Success** |
| Duration | 4 minutes |
| Individual jobs and steps | Not independently verified. Expected jobs (from `.github/workflows/ci.yml`): `Checks, migrations and tests`, and `Build Docker image` (includes `Validate compose file`, `Build image`). |

What `a40fbea` changed in CI: nothing. The workflow file is unchanged since `480b79b`. The change is the test configuration only (see §9).

### Earlier run #6 on `480b79b` (also user-provided)

Run number #6 on `480b79b`, the CI-fix commit. Results as recorded before: both jobs success (`Checks, migrations and tests` 1 min 26 s; `Build Docker image` 2 min 9 s; total 3 min 41 s). This run is also user-provided and not independently verified. It remains in the report as history.

### Previous record (kept)

The section below was written when run #6 was the latest evidence.

## 1a. GitHub Actions CI for `480b79b`: PASS

Evidence: the user checked the run in GitHub Actions and provided the details below. I did not re-query GitHub from this environment; it returned 404 to all unauthenticated access from here.

| Field | Value |
|---|---|
| Workflow | `fix: provide CI environment for Docker Compose` (`.github/workflows/ci.yml`) |
| Run number | #6 |
| Run URL | https://github.com/amiinemohamed/Bug-Detector/actions/runs/47683871731 |
| Trigger | push |
| Branch | `main` |
| Commit | `480b79b` (`480b79bd35168f72ba444550e782962380842483`) |
| Overall conclusion | **Success** |
| Total duration | 3 min 41 s |

| Job | Result | Duration |
|---|---|---|
| `Checks, migrations and tests` (the `test` job) | Success | 1 min 26 s |
| `Build Docker image` (the `docker` job) | Success | 2 min 9 s |

**What this covers:** the CI checks the workflow runs for `480b79b`: Django system checks, migrations check, migrations on a fresh database, the test suite with coverage (fails below 70 %), the pytest unit tests, the compose validation step (`cp .env.example .env` then `docker compose config --quiet`), and the Docker image build. The run reports the job-level results above; step-level results were not separately recorded.

**Warnings (non-blocking):** GitHub showed two warnings that actions in this workflow use Node.js 20, which is deprecated and is being forced to Node.js 24. Both jobs still succeeded. These are not failures, but the action versions should be updated before the Node.js 20 runtime is removed.

**What this does not cover:** CI passing does not by itself prove the local Docker test suite works. The local Docker run with the real `.env` had 6 failures and 1 error before the fix in §8; the isolated test configuration in §8 passes. CI and the local Docker test run are separate checks.

---

## 2. PDF export inside Docker: PASS

Checks executed inside the `web` container:

| Check | Result |
|---|---|
| Web container health | `healthy` (Docker status) |
| WeasyPrint importable | `weasyprint ok` |
| Export method | `ExporterFactory.create("pdf").export(analysis)` returns bytes (`PdfExporter.export`, `apps/predictions/exporters.py`). Takes one `Analysis` argument. |
| PDF for analysis #3 (pallets/flask, 83 files) | 62,714 bytes; header `%PDF-1.7`; `%%EOF` present |
| PDF for analysis #1 (0 files) | 19,495 bytes; header `%PDF-1.7`; `%%EOF` present |
| Text in PDF (analysis #3, from `pdftotext`) | Title "Bug Predictor report", "Analysis #3", project "flask delivery check", repository `https://github.com/pallets/flask`, level labels FAIBLE / MOYEN / ELEVE, 26 `src/flask` file rows |
| Existing records | Not modified. Export only reads the analysis. |

The PDFs were written to `/tmp` inside the container and copied to the local scratchpad. The container copies were deleted. Nothing was written to the project.

---

## 3. Skipped exporter test: PASS (explained)

- **Skipped test:** `test_real_pdf_is_generated` in `tests/test_exporters.py` (class `PdfExportTests`).
- **Skip condition (line 139–141):** `@unittest.skipUnless(WEASYPRINT_AVAILABLE, "WeasyPrint native libraries are not installed here; runs in Docker/CI")`.
- **Where `WEASYPRINT_AVAILABLE` comes from (line 30):** the result of `_weasyprint_loads()`, which imports WeasyPrint and reports whether that works.
- **Why it skips on the host:** on this Windows machine WeasyPrint's native Pango/GObject libraries are missing. Host run: `test_real_pdf_is_generated ... skipped 'WeasyPrint native libraries are not installed here; runs in Docker/CI'`. Result: `Ran 3 tests … OK (skipped=1)`.
- **Is it environment detection?** Yes. It is a platform check, not a hidden skip. The condition was **not** changed.
- **Does it run in Docker?** Yes. Inside the `web` container it ran and passed: `test_real_pdf_is_generated ... ok`. Result for `tests.test_exporters`: `Ran 13 tests … OK`, with no skips in the Docker run.

---

## 4. Real Celery analysis of `pallets/flask`: PASS

### Configuration (values checked, secrets not shown)

| Check | Result |
|---|---|
| Service class in `web` | `ANALYSIS_SERVICE_CLASS=apps.predictions.services.RealAnalysisService` |
| Service class in `worker` | `ANALYSIS_SERVICE_CLASS=apps.predictions.services.RealAnalysisService` |
| Celery eager mode | `CELERY_TASK_ALWAYS_EAGER=0` (task runs in the worker, not inline) |
| Model file in worker | `/app/ml_models/best_model.joblib` loads with `joblib.load`. Keys: `background, explainer_model, features, is_tree, model, name, threshold, trained_at` |
| Threshold | **0.3063**, read from the model artifact's `threshold` key. Not changed. |
| Worker registration | `celery -A config inspect registered` lists `predictions.run_analysis` |
| Engine entry point | `RealAnalysisService.analyse` calls `core.services.AnalysisService(workdir=...).run(source)` (`apps/predictions/services.py`) |

### Run

- Submitted through the normal REST API: `POST /api/analyses/` with project id 2 (repository `https://github.com/pallets/flask`). Response: **HTTP 202**, `"status":"pending"`, analysis id **3**.
- The task ran in the worker (`Task predictions.run_analysis[18262d3a-…] received` at 18:33:30; `succeeded in 14.64s: 'done'`).
- Status history, from polling the database:

| Time (UTC) | Status | Notes |
|---|---|---|
| 18:33:30 | `pending` | Created by the API (HTTP 202 response) |
| 18:33:36 | `running` | `started_at` = 18:33:30.16 |
| 18:33:47 | `done` | `completed_at` = 18:33:44.72 |

- Engine result stored: **5,566 commits analysed, 83 files**. Error message: empty.

Lifecycle: **pending → running → done: PASS**.

### Failure analysis

Not applicable. The run did not fail.

---

## 5. PostgreSQL persistence and risk consistency: PASS

Database: `connection.vendor = postgresql`, name `bug_predictor`.

| Check | Result |
|---|---|
| Analysis #3 exists, final status | `done` |
| Owner | `delivery-check` (project 2). No records belong to another owner. |
| `SourceFile` rows | 83 |
| `FileMetrics` rows | 83 |
| `Prediction` rows | 83 |
| Level counts stored | ELEVE 27, MOYEN 15, FAIBLE 41 |
| Top file by score | `src/flask/sansio/app.py`, ELEVE, 0.9226 |
| Engine vs database | The engine was run again directly (`RealAnalysisService().run(...)`, not saved). Result: 83 files, same levels and scores as the stored rows. **Mismatches: 0. Only in engine: 0. Only in database: 0.** |
| Threshold rule (0.3063) | Every row checked. ELEVE iff score ≥ 0.3063; FAIBLE iff score < 0.15315. **Violations: 0.** |
| Django recalculation | None. `save_result` validates that `level` is one of the allowed values and stores it as given (`apps/predictions/services.py`). The engine's levels are kept. |
| Temporary clone directories | `ANALYSIS_WORKDIR` (`/app/data/repos`) is empty after the run (0 entries). |

Existing analyses #1 and #2 (not created by this run): both `done`, 41 commits, **0 files and 0 predictions**. Not investigated. They cannot verify persistence. They are listed below as an open question.

---

## Test results (exact)

| Run | Command | Result |
|---|---|---|
| Host, earlier in this session (Windows `.venv`) | `manage.py test tests` with coverage | `Ran 141 tests … OK (skipped=1)`. Coverage of `apps` + `config`: 96 % (739 statements, 27 missed). Skipped: `test_real_pdf_is_generated` (see §3). |
| Host, PDF class | `manage.py test tests.test_exporters.PdfExportTests` | `Ran 3 tests … OK (skipped=1)` |
| Docker, exporter tests | `manage.py test tests.test_exporters` in `web` | `Ran 13 tests … OK` (includes `test_real_pdf_is_generated … ok`) |
| Docker, full suite, real `.env` | `manage.py test tests` in `web` | `Ran 142 tests … FAILED (failures=6, errors=1)` |
| Docker, full suite, mock engine forced for this run | same, with `-e ANALYSIS_SERVICE_CLASS=apps.predictions.services.MockAnalysisService` | `Ran 142 tests … FAILED (errors=1)`. No failures. Skipped: 0. |

Failures in the real-`.env` run (all caused by the environment, not by application logic shown here):

| Test | Assertion | Cause |
|---|---|---|
| `test_services.MockServiceTests.test_default_engine_is_the_mock` | `RealAnalysisService` is not `MockAnalysisService` | `.env` sets the real engine. |
| `test_services.ExecuteAnalysisTests.test_successful_run_marks_done_and_saves_results` | `FAILED != DONE` | The test expects the mock engine, but the real engine ran. |
| `test_services.ExecuteAnalysisTests.test_repeated_execution_does_not_duplicate_rows` | (same family) | Same cause. |
| `test_tasks.EnqueueTests.test_creating_a_project_through_the_view_runs_the_first_analysis` | `'failed' != DONE` | Same cause. |
| `test_tasks.RunAnalysisTaskTests.test_task_runs_the_analysis_and_returns_its_status` | (same family) | Same cause. |
| `test_views.LandingAndHealthTests.test_demo_mode_banner_is_shown_with_the_mock_engine` | (same family) | Same cause. |
| `tests.unit.test_ml` (error) | `ModuleNotFoundError: No module named 'pytest'` | `pytest` is in `requirements-dev.txt`, not in the runtime image (`requirements.txt`). |

CI is not affected by the first group: the workflow does not set `ANALYSIS_SERVICE_CLASS`, so the default (mock) is used. The `.env` file is the local developer setting.

---

## Errors found and fixes applied

| # | Error | Status | Fix |
|---|---|---|---|
| E1 | `docker compose exec` full suite: 6 tests assume the mock engine, but `.env` selects the real one. | **Fixed (§8).** | The test run no longer reads `.env`. `docker-compose.test.yml` sets `ANALYSIS_SERVICE_CLASS` to the mock explicitly, and runs against an isolated test Postgres. No test code was changed. |
| E2 | `tests/unit/test_ml.py` imports `pytest`, which the runtime image does not install. | **Fixed (§8).** | The test service installs `requirements-dev.txt` (pinned, includes pytest) and runs `python -m pytest tests/unit -q`, the same runner CI uses. The production image is unchanged. |
| E3 | First `docker compose up` left `db` and `redis` in state "Created". | Fixed earlier this session (manual `docker start`). | Compose file unchanged. |
| E4 | Project creation failed with a wrong field name in my own test script (`repo_url`; the model field is `repository_url`). | Fixed in my script. No code change. | — |

---

## Files modified

- **Repository files:** none in this run.
- **Docker containers:** no changes to images, volumes, or the database schema.
- **Database records created by this run** (kept, so you can inspect them):
  - User `delivery-check` (password unusable, a DRF token exists for it; the token was not shown here).
  - Project id **2**, "flask delivery check", `https://github.com/pallets/flask`, owner `delivery-check`.
  - Analysis id **3**, status `done`, with 83 `SourceFile`, 83 `FileMetrics`, 83 `Prediction` rows.
- **Temporary files:** PDFs in `C:/Users/sasas/AppData/Local/Temp/claude/s/326678427488/scratchpad/` (`delivery-check.pdf`, `flask-check.pdf`) and status logs there. The copies in `/tmp` inside the container were deleted.
- **Reports:** this file, `docs/delivery-verification-report.md`. Also untracked: `docs/task-report.md` and `docs/haytam-django-delivery-report.md`.

---

## 8. Docker test-suite fix (this task)

### Original failures and root causes

| Failure | Root cause (confirmed from the test output and code) |
|---|---|
| 6 tests: `test_default_engine_is_the_mock`, `test_successful_run_marks_done_and_saves_results`, `test_repeated_execution_does_not_duplicate_rows`, `test_creating_a_project_through_the_view_runs_the_first_analysis`, `test_task_runs_the_analysis_and_returns_its_status`, `test_demo_mode_banner_is_shown_with_the_mock_engine` | All six rely on the default service and set none explicitly. `config/settings.py` defaults `ANALYSIS_SERVICE_CLASS` to `MockAnalysisService`. The `web` and `worker` services get `RealAnalysisService` from the developer's `.env`, because `docker-compose.yml` uses `env_file: .env` in the shared app block. The test container inherited that setting. The real engine then ran on a fake URL and the tests failed. The assertion message confirms it (`RealAnalysisService object … is not an instance of MockAnalysisService`). |
| `tests/unit/test_ml.py`: `ModuleNotFoundError: No module named 'pytest'` | `tests/unit/` is the engine team's **pytest** suite. CI runs it with `pytest tests/unit -q`, and `README.md` says so. `pytest` is pinned in `requirements-dev.txt`, which the runtime image does not install (`requirements.txt` only). The Django runner also imports `tests/unit` because it is a package under `tests/`, so a plain `manage.py test tests` fails without pytest. |

### Decisions

- **Test configuration is separate from runtime configuration.** The production defaults and `.env` are unchanged. A test-only env file (`.env.test`) and a Compose override (`docker-compose.test.yml`) select the test settings. The test service does not read `.env` at all, because it is not built on the `env_file: .env` anchor.
- **Mock selection is explicit.** `ANALYSIS_SERVICE_CLASS: apps.predictions.services.MockAnalysisService` is set in the test service. The real-engine tests (`tests/test_real_engine.py`) still select `RealAnalysisService` or their own engine with `override_settings` and `mock.patch`. They were not changed.
- **The test database is isolated.** The dev `db` service keeps its volume and password (its password was set when that volume was first created, so a test password cannot log in to it). The test run uses its own `test-db` Postgres with a `tmpfs` data directory. Nothing persists after the run, and the dev database is not used or migrated.
- **pytest runs as the test runner for `tests/unit`.** The test service installs `requirements-dev.txt` into the user site (`pip install --user`) on each run. The production image is not rebuilt and does not contain pytest.
- **The Node.js update was not made.** See the last subsection.

### Files modified in this task

| File | Change |
|---|---|
| `.env.test` (new) | Test-only Postgres password. Not a secret. Used with `--env-file`. |
| `docker-compose.test.yml` (new) | `test-db` (isolated Postgres, `tmpfs`) and `test` service (`build: .`, explicit mock engine, `depends_on` the test DB and Redis, command: install dev requirements, Django suite with coverage, coverage report, pytest `tests/unit`). |
| `README.md` | Testing section: the Docker command, and a note that the non-Docker path uses the mock by default. |

No change to: `.env`, `docker-compose.yml`, `Dockerfile`, `.dockerignore`, `config/settings.py`, `apps/`, `core/`, `tests/`, the model, the threshold, `requirements*.txt`, `.github/workflows/ci.yml`.

### Exact test command

```bash
docker compose --env-file .env.test -f docker-compose.yml -f docker-compose.test.yml run --rm test
```

Inside the container, the service runs:
`pip install --user -q -r requirements-dev.txt && python -m coverage run manage.py test tests --noinput --verbosity 2 && python -m coverage report && python -m pytest tests/unit -q`

### Results (after the fix)

| Check | Result |
|---|---|
| Exit code | 0 |
| Django suite (`manage.py test tests`) | **141 run, 141 passed, 0 failed, 0 errors, 0 skipped** (`Ran 141 tests … OK`) |
| pytest (`tests/unit`) | **29 passed**, 0 failed, 0 errors, 0 skipped |
| Coverage (`coverage report`, `apps` + `config`) | **97 %** (739 statements, 23 missed). Threshold 70 %. |
| The six previously failing tests | Pass (all inside the 141 OK run; zero FAIL/ERROR lines) |
| `test_real_pdf_is_generated` | Runs and passes; not skipped |
| `tests/unit/test_ml.py` | Imports cleanly; its tests run under pytest (29 passed) |
| Real-engine tests (`tests/test_real_engine.py`) | 13 tests reported `ok` in the run; no failures |
| Production Compose validation (`docker compose config --quiet`, run from the repo without changing `.env`) | **PASS** (exit 0) |
| Final re-run of the documented command, after review (before the commit) | **PASS**: Django `Ran 141 tests … OK`; pytest `29 passed in 24.51s`; coverage TOTAL 97 % (739 statements, 23 missed); exit 0 |

Note: the earlier Docker run reported `Ran 142 tests`, which counted the `tests.unit.test_ml` import error as one extra test. The fixed run has no such entry, so 141 is the correct Django count.

### Production configuration (checked after the fix)

- `web`: `ANALYSIS_SERVICE_CLASS=apps.predictions.services.RealAnalysisService`
- `worker`: `ANALYSIS_SERVICE_CLASS=apps.predictions.services.RealAnalysisService`
- No risk threshold, classification code, or model file was changed. The threshold is still 0.3063 in the model artifact.

### Analyses #1 and #2 (read-only investigation)

| Field | Analysis #1 | Analysis #2 |
|---|---|---|
| Project / owner | #1 "myprojet" (`https://github.com/DonHaytam/GoAbility-project.git`) / `haytamlam20` | same |
| Status | `done` | `done` |
| Created (UTC) | 2026-12-06 18:16:56 | 2026-12-06 18:17:53 |
| Started / completed | 18:16:56.36 / 18:17:05.31 | 18:17:53.27 / 18:17:56.74 |
| Commits / files | 41 / 0 | 41 / 0 |
| Error message | empty | empty |
| Task ID | not stored (the model has no task-ID field) | not stored |

- **Which service ran:** the real engine. The worker log has `predictions.run_analysis` tasks received at 18:16:56 and 18:17:53, which match the creation times exactly. Both finished as `done` (8.99 s and 3.47 s). The mock service always returns `n_commits` 1234, but these show 41, so they did not use the mock.
- **Why 0 files:** the repository `DonHaytam/GoAbility-project` has **0 `.py` files** (checked with a temporary clone, removed afterwards; its top file types are `.js`, `.json`, `.gitignore`, `.sql`, and similar). The engine's file list defaults to `suffixes=(".py",)` (`core/mining/git_miner.py`, `core/ml/features.py`). With no `.py` files, the engine returns no files, and the analysis ends `done` with 0 files. This is consistent with the code.
- **Open question (product, not a bug in the path):** a repository with no Python files is recorded as `done` with 0 results. Whether it should show a warning or a different status is a decision for the team.
- **Not changed:** these records were not updated, retried, or deleted.

### GitHub Actions Node.js warning status

- `.github/workflows/ci.yml` uses `actions/checkout@v4` and `actions/setup-python@v5`.
- Checked the public `action.yml` files on GitHub:
  - `actions/checkout@v4`: `using: node20`. `actions/checkout@v5`: `node24`. `actions/checkout@v6`: `node24`.
  - `actions/setup-python@v5`: `node20`. `actions/setup-python@v6`: `node24`.
- **Status: not changed.** The two warnings are non-blocking, and run #6 passed. A version bump cannot be verified here: validating it needs a GitHub Actions run after a push, and this task does not allow pushing. Recommended change, to be made as a separate commit and verified by CI: `checkout@v5` (or `v6`) and `setup-python@v6`. Read each action's release notes for input changes before bumping.

### Remaining limitations

- The test service installs dev requirements at run time. This takes a few seconds each run. Baking them into a test image would remove that step.
- The test run reuses the dev Redis service (tests run Celery eagerly, so no broker traffic is expected).
- The test run was executed on this Windows machine with Docker Desktop, not on a Linux CI runner. CI's own run (run #6) does not run the Docker test service; it runs the pytest and Django steps directly on Ubuntu.
- The `.env.test` file is committed as a test-only file. It is not in `.gitignore`, which only ignores `.env`. It also goes into the Docker build context (not excluded by `.dockerignore`). It holds no real secret.
- Nothing in this task is committed or pushed. The fix is local and needs review before it reaches `main`.

---

## Remaining work

### Belongs to Haytam (Django / Docker / tests in `tests/`)

1. ~~**E1:** make the test suite independent of `.env`~~ — **done in §8.** The test run uses `.env.test` and the explicit mock setting.
2. ~~**E2:** decide how `pytest` tests run in Docker~~ — **done in §8.** Dev requirements are installed in the test service; pytest runs `tests/unit`.
3. ~~**Existing analyses #1 and #2**~~ — **explained in §8** (real engine; the repository has no `.py` files, so 0 files is the expected result). Whether a zero-file analysis should be shown as `done` is a product decision; the records are unchanged.
4. **Roles:** still not implemented (owner-only access).
5. **Model location:** `Analysis` and `SourceFile` live in `apps/predictions`, not `apps/projects` as the original spec says.
6. **Node.js 20 action versions** flagged by GitHub (non-blocking; both jobs passed on run #6). Compatible versions exist (see §8); not changed in this task.
7. **Delete the test records** above (user `delivery-check`, project 2, analysis 3) when they are no longer needed. Nothing else was touched.

### Requires Mohamed Amine (`core/`, ML model)

- Nothing failed inside `core/` or the model in this run. The engine:
  - cloned `pallets/flask`, mined 5,566 commits, and scored 83 files;
  - returned results that Django stored exactly, using threshold 0.3063 from the model artifact.
- **Note for Mohamed:** the threshold used at inference is read from `best_model.joblib` (`threshold` key = 0.3063). The source code does not contain the number, so changing the model artifact changes the threshold without a code change. This is expected, but worth knowing.

---

## 9. Committed changes and audit (`a40fbea`)

| Item | Result (command output) |
|---|---|
| Commit | `a40fbeacc0bc0bc0494ed007064752c424187864`, `test: isolate Docker test environment and fix test dependencies`. Parent: `480b79b`. On `origin/main`. |
| Files in the commit | Exactly three: `.env.test` (+2), `docker-compose.test.yml` (+37), `README.md` (+8, Testing section). `git show --stat a40fbea`: 3 files, 47 insertions. |
| Files changed since `480b79b` | The same three (`git diff --name-only 480b79b a40fbea`). |
| `core/`, `ml_models/`, `config/`, `apps/`, `Dockerfile`, `docker-compose.yml`, `.github/` changed | **No** (`git diff --name-only` on those paths: empty). |
| Model, threshold `0.3063`, risk classification | **Not changed** (no file in those paths changed). |
| Production `.env` | **Not committed**: `.env` is in `.gitignore` (line 15) and not tracked (`git ls-files .env` empty). Its file time is unchanged (17:40). |
| Secrets in the commit | Scanned the commit's added lines for password, secret, token, key, and private-key patterns. Only `POSTGRES_PASSWORD=test-only-password` and `${POSTGRES_PASSWORD:?…}` references. No real credential. |
| Production database or Docker volumes | **Not modified.** The dev database still has 2 users, 2 projects, 3 `done` analyses (counted read-only in §8). The test run used its own tmpfs `test-db`. |
| Production dependencies | `requirements.txt` has no pytest (checked). Dev dependencies (`requirements-dev.txt`, which includes pytest and coverage) are installed only inside the test service at run time. |
| Production behavior | Unchanged. `web` and `worker` still report `ANALYSIS_SERVICE_CLASS=apps.predictions.services.RealAnalysisService` (checked in §8). |

Preserved evidence from earlier verification (unchanged by this commit): RealAnalysisService integration (§4), Celery processing and status flow (§4), PostgreSQL persistence (§5), PDF export in Docker (§2), risk-level consistency (§5), and production configuration integrity (§8). This commit does not change any of these.

---

## 10. Requirements classification (final audit)

Classification is based on the project requirements as stated for this delivery (apps `accounts` (login, roles), `projects`, `predictions`; Celery; dashboard with Chart.js and SHAP; PDF and CSV export; DRF API; Dockerfile and Compose; README; integration tests with coverage ≥ 70 %), and on the repository's code and tests.

| Requirement | Class | Evidence |
|---|---|---|
| **User roles and permissions** (spec: "accounts (login, roles)") | **REQUIRED BEFORE SUBMISSION** | No group, role, or permission model in `apps/` or `config/` (grep for `Group`, `has_perm`, `permission_required`, `is_staff`, `is_superuser`, `role`: no matches). Access control is owner-only (`tests/test_permissions.py`). |
| Login, registration, profile, password change | COMPLETED | `apps/accounts/`, `templates/accounts/`; covered by the 141 Django tests that passed (`tests/test_auth.py`). |
| Analysis via Celery (`AnalysisService.run()`, status `pending → running → done/failed`) | COMPLETED | §4 (real run, 5,566 commits), §5 (persistence), §8 (tests). |
| Dashboard with files sorted by score and Chart.js | COMPLETED in code; **NOT VERIFIED in a browser** | Sorting: `apps/predictions/services.py` (`order_by("-score", …)`); Chart.js 4.4.1 in `templates/base.html`; charts in `static/js/charts.js`. Rendering was not checked in a browser. |
| File detail page with SHAP | COMPLETED in code; **NOT VERIFIED in a browser** | `templates/predictions/file_detail.html` renders the SHAP chart from stored explanations. Not opened in a browser. |
| PDF export (WeasyPrint) | COMPLETED | §2 (valid PDF generated in Docker; real-PDF test runs and passes in Docker). |
| CSV export via `ExporterFactory` | COMPLETED | `CsvExportTests` and `ExportViewTests` in `tests/test_exporters.py` (13 tests OK in the Docker run, §3). |
| DRF API: `POST /api/analyses/` and `GET /api/analyses/{id}/predictions/` | COMPLETED | `apps/api/`; API tests in `tests/test_api.py` (part of the 141 OK run); the POST was used for the real run in §4. |
| Dockerfile, `docker-compose.yml` (web, worker, redis, postgres), README | COMPLETED | Production Compose validates (§8); stack ran healthy (§2, §4); README updated. |
| Integration tests; overall coverage ≥ 70 % | COMPLETED | 141 Django + 29 pytest passed; coverage 97 % (§8). |
| **Model location** (spec: `Analysis` and `SourceFile` in `apps/projects`) | **REQUIRED BEFORE SUBMISSION** (move them, or document the deviation for the reviewer) | In the code they live in `apps/predictions/models.py`. |
| Node.js 20 deprecation warnings (GitHub) | **OPTIONAL IMPROVEMENT** (non-blocking) | Both jobs succeeded on run #6 and are reported as succeeded for `a40fbea`. Compatible versions exist: `actions/checkout@v5`/`@v6` and `actions/setup-python@v6` declare `node24` (public `action.yml`). Not changed; a version bump must be verified by a CI run. |
| Test dependency installation on each Docker test run | **OPTIONAL IMPROVEMENT** | Documented shortcut in `docker-compose.test.yml`. Pinned, so reproducible; slower than a baked test image. |
| Existing analyses #1 and #2 (0 files) | COMPLETED (explained) | §8. The repository has no `.py` files; the engine scores only `.py`. Records unchanged. |
| CI run `47688046722` on `a40fbea`: individual job and step results | **NOT VERIFIED** (independently) | User-provided summary: success, 4 minutes. Job results not opened from this environment. |
| Local Docker test suite (the earlier 6 failures and 1 error) | COMPLETED | Fixed and re-run (§8): Django 141 OK, pytest 29 passed. |

**Unresolved functional or documentation items found in the audit:** the model-location deviation (above), and the previously noted open question on zero-file analyses (§8). Neither was changed.

---

## 11. Final verification and UI run (2026-12-06)

**Result: all checks passed.** Services, the test suite, and the UI flow were run on the local dev stack. The Django test suite was run in the isolated test stack.

### Services and configuration
- Containers `db`, `redis`, `web`, `worker` are running, and `web` is healthy. `test-db` is also running from the earlier test run.
- `GET /health/` returns `200 {"status": "ok"}`.
- Production `web` and `worker` use `ANALYSIS_SERVICE_CLASS=apps.predictions.services.RealAnalysisService`. The production compose file validates.
- Bug Detector repo: branch `test/docker-test-env`, HEAD `a40fbea`. The three untracked report files are still not committed.

### Test suite (Docker, isolated test stack)
- Django: `Ran 141 tests`, `OK`.
- Coverage: `TOTAL 739 statements, 23 missed, 97%` (threshold 70%).
- pytest `tests/unit`: `29 passed`.

### UI verification (scripted through the HTML pages, against `http://127.0.0.1:8000`)
Script: outside the repo, stdlib only. Result: **18/18 checks passed**.

| Step | Result |
|---|---|
| Login (dedicated user `ui-verify`) | 302 redirect to dashboard |
| Dashboard | 200, no demo-mode banner (real engine) |
| Create project with `https://github.com/DonHaytam/myprojettst1` | 302 to `/projects/4/` |
| Analysis queued on creation | analysis `5` |
| Lifecycle, analysis 5 (3 s polling) | Pending → Done |
| Lifecycle, analysis 6 (`Analyze` button, 0.2 s polling) | Running (0.0 s) → Done (1.2 s) |
| Results table | 16 file rows, every row has a score and a level |
| File detail, 4 files (3 highest, 1 lowest) | 200, SHAP chart element present |
| PDF export | `application/pdf`, valid `%PDF`…`%%EOF`, 29,528 bytes |
| CSV export | `text/csv`, header row, 16 data rows (matches the table) |
| Logout via GET | 405 (POST only) |

### Predictions compared with `docs/known-bugs.md`
All 16 files came back **ELEVE**. The scores are:

- Highest: `app/users.py` 0.83 (3 known bugs), `app/payments.py` 0.83 (4), `app/auth.py` 0.82 (3).
- Clean files score in the same range: `app/main.py` 0.72 (0 known bugs), and the `__init__.py` files 0.47–0.54.

**What this shows:** the buggy files rank near the top, but the model does not separate them from clean files. Every file is in the top risk level, so the level is not informative on this fixture. This is a single run on a 3-commit repository with little history. It is not evidence about model accuracy.

### Side effects in the dev database (to clean up)
- Created a dedicated user `ui-verify` and project `UI verify - buggy demo` (id 4).
- Created analyses 5 and 6 on that project. The password is in a temporary file outside the repo.
- Delete these records when the check is finished. The earlier `delivery-check` user note still applies.

### Limitations
- The checks ran over HTTP with a script, not in a real browser. The SHAP chart was checked only for its presence in the HTML, not for rendering.
- The PDF was checked for structure and size, not read visually.
- Polling in analysis 5 was every 3 s, so `Running` was not captured there. It was captured in analysis 6.

## Is the application ready for delivery?

**Final readiness (audit, 2026-12-06): NOT READY for final submission.** The blocking item is roles: they are listed in the project spec (`accounts`: login, roles) and are not implemented; access is owner-only. Also required before submission: the model-location deviation (move the models or document the deviation; §10). SHAP browser verification is not done. If the team agrees that roles are out of scope, the status becomes READY WITH DOCUMENTED LIMITATIONS.

**GitHub Actions CI passed on `a40fbea`** (run `47688046722`, user-provided: success, 4 minutes; individual jobs not independently verified) and earlier on `480b79b` (run #6, user-provided: success, both jobs green). The core pipeline works end to end in Docker, and the PDF export and the real Celery analysis were verified. The local Docker test suite now passes with the isolated test configuration (§8). The application is **not yet fully ready for delivery**. Remaining blockers:

- **Roles are not implemented** (owner-only access), and the spec's model location differs from the code.
- **SHAP browser verification** has not been done. The UI run (§11) confirmed the SHAP chart element is in the file page, but no browser rendered it.
- **Node.js 20 action versions** flagged by GitHub: non-blocking, but should be updated in a separate change verified by a CI run.
- **The local test fix (§8) is on `origin/main` as `a40fbea`** (committed and pushed; see §9). Its CI run is `47688046722` (user-provided success, §1).

Once the roles and SHAP items are resolved or accepted as out of scope, the Django delivery can be declared ready.

*Ponytail check:* did not review the view and template code line by line for the UI items, and did not open the SHAP page in a browser. Not checked: whether the 0-file analyses #1 and #2 are a data bug or legacy data. Risk: the test records in the database contain a token for user `delivery-check`; delete that user when you are done with this check.
