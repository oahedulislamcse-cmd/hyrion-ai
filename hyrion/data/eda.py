"""Exploratory checks for the resume-job fit dataset."""
import hashlib
import json
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # save charts to files instead of opening windows
import matplotlib.pyplot as plt
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FIG_DIR = PROJECT_ROOT / "reports" / "figures"
SUMMARY_PATH = PROJECT_ROOT / "reports" / "eda_summary.json"


def text_id(text: str) -> str:
    """Short fingerprint of a text, ignoring case and extra spaces, to find repeats."""
    normalized = re.sub(r"\s+", " ", str(text)).strip().lower()
    return hashlib.sha1(normalized.encode("utf-8")).hexdigest()[:12]


def add_ids(df: pd.DataFrame) -> pd.DataFrame:
    """Give every resume, job description and pair an ID, and count words."""
    df = df.copy()
    df["resume_id"] = df["resume_text"].map(text_id)
    df["jd_id"] = df["job_description_text"].map(text_id)
    df["pair_id"] = df["resume_id"] + "_" + df["jd_id"]
    df["resume_words"] = df["resume_text"].fillna("").str.split().str.len()
    df["jd_words"] = df["job_description_text"].fillna("").str.split().str.len()
    return df


def summarize(df: pd.DataFrame) -> dict:
    """Collect the key facts about the dataset in one dictionary."""
    train = df[df["source_split"] == "train"]
    test = df[df["source_split"] == "test"]
    pairs_per_jd = df.groupby("jd_id").size()
    labels_per_pair = df.groupby("pair_id")["label"].nunique()
    train_resumes = set(train["resume_id"])
    train_jds = set(train["jd_id"])

    return {
        "total_rows": len(df),
        "rows_per_split": df["source_split"].value_counts().to_dict(),
        "label_counts": df["label"].value_counts().to_dict(),
        "label_share_by_split": pd.crosstab(
            df["source_split"], df["label"], normalize="index"
        ).round(3).to_dict(orient="index"),
        "unique_resumes": df["resume_id"].nunique(),
        "unique_jds": df["jd_id"].nunique(),
        "pairs_per_jd": {
            "min": pairs_per_jd.min(),
            "median": pairs_per_jd.median(),
            "max": pairs_per_jd.max(),
        },
        "duplicate_pairs_same_label": int(df.duplicated(["pair_id", "label"]).sum()),
        "pairs_with_conflicting_labels": int((labels_per_pair > 1).sum()),
        "empty_resumes": int((df["resume_words"] == 0).sum()),
        "empty_jds": int((df["jd_words"] == 0).sum()),
        "resume_words": df.drop_duplicates("resume_id")["resume_words"].describe().round(1).to_dict(),
        "jd_words": df.drop_duplicates("jd_id")["jd_words"].describe().round(1).to_dict(),
        "train_test_overlap": {
            "shared_resumes": len(train_resumes & set(test["resume_id"])),
            "shared_jds": len(train_jds & set(test["jd_id"])),
            "shared_pairs": len(set(train["pair_id"]) & set(test["pair_id"])),
            "test_rows_with_resume_seen_in_train": int(test["resume_id"].isin(train_resumes).sum()),
            "test_rows_with_jd_seen_in_train": int(test["jd_id"].isin(train_jds).sum()),
        },
    }


def save_figures(df: pd.DataFrame) -> None:
    """Save a label-count chart and a text-length chart."""
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    ax = pd.crosstab(df["label"], df["source_split"]).plot(kind="bar", figsize=(7, 4), rot=0)
    ax.set_title("Label counts by split")
    ax.set_xlabel("Label")
    ax.set_ylabel("Pairs")
    plt.tight_layout()
    plt.savefig(FIG_DIR / "label_counts.png", dpi=150)
    plt.close()

    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    df.drop_duplicates("resume_id")["resume_words"].plot(
        kind="hist", bins=40, ax=axes[0], title="Resume length (unique resumes)"
    )
    df.drop_duplicates("jd_id")["jd_words"].plot(
        kind="hist", bins=40, ax=axes[1], title="Job description length (unique JDs)"
    )
    for axis in axes:
        axis.set_xlabel("Words")
    plt.tight_layout()
    plt.savefig(FIG_DIR / "text_lengths.png", dpi=150)
    plt.close()


def _to_json_safe(value):
    """Convert numpy numbers so they can be written to JSON."""
    return value.item() if hasattr(value, "item") else str(value)


def save_summary(summary: dict) -> None:
    SUMMARY_PATH.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY_PATH.write_text(json.dumps(summary, indent=2, default=_to_json_safe), encoding="utf-8")