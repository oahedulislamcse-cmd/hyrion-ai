"""Compute extraction precision / recall / F1 from the completed review sheet."""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hyrion.data.splits import PROJECT_ROOT

SHEET = PROJECT_ROOT / "data" / "gold" / "extraction_review.xlsx"
REPORT = PROJECT_ROOT / "reports" / "extraction_accuracy.json"
FIELDS = ["skills", "education", "experience", "certifications"]


def ratio(a, b) -> float:
    return round(a / b, 3) if b else float("nan")


def main() -> None:
    items = pd.read_excel(SHEET, sheet_name="items")
    missed = pd.read_excel(SHEET, sheet_name="missed").dropna(subset=["missed_item"])
    items["correct"] = items["correct"].astype(str).str.strip().str.lower()
    reviewed = items[items["correct"].isin(["yes", "no"])]
    if len(reviewed) < len(items):
        print(f"WARNING: {len(items) - len(reviewed)} items are not marked yet; they are ignored.")

    rows = []
    for field in FIELDS + ["ALL"]:
        part = reviewed if field == "ALL" else reviewed[reviewed["field"] == field]
        miss = missed if field == "ALL" else missed[missed["field"] == field]
        kept = part[part["kept_by_check"] == "yes"]
        tp = int((kept["correct"] == "yes").sum())
        fp = int((kept["correct"] == "no").sum())
        dropped_but_correct = int(((part["kept_by_check"] == "no") & (part["correct"] == "yes")).sum())
        dropped_and_wrong = int(((part["kept_by_check"] == "no") & (part["correct"] == "no")).sum())
        fn = len(miss) + dropped_but_correct
        precision, recall = ratio(tp, tp + fp), ratio(tp, tp + fn)
        f1 = round(2 * precision * recall / (precision + recall), 3) if tp else float("nan")
        rows.append({"field": field, "extracted": len(part), "correct": tp, "wrong": fp, "missed": fn,
                     "precision": precision, "recall": recall, "f1": f1,
                     "precision_without_check": ratio(int((part["correct"] == "yes").sum()), len(part)),
                     "check_dropped_wrong": dropped_and_wrong, "check_dropped_correct": dropped_but_correct})

    table = pd.DataFrame(rows)
    print(f"Reviewed {reviewed['doc_no'].nunique()} resumes, {len(reviewed)} items.\n")
    print(table.to_string(index=False))
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    table.to_csv(REPORT.with_suffix(".csv"), index=False)
    print(f"\nSaved -> {REPORT}")


if __name__ == "__main__":
    main()