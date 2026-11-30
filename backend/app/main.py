"""Hyrion AI backend API.

Run from the project folder:   uvicorn backend.app.main:app --reload
Then open http://127.0.0.1:8000/docs to test it in the browser.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from hyrion.extraction.llm_client import ExtractionFailed
from hyrion.ingestion.readers import InvalidDocument


def create_app(pipeline=None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if app.state.pipeline is None:  # load the model once, at startup
            from backend.app.pipeline import HyrionPipeline
            app.state.pipeline = HyrionPipeline()
        yield

    app = FastAPI(title="Hyrion AI API", version="0.1.0", lifespan=lifespan,
                  description="Resume-job suitability scoring with LLM + RAG extraction, XGBoost and SHAP.")
    app.state.pipeline = pipeline
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"],  # the React dev server, later
                       allow_methods=["*"], allow_headers=["*"])

    @app.get("/health")
    def health():
        return {"status": "ok", **app.state.pipeline.info()}

    @app.post("/analyze")
    def analyze(resume: UploadFile = File(..., description="Resume file: PDF, DOCX or TXT"),
                job_description: str = Form(..., description="The full job description text")):
        data = resume.file.read()
        try:
            return app.state.pipeline.analyze(resume.filename or "", data, job_description)
        except InvalidDocument as error:
            raise HTTPException(status_code=400, detail=str(error))
        except ExtractionFailed as error:
            if "per day" in str(error).lower():
                raise HTTPException(status_code=429, detail="The daily LLM limit is reached. Please try again later.")
            raise HTTPException(status_code=502, detail="The language model could not process this document. Please try again.")

    return app


app = create_app()