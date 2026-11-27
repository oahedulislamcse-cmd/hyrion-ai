"""The fixed list and order of model features. Change FEATURE_VERSION whenever this list changes."""

FEATURE_VERSION = "1.0"

FEATURE_NAMES = [
    # skills
    "req_skill_coverage",        # share of required job skills the candidate has (0-1)
    "pref_skill_coverage",       # share of preferred job skills the candidate has (0-1)
    "n_required_skills",         # how many skills the job requires
    "n_missing_required",        # how many required skills the candidate lacks
    "skill_overlap_jaccard",     # overlap of all job skills and all candidate skills (0-1)
    "n_candidate_skills",        # how many distinct skills the candidate lists
    # experience
    "total_years_exp",           # total years of work, overlapping roles merged
    "relevant_years_exp",        # years in roles similar to the job (title or skills)
    "required_years",            # minimum years the job asks for
    "exp_gap_years",             # max(0, required - total)
    "meets_exp_requirement",     # 1 if total >= required, else 0
    # education
    "candidate_degree_level",    # 0 none, 1 high school, 2 diploma, 3 bachelor, 4 master, 5 phd
    "required_degree_level",     # same scale, for the job
    "degree_gap",                # max(0, required - candidate)
    "meets_degree_requirement",  # 1 if candidate >= required, else 0
    "field_match",               # 1 if a field of study matches the job's preferred fields
    # other
    "cert_match_count",          # required certifications the candidate holds
    "project_skill_coverage",    # share of required skills shown in the candidate's projects
    "title_similarity",          # best similarity between job title and candidate's role titles (0-1)
]