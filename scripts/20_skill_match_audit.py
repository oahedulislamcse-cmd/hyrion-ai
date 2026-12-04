"""Skill-matching audit (TRAIN split only, so validation stays a fair judge for model selection).

For pairs whose required-skill coverage is 0, checks whether the job's required skills have
near-misses among the candidate's skills (e.g. 'REST APIs' vs 'RESTful API').
Compares Good Fit vs No Fit, prints a few examples and saves the most common near-misses to
reports/skill_match_audit.csv. Prints skill names only, no personal data.

Run:  python scripts/20_skill_match_audit.py
"""
import importlib.util
import random
import sys
from collections import Counter
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
NEAR = 85          # similarity (0-100) counted as a possible missed match
EXAMPLES = 8
REPORT = ROOT / "reports" / "skill_match_audit.csv"

# reuse load_profile() from scripts/08_build_features.py (file name starts with a digit, so load it by path)
spec = importlib.util.spec_from_file_location("build_features_script", ROOT / "scripts" / "08_build_features.py")
bfs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bfs)


def get_profile(kind, doc_id):
    data = bfs.load_profile(kind, doc_id)
    if isinstance(data, dict) and "profile" in data:
        data = data["profile"]
    return data or {}


def names(items):
    out = []
    for item in items or []:
        name = item.get("name") or item.get("skill") if isinstance(item, dict) else item
        name = str(name or "").strip()
        if name:
            out.append(name)
    return out


def best_match(skill, candidates):
    if not candidates:
        return None, 0
    scores = [(c, fuzz.token_set_ratio(skill.lower(), c.lower())) for c in candidates]
    return max(scores, key=lambda pair: pair[1])


def main():
    df = pd.read_parquet(ROOT / "data" / "processed" / "features.parquet")
    df = df[(df["split"] == "train") & (df["req_skill_coverage"] == 0)]
    print(f"TRAIN pairs with 0% required-skill coverage: {len(df)}")
    print(df["label"].value_counts().to_string(), "\n")

    stats, near_misses, examples = {}, Counter(), []
    for row in df.itertuples():
        job, resume = get_profile("job", row.jd_id), get_profile("resume", row.resume_id)
        required, skills = names(job.get("required_skills")), names(resume.get("skills"))
        s = stats.setdefault(row.label, Counter())
        s["pairs"] += 1
        s["job_has_no_required_skills"] += not required
        s["candidate_has_no_skills"] += not skills
        found = []
        for req in required:
            match, score = best_match(req, skills)
            s["required_skills"] += 1
            if score >= NEAR:
                s["required_with_near_miss"] += 1
                found.append((req, match, score))
                near_misses[(req.lower(), match.lower(), score)] += 1
        s["pairs_with_near_miss"] += bool(found)
        if row.label == "Good Fit" and required and skills:
            examples.append((job.get("job_title"), required, skills, found))

    print("Per label (pairs with 0% coverage):")
    table = pd.DataFrame(stats).T
    table["near_miss_rate_per_skill"] = (table["required_with_near_miss"] / table["required_skills"]).round(3)
    table["pairs_with_near_miss_rate"] = (table["pairs_with_near_miss"] / table["pairs"]).round(3)
    print(table.to_string(), "\n")

    for title, required, skills, found in random.Random(42).sample(examples, min(EXAMPLES, len(examples))):
        print(f"=== Job: {title}")
        print(f"  Required : {required[:15]}")
        print(f"  Candidate: {skills[:25]}")
        print(f"  Near-misses: {[(r, m, s) for r, m, s in found] or 'none'}\n")

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    rows = [{"required_skill": r, "candidate_skill": c, "similarity": s, "pairs": n}
            for (r, c, s), n in near_misses.most_common(300)]
    pd.DataFrame(rows).to_csv(REPORT, index=False, encoding="utf-8")
    print(f"Saved the {len(rows)} most common near-misses -> {REPORT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()