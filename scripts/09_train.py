"""Step 8: train baselines + tuned XGBoost on TRAIN, report on VALIDATION. Test is untouched."""
import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hyrion.model.train import MODEL_DIR, run_training


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--trials", type=int, default=30, help="Optuna tuning trials")
    args = parser.parse_args()

    output = run_training(n_trials=args.trials)
    meta = output["meta"]
    print(f"Trained on {meta['train_rows']} pairs, validated on {meta['val_rows']} pairs (Good Fit vs No Fit).")
    if meta["train_rows"] < 2000:
        print("*** DRY RUN: very little data so far. These numbers are NOT results. ***")

    print("\nValidation results:")
    print(pd.DataFrame(output["results"]).T.round(3).to_string())
    print("\nAverage tuned-model score by label on validation (Potential Fit should be in between):")
    for label, score in output["by_label"].items():
        print(f"  {label:<14} {score}")
    print(f"\nBest settings: {meta['params']}")
    print(f"Decision threshold (chosen on validation): {meta['threshold']:.2f}")
    print(f"Saved model + metadata + metrics in {MODEL_DIR}  (reload check passed)")


if __name__ == "__main__":
    main()