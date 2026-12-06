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

### 4.1 Data
- Repos (9): click, flask, httpx, itsdangerous, jinja, requests, rich, scrapy, werkzeug. `black` was dropped:
  its dataset build did not finish in the time available.
- 4 snapshots per repo, horizon 365 days. 4,010 rows (train 2,956 from snapshots 2-4, test 1,054 = newest snapshot).
- Positive rate: 23 % train, 37 % test. **F1 depends on this rate, so it must be stated next to the F1 in the report.**

### 4.2 Choice of the prediction horizon (experiment, 8 repos at that time)
| Horizon | Test F1 (best) | Test ROC-AUC | Positive rate train/test |
|---|---|---|---|
| 180 days | 0.682 (naive Bayes), others 0.53-0.61 | ~0.81 | 0.19 / 0.36 |
| 365 days | 0.726 (logistic regression) | ~0.80 | 0.24 / 0.44 |

A longer window gives more positives and more stable results (CV ROC-AUC 0.53-0.61 at 180 d vs 0.71-0.74 at 365 d), so 365 days was kept.

### 4.3 Final model comparison (9 repos, `ml_models/model_comparison.md`)
| Model | CV F1 | CV ROC-AUC | Test F1 | Test ROC-AUC | Precision | Recall |
|---|---|---|---|---|---|---|
| logistic_regression | 0.515 | 0.756 | 0.676 | 0.796 | 0.573 | 0.824 |
| random_forest | 0.503 | 0.742 | 0.640 | 0.816 | 0.684 | 0.602 |
| xgboost | 0.503 | 0.735 | 0.612 | 0.808 | 0.667 | 0.566 |
| naive_bayes | 0.544 | 0.739 | 0.659 | 0.806 | 0.662 | 0.656 |

Best model by grouped-CV ROC-AUC: **logistic regression** (confusion matrix on test: TN 421, FP 241, FN 69, TP 323).

**Targets (BNF-02):** ROC-AUC >= 0.75 is reached (0.796). **F1 >= 0.70 is NOT reached on the final run (0.676).**
It reached 0.726 in the 8-repo experiment, so the result is sensitive to the repo set. The report must say this honestly
(threshold chosen on training data only, no tuning on the test set).
Note: the simple linear model beats the tree models, probably because the data is small and the features are few.

### 4.4 Timing (BNF-01 / CT-12)
`AnalysisService.run` on `requests` (6,497 commits, 37 .py files): **10 s**. The 1,000-file case is still to be timed.
Dataset building is the slow part (scrapy, 4 snapshots: ~3 min).

### 4.5 Tests
28 unit tests pass (mining, SZZ window, renames, metrics vs Radon, no-leakage, factory, trainer temporal split,
registry singleton, predictor, service contract). Coverage % still to be measured.

## 5. Open items
- Time `AnalysisService.run` on a ~1,000-file repo (CT-12); measure coverage; try to reach F1 >= 0.70 (more repos, `black`).

