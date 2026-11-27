"""Step 7: build the feature table for every pair whose resume AND job are already extracted."""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hyrion.data.splits import PROCESSED_DIR, PROJECT_ROOT
from hyrion.extraction.rag.kb_builder import KB_OUT
from hyrion.extraction.rag.normalizer import SkillNormalizer
from hyrion.features.build_features import build_features
from hyrion.features.feature_schema import FEATURE_NAMES, FEATURE_VERSION

EXTRACTIONS = PROJECT_ROOT / "data" / "interim" / "extractions"
FEATURES_PATH = PROCESSED_DIR / "features.parquet"
_profiles = {}


def load_profile(kind: str, doc_id: str):
    key = (kind, doc_id)
    if key not in _profiles:
        path = EXTRACTIONS / kind / f"{doc_id}.json"
        _profiles[key] = json.loads(path.read_text(encoding="utf-8"))["profile"] if path.exists() else None
    return _profiles[key]


def main() -> None:
    pairs = pd.read_parquet(PROCESSED_DIR / "pairs.parquet")
    normalizer = SkillNormalizer(pd.read_parquet(KB_OUT))

    rows, skipped = [], 0
    for pair in pairs.itertuples(index=False):
        candidate, job = load_profile("resume", pair.resume_id), load_profile("job", pair.jd_id)
        if candidate is None or job is None:
            skipped += 1
            continue
        features, _ = build_features(candidate, job, normalizer)
        rows.append({"pair_id": pair.pair_id, "resume_id": pair.resume_id, "jd_id": pair.jd_id,
                     "split": pair.split, "strict_split": pair.strict_split, "label": pair.label,
                     "grade": pair.grade, "target": pair.target, **features})

    df = pd.DataFrame(rows)
    df.attrs["feature_version"] = FEATURE_VERSION
    df.to_parquet(FEATURES_PATH, index=False)
    print(f"Feature rows: {len(df)}  (skipped {skipped} pairs whose resume is not extracted yet)")
    print(pd.crosstab(df["split"], df["label"]))

    print("\nFeature summary:")
    print(df[FEATURE_NAMES].describe().T[["count", "mean", "min", "max"]].round(2))

    print("\nSanity check (TRAIN split only): averages by label")
    train = df[df["split"] == "train"]
    print(train.groupby("label")[["req_skill_coverage", "skill_overlap_jaccard", "title_similarity",
                                  "exp_gap_years", "total_years_exp"]].mean().round(3))
    print(f"\nSaved -> {FEATURES_PATH}")


if __name__ == "__main__":
    main()