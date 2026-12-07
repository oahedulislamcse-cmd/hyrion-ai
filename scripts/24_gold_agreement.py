"""Gold-set agreement report.

1. Annotator A vs annotator B (Cohen's kappa, weighted kappa).
2. Human consensus (pairs where A and B agree) vs the dataset labels -> how noisy the dataset is.
3. Do labels follow skills? Spearman correlation of skill coverage with human vs dataset labels.
Model vs human is a separate step, run once with the final model.

Put the returned sheets in data/gold/returned/ as gold_annotation_A.xlsx and gold_annotation_B.xlsx.
Run:  python scripts/24_gold_agreement.py
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hyrion.evaluation.agreement import LABELS, ORDER, agreement, interpret_kappa, normalize_label  # noqa: E402

GOLD = ROOT / "data" / "gold"
RETURNED = GOLD / "returned"
REPORT = ROOT / "reports" / "gold_agreement.json"


def load_sheet(letter):
    path = RETURNED / f"gold_annotation_{letter}.xlsx"
    if not path.exists():
        raise SystemExit(f"Missing {path.relative_to(ROOT)}: save the returned sheet there first.")
    df = pd.read_excel(path)[["gold_id", "your_label", "confidence"]]
    df["label"] = df["your_label"].map(normalize_label)
    unclear = df[df["your_label"].notna() & df["label"].isna()]
    if len(unclear):
        print(f"Annotator {letter}: {len(unclear)} unclear labels ignored, e.g. {unclear['your_label'].head(3).tolist()}")
    print(f"Annotator {letter}: {df['label'].notna().sum()} of {len(df)} pairs labelled")
    return df.rename(columns={"label": f"label_{letter}", "confidence": f"confidence_{letter}"})


def show(title, result):
    print(f"\n=== {title} (n = {result['n']})")
    if not result["n"]:
        print("   no comparable pairs")
        return
    print(f"   percent agreement: {result['percent_agreement']:.1%}")
    for name, field in [("Cohen's kappa", "cohen_kappa"), ("weighted kappa", "weighted_kappa")]:
        value = result[field]
        if value is None:
            print(f"   {name}: undefined (too few pairs)")
        else:
            print(f"   {name}: {value:.3f} ({interpret_kappa(value)})")
    print(result["confusion"].to_string())


def main():
    key = pd.read_csv(GOLD / "gold_key_DO_NOT_SHARE.csv")
    df = key.merge(load_sheet("A")[["gold_id", "label_A"]], on="gold_id") \
            .merge(load_sheet("B")[["gold_id", "label_B"]], on="gold_id")

    ab = agreement(df["label_A"], df["label_B"])
    show("1. Annotator A vs annotator B", ab)

    df["consensus"] = df.apply(lambda r: r["label_A"] if r["label_A"] == r["label_B"] else None, axis=1)
    consensus = df[df["consensus"].notna()]
    print(f"\nConsensus pairs (A and B agree): {len(consensus)} of {len(df)}")
    hd = agreement(consensus["consensus"], consensus["label"])
    show("2. Human consensus (rows) vs dataset labels (columns)", hd)
    if hd["n"]:
        wrong_good = int(hd["confusion"].loc["No Fit", "Good Fit"])
        print(f"   pairs humans call No Fit but the dataset calls Good Fit: {wrong_good}")

    features = pd.read_parquet(ROOT / "data" / "processed" / "features.parquet")[["pair_id", "req_skill_coverage", "split"]]
    merged = consensus.merge(features, on="pair_id", how="left")
    print("\n=== 3. Do labels follow skills? (Spearman with required-skill coverage)")
    with_skills = merged.dropna(subset=["req_skill_coverage"])
    human_rho = with_skills["consensus"].map(ORDER).corr(with_skills["req_skill_coverage"], method="spearman")
    data_rho = with_skills["label"].map(ORDER).corr(with_skills["req_skill_coverage"], method="spearman")
    print(f"   pairs with features: {len(with_skills)}")
    print(f"   human labels   vs skill coverage: {human_rho:+.3f}")
    print(f"   dataset labels vs skill coverage: {data_rho:+.3f}")
    print(f"   gold pairs per split: {merged['split'].value_counts(dropna=False).to_dict()}")

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    strip = lambda r: {k: v for k, v in r.items() if k != "confusion"}  # noqa: E731
    REPORT.write_text(json.dumps({
        "annotators": strip(ab), "human_vs_dataset": strip(hd),
        "consensus_pairs": len(consensus), "total_pairs": len(df),
        "spearman_skill_human": None if pd.isna(human_rho) else round(float(human_rho), 3),
        "spearman_skill_dataset": None if pd.isna(data_rho) else round(float(data_rho), 3),
        "labels": LABELS,
    }, indent=2), encoding="utf-8")
    print(f"\nSaved: {REPORT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()