# Work log — Analysis engine (Mohamed Amine)

Running notes for the report (chapter 4, section 4.2.3 "difficulties and solutions").
Scope: `core/` (no Django). Deadline 7 Dec 2026, 23:59.

## 1. What was built

| Module | Class | Pattern | Notes |
|---|---|---|---|
| `core/mining/git_miner.py` | `GitMiner` | Facade | clone/open, commits, fix flag, bulk file read |
| `core/mining/szz.py` | `label_files` | — | simplified SZZ, windowed |
| `core/metrics/base.py` | `MetricsCalculator` | Template Method | `compute_all` fixes the steps |
| `core/metrics/code_metrics.py` | `CodeMetrics` | Template Method | Radon: LOC, cc mean/max, nb functions, MI |
| `core/metrics/process_metrics.py` | `ProcessMetrics` | Template Method | commits, churn, relative churn, authors, age, fixes |
| `core/ml/model_factory.py` | `ModelFactory` | Factory Method / Strategy | LR, RF, XGBoost, Naive Bayes |
| `core/ml/trainer.py` | `ModelTrainer` | — | GroupKFold, class weights, calibration, `.joblib` + `metrics.json` |
| `core/ml/predictor.py` | `RiskPredictor` | Strategy | score, level, top-3 SHAP |
| `core/ml/registry.py` | `ModelRegistry` | Singleton | loads model once |
| `core/services.py` | `AnalysisService` | Facade + Observer | `run(repo_url_or_path) -> dict` (the contract) |

The 11 model features are exactly the contract keys:
`loc, cc_mean, cc_max, n_functions, mi, n_commits, churn, churn_rel, n_authors, age_days, n_fixes`.

## 2. Design decisions (and why)

1. **Temporal labelling, no leakage.** For a cut-off date *T*, features use only history ≤ *T* and the code
   as of *T*; a file is "buggy" if a fix commit touches it in (*T*, *T* + horizon]. This is the
   "simplified SZZ" of spec 3.3 plus the temporal split of spec 3.5.
2. **Snapshots.** Several cut-offs per repo (k × horizon before the last commit). Snapshot 1 (newest) is the
   test set, older snapshots train. Cross-validation is `GroupKFold` grouped by repository, so a model
   is always validated on a repo it has not seen.
3. **Class imbalance:** class weights (`balanced`, `balanced_subsample`, `scale_pos_weight`) as allowed by spec 3.5.
4. **Calibration:** every model is wrapped in `CalibratedClassifierCV(sigmoid)` so the score is a real probability.
5. **Risk level:** `ELEVE` ≥ F1-optimal threshold (picked on grouped-CV out-of-fold predictions, never on the test set),
   `MOYEN` ≥ half of it, otherwise `FAIBLE`.
6. **Model choice** is made on grouped-CV ROC-AUC, never on the test set. The final model is refit on all data.
7. **SHAP** is computed on the uncalibrated base model (`TreeExplainer` for RF/XGBoost, model-agnostic explainer for
   LR/NB). Values are signed: positive pushes the risk up, negative pushes it down.
   Hand-off note for Haytam: the contract example shows positive values, real ones can be negative.

## 3. Difficulties met and how they were solved (for report section 4.2.3)

| # | Difficulty | Solution |
|---|---|---|
| 1 | **PyDriller far too slow.** Benchmark on `click` (3,416 commits): **108 s**. BNF-01 asks for 5,000 commits in < 5 min for the whole analysis. | Replaced the traversal by one `git log --numstat -M` call: **0.9 s** for the same repo, same data (author, date, files, added/deleted lines). PyDriller stays in `requirements.txt` as optional. **The report must say the spec's PyDriller was replaced for performance, with these two numbers.** |
| 2 | **Commit count must equal `git log --oneline \| wc -l` (CT-03).** | Merges are kept in the commit list (counted) but ignored for per-file stats and labels. Verified on click: 3416 = 3416. |
| 3 | **Fix detection far too permissive.** Treating any `#123` as a ticket reference flagged **50 %** of click's commits as fixes, because GitHub squash-merges append `(#123)` to every subject. | Ticket refs now need a closing verb (`closes #12`, `resolves #12`) or a JIRA-style key. Fix rate falls to **~20–26 %** on all 5 first repos. |
| 4 | **Renames lose file history.** | `numstat -M` rename syntax (`a => b`, `dir/{a => b}/x.py`) is parsed; `ProcessMetrics` moves the stats from old to new path; labelling also matches `old_path`. |
| 5 | **Reading ~1,000 files from a revision with `git show` = one process per file.** | One `git cat-file --batch` process for all files. |
| 6 | **Python 2 / invalid files crash Radon.** | Falls back to LOC only with zeroed complexity (no crash). |

## 4. Dataset and results

_(filled in below as experiments finish)_

