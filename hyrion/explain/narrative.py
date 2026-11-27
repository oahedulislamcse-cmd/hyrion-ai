"""Turn SHAP values into short, plain-English reasons a recruiter can read."""
import math

DEGREE_NAMES = {0: "no degree", 1: "high school", 2: "diploma", 3: "bachelor's", 4: "master's", 5: "PhD"}


def _missing(value) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value))


def describe_feature(name: str, value) -> str:
    """One readable phrase for a feature value."""
    if _missing(value):
        return f"{name.replace('_', ' ')}: not stated"
    texts = {
        "req_skill_coverage": f"covers {value:.0%} of the required skills",
        "pref_skill_coverage": f"covers {value:.0%} of the preferred skills",
        "n_required_skills": f"the job lists {value:.0f} required skills",
        "n_missing_required": f"{value:.0f} required skills missing",
        "skill_overlap_jaccard": f"overall skill overlap {value:.2f}",
        "n_candidate_skills": f"lists {value:.0f} skills",
        "total_years_exp": f"{value:.1f} years of total experience",
        "relevant_years_exp": f"{value:.1f} years of relevant experience",
        "required_years": f"the job asks for {value:.0f}+ years",
        "exp_gap_years": ("meets the experience requirement" if value == 0
                          else f"{value:.1f} years short of the experience requirement"),
        "meets_exp_requirement": ("meets the experience requirement" if value == 1
                                  else "does not meet the experience requirement"),
        "candidate_degree_level": f"highest degree: {DEGREE_NAMES.get(int(value), value)}",
        "required_degree_level": f"the job requires: {DEGREE_NAMES.get(int(value), value)}",
        "degree_gap": ("meets the degree requirement" if value == 0
                       else f"{value:.0f} level(s) below the degree requirement"),
        "meets_degree_requirement": ("meets the degree requirement" if value == 1
                                     else "does not meet the degree requirement"),
        "field_match": "field of study matches" if value == 1 else "field of study does not match",
        "cert_match_count": f"holds {value:.0f} required certification(s)",
        "project_skill_coverage": f"projects show {value:.0%} of the required skills",
        "title_similarity": f"past job titles {value:.0%} similar to this role",
    }
    return texts.get(name, f"{name}: {value}")


def top_reasons(shap_row, feature_row, k: int = 3, min_effect: float = 0.01) -> tuple:
    """Top-k positive and top-k negative reasons, strongest first."""
    ordered = shap_row.sort_values()
    positives = [(n, v) for n, v in ordered[::-1].items() if v > min_effect][:k]
    negatives = [(n, v) for n, v in ordered.items() if v < -min_effect][:k]
    fmt = lambda n, v: f"[{'+' if v > 0 else '-'}] {describe_feature(n, feature_row[n])} ({v:+.2f})"
    return [fmt(n, v) for n, v in positives], [fmt(n, v) for n, v in negatives]