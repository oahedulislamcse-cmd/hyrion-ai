"""Hyrion AI backend API.

Run from the project folder:   uvicorn backend.app.main:app --reload
Then open http://127.0.0.1:8000/docs to test it in the browser.
"""
import json
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Literal, Optional
from urllib.parse import quote

from fastapi import Depends, FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select

from backend.app.auth import DUMMY_HASH, bearer, create_token, get_secret, hash_password, read_token, verify_password
from backend.app.config import cors_origins
from backend.app.db import DEFAULT_DB_URL, Candidate, Job, SelfCheck, User, make_session_factory, now
from backend.app.learning import learning_suggestions
from hyrion.extraction.llm_client import ExtractionFailed
from hyrion.ingestion.readers import InvalidDocument

DISCLAIMER = ("Decision support only. Scores estimate job-relevant fit from the documents; "
              "they are not hiring decisions. A recruiter should review every candidate.")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DAILY_CHECK_LIMIT = 20  # CV checks + applications per candidate per day (protects the free LLM quota)
FILE_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain; charset=utf-8",
}
CONSENT_TEXT = "I agree to share my CV file and profile with this recruiter."


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)
    role: Literal["recruiter", "candidate"]

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Please enter your name.")
        return value

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str) -> str:
        value = value.strip().lower()
        if not EMAIL_PATTERN.match(value):
            raise ValueError("Please enter a valid email address.")
        return value


class LoginIn(BaseModel):
    email: str
    password: str


class JobStatusIn(BaseModel):
    is_open: bool


def user_public(user: User) -> dict:
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role}


def _llm_error(error: Exception) -> HTTPException:
    if "per day" in str(error).lower():
        return HTTPException(status_code=429, detail="The daily LLM limit is reached. Please try again later.")
    return HTTPException(status_code=502, detail="The language model could not process this document. Please try again.")


def _snippet(text: str, length: int = 220) -> str:
    text = " ".join(text.split())
    return text if len(text) <= length else text[:length].rsplit(" ", 1)[0] + "…"


def create_app(pipeline=None, database_url: str = DEFAULT_DB_URL, secret_key: Optional[str] = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if app.state.secret is None:
            app.state.secret = get_secret()
        if app.state.pipeline is None:  # load the model once, at startup
            from backend.app.pipeline import HyrionPipeline
            app.state.pipeline = HyrionPipeline()
        yield

    app = FastAPI(title="Hyrion AI API", version="0.6.0", lifespan=lifespan,
                  description="Resume-job suitability scoring with LLM + RAG extraction, XGBoost and SHAP.")
    app.state.pipeline = pipeline
    app.state.secret = secret_key
    app.state.sessions = make_session_factory(database_url)
    app.add_middleware(CORSMiddleware, allow_origins=cors_origins(),  # HYRION_CORS_ORIGINS, default: React dev server
                       allow_methods=["*"], allow_headers=["*"])

    # ---------- who is calling ----------
    def current_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer)) -> dict:
        if credentials is None:
            raise HTTPException(status_code=401, detail="Please sign in.", headers={"WWW-Authenticate": "Bearer"})
        user_id = read_token(credentials.credentials, app.state.secret)
        with app.state.sessions() as session:
            user = session.get(User, user_id)
            if user is None:
                raise HTTPException(status_code=401, detail="This account no longer exists. Please sign in again.")
            return user_public(user)

    def recruiter_only(user: dict = Depends(current_user)) -> dict:
        if user["role"] != "recruiter":
            raise HTTPException(status_code=403, detail="This page is for recruiters only.")
        return user

    def candidate_only(user: dict = Depends(current_user)) -> dict:
        if user["role"] != "candidate":
            raise HTTPException(status_code=403, detail="This page is for candidates only.")
        return user

    def owned_job(session, job_id: int, user: dict) -> Job:
        """A job that exists AND belongs to this recruiter; anything else looks like 'not found'."""
        job = session.get(Job, job_id)
        if job is None or job.owner_id != user["id"]:
            raise HTTPException(status_code=404, detail=f"Job {job_id} not found.")
        return job

    def owned_candidate(session, candidate_id: int, user: dict) -> Candidate:
        candidate = session.get(Candidate, candidate_id)
        if candidate is None or candidate.job.owner_id != user["id"]:
            raise HTTPException(status_code=404, detail=f"Candidate {candidate_id} not found.")
        return candidate

    def owned_check(session, check_id: int, user: dict) -> SelfCheck:
        check = session.get(SelfCheck, check_id)
        if check is None or check.user_id != user["id"]:
            raise HTTPException(status_code=404, detail=f"Check {check_id} not found.")
        return check

    def open_job(session, job_id: int) -> Job:
        """A job candidates may see: it exists and the recruiter has not closed it."""
        job = session.get(Job, job_id)
        if job is None or not job.is_open:
            raise HTTPException(status_code=404, detail="This job is not open for applications.")
        return job

    def my_application(session, job_id: int, user: dict) -> Optional[Candidate]:
        return session.scalar(select(Candidate).where(Candidate.job_id == job_id,
                                                      Candidate.applicant_id == user["id"]))

    def enforce_daily_limit(user: dict) -> None:
        today = now()[:10]  # "YYYY-MM-DD" (UTC)
        with app.state.sessions() as session:
            checks = session.scalar(select(func.count(SelfCheck.id)).where(
                SelfCheck.user_id == user["id"], SelfCheck.created_at >= today))
            applications = session.scalar(select(func.count(Candidate.id)).where(
                Candidate.applicant_id == user["id"], Candidate.created_at >= today))
        if checks + applications >= DAILY_CHECK_LIMIT:
            raise HTTPException(status_code=429, detail=f"You have reached today's limit of {DAILY_CHECK_LIMIT} "
                                                        "CV checks. Please try again tomorrow.")

    def run_pipeline(step, *args) -> dict:
        try:
            return step(*args)
        except InvalidDocument as error:
            raise HTTPException(status_code=400, detail=str(error))
        except ExtractionFailed as error:
            raise _llm_error(error)

    # ---------- public ----------
    @app.get("/health")
    def health():
        return {"status": "ok", **app.state.pipeline.info()}

    # ---------- accounts ----------
    @app.post("/auth/register")
    def register(data: RegisterIn):
        with app.state.sessions() as session:
            if session.scalar(select(User.id).where(User.email == data.email)) is not None:
                raise HTTPException(status_code=409, detail="An account with this email already exists.")
            user = User(name=data.name, email=data.email, password_hash=hash_password(data.password),
                        role=data.role, created_at=now())
            session.add(user)
            session.commit()
            return {"token": create_token(user.id, user.role, app.state.secret), "user": user_public(user)}

    @app.post("/auth/login")
    def login(data: LoginIn):
        email = data.email.strip().lower()
        with app.state.sessions() as session:
            user = session.scalar(select(User).where(User.email == email))
            if user is None:
                verify_password(data.password, DUMMY_HASH)  # same timing whether or not the email exists
                raise HTTPException(status_code=401, detail="Incorrect email or password.")
            if not verify_password(data.password, user.password_hash):
                raise HTTPException(status_code=401, detail="Incorrect email or password.")
            return {"token": create_token(user.id, user.role, app.state.secret), "user": user_public(user)}

    @app.get("/auth/me")
    def me(user: dict = Depends(current_user)):
        return user

    # ---------- analysis (any signed-in user) ----------
    @app.post("/analyze")
    def analyze(resume: UploadFile = File(..., description="Resume file: PDF, DOCX or TXT"),
                job_description: str = Form(..., description="The full job description text"),
                user: dict = Depends(current_user)):
        return run_pipeline(app.state.pipeline.analyze, resume.filename or "", resume.file.read(), job_description)

    # ---------- candidates: private CV self-checks ----------
    def save_check(user: dict, job_title: str, filename: str, result: dict, job_id: Optional[int] = None) -> dict:
        with app.state.sessions() as session:
            check = SelfCheck(user_id=user["id"], job_id=job_id, job_title=(job_title.strip() or "Untitled job")[:200],
                              filename=filename, score=result.get("score"),
                              result_json=json.dumps(result), created_at=now())
            session.add(check)
            session.commit()
            return {"id": check.id, "score": check.score, "recommendation": result.get("recommendation")}

    @app.post("/me/checks")
    def create_check(resume: UploadFile = File(..., description="Your CV: PDF, DOCX or TXT"),
                     job_description: str = Form(..., description="The full job description text"),
                     job_title: str = Form("", description="Optional job title, for your own list"),
                     user: dict = Depends(candidate_only)):
        enforce_daily_limit(user)
        result = run_pipeline(app.state.pipeline.analyze, resume.filename or "", resume.file.read(), job_description)
        return save_check(user, job_title, resume.filename or "resume", result)

    @app.get("/me/checks")
    def list_checks(user: dict = Depends(candidate_only)):
        with app.state.sessions() as session:
            checks = session.scalars(select(SelfCheck).where(SelfCheck.user_id == user["id"])
                                     .order_by(SelfCheck.id.desc())).all()
            return [{"id": c.id, "job_id": c.job_id, "job_title": c.job_title, "filename": c.filename,
                     "score": c.score, "recommendation": json.loads(c.result_json).get("recommendation"),
                     "created_at": c.created_at} for c in checks]

    @app.get("/me/checks/{check_id}")
    def get_check(check_id: int, user: dict = Depends(candidate_only)):
        with app.state.sessions() as session:
            check = owned_check(session, check_id, user)
            result = json.loads(check.result_json)
            return {"id": check.id, "job_id": check.job_id, "job_title": check.job_title,
                    "filename": check.filename, "created_at": check.created_at, **result,
                    "learning": learning_suggestions(result.get("skills") or {}),
                    "disclaimer": "A guide to help you improve, not a hiring decision."}

    @app.delete("/me/checks/{check_id}")
    def delete_check(check_id: int, user: dict = Depends(candidate_only)):
        with app.state.sessions() as session:
            check = owned_check(session, check_id, user)
            session.delete(check)
            session.commit()
            return {"deleted": check_id}

    # ---------- candidates: browse open jobs, check, apply ----------
    @app.get("/open-jobs")
    def list_open_jobs(user: dict = Depends(candidate_only)):
        with app.state.sessions() as session:
            jobs = session.scalars(select(Job).where(Job.is_open.is_(True)).order_by(Job.id.desc())).all()
            applied = set(session.scalars(select(Candidate.job_id).where(Candidate.applicant_id == user["id"])))
            return [{"id": j.id, "title": j.title, "recruiter": j.owner.name if j.owner else "Recruiter",
                     "created_at": j.created_at, "summary": _snippet(j.description),
                     "applied": j.id in applied} for j in jobs]

    @app.get("/open-jobs/{job_id}")
    def get_open_job(job_id: int, user: dict = Depends(candidate_only)):
        with app.state.sessions() as session:
            job = session.get(Job, job_id)
            application = my_application(session, job_id, user) if job else None
            if job is None or (not job.is_open and application is None):  # applicants can still see a closed job
                raise HTTPException(status_code=404, detail="This job is not open for applications.")
            return {"id": job.id, "title": job.title, "recruiter": job.owner.name if job.owner else "Recruiter",
                    "created_at": job.created_at, "is_open": job.is_open, "description": job.description,
                    "job_profile": json.loads(job.profile_json), "consent_text": CONSENT_TEXT,
                    "application": None if application is None else {
                        "id": application.id, "score": application.score, "created_at": application.created_at}}

    @app.post("/open-jobs/{job_id}/check")
    def check_open_job(job_id: int, resume: UploadFile = File(..., description="Your CV: PDF, DOCX or TXT"),
                       user: dict = Depends(candidate_only)):
        """Private: the score is saved only in the candidate's own checks. The recruiter sees nothing."""
        with app.state.sessions() as session:
            job = open_job(session, job_id)
            title, profile = job.title, json.loads(job.profile_json)
        enforce_daily_limit(user)
        result = run_pipeline(app.state.pipeline.score_candidate, resume.filename or "resume", resume.file.read(),
                              profile)
        return save_check(user, title, resume.filename or "resume", result, job_id=job_id)

    @app.post("/open-jobs/{job_id}/apply")
    def apply_to_job(job_id: int, resume: UploadFile = File(..., description="Your CV: PDF, DOCX or TXT"),
                     consent: bool = Form(False, description=CONSENT_TEXT),
                     user: dict = Depends(candidate_only)):
        if not consent:
            raise HTTPException(status_code=400, detail="Please tick the box to agree to share your CV "
                                                        "with this recruiter.")
        with app.state.sessions() as session:
            job = open_job(session, job_id)
            profile = json.loads(job.profile_json)
            if my_application(session, job_id, user) is not None:
                raise HTTPException(status_code=409, detail="You have already applied to this job.")
        enforce_daily_limit(user)
        filename = resume.filename or "resume"
        data = resume.file.read()
        result = run_pipeline(app.state.pipeline.score_candidate, filename, data, profile)  # rejects bad files
        file_type = FILE_TYPES.get(Path(filename).suffix.lower(), "application/octet-stream")
        with app.state.sessions() as session:
            candidate = Candidate(job_id=job_id, filename=filename[:255],
                                  content_hash=result.get("meta", {}).get("resume_hash"),
                                  score=result.get("score"), result_json=json.dumps(result), source="applied",
                                  applicant_id=user["id"], file_type=file_type, file_data=data, created_at=now())
            session.add(candidate)
            session.commit()
            return {"application_id": candidate.id, "job_id": job_id, "score": candidate.score,
                    "message": "Application sent. The recruiter reviews every applicant; the score is not a decision."}

    @app.get("/me/applications")
    def list_applications(user: dict = Depends(candidate_only)):
        with app.state.sessions() as session:
            rows = session.scalars(select(Candidate).where(Candidate.applicant_id == user["id"])
                                   .order_by(Candidate.id.desc())).all()
            return [{"id": c.id, "job_id": c.job_id, "job_title": c.job.title, "job_open": c.job.is_open,
                     "filename": c.filename, "score": c.score, "created_at": c.created_at} for c in rows]

    # ---------- recruiters ----------
    @app.post("/jobs")
    def create_job(title: str = Form(..., description="Job title shown to recruiters"),
                   description: str = Form(..., description="The full job description text"),
                   user: dict = Depends(recruiter_only)):
        profile = run_pipeline(app.state.pipeline.prepare_job, description)
        with app.state.sessions() as session:
            job = Job(owner_id=user["id"], title=title.strip()[:200], description=description,
                      profile_json=json.dumps(profile), is_open=True, created_at=now())
            session.add(job)
            session.commit()
            return {"id": job.id, "title": job.title, "created_at": job.created_at, "is_open": job.is_open,
                    "job_profile": profile}

    @app.get("/jobs")
    def list_jobs(user: dict = Depends(recruiter_only)):
        with app.state.sessions() as session:
            jobs = session.scalars(select(Job).where(Job.owner_id == user["id"]).order_by(Job.id.desc())).all()
            return [{"id": j.id, "title": j.title, "created_at": j.created_at, "is_open": j.is_open,
                     "candidate_count": len(j.candidates),
                     "applicant_count": sum(c.source == "applied" for c in j.candidates)} for j in jobs]

    @app.get("/jobs/{job_id}")
    def get_job_details(job_id: int, user: dict = Depends(recruiter_only)):
        with app.state.sessions() as session:
            job = owned_job(session, job_id, user)
            return {"id": job.id, "title": job.title, "created_at": job.created_at, "is_open": job.is_open,
                    "description": job.description, "job_profile": json.loads(job.profile_json),
                    "candidate_count": len(job.candidates),
                    "applicant_count": sum(c.source == "applied" for c in job.candidates)}

    @app.patch("/jobs/{job_id}/status")
    def set_job_status(job_id: int, data: JobStatusIn, user: dict = Depends(recruiter_only)):
        with app.state.sessions() as session:
            job = owned_job(session, job_id, user)
            job.is_open = data.is_open
            session.commit()
            return {"id": job.id, "is_open": job.is_open}

    @app.post("/jobs/{job_id}/candidates")
    def add_candidates(job_id: int, files: List[UploadFile] = File(..., description="One or more resumes"),
                       user: dict = Depends(recruiter_only)):
        with app.state.sessions() as session:
            profile = json.loads(owned_job(session, job_id, user).profile_json)
            results = []
            for upload in files:
                name = upload.filename or "unnamed"
                try:
                    result = app.state.pipeline.score_candidate(name, upload.file.read(), profile)
                except InvalidDocument as error:
                    results.append({"filename": name, "ok": False, "error": str(error)})
                    continue
                except ExtractionFailed as error:
                    results.append({"filename": name, "ok": False, "error": _llm_error(error).detail})
                    continue

                resume_hash = result.get("meta", {}).get("resume_hash")
                existing = None
                if resume_hash:
                    existing = session.scalar(select(Candidate.id).where(
                        Candidate.job_id == job_id, Candidate.content_hash == resume_hash))
                if existing is not None:
                    results.append({"filename": name, "ok": False, "duplicate_of": existing,
                                    "error": f"This resume is already uploaded for this job (candidate {existing})."})
                    continue

                candidate = Candidate(job_id=job_id, filename=name, content_hash=resume_hash, score=result["score"],
                                      result_json=json.dumps(result), source="upload", created_at=now())
                session.add(candidate)
                session.commit()
                results.append({"filename": name, "ok": True, "candidate_id": candidate.id, "score": result["score"]})
            return {"job_id": job_id, "processed": len(files),
                    "succeeded": sum(r["ok"] for r in results),
                    "duplicates_skipped": sum("duplicate_of" in r for r in results),
                    "results": results}

    @app.get("/jobs/{job_id}/ranking")
    def ranking(job_id: int, user: dict = Depends(recruiter_only)):
        with app.state.sessions() as session:
            job = owned_job(session, job_id, user)
            rows = []
            for candidate in job.candidates:
                result = json.loads(candidate.result_json)
                positive, negative = result["reasons"]["positive"], result["reasons"]["negative"]
                rows.append({
                    "candidate_id": candidate.id,
                    "filename": candidate.filename,
                    "source": candidate.source or "upload",
                    "applicant_name": candidate.applicant.name if candidate.applicant else None,
                    "score": candidate.score,
                    "recommendation": result["recommendation"],
                    "required_skill_coverage": result["features"].get("req_skill_coverage"),
                    "missing_required_count": len(result["skills"]["missing_required"]),
                    "top_strength": positive[0]["text"] if positive else None,
                    "top_concern": negative[0]["text"] if negative else None,
                })
            rows.sort(key=lambda r: (-(r["score"] or 0), -(r["required_skill_coverage"] or 0)))
            for rank, row in enumerate(rows, start=1):
                row["rank"] = rank
            return {"job": {"id": job.id, "title": job.title, "is_open": job.is_open}, "candidates": rows,
                    "disclaimer": DISCLAIMER}

    @app.get("/candidates/{candidate_id}")
    def get_candidate(candidate_id: int, user: dict = Depends(recruiter_only)):
        with app.state.sessions() as session:
            candidate = owned_candidate(session, candidate_id, user)
            applicant = candidate.applicant
            return {"id": candidate.id, "job_id": candidate.job_id, "filename": candidate.filename,
                    "created_at": candidate.created_at, "source": candidate.source or "upload",
                    "applicant": {"name": applicant.name, "email": applicant.email} if applicant else None,
                    "has_file": candidate.file_type is not None,
                    **json.loads(candidate.result_json)}

    @app.get("/candidates/{candidate_id}/file")
    def download_candidate_file(candidate_id: int, user: dict = Depends(recruiter_only)):
        """Only the recruiter who owns the job, and only for candidates who applied with consent."""
        with app.state.sessions() as session:
            candidate = owned_candidate(session, candidate_id, user)
            if candidate.file_type is None:
                raise HTTPException(status_code=404, detail="No CV file is stored for this candidate. "
                                                            "Files are kept only for candidates who applied.")
            data, file_type, filename = candidate.file_data, candidate.file_type, candidate.filename
        return Response(content=data, media_type=file_type,
                        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"})

    @app.delete("/candidates/{candidate_id}")
    def delete_candidate(candidate_id: int, user: dict = Depends(recruiter_only)):
        with app.state.sessions() as session:
            candidate = owned_candidate(session, candidate_id, user)
            session.delete(candidate)  # also deletes a stored CV file
            session.commit()
            return {"deleted": candidate_id}

    return app


app = create_app()
