"""Train and validate the XGBoost suitability model.

The TEST split is never used here: it is evaluated once, at the end of the project.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import optuna
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, brier_score_loss, f1_score, ndcg_score,
                             precision_score, recall_score, roc_auc_score)
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from hyrion.features.feature_schema import FEATURE_NAMES, FEATURE_VERSION

SEED = 42
PROJECT_ROOT = Path(__file__).resolve().parents[2]
FEATURES_PATH = PROJECT_ROOT / "data" / "processed" / "features.parquet"
MODEL_DIR = PROJECT_ROOT / "models"

# +1: score may only rise with the feature; -1: may only fall; others unconstrained
MONOTONE = {"req_skill_coverage": 1, "pref_skill_coverage": 1, "skill_overlap_jaccard": 1,
            "title_similarity": 1, "meets_exp_requirement": 1, "exp_gap_years": -1}


def load_splits() -> tuple:
    df = pd.read_parquet(FEATURES_PATH)
    return df[df["split"] == "train"], df[df["split"] == "val"]


def binary_rows(df: pd.DataFrame) -> pd.DataFrame:
    """Good Fit (1) and No Fit (0) only; Potential Fit has no target."""
    return df[df["target"].notna()]


def make_xgb(params: dict, scale_pos_weight: float) -> XGBClassifier:
    constraints = "(" + ",".join(str(MONOTONE.get(name, 0)) for name in FEATURE_NAMES) + ")"
    return XGBClassifier(objective="binary:logistic", eval_metric="aucpr", tree_method="hist",
                         random_state=SEED, n_jobs=-1, scale_pos_weight=scale_pos_weight,
                         monotone_constraints=constraints, **params)


def ranking_ndcg(df: pd.DataFrame, scores, k: int = 5) -> float:
    """Average NDCG@k across jobs, using grades 0/1/2 (No/Potential/Good) as relevance."""
    values = []
    for _, group in df.assign(score=np.asarray(scores)).groupby("jd_id"):
        if len(group) < 2 or group["grade"].max() == 0:
            continue
        values.append(ndcg_score([group["grade"].to_numpy()], [group["score"].to_numpy()], k=k))
    return float(np.mean(values)) if values else float("nan")


def best_threshold(y, p) -> float:
    """Threshold with the best F1 on validation. Fixed afterwards; never re-chosen on test."""
    thresholds = np.linspace(0.05, 0.95, 91)
    scores = [f1_score(y, p >= t, zero_division=0) for t in thresholds]
    return float(thresholds[int(np.argmax(scores))])


def classification_metrics(y, p, threshold: float) -> dict:
    predicted = p >= threshold
    return {
        "roc_auc": roc_auc_score(y, p),
        "pr_auc": average_precision_score(y, p),
        "f1": f1_score(y, predicted, zero_division=0),
        "precision": precision_score(y, predicted, zero_division=0),
        "recall": recall_score(y, predicted, zero_division=0),
        "brier": brier_score_loss(y, p),
        "threshold": threshold,
    }


def tune(train: pd.DataFrame, n_trials: int) -> tuple:
    """Optuna search; each trial scored by grouped cross-validation (no job in two folds)."""
    X, y, groups = train[FEATURE_NAMES], train["target"].astype(int), train["jd_id"]
    scale_pos_weight = float((y == 0).sum() / max((y == 1).sum(), 1))
    folds = list(GroupKFold(n_splits=min(5, groups.nunique())).split(X, y, groups))

    def objective(trial):
        params = {
            "n_estimators": trial.suggest_int("n_estimators", 100, 600),
            "max_depth": trial.suggest_int("max_depth", 2, 6),
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.3, log=True),
            "min_child_weight": trial.suggest_float("min_child_weight", 1, 10),
            "subsample": trial.suggest_float("subsample", 0.6, 1.0),
            "colsample_bytree": trial.suggest_float("colsample_bytree", 0.6, 1.0),
            "reg_lambda": trial.suggest_float("reg_lambda", 0.1, 10, log=True),
        }
        scores = []
        for train_idx, check_idx in folds:
            if y.iloc[check_idx].nunique() < 2:
                continue
            model = make_xgb(params, scale_pos_weight).fit(X.iloc[train_idx], y.iloc[train_idx])
            scores.append(average_precision_score(y.iloc[check_idx], model.predict_proba(X.iloc[check_idx])[:, 1]))
        return float(np.mean(scores)) if scores else 0.0

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    study = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=SEED))
    study.optimize(objective, n_trials=n_trials)
    return study.best_params, study.best_value, scale_pos_weight


def run_training(n_trials: int = 30) -> dict:
    train_all, val_all = load_splits()
    train, val = binary_rows(train_all), binary_rows(val_all)
    X_train, y_train = train[FEATURE_NAMES], train["target"].astype(int)
    X_val, y_val = val[FEATURE_NAMES], val["target"].astype(int)
    results = {}

    # Baseline 1: rank by required-skill coverage only
    coverage = val["req_skill_coverage"].fillna(0).to_numpy()
    results["coverage_only"] = {"roc_auc": roc_auc_score(y_val, coverage),
                                "pr_auc": average_precision_score(y_val, coverage),
                                "ndcg@5": ranking_ndcg(val_all, val_all["req_skill_coverage"].fillna(0))}

    # Baseline 2: logistic regression on the same features
    logreg = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                           LogisticRegression(max_iter=1000, class_weight="balanced"))
    logreg.fit(X_train, y_train)
    p = logreg.predict_proba(X_val)[:, 1]
    results["logistic_regression"] = {**classification_metrics(y_val, p, best_threshold(y_val, p)),
                                      "ndcg@5": ranking_ndcg(val_all, logreg.predict_proba(val_all[FEATURE_NAMES])[:, 1])}

    # Baseline 3: XGBoost with default-ish settings
    scale_pos_weight = float((y_train == 0).sum() / max((y_train == 1).sum(), 1))
    default = make_xgb({"n_estimators": 300, "max_depth": 3, "learning_rate": 0.05}, scale_pos_weight)
    default.fit(X_train, y_train)
    p = default.predict_proba(X_val)[:, 1]
    results["xgboost_default"] = {**classification_metrics(y_val, p, best_threshold(y_val, p)),
                                  "ndcg@5": ranking_ndcg(val_all, default.predict_proba(val_all[FEATURE_NAMES])[:, 1])}

    # Main model: tuned XGBoost
    best_params, cv_pr_auc, scale_pos_weight = tune(train, n_trials)
    model = make_xgb(best_params, scale_pos_weight).fit(X_train, y_train)
    p = model.predict_proba(X_val)[:, 1]
    threshold = best_threshold(y_val, p)
    all_val_scores = model.predict_proba(val_all[FEATURE_NAMES])[:, 1]
    results["xgboost_tuned"] = {**classification_metrics(y_val, p, threshold),
                                "ndcg@5": ranking_ndcg(val_all, all_val_scores), "cv_pr_auc": cv_pr_auc}
    by_label = val_all.assign(score=all_val_scores).groupby("label")["score"].mean().round(3).to_dict()

    # Save model + metadata + metrics, then prove the saved model reloads identically
    MODEL_DIR.mkdir(exist_ok=True)
    model.save_model(MODEL_DIR / "xgb_model.json")
    meta = {"feature_names": FEATURE_NAMES, "feature_version": FEATURE_VERSION, "threshold": threshold,
            "params": best_params, "scale_pos_weight": scale_pos_weight, "seed": SEED,
            "train_rows": len(train), "val_rows": len(val),
            "trained_at": datetime.now(timezone.utc).isoformat()}
    (MODEL_DIR / "model_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    (MODEL_DIR / "metrics_val.json").write_text(
        json.dumps({"results": results, "val_mean_score_by_label": by_label}, indent=2, default=float), encoding="utf-8")

    reloaded = XGBClassifier()
    reloaded.load_model(MODEL_DIR / "xgb_model.json")
    assert np.allclose(reloaded.predict_proba(X_val)[:, 1], p), "Reloaded model gives different predictions!"

    return {"results": results, "by_label": by_label, "meta": meta}