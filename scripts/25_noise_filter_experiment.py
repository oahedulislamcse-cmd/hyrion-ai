"""Noise-filter experiment (confident learning, Northcutt et al. 2021, simplified).

1. Out-of-fold predictions on TRAIN (job-grouped folds): every train pair is scored by a model
   that never saw it.
2. A pair is flagged as a likely label error when the model is confidently on the other side:
   labelled Good Fit but P(No Fit) is at least the average P(No Fit) of No Fit pairs, and vice versa.
3. Retrain without the flagged pairs (same tuning budget) and compare with the baseline on VALIDATION.

Caveat: validation labels are noisy too, so validation can under-rate the cleaned model.
The gold set (human labels) is the real judge. TEST is not used.

Run:  python scripts/25_noise_filter_experiment.py --trials 10
"""
import argparse
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import optuna
import pandas as pd
from sklearn.model_selection import GroupKFold

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# reuse tune / make_model / evaluate from the fairness experiment (file name starts with a digit)
spec = importlib.util.spec_from_file_location("fairness", ROOT / "scripts" / "18_fairness_experiment.py")
fx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fx)

from hyrion.features.feature_schema import FEATURE_NAMES  # noqa: E402
from hyrion.model.train import binary_rows  # noqa: E402

FEATURES = list(FEATURE_NAMES)
MAX_DROP = 0.30  # safety cap: never remove more than 30% of TRAIN
REPORT = ROOT / "reports" / "noise_filter_experiment.json"
FLAGGED_CSV = ROOT / "reports" / "noisy_train_pairs.csv"


def out_of_fold(train, params, spw):
    X, y, groups = train[FEATURES], train["target"].astype(int), train["jd_id"]
    p = np.zeros(len(train))
    for tr, va in GroupKFold(n_splits=5).split(X, y, groups):
        model = fx.make_model(params, FEATURES, spw).fit(X.iloc[tr], y.iloc[tr])
        p[va] = model.predict_proba(X.iloc[va])[:, 1]
    return p


def flag_label_errors(y, p):
    t_good = p[y == 1].mean()        # typical confidence for Good Fit pairs
    t_no = (1 - p[y == 0]).mean()    # typical confidence for No Fit pairs
    suspect = ((y == 1) & ((1 - p) >= t_no)) | ((y == 0) & (p >= t_good))
    if suspect.mean() > MAX_DROP:    # keep only the most confident flags
        margin = np.where(y == 1, (1 - p) - t_no, p - t_good)
        order = np.argsort(-np.where(suspect, margin, -np.inf))
        suspect = np.zeros(len(y), dtype=bool)
        suspect[order[:int(MAX_DROP * len(y))]] = True
    return suspect, float(t_good), float(t_no)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--trials", type=int, default=30)
    args = parser.parse_args()
    optuna.logging.set_verbosity(optuna.logging.WARNING)

    df = binary_rows(pd.read_parquet(ROOT / "data" / "processed" / "features.parquet")).reset_index(drop=True)
    train = df[df["split"] == "train"].reset_index(drop=True)
    val = df[df["split"].isin(["val", "validation"])].reset_index(drop=True)
    print(f"Train: {len(train)} rows | Validation: {len(val)} rows | Test: not used.\n")

    print(f"1/3 Baseline: tuning on all train rows ({args.trials} trials)...")
    params, _, spw = fx.tune(train, FEATURES, args.trials)
    baseline = fx.make_model(params, FEATURES, spw).fit(train[FEATURES], train["target"].astype(int))

    print("2/3 Out-of-fold scoring and flagging likely label errors...")
    y = train["target"].astype(int).to_numpy()
    p = out_of_fold(train, params, spw)
    suspect, t_good, t_no = flag_label_errors(y, p)
    good, no = y == 1, y == 0
    print(f"   flagged {suspect.sum()} of {len(y)} train pairs ({suspect.mean():.1%})")
    print(f"   labelled Good Fit but look like No Fit: {(suspect & good).sum()} of {good.sum()}")
    print(f"   labelled No Fit but look like Good Fit: {(suspect & no).sum()} of {no.sum()}")
    cov = train["req_skill_coverage"]
    print(f"   mean skill coverage, Good Fit kept: {cov[good & ~suspect].mean():.3f} | "
          f"Good Fit flagged: {cov[good & suspect].mean():.3f}")

    cleaned = train[~suspect].reset_index(drop=True)
    print(f"3/3 Cleaned: tuning on {len(cleaned)} train rows ({args.trials} trials)...")
    params_c, _, spw_c = fx.tune(cleaned, FEATURES, args.trials)
    model_c = fx.make_model(params_c, FEATURES, spw_c).fit(cleaned[FEATURES], cleaned["target"].astype(int))

    results = {"baseline": fx.evaluate(baseline, FEATURES, val), "noise_filtered": fx.evaluate(model_c, FEATURES, val)}
    print("\nVALIDATION RESULTS (noisy labels; test set untouched)")
    print(pd.DataFrame(results).round(3).to_string())

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps({
        "train_rows": len(train), "flagged": int(suspect.sum()), "thresholds": {"good": t_good, "no": t_no},
        "flagged_good_as_no": int((suspect & good).sum()), "flagged_no_as_good": int((suspect & no).sum()),
        "params": {"baseline": params, "noise_filtered": params_c}, "validation": results,
    }, indent=2, default=float), encoding="utf-8")
    flagged = train.loc[suspect, ["pair_id", "resume_id", "jd_id", "label"]].assign(oof_prob_good=p[suspect].round(3))
    flagged.to_csv(FLAGGED_CSV, index=False, encoding="utf-8")
    print(f"\nSaved: {REPORT.relative_to(ROOT)} and {FLAGGED_CSV.relative_to(ROOT)} (ids and labels only)")


if __name__ == "__main__":
    main()