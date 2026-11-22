"""Step 3: inspect the resume-job fit dataset and save a summary + charts."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hyrion.data.eda import FIG_DIR, SUMMARY_PATH, _to_json_safe, add_ids, save_figures, save_summary, summarize
from hyrion.data.load_datasets import load_fit_dataset


def main() -> None:
    df = add_ids(load_fit_dataset())
    summary = summarize(df)

    print(json.dumps(summary, indent=2, default=_to_json_safe))

    print("\nOne short example per label (first 200 characters):")
    for label, group in df.groupby("label"):
        row = group.iloc[0]
        print(f"\n=== {label} ===")
        print("RESUME:", " ".join(str(row["resume_text"]).split())[:200])
        print("JOB:   ", " ".join(str(row["job_description_text"]).split())[:200])

    save_figures(df)
    save_summary(summary)
    print(f"\nSaved summary -> {SUMMARY_PATH}")
    print(f"Saved charts  -> {FIG_DIR}")


if __name__ == "__main__":
    main()