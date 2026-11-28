"""Create blind annotation sheets for the gold test set (150 pairs from the TEST split)."""
import sys
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font
from openpyxl.worksheet.datavalidation import DataValidation

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hyrion.data.splits import PROCESSED_DIR, PROJECT_ROOT

SEED = 2026
PER_LABEL = 50
MAX_PER_JOB = 3
GOLD_DIR = PROJECT_ROOT / "data" / "gold"
ANNOTATORS = ["A", "B"]


def select_pairs(pairs: pd.DataFrame) -> pd.DataFrame:
    """Balanced sample from the test split: PER_LABEL per dataset label, at most MAX_PER_JOB per job."""
    test = pairs[pairs["split"] == "test"].sample(frac=1, random_state=SEED)
    test = test[test.groupby("jd_id").cumcount() < MAX_PER_JOB]
    chosen = test.groupby("label", group_keys=False).head(PER_LABEL)
    chosen = chosen.sample(frac=1, random_state=SEED).reset_index(drop=True)  # mix labels
    chosen.insert(0, "gold_id", [f"G{i:03d}" for i in range(1, len(chosen) + 1)])
    return chosen


def format_sheet(path: Path) -> None:
    """Readable columns, wrapped text, and dropdowns for label and confidence."""
    workbook = load_workbook(path)
    sheet = workbook.active
    widths = {"A": 9, "B": 70, "C": 70, "D": 16, "E": 12, "F": 30}
    for column, width in widths.items():
        sheet.column_dimensions[column].width = width
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    sheet.freeze_panes = "B2"

    labels = DataValidation(type="list", formula1='"Good Fit,Potential Fit,No Fit"', allow_blank=True)
    confidence = DataValidation(type="list", formula1='"1,2,3"', allow_blank=True)
    sheet.add_data_validation(labels)
    sheet.add_data_validation(confidence)
    last = sheet.max_row
    labels.add(f"D2:D{last}")
    confidence.add(f"E2:E{last}")
    workbook.save(path)


def main() -> None:
    pairs = pd.read_parquet(PROCESSED_DIR / "pairs.parquet")
    chosen = select_pairs(pairs)
    GOLD_DIR.mkdir(parents=True, exist_ok=True)

    key = chosen[["gold_id", "pair_id", "resume_id", "jd_id", "label"]]
    key.to_csv(GOLD_DIR / "gold_key_DO_NOT_SHARE.csv", index=False)

    sheet = pd.DataFrame({
        "gold_id": chosen["gold_id"],
        "job_description": chosen["job_description_text"].str.slice(0, 32000),
        "resume": chosen["resume_text"].str.slice(0, 32000),
        "your_label": "",
        "confidence": "",
        "notes": "",
    })
    for annotator in ANNOTATORS:
        path = GOLD_DIR / f"gold_annotation_{annotator}.xlsx"
        sheet.to_excel(path, index=False)
        format_sheet(path)
        print(f"Saved annotation sheet -> {path}")

    print(f"\nSelected {len(chosen)} pairs from {chosen['jd_id'].nunique()} test jobs and "
          f"{chosen['resume_id'].nunique()} resumes.")
    print("Dataset label mix (hidden from annotators):")
    print(chosen["label"].value_counts().to_string())
    print(f"\nAnswer key -> {GOLD_DIR / 'gold_key_DO_NOT_SHARE.csv'}  (never send this to annotators)")


if __name__ == "__main__":
    main()