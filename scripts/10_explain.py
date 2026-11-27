"""Step 9: SHAP explanations on VALIDATION data: checks, example explanations, and plots."""
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from xgboost import XGBClassifier

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hyrion.explain.narrative import top_reasons
from hyrion.explain.shap_explainer import HyrionExplainer, validate_explanations
from hyrion.features.feature_schema import FEATURE_NAMES
from hyrion.model.train import FEATURES_PATH, MODEL_DIR, PROJECT_ROOT

FIG_DIR = PROJECT_ROOT / "reports" / "figures"


def main() -> None:
    model = XGBClassifier()
    model.load_model(MODEL_DIR / "xgb_model.json")
    meta = json.loads((MODEL_DIR / "model_meta.json").read_text(encoding="utf-8"))
    assert meta["feature_names"] == FEATURE_NAMES, "Model was trained with a different feature list!"

    val = pd.read_parquet(FEATURES_PATH).query("split == 'val'")
    X = val[FEATURE_NAMES]
    explainer = HyrionExplainer(model)
    shap_df, base = explainer.explain(X)
    print(f"Explained {len(X)} validation pairs using: {explainer.backend}   (base value {base:+.3f} log-odds)")

    print("\nExplanation checks:")
    print(json.dumps(validate_explanations(explainer, X, shap_df, base), indent=2))

    one = X.iloc[[0]]
    low, high = one.copy(), one.copy()
    low["req_skill_coverage"], high["req_skill_coverage"] = 0.0, 1.0
    p_low, p_high = model.predict_proba(low)[0, 1], model.predict_proba(high)[0, 1]
    print(f"\nWhat-if test: coverage 0% -> score {p_low:.3f};  coverage 100% -> score {p_high:.3f}  "
          f"({'OK' if p_high >= p_low else 'PROBLEM'})")

    val = val.assign(score=model.predict_proba(X)[:, 1])
    job_id = val["jd_id"].value_counts().idxmax()
    ranked = val[val["jd_id"] == job_id].sort_values("score", ascending=False).head(3)
    print(f"\nExample: top 3 candidates for one validation job ({job_id})")
    for rank, (index, row) in enumerate(ranked.iterrows(), start=1):
        positives, negatives = top_reasons(shap_df.loc[index], X.loc[index])
        print(f"\n  #{rank}  score {row['score']:.2f}   (dataset label: {row['label']})")
        for line in positives + negatives:
            print("     ", line)

    import shap
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    shap.summary_plot(shap_df.to_numpy(), X, feature_names=FEATURE_NAMES, show=False)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "shap_summary_val.png", dpi=150)
    plt.close()

    top = ranked.index[0]
    explanation = shap.Explanation(values=shap_df.loc[top].to_numpy(), base_values=base,
                                   data=X.loc[top].to_numpy(), feature_names=FEATURE_NAMES)
    shap.plots.waterfall(explanation, show=False)
    plt.savefig(FIG_DIR / "shap_waterfall_example.png", dpi=150, bbox_inches="tight")
    plt.close()
    print(f"\nSaved plots -> {FIG_DIR / 'shap_summary_val.png'} and shap_waterfall_example.png")


if __name__ == "__main__":
    main()