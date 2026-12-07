"""Tests for the gold-set agreement helpers."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hyrion.evaluation.agreement import agreement, interpret_kappa, normalize_label  # noqa: E402


def test_normalize_label_variants():
    assert normalize_label("Good Fit") == "Good Fit"
    assert normalize_label(" good ") == "Good Fit"
    assert normalize_label("Potential fit") == "Potential Fit"
    assert normalize_label("No Fit") == "No Fit"
    assert normalize_label("") is None
    assert normalize_label(float("nan")) is None
    assert normalize_label("???") is None


def test_perfect_and_partial_agreement():
    same = ["Good Fit", "No Fit", "Potential Fit", "No Fit"]
    perfect = agreement(same, same)
    assert perfect["percent_agreement"] == 1.0 and perfect["cohen_kappa"] == 1.0

    other = ["Good Fit", "No Fit", "No Fit", "Good Fit"]
    partial = agreement(same, other)
    assert partial["n"] == 4 and partial["percent_agreement"] == 0.5
    assert partial["cohen_kappa"] < 1.0


def test_unlabelled_pairs_are_skipped():
    result = agreement(["Good Fit", None, "No Fit"], ["Good Fit", "No Fit", None])
    assert result["n"] == 1


def test_interpret_kappa_bands():
    assert interpret_kappa(0.1) == "slight"
    assert interpret_kappa(0.5) == "moderate"
    assert interpret_kappa(0.9) == "almost perfect"