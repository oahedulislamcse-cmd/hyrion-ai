"""Step 4: clean the data, map labels, create leakage-safe splits and save them."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hyrion.data.splits import PROCESSED_DIR, SPLITS_DIR, SUMMARY_PATH, build_splits, save


def main() -> None:
    df, summary = build_splits()
    print("Leakage checks passed.\n")
    print(json.dumps(summary, indent=2, default=lambda v: v.item() if hasattr(v, "item") else str(v)))
    save(df, summary)
    print(f"\nSaved pairs      -> {PROCESSED_DIR / 'pairs.parquet'}")
    print(f"Saved splits     -> {SPLITS_DIR / 'split_assignments.csv'}")
    print(f"Saved summary    -> {SUMMARY_PATH}")


if __name__ == "__main__":
    main()