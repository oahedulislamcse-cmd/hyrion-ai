"""Clean the fit dataset, map labels, and create leakage-safe splits."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupShuffleSplit

from hyrion.data.eda import add_ids
from hyrion.data.load_datasets import load_fit_dataset

SEED = 42
VAL_SHARE_OF_TRAIN_JDS = 0.15      # share of training jobs moved to validation
STRICT_TEST_RESUME_SHARE = 0.20    # share of test resumes held out for the strict split
SHORT_JD_WORDS = 50                # job descriptions shorter than this are flagged

GRADE_MAP = {"No Fit": 0, "Potential Fit": 1, "Good Fit": 2}

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
SPLITS_DIR = PROJECT_ROOT / "data" / "splits"
SUMMARY_PATH = PROJECT_ROOT / "reports" / "splits_summary.json"


def clean(df: pd.DataFrame) -> tuple:
    """Remove conflicting and duplicate pairs; flag very short job descriptions."""
    df = add_ids(df)
    rows_before = len(df)
    labels_per_pair = df.groupby("pair_id")["label"].nunique()
    conflicting = labels_per_pair[labels_per_pair > 1].index
    df = df[~df["pair_id"].isin(conflicting)]
    df = df.drop_duplicates(subset=["pair_id"], keep="first").copy()
    df["short_jd"] = df["jd_words"] < SHORT_JD_WORDS
    log = {
        "rows_before": rows_before,
        "conflicting_pairs_removed": len(conflicting),
        "rows_after": len(df),
    }
    return df.reset_index(drop=True), log


def add_targets(df: pd.DataFrame) -> pd.DataFrame:
    """grade: 0/1/2 for ranking. target: 1 = Good Fit, 0 = No Fit, empty = Potential Fit."""
    unknown = set(df["label"]) - set(GRADE_MAP)
    if unknown:
        raise ValueError(f"Unexpected labels: {sorted(unknown)}")
    df = df.copy()
    df["grade"] = df["label"].map(GRADE_MAP).astype(int)
    df["target"] = df["grade"].map({0: 0.0, 1: np.nan, 2: 1.0})
    df["in_binary_task"] = df["target"].notna()
    return df


def make_main_split(df: pd.DataFrame) -> pd.DataFrame:
    """Keep the official (job-disjoint) test set; move 15% of training jobs to validation."""
    df = df.copy()
    df["split"] = np.where(df["source_split"] == "test", "test", "train")
    train_idx = df.index[df["split"] == "train"]
    splitter = GroupShuffleSplit(n_splits=1, test_size=VAL_SHARE_OF_TRAIN_JDS, random_state=SEED)
    _, val_positions = next(splitter.split(train_idx, groups=df.loc[train_idx, "jd_id"]))
    df.loc[train_idx[val_positions], "split"] = "val"
    return df


def make_strict_split(df: pd.DataFrame) -> pd.DataFrame:
    """Hold out 20% of test resumes: their test rows form the strict test set,
    and every row using them is removed from strict train/val."""
    rng = np.random.default_rng(SEED)
    test_resumes = np.sort(df.loc[df["split"] == "test", "resume_id"].unique())
    n_hold = int(round(len(test_resumes) * STRICT_TEST_RESUME_SHARE))
    held_out = set(rng.choice(test_resumes, size=n_hold, replace=False))
    is_held = df["resume_id"].isin(held_out)

    df = df.copy()
    df["strict_split"] = "excluded"
    df.loc[(df["split"] == "test") & is_held, "strict_split"] = "test"
    keep_for_training = (df["split"] != "test") & ~is_held
    df.loc[keep_for_training, "strict_split"] = df.loc[keep_for_training, "split"]
    return df


def check_leakage(df: pd.DataFrame, split_col: str, check_resumes: bool) -> None:
    """Stop with an error if jobs (and, if asked, test resumes) are shared between splits."""
    parts = {name: group for name, group in df.groupby(split_col) if name != "excluded"}
    names = sorted(parts)
    problems = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            shared_jds = set(parts[a]["jd_id"]) & set(parts[b]["jd_id"])
            if shared_jds:
                problems.append(f"{split_col}: {len(shared_jds)} jobs shared by {a} and {b}")
            if check_resumes and "test" in (a, b):
                shared_resumes = set(parts[a]["resume_id"]) & set(parts[b]["resume_id"])
                if shared_resumes:
                    problems.append(f"{split_col}: {len(shared_resumes)} resumes shared by {a} and {b}")
    if problems:
        raise AssertionError("Leakage found:\n" + "\n".join(problems))


def summarize_splits(df: pd.DataFrame, clean_log: dict) -> dict:
    def describe(col: str) -> dict:
        used = df[df[col] != "excluded"]
        return {
            name: {
                "rows": len(group),
                "jobs": group["jd_id"].nunique(),
                "resumes": group["resume_id"].nunique(),
                "labels": group["label"].value_counts().to_dict(),
            }
            for name, group in used.groupby(col)
        }

    return {
        "seed": SEED,
        "cleaning": clean_log,
        "short_jobs_flagged": int(df.drop_duplicates("jd_id")["short_jd"].sum()),
        "main_split": describe("split"),
        "strict_split": describe("strict_split"),
        "strict_excluded_rows": int((df["strict_split"] == "excluded").sum()),
    }


def build_splits() -> tuple:
    """Run the whole step: clean, add targets, split, check, summarize."""
    df, clean_log = clean(load_fit_dataset())
    df = add_targets(df)
    df = make_main_split(df)
    df = make_strict_split(df)
    check_leakage(df, "split", check_resumes=False)
    check_leakage(df, "strict_split", check_resumes=True)
    return df, summarize_splits(df, clean_log)


def save(df: pd.DataFrame, summary: dict) -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    SPLITS_DIR.mkdir(parents=True, exist_ok=True)
    SUMMARY_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(PROCESSED_DIR / "pairs.parquet", index=False)
    df[["pair_id", "resume_id", "jd_id", "label", "split", "strict_split"]].to_csv(
        SPLITS_DIR / "split_assignments.csv", index=False
    )
    SUMMARY_PATH.write_text(
        json.dumps(summary, indent=2, default=lambda v: v.item() if hasattr(v, "item") else str(v)),
        encoding="utf-8",
    )