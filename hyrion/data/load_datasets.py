"""Download and load the primary resume-job fit dataset."""
from pathlib import Path

import pandas as pd
from datasets import load_dataset

DATASET_ID = "cnamuangtoun/resume-job-description-fit"
PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "raw" / "resume_jd_fit"
EXPECTED_COLUMNS = {"resume_text", "job_description_text", "label"}


def download_fit_dataset(raw_dir: Path = RAW_DIR) -> dict:
    """Download every split from Hugging Face and save each as a parquet file."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    dataset = load_dataset(DATASET_ID)
    saved = {}
    for split_name, split in dataset.items():
        df = split.to_pandas()
        missing = EXPECTED_COLUMNS - set(df.columns)
        if missing:
            raise ValueError(f"Split '{split_name}' is missing columns: {sorted(missing)}")
        out_path = raw_dir / f"{split_name}.parquet"
        df.to_parquet(out_path, index=False)
        saved[split_name] = out_path
    return saved


def load_fit_dataset(raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    """Load all saved splits into one table, remembering which split each row came from."""
    files = sorted(raw_dir.glob("*.parquet"))
    if not files:
        raise FileNotFoundError(f"No data in {raw_dir}. Run scripts/01_download.py first.")
    frames = []
    for path in files:
        df = pd.read_parquet(path)
        df["source_split"] = path.stem
        frames.append(df)
    return pd.concat(frames, ignore_index=True)