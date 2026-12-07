"""Label agreement helpers: label cleaning, percent agreement, Cohen's kappa, confusion tables."""
import warnings

import pandas as pd
from sklearn.metrics import cohen_kappa_score

LABELS = ["No Fit", "Potential Fit", "Good Fit"]   # ordinal: No < Potential < Good
ORDER = {label: i for i, label in enumerate(LABELS)}


def normalize_label(value):
    """Map an annotator's text to one of LABELS; None if empty or unclear."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip().lower()
    if not text:
        return None
    if "good" in text or text in {"g", "yes", "fit", "2"}:
        return "Good Fit"
    if "potential" in text or "partial" in text or "maybe" in text or text in {"p", "1"}:
        return "Potential Fit"
    if text.startswith("no") or text in {"n", "0", "not fit", "none"}:
        return "No Fit"
    return None


def _kappa(x, y, **kwargs):
    """Cohen's kappa, or None when it is undefined (e.g. too few pairs or only one label used)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        value = cohen_kappa_score(x, y, **kwargs)
    return None if pd.isna(value) else round(float(value), 3)


def agreement(a, b) -> dict:
    """Agreement between two equal-length lists of LABELS values."""
    pairs = [(x, y) for x, y in zip(a, b) if x in ORDER and y in ORDER]
    if not pairs:
        return {"n": 0}
    x, y = zip(*pairs)
    confusion = pd.crosstab(pd.Series(x, name="first"), pd.Series(y, name="second"))
    confusion = confusion.reindex(index=LABELS, columns=LABELS, fill_value=0)
    return {
        "n": len(pairs),
        "percent_agreement": round(sum(p == q for p, q in pairs) / len(pairs), 3),
        "cohen_kappa": _kappa(x, y, labels=LABELS),
        "weighted_kappa": _kappa([ORDER[v] for v in x], [ORDER[v] for v in y], weights="quadratic"),
        "confusion": confusion,
    }


def interpret_kappa(k: float) -> str:
    """Landis & Koch (1977) bands, the usual way to describe kappa in a report."""
    if k < 0:
        return "worse than chance"
    for limit, word in [(0.20, "slight"), (0.40, "fair"), (0.60, "moderate"), (0.80, "substantial")]:
        if k <= limit:
            return word
    return "almost perfect"