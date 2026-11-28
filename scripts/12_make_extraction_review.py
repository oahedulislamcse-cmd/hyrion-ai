"""Create a review sheet to measure LLM extraction accuracy on a random sample of resumes."""
import json
import random
import sys
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font
from openpyxl.worksheet.datavalidation import DataValidation

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hyrion.data.splits import PROCESSED_DIR, PROJECT_ROOT

SEED = 7
N_RESUMES = 20
RESUME_DIR = PROJECT_ROOT / "data" / "interim" / "extractions" / "resume"
OUT_PATH = PROJECT_ROOT / "data" / "gold" / "extraction_review.xlsx"

# how each field's item is shown to the reviewer
FIELDS = {
    "skills": lambda i: i["name"],
    "education": lambda i: f"{i['degree_level']} | {i.get('field_of_study') or '-'} | {i.get('graduation_year') or '-'}",
    "experience": lambda i: f"{i['title']} @ {i.get('organization') or '-'} | {i.get('start') or '?'} to {i.get('end') or '?'}",
    "certifications": lambda i: i["name"],
}


def item_rows(doc_no: str, resume_id: str, record: dict) -> list:
    """All items the LLM extracted (before the evidence check), marking which ones the check kept."""
    raw = record.get("raw_profile", record["profile"])
    kept = {field: {json.dumps(item, sort_keys=True) for item in record["profile"][field]} for field in FIELDS}
    rows = []
    for field, describe in FIELDS.items():
        for item in raw[field]:
            rows.append({
                "doc_no": doc_no, "resume_id": resume_id, "field": field,
                "extracted_item": describe(item), "evidence": item.get("evidence", ""),
                "kept_by_check": "yes" if json.dumps(item, sort_keys=True) in kept[field] else "no",
                "correct": "", "notes": "",
            })
    return rows


def format_workbook(path: Path) -> None:
    workbook = load_workbook(path)
    layouts = {"items": {"A": 8, "B": 15, "C": 14, "D": 50, "E": 50, "F": 14, "G": 10, "H": 30},
               "missed": {"A": 8, "B": 14, "C": 50, "D": 30},
               "resumes": {"A": 8, "B": 140}}
    for name, widths in layouts.items():
        sheet = workbook[name]
        for column, width in widths.items():
            sheet.column_dimensions[column].width = width
        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        sheet.freeze_panes = "A2"

    correct = DataValidation(type="list", formula1='"yes,no"', allow_blank=True)
    workbook["items"].add_data_validation(correct)
    correct.add(f"G2:G{workbook['items'].max_row}")
    field = DataValidation(type="list", formula1=f'"{",".join(FIELDS)}"', allow_blank=True)
    workbook["missed"].add_data_validation(field)
    field.add("B2:B500")
    workbook.save(path)


def main() -> None:
    files = sorted(RESUME_DIR.glob("*.json"))
    if len(files) < N_RESUMES:
        raise SystemExit(f"Only {len(files)} resumes extracted so far; need {N_RESUMES}.")
    sample = random.Random(SEED).sample(files, N_RESUMES)
    texts = (pd.read_parquet(PROCESSED_DIR / "pairs.parquet")
             .drop_duplicates("resume_id").set_index("resume_id")["resume_text"])

    items, resumes = [], []
    for number, path in enumerate(sample, start=1):
        doc_no, resume_id = f"R{number:02d}", path.stem
        items += item_rows(doc_no, resume_id, json.loads(path.read_text(encoding="utf-8")))
        resumes.append({"doc_no": doc_no, "resume_text": str(texts[resume_id])[:32000]})

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(OUT_PATH, engine="openpyxl") as writer:
        pd.DataFrame(items).to_excel(writer, sheet_name="items", index=False)
        pd.DataFrame(columns=["doc_no", "field", "missed_item", "notes"]).to_excel(writer, sheet_name="missed", index=False)
        pd.DataFrame(resumes).to_excel(writer, sheet_name="resumes", index=False)
    format_workbook(OUT_PATH)

    counts = pd.DataFrame(items)["field"].value_counts()
    print(f"Review sheet -> {OUT_PATH}")
    print(f"{N_RESUMES} resumes, {len(items)} extracted items to review:")
    print(counts.to_string())


if __name__ == "__main__":
    main()