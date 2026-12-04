"""Fairness experiment: does the model need job-only features?

Model A uses all features. Model B drops the job-only features (they are the same for every
applicant to a job, so they cannot tell candidates apart). Both get the same train split, the same
tuning budget and the same monotone constraints, and are compared on the VALIDATION split only.
The test set is NOT used here.

Run:  python scripts/18_fairness_experiment.py --trials 30
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import optuna
import pandas as pd
import xgboost as xgb
from sklearn.metrics import average_precision_score, f1_score, ndcg_score, roc_auc_score
from sklearn.model_selection import GroupKFold

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hyrion.features.feature_schema import FEATURE_NAMES  # noqa: E402
from hyrion.model.train import MONOTONE, SEED, binary_rows  # noqa: E402

JOB_ONLY = ["n_required_skills", "required_years", "required_degree_level"]  # same as backend/app/pipeline.py
VARIANTS = {
    "A_full": list(FEATURE_NAMES),
    "B_candidate_relative": [f for f in FEATURE_NAMES if f not in JOB_ONLY],
}
MAX_PR_AUC_LOSS = 0.02  # decision rule, fixed BEFORE looking at results
REPORT = ROOT / "reports" / "fairness_experiment.json"


def make_model(params, features, scale_pos_weight):
    return xgb.XGBClassifier(
        **params, objective="binary:logistic", eval_metric="logloss", tree_method="hist",
        scale_pos_weight=scale_pos_weight, random_state=SEED, n_jobs=-1,
        monotone_constraints=tuple(MONOTONE.get(f, 0) for f in features))


def tune(train, features, n_trials):
    """Optuna on the TRAIN split only, with job-grouped folds (no job appears in two folds)."""
    X, y, groups = train[features], train["target"].astype(int), train["jd_id"]
    spw = float((y == 0).sum() / max((y == 1).sum(), 1))
    folds = list(GroupKFold(n_splits=min(5, groups.nunique())).split(X, y, groups))

    def objective(trial):
        params = {
            "max_depth": trial.suggest_int("max_depth", 2, 6),
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.3, log=True),
            "n_estimators": trial.suggest_int("n_estimators", 100, 600, step=50),
            "min_child_weight": trial.suggest_float("min_child_weight", 1, 10),
            "subsample": trial.suggest_float("subsample", 0.6, 1.0),
            "colsample_bytree": trial.suggest_float("colsample_bytree", 0.6, 1.0),
            "reg_lambda": trial.suggest_float("reg_lambda", 1e-3, 10, log=True),
        }
        scores = []
        for tr, va in folds:
            if y.iloc[va].nunique() < 2:
                continue
            model = make_model(params, features, spw).fit(X.iloc[tr], y.iloc[tr])
            scores.append(average_precision_score(y.iloc[va], model.predict_proba(X.iloc[va])[:, 1]))
        return float(np.mean(scores)) if scores else 0.0

    study = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=SEED))
    study.optimize(objective, n_trials=n_trials)
    return study.best_params, float(study.best_value), spw


def ndcg_at_k(df, scores, k=5):
    """Average NDCG@k over jobs with 2+ candidates and at least one Good Fit."""
    values = []
    for idx in df.groupby("jd_id").indices.values():
        truth = df["target"].to_numpy()[idx]
        if len(idx) < 2 or truth.sum() == 0:
            continue
        values.append(ndcg_score([truth], [scores[idx]], k=k))
    return float(np.mean(values)) if values else None


def best_threshold(y, p):
    grid = np.linspace(0.05, 0.95, 91)
    f1s = [f1_score(y, (p >= t).astype(int), zero_division=0) for t in grid]
    return float(grid[int(np.argmax(f1s))])


def job_variance_share(df, scores):
    """Share of score variation explained by WHICH JOB it is (1.0 = the candidate does not matter)."""
    s = pd.Series(scores, index=df.index)
    total = ((s - s.mean()) ** 2).sum()
    between = df.assign(s=s).groupby("jd_id")["s"].agg(["mean", "size"])
    between = (between["size"] * (between["mean"] - s.mean()) ** 2).sum()
    return float(between / total) if total > 0 else None


def evaluate(model, features, val):
    X, y = val[features], val["target"].astype(int).to_numpy()
    p = model.predict_proba(X)[:, 1]
    threshold = best_threshold(y, p)
    contribs = np.abs(model.get_booster().predict(xgb.DMatrix(X), pred_contribs=True)[:, :-1]).mean(axis=0)
    job_share = sum(c for f, c in zip(features, contribs) if f in JOB_ONLY) / contribs.sum()
    zero_skill = (val["req_skill_coverage"] == 0).to_numpy()
    return {
        "pr_auc": float(average_precision_score(y, p)),
        "roc_auc": float(roc_auc_score(y, p)) if len(set(y)) > 1 else None,
        "threshold": threshold,
        "f1": float(f1_score(y, (p >= threshold).astype(int), zero_division=0)),
        "ndcg@5": ndcg_at_k(val, p),
        "job_only_shap_share": float(job_share),
        "job_variance_share": job_variance_share(val, p),
        "zero_skill_rows": int(zero_skill.sum()),
        "zero_skill_shortlisted": float((p[zero_skill] >= threshold).mean()) if zero_skill.any() else None,
        "spearman_skill_vs_score": float(pd.Series(p).corr(val["req_skill_coverage"].reset_index(drop=True),
                                                           method="spearman")),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--trials", type=int, default=30)
    args = parser.parse_args()
    optuna.logging.set_verbosity(optuna.logging.WARNING)

    df = binary_rows(pd.read_parquet(ROOT / "data" / "processed" / "features.parquet")).reset_index(drop=True)
    print("Rows per split:", df["split"].value_counts().to_dict())
    train = df[df["split"] == "train"].reset_index(drop=True)
    val = df[df["split"].isin(["val", "validation"])].reset_index(drop=True)
    assert len(train) and len(val), "Expected 'train' and 'val' rows in the split column."
    print(f"Train: {len(train)} rows, {train['jd_id'].nunique()} jobs | Validation: {len(val)} rows. Test: not used.\n")

    results = {}
    for name, features in VARIANTS.items():
        print(f"Tuning {name} ({len(features)} features, {args.trials} trials)...")
        params, cv_pr_auc, spw = tune(train, features, args.trials)
        model = make_model(params, features, spw).fit(train[features], train["target"].astype(int))
        results[name] = {"n_features": len(features), "cv_pr_auc": cv_pr_auc, "params": params,
                         "validation": evaluate(model, features, val)}

    table = pd.DataFrame({name: r["validation"] for name, r in results.items()})
    print("\nVALIDATION RESULTS (test set untouched)")
    print(table.round(3).to_string())

    loss = results["A_full"]["validation"]["pr_auc"] - results["B_candidate_relative"]["validation"]["pr_auc"]
    choice = "B_candidate_relative" if loss <= MAX_PR_AUC_LOSS else "A_full"
    print(f"\nDecision rule: choose B unless its PR-AUC is more than {MAX_PR_AUC_LOSS} below A "
          f"(difference A - B = {loss:+.3f}).  ->  Chosen: {choice}")

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps({"rows": {"train": len(train), "val": len(val)}, "job_only_features": JOB_ONLY,
                                  "decision_rule_max_pr_auc_loss": MAX_PR_AUC_LOSS, "chosen": choice,
                                  "results": results}, indent=2), encoding="utf-8")
    print(f"Saved: {REPORT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()