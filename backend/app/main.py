"""Serveur : API + vidéo + sous-titres + interface."""

from __future__ import annotations

import shutil
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import get_settings
from .jobs import JobStore
from .media import MediaError, normalize_url
from .pipeline import SUBTITLES_FILE, VIDEO_FILE

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"

app = FastAPI(title="Traducteur vidéo", version="2.0.0")
settings = get_settings()
store = JobStore(settings)


async def require_key(request: Request, key: str | None = Query(default=None)) -> None:
    """Mot de passe facultatif (APP_API_KEY), pour une adresse publique."""
    expected = settings.app_api_key
    if expected and (request.headers.get("x-api-key") or key) != expected:
        raise HTTPException(status_code=401, detail="Mot de passe incorrect.")


class JobRequest(BaseModel):
    url: str = Field(..., min_length=4)


@app.get("/api/health")
async def health() -> dict:
    return {
        "status": "ok",
        "groq_key": bool(settings.groq_api_key),
        "ffmpeg": bool(shutil.which("ffmpeg")),
        "auth_required": bool(settings.app_api_key),
    }


@app.post("/api/jobs", dependencies=[Depends(require_key)])
async def create_job(payload: JobRequest) -> JSONResponse:
    try:
        url = normalize_url(payload.url)
    except MediaError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    existing = store.find_recent_success(url)
    if existing:
        return JSONResponse({"id": existing.id})
    job = store.create(url)
    return JSONResponse({"id": job.id}, status_code=202)


def _job_or_404(job_id: str):
    job = store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Introuvable.")
    return job


@app.get("/api/jobs/{job_id}", dependencies=[Depends(require_key)])
async def get_job(job_id: str) -> dict:
    job = _job_or_404(job_id)
    return {
        "id": job.id,
        "status": job.status,
        "progress": job.progress,
        "step": job.step,
        "error": job.error,
        "result": job.result,
    }


def _job_file(job_id: str, name: str) -> Path:
    _job_or_404(job_id)
    path = settings.job_dir(job_id) / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Fichier indisponible.")
    return path


@app.get("/api/jobs/{job_id}/video.mp4", dependencies=[Depends(require_key)])
async def job_video(job_id: str) -> FileResponse:
    # FileResponse gère les requêtes partielles (Range) exigées par Safari iOS.
    return FileResponse(_job_file(job_id, VIDEO_FILE), media_type="video/mp4")


@app.get("/api/jobs/{job_id}/fr.vtt", dependencies=[Depends(require_key)])
async def job_subtitles(job_id: str) -> FileResponse:
    return FileResponse(_job_file(job_id, SUBTITLES_FILE), media_type="text/vtt; charset=utf-8")


if FRONTEND_DIR.is_dir():

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(FRONTEND_DIR / "index.html", headers={"Cache-Control": "no-cache"})

    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
