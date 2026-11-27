"""SHAP explanations for the XGBoost suitability model (TreeSHAP, in log-odds).

Uses the shap library's TreeExplainer; XGBoost's built-in TreeSHAP is used to cross-check it
(and as a fallback if the shap library cannot read the model).
"""
import numpy as np
import pandas as pd
import xgboost as xgb

from hyrion.features.feature_schema import FEATURE_NAMES


class HyrionExplainer:
    def __init__(self, model):
        self.model = model
        self.backend = "shap"
        try:
            import shap
            self._explainer = shap.TreeExplainer(model)
        except Exception as error:  # some shap/xgboost version combinations clash
            print(f"shap.TreeExplainer unavailable ({error}); using XGBoost's built-in TreeSHAP.")
            self._explainer, self.backend = None, "xgboost"

    def explain(self, X: pd.DataFrame) -> tuple:
        """(DataFrame of SHAP values, one column per feature; base value)."""
        X = X[FEATURE_NAMES]
        if self._explainer is None:
            values, base = self.native_contributions(X)
        else:
            values = np.asarray(self._explainer.shap_values(X))
            if values.ndim == 3:  # some versions return one array per class
                values = values[-1]
            base = float(np.ravel(self._explainer.expected_value)[-1])
        return pd.DataFrame(values, columns=FEATURE_NAMES, index=X.index), base

    def native_contributions(self, X: pd.DataFrame) -> tuple:
        """XGBoost's own TreeSHAP: last column is the base value."""
        contributions = self.model.get_booster().predict(
            xgb.DMatrix(X[FEATURE_NAMES], missing=np.nan), pred_contribs=True)
        return contributions[:, :-1], float(contributions[0, -1])

    def margin(self, X: pd.DataFrame) -> np.ndarray:
        """The model's raw output in log-odds (before converting to a probability)."""
        return self.model.predict(X[FEATURE_NAMES], output_margin=True)


def validate_explanations(explainer: HyrionExplainer, X: pd.DataFrame, shap_df: pd.DataFrame, base: float) -> dict:
    """Checks that the explanations faithfully reflect the model."""
    margin = explainer.margin(X)
    additivity_error = float(np.max(np.abs(base + shap_df.sum(axis=1).to_numpy() - margin)))
    native, _ = explainer.native_contributions(X)
    agreement = float(np.max(np.abs(native - shap_df.to_numpy())))

    sign_checks = {}
    for name, expected in [("req_skill_coverage", 1), ("title_similarity", 1), ("exp_gap_years", -1)]:
        known = X[name].notna()
        if known.sum() > 5 and X.loc[known, name].nunique() > 1:
            corr = X.loc[known, name].corr(shap_df.loc[known, name], method="spearman")
            sign_checks[name] = {"spearman": round(float(corr), 3), "expected_sign": expected,
                                 "ok": bool(np.isnan(corr) or np.sign(corr) == expected)}
    return {
        "additivity_max_error": additivity_error,
        "additivity_ok": additivity_error < 1e-3,
        "shap_vs_xgboost_max_diff": agreement,
        "agreement_ok": agreement < 1e-3,
        "sign_checks": sign_checks,
    }