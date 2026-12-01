"""Hyrion AI backend API.

Run from the project folder:   uvicorn backend.app.main:app --reload
Then open http://127.0.0.1:8000/docs to test it in the browser.
"""
import json
from contextlib import asynccontextmanager
from typing import List

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from backend.app.db import DEFAULT_DB_URL, Candidate, Job, make_session_factory, now
from hyrion.extraction.llm_client import ExtractionFailed
from hyrion.ingestion.readers import InvalidDocument

DISCLAIMER = ("Decision support only. Scores estimate job-relevant fit from the documents; "
              "they are not hiring decisions. A recruiter should review every candidate.")


def _llm_error(error: Exception) -> HTTPException:
    if "per day" in str(error).lower():
        return HTTPException(status_code=429, detail="The daily LLM limit is reached. Please try again later.")
    return HTTPException(status_code=502, detail="The language model could not process this document. Please try again.")


def create_app(pipeline=None, database_url: str = DEFAULT_DB_URL) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if app.state.pipeline is None:  # load the model once, at startup
            from backend.app.pipeline import HyrionPipeline
            app.state.pipeline = HyrionPipeline()
        yield

    app = FastAPI(title="Hyrion AI API", version="0.3.0", lifespan=lifespan,
                  description="Resume-job suitability scoring with LLM + RAG extraction, XGBoost and SHAP.")
    app.state.pipeline = pipeline
    app.state.sessions = make_session_factory(database_url)
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"],  # the React dev server, later
                       allow_methods=["*"], allow_headers=["*"])

    def get_job(session, job_id: int) -> Job:
        job = session.get(Job, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail=f"Job {job_id} not found.")
        return job

    @app.get("/health")
    def health():
        return {"status": "ok", **app.state.pipeline.info()}

    @app.post("/analyze")
    def analyze(resume: UploadFile = File(..., description="Resume file: PDF, DOCX or TXT"),
                job_description: str = Form(..., description="The full job description text")):
        try:
            return app.state.pipeline.analyze(resume.filename or "", resume.file.read(), job_description)
        except InvalidDocument as error:
            raise HTTPException(status_code=400, detail=str(error))
        except ExtractionFailed as error:
            raise _llm_error(error)

    @app.post("/jobs")
    def create_job(title: str = Form(..., description="Job title shown to recruiters"),
                   description: str = Form(..., description="The full job description text")):
        try:
            profile = app.state.pipeline.prepare_job(description)
        except InvalidDocument as error:
            raise HTTPException(status_code=400, detail=str(error))
        except ExtractionFailed as error:
            raise _llm_error(error)
        with app.state.sessions() as session:
            job = Job(title=title.strip()[:200], description=description,
                      profile_json=json.dumps(profile), created_at=now())
            session.add(job)
            session.commit()
            return {"id": job.id, "title": job.title, "created_at": job.created_at, "job_profile": profile}

    @app.get("/jobs")
    def list_jobs():
        with app.state.sessions() as session:
            jobs = session.scalars(select(Job).order_by(Job.id.desc())).all()
            return [{"id": j.id, "title": j.title, "created_at": j.created_at,
                     "candidate_count": len(j.candidates)} for j in jobs]

    @app.get("/jobs/{job_id}")
    def get_job_details(job_id: int):
        with app.state.sessions() as session:
            job = get_job(session, job_id)
            return {"id": job.id, "title": job.title, "created_at": job.created_at,
                    "description": job.description, "job_profile": json.loads(job.profile_json),
                    "candidate_count": len(job.candidates)}

    @app.post("/jobs/{job_id}/candidates")
    def add_candidates(job_id: int, files: List[UploadFile] = File(..., description="One or more resumes")):
        with app.state.sessions() as session:
            profile = json.loads(get_job(session, job_id).profile_json)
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
                                      result_json=json.dumps(result), created_at=now())
                session.add(candidate)
                session.commit()
                results.append({"filename": name, "ok": True, "candidate_id": candidate.id, "score": result["score"]})
            return {"job_id": job_id, "processed": len(files),
                    "succeeded": sum(r["ok"] for r in results),
                    "duplicates_skipped": sum("duplicate_of" in r for r in results),
                    "results": results}

    @app.get("/jobs/{job_id}/ranking")
    def ranking(job_id: int):
        with app.state.sessions() as session:
            job = get_job(session, job_id)
            rows = []
            for candidate in job.candidates:
                result = json.loads(candidate.result_json)
                positive, negative = result["reasons"]["positive"], result["reasons"]["negative"]
                rows.append({
                    "candidate_id": candidate.id,
                    "filename": candidate.filename,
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
            return {"job": {"id": job.id, "title": job.title}, "candidates": rows, "disclaimer": DISCLAIMER}

    @app.get("/candidates/{candidate_id}")
    def get_candidate(candidate_id: int):
        with app.state.sessions() as session:
            candidate = session.get(Candidate, candidate_id)
            if candidate is None:
                raise HTTPException(status_code=404, detail=f"Candidate {candidate_id} not found.")
            return {"id": candidate.id, "job_id": candidate.job_id, "filename": candidate.filename,
                    "created_at": candidate.created_at, **json.loads(candidate.result_json)}

    @app.delete("/candidates/{candidate_id}")
    def delete_candidate(candidate_id: int):
        with app.state.sessions() as session:
            candidate = session.get(Candidate, candidate_id)
            if candidate is None:
                raise HTTPException(status_code=404, detail=f"Candidate {candidate_id} not found.")
            session.delete(candidate)
            session.commit()
            return {"deleted": candidate_id}

    return app


app = create_app()