"""The Hyrion AI pipeline: prepare a job once, then score any number of resumes against it."""
import hashlib
import json
import math
import time
from datetime import date
from pathlib import Path

import pandas as pd
from xgboost import XGBClassifier

from hyrion.explain.narrative import DEGREE_NAMES, describe_feature
from hyrion.explain.shap_explainer import HyrionExplainer
from hyrion.extraction.evidence import check_evidence
from hyrion.extraction.llm_client import LLMClient
from hyrion.extraction.prompts import JOB_PROMPT, PROMPT_VERSION, RESUME_PROMPT
from hyrion.extraction.rag.kb_builder import KB_OUT
from hyrion.extraction.rag.normalizer import SkillNormalizer
from hyrion.extraction.schemas import CandidateProfile, JobProfile
from hyrion.features.build_features import build_features
from hyrion.features.feature_schema import FEATURE_NAMES, FEATURE_VERSION
from hyrion.ingestion.pii import redact_contacts
from hyrion.ingestion.readers import InvalidDocument, clean_text, read_document

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = PROJECT_ROOT / "models"
CACHE_DIR = PROJECT_ROOT / "data" / "interim" / "api_cache"
MIN_JOB_CHARS = 100
JOB_ONLY_FEATURES = {"n_required_skills", "required_years", "required_degree_level"}
DISCLAIMER = ("Decision support only. The score estimates job-relevant fit from the documents; "
              "it is not a hiring decision. A recruiter should review every candidate.")


def _clean(value):
    """NaN -> None so the result can be sent as JSON."""
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, float):
        return round(value, 4)
    return value


def job_summary(job_profile: dict) -> dict:
    return {
        "job_title": job_profile.get("job_title"),
        "required_skills": [s["name"] for s in job_profile.get("required_skills", [])],
        "preferred_skills": [s["name"] for s in job_profile.get("preferred_skills", [])],
        "min_years_experience": job_profile.get("min_years_experience"),
        "required_degree_level": job_profile.get("required_degree_level"),
    }


class HyrionPipeline:
    def __init__(self, llm: LLMClient = None):
        meta_path = MODEL_DIR / "model_meta.json"
        if not meta_path.exists():
            raise RuntimeError("No trained model found. Run scripts/09_train.py first.")
        self.meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if self.meta["feature_names"] != FEATURE_NAMES:
            raise RuntimeError("The saved model uses a different feature list. Retrain it with scripts/09_train.py.")
        self.model = XGBClassifier()
        self.model.load_model(MODEL_DIR / "xgb_model.json")
        self.explainer = HyrionExplainer(self.model)
        self.normalizer = SkillNormalizer(pd.read_parquet(KB_OUT))
        self.llm = llm or LLMClient(provider="groq")

    def info(self) -> dict:
        return {"model_loaded": True, "feature_version": FEATURE_VERSION, "prompt_version": PROMPT_VERSION,
                "llm_model": self.llm.model, "model_trained_rows": self.meta["train_rows"],
                "dry_run_model": self.meta["train_rows"] < 2000}

    def _extract(self, kind: str, text: str, schema, prompt: str) -> tuple:
        """LLM extraction with a disk cache: the same text is never sent to the LLM twice."""
        key = hashlib.sha256(f"{PROMPT_VERSION}|{text}".encode("utf-8")).hexdigest()[:20]
        path = CACHE_DIR / kind / f"{key}.json"
        if path.exists():
            return schema.model_validate(json.loads(path.read_text(encoding="utf-8"))), True
        profile, _ = self.llm.extract(prompt, text, schema)
        profile, _ = check_evidence(profile, text)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(profile.model_dump(), ensure_ascii=False), encoding="utf-8")
        return profile, False

    def _reasons(self, shap_row: pd.Series, features: dict, k: int = 4) -> dict:
        items = []
        for name, effect in shap_row.items():
            if abs(effect) < 0.01:
                continue
            items.append({"feature": name, "text": describe_feature(name, features[name]),
                          "effect": round(float(effect), 3),
                          "about": "job" if name in JOB_ONLY_FEATURES else "candidate"})
        positive = sorted([i for i in items if i["effect"] > 0], key=lambda i: -i["effect"])[:k]
        negative = sorted([i for i in items if i["effect"] < 0], key=lambda i: i["effect"])[:k]
        return {"positive": positive, "negative": negative}

    def prepare_job(self, job_description: str) -> dict:
        """Extract the job's requirements once. Returns the job profile as a dict."""
        job_text = clean_text(job_description or "")
        if len(job_text) < MIN_JOB_CHARS:
            raise InvalidDocument("Please paste the full job description (at least 100 characters).")
        job, _ = self._extract("job", job_text, JobProfile, JOB_PROMPT)
        return job.model_dump()

    def score_candidate(self, resume_filename: str, resume_bytes: bytes, job_profile: dict) -> dict:
        """Read, extract and score one resume against a prepared job."""
        start = time.time()
        resume_text = read_document(resume_filename, resume_bytes)
        resume_text, removed = redact_contacts(resume_text)
        resume_hash = hashlib.sha256(resume_text.encode("utf-8")).hexdigest()[:32]  # fingerprint for duplicates
        candidate, resume_cached = self._extract("resume", resume_text, CandidateProfile, RESUME_PROMPT)

        today = date.today()
        features, details = build_features(candidate.model_dump(), job_profile, self.normalizer,
                                           reference=(today.year, today.month))
        X = pd.DataFrame([features])[FEATURE_NAMES]
        score = float(self.model.predict_proba(X)[0, 1])
        shap_df, base = self.explainer.explain(X)
        threshold = float(self.meta["threshold"])
        degree = features["candidate_degree_level"]

        return {
            "score": round(score, 4),
            "threshold": threshold,
            "recommendation": "Shortlist for review" if score >= threshold else "Below the shortlist threshold",
            "reasons": self._reasons(shap_df.iloc[0], features),
            "skills": details,
            "candidate_summary": {
                "headline": candidate.headline,
                "skills": [s.name for s in candidate.skills][:40],
                "total_years_experience": _clean(features["total_years_exp"]),
                "highest_degree": None if math.isnan(degree) else DEGREE_NAMES.get(int(degree)),
            },
            "job_summary": job_summary(job_profile),
            "features": {name: _clean(value) for name, value in features.items()},
            "meta": {**self.info(), "shap_base_value": round(base, 4), "contacts_removed": removed,
                     "llm_cache_hit": resume_cached, "resume_hash": resume_hash,
                     "seconds": round(time.time() - start, 1)},
            "disclaimer": DISCLAIMER,
        }

    def analyze(self, resume_filename: str, resume_bytes: bytes, job_description: str) -> dict:
        """One resume + one job description, in one call."""
        return self.score_candidate(resume_filename, resume_bytes, self.prepare_job(job_description))