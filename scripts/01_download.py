"""Step 2: download the resume-job fit dataset and print a first summary."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # lets Python find the hyrion package

from hyrion.data.load_datasets import download_fit_dataset, load_fit_dataset


def main() -> None:
    print("Downloading dataset from Hugging Face...")
    saved = download_fit_dataset()
    for split_name, path in saved.items():
        print(f"  saved {split_name:<6} -> {path}")

    df = load_fit_dataset()
    print(f"\nTotal rows: {len(df)}")
    print(f"Columns: {list(df.columns)}")
    print("\nRows per split:")
    print(df["source_split"].value_counts().to_string())
    print("\nLabel counts:")
    print(df["label"].value_counts().to_string())


if __name__ == "__main__":
    main()