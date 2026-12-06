"""Turn (candidate profile, job profile) into a fixed-order numeric feature vector.

Inputs are the extracted profiles (dicts). They contain no names, contact details, gender or age.
Missing information stays NaN; XGBoost handles NaN natively.
"""
import math

from rapidfuzz import fuzz

from hyrion.features.feature_schema import FEATURE_NAMES
from hyrion.features.skill_families import family_match, is_soft_skill

NAN = float("nan")
DEGREE_RANK = {"none": 0, "high_school": 1, "diploma": 2, "bachelor": 3, "master": 4, "phd": 5}
RAW_MATCH = 90         # spelling similarity needed to match an unrecognised ("raw") skill
TITLE_RELEVANT = 60    # title similarity above which a past role counts as relevant
FIELD_MATCH = 80       # similarity needed for a field-of-study match
CERT_MATCH = 85        # similarity needed for a certification match
DATASET_REFERENCE = (2024, 6)  # 'present' in dataset resumes = mid-2024 (dataset publication)


# ---------- experience ----------
def _to_months(value, reference):
    """'2019-03' -> months since year 0; 'present' -> reference date; None stays None."""
    if not value:
        return None
    if value == "present":
        return reference[0] * 12 + reference[1]
    parts = value.split("-")
    month = int(parts[1]) if len(parts) > 1 else 6  # year only: assume mid-year
    return int(parts[0]) * 12 + month


def experience_years(roles: list, reference=DATASET_REFERENCE) -> float:
    """Total years across roles, merging overlaps so parallel jobs are not counted twice."""
    intervals = []
    for role in roles:
        start, end = _to_months(role.get("start"), reference), _to_months(role.get("end"), reference)
        if start is not None and end is not None and end >= start:
            intervals.append((start, end))
    if not intervals:
        return NAN
    intervals.sort()
    total, (current_start, current_end) = 0, intervals[0]
    for start, end in intervals[1:]:
        if start <= current_end:
            current_end = max(current_end, end)
        else:
            total += current_end - current_start
            current_start, current_end = start, end
    total += current_end - current_start
    return round(total / 12, 2)


# ---------- skills ----------
def _normalize_names(names: list, normalizer) -> dict:
    """canonical_id -> canonical_name for a list of raw skill names (soft-skill phrases are skipped:
    CVs rarely list them, so they would only inflate 'missing skills')."""
    result = {}
    for name in names:
        if is_soft_skill(name):
            continue
        for item in normalizer.normalize(name):
            result.setdefault(item["canonical_id"], item["canonical_name"])
    return result


def _is_matched(skill_id: str, skill_name: str, candidate: dict) -> bool:
    if skill_id in candidate:
        return True
    if skill_id.startswith("raw:") and len(skill_name) >= 4:
        if any(len(name) >= 4 and fuzz.token_set_ratio(skill_name, name) >= RAW_MATCH
               for name in candidate.values()):
            return True
    # a general requirement (e.g. "SQL", "version control") is met by a specific family member
    return family_match(skill_name, candidate.values())


def _coverage(job_part: dict, candidate: dict) -> tuple:
    """(share matched, matched names, missing names); share is NaN if the job lists none."""
    if not job_part:
        return NAN, [], []
    matched, missing = [], []
    for skill_id, name in job_part.items():
        (matched if _is_matched(skill_id, name, candidate) else missing).append(name)
    return len(matched) / len(job_part), matched, missing


def _best_similarity(text: str, options: list) -> float:
    if not text or not options:
        return NAN
    return max(fuzz.token_set_ratio(text.lower(), option.lower()) for option in options if option) / 100


# ---------- main ----------
def build_features(candidate: dict, job: dict, normalizer, reference=DATASET_REFERENCE) -> tuple:
    """Returns (features dict in FEATURE_NAMES order, details dict for explanations and skill gaps)."""
    cand_skills = _normalize_names(
        [s["name"] for s in candidate["skills"]]
        + [skill for role in candidate["experience"] for skill in role["skills_used"]]
        + [tech for project in candidate["projects"] for tech in project["technologies"]],
        normalizer,
    )
    project_skills = _normalize_names(
        [tech for project in candidate["projects"] for tech in project["technologies"]], normalizer)
    required = _normalize_names([s["name"] for s in job["required_skills"]], normalizer)
    preferred = _normalize_names([s["name"] for s in job["preferred_skills"]], normalizer)
    job_all = {**required, **preferred}

    req_cov, matched_req, missing_req = _coverage(required, cand_skills)
    pref_cov, matched_pref, _ = _coverage(preferred, cand_skills)
    union = set(job_all) | set(cand_skills)
    jaccard = len(set(job_all) & set(cand_skills)) / len(union) if union else NAN
    project_cov = _coverage(required, project_skills)[0] if candidate["projects"] else NAN

    # experience
    total_years = experience_years(candidate["experience"], reference)
    relevant_roles = []
    for role in candidate["experience"]:
        title_ok = (_best_similarity(job.get("job_title") or "", [role["title"]]) or 0) * 100 >= TITLE_RELEVANT
        role_skills = _normalize_names(role["skills_used"], normalizer)
        if title_ok or set(role_skills) & set(job_all):
            relevant_roles.append(role)
    relevant_years = experience_years(relevant_roles, reference) if relevant_roles else 0.0
    required_years = job.get("min_years_experience")
    if required_years is None or math.isnan(total_years):
        exp_gap, meets_exp = NAN, NAN
    else:
        exp_gap = max(0.0, required_years - total_years)
        meets_exp = float(total_years >= required_years)

    # education
    levels = [DEGREE_RANK[e["degree_level"]] for e in candidate["education"] if e["degree_level"] in DEGREE_RANK]
    cand_level = max(levels) if levels else NAN
    req_level = DEGREE_RANK.get(job.get("required_degree_level"), NAN)
    if math.isnan(cand_level) or math.isnan(req_level):
        degree_gap, meets_degree = NAN, NAN
    else:
        degree_gap, meets_degree = max(0, req_level - cand_level), float(cand_level >= req_level)
    fields = [e["field_of_study"] for e in candidate["education"] if e.get("field_of_study")]
    if not job.get("preferred_fields_of_study"):
        field_match = NAN
    else:
        field_match = float(any(fuzz.token_set_ratio(f.lower(), p.lower()) >= FIELD_MATCH
                                for f in fields for p in job["preferred_fields_of_study"]))

    # other
    cert_names = [c["name"] for c in candidate["certifications"]]
    if not job.get("required_certifications"):
        cert_count = NAN
    else:
        cert_count = float(sum(any(fuzz.token_set_ratio(req.lower(), c.lower()) >= CERT_MATCH for c in cert_names)
                               for req in job["required_certifications"]))
    titles = [role["title"] for role in candidate["experience"]] + ([candidate["headline"]] if candidate.get("headline") else [])
    title_sim = _best_similarity(job.get("job_title") or "", titles)

    values = {
        "req_skill_coverage": req_cov,
        "pref_skill_coverage": pref_cov,
        "n_required_skills": float(len(required)),
        "n_missing_required": float(len(missing_req)),
        "skill_overlap_jaccard": jaccard,
        "n_candidate_skills": float(len(cand_skills)),
        "total_years_exp": total_years,
        "relevant_years_exp": relevant_years,
        "required_years": NAN if required_years is None else float(required_years),
        "exp_gap_years": exp_gap,
        "meets_exp_requirement": meets_exp,
        "candidate_degree_level": float(cand_level),
        "required_degree_level": float(req_level),
        "degree_gap": float(degree_gap),
        "meets_degree_requirement": meets_degree,
        "field_match": field_match,
        "cert_match_count": cert_count,
        "project_skill_coverage": project_cov,
        "title_similarity": title_sim,
    }
    features = {name: values[name] for name in FEATURE_NAMES}  # enforce schema order
    details = {"matched_required": matched_req, "missing_required": missing_req, "matched_preferred": matched_pref}
    return features, details