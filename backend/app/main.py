"""API FastAPI + service des fichiers statiques de la PWA."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import Settings, get_settings
from .jobs import JobStore
from .media import MediaError, normalize_url
from .pipeline import render_export

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"

app = FastAPI(
    title="Traducteur de vidéos",
    description="Transcrit et traduit en français les vidéos YouTube, Facebook et Instagram.",
    version="1.0.0",
)

settings = get_settings()
store = JobStore(settings)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)


# --------------------------------------------------------------------------
# Sécurité
# --------------------------------------------------------------------------


async def require_key(request: Request, key: str | None = Query(default=None)) -> None:
    expected = settings.app_api_key
    if not expected:
        return
    provided = request.headers.get("x-api-key") or key
    if provided != expected:
        raise HTTPException(status_code=401, detail="Clé d'accès invalide ou manquante.")


# --------------------------------------------------------------------------
# Schémas
# --------------------------------------------------------------------------


class JobRequest(BaseModel):
    url: str = Field(..., min_length=4, description="Lien de la vidéo à traduire")
    force: bool = Field(default=False, description="Ignorer le résultat déjà en cache")


# --------------------------------------------------------------------------
# Routes API
# --------------------------------------------------------------------------


@app.get("/api/health")
async def health() -> dict:
    import shutil

    return {
        "status": "ok",
        "stt_provider": settings.stt_provider,
        "stt_model": settings.stt_model_name,
        "stt_key": bool(settings.stt_key),
        "anthropic_key": bool(settings.anthropic_api_key),
        "translation_model": settings.translation_model,
        "ffmpeg": bool(shutil.which("ffmpeg")),
        "auth_required": bool(settings.app_api_key),
        "transcript_source": settings.transcript_source,
    }


@app.post("/api/jobs", dependencies=[Depends(require_key)])
async def create_job(payload: JobRequest) -> JSONResponse:
    try:
        url = normalize_url(payload.url)
    except MediaError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not payload.force:
        existing = store.find_recent_success(url)
        if existing:
            return JSONResponse({"id": existing.id, "cached": True})

    job = store.create(url)
    return JSONResponse({"id": job.id, "cached": False}, status_code=202)


@app.get("/api/jobs", dependencies=[Depends(require_key)])
async def list_jobs(limit: int = Query(default=30, ge=1, le=200)) -> dict:
    return {"jobs": store.list(limit)}


@app.get("/api/jobs/{job_id}", dependencies=[Depends(require_key)])
async def get_job(job_id: str) -> dict:
    job = store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Traduction introuvable.")
    return {
        "id": job.id,
        "url": job.url,
        "status": job.status,
        "progress": job.progress,
        "step": job.step,
        "error": job.error,
        "created_at": job.created_at,
        "finished_at": job.finished_at,
        "result": job.result,
    }


@app.delete("/api/jobs/{job_id}", dependencies=[Depends(require_key)])
async def delete_job(job_id: str) -> dict:
    if not store.delete(job_id):
        raise HTTPException(status_code=404, detail="Traduction introuvable.")
    return {"deleted": True}


@app.get("/api/jobs/{job_id}/export", dependencies=[Depends(require_key)])
async def export_job(
    job_id: str,
    format: str = Query(default="txt", pattern="^(txt|md|srt|vtt|timecoded|original|bilingual)$"),
    download: bool = Query(default=False),
) -> PlainTextResponse:
    job = store.get(job_id)
    if not job or not job.result:
        raise HTTPException(status_code=404, detail="Traduction non disponible.")
    content, media_type = render_export(job.result, format)
    headers = {}
    if download:
        title = job.result.get("video", {}).get("title_fr") or "traduction"
        slug = re.sub(r"[^\w\-]+", "-", title, flags=re.UNICODE).strip("-")[:60] or "traduction"
        extension = {"timecoded": "txt", "original": "txt", "bilingual": "txt"}.get(format, format)
        headers["Content-Disposition"] = f'attachment; filename="{slug}.{extension}"'
    return PlainTextResponse(content, media_type=media_type, headers=headers)


# --------------------------------------------------------------------------
# Raccourci iOS : un seul appel, réponse texte brute quand c'est terminé
# --------------------------------------------------------------------------


@app.post("/api/shortcut", dependencies=[Depends(require_key)])
async def shortcut(payload: JobRequest) -> dict:
    """Point d'entrée pratique pour l'app Raccourcis : renvoie l'ID à sonder."""
    response = await create_job(payload)
    import json as _json

    data = _json.loads(bytes(response.body).decode("utf-8"))
    data["poll_url"] = f"/api/jobs/{data['id']}"
    return data


# --------------------------------------------------------------------------
# Frontend (PWA)
# --------------------------------------------------------------------------

if FRONTEND_DIR.is_dir():

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(FRONTEND_DIR / "index.html")

    @app.get("/sw.js")
    async def service_worker() -> FileResponse:
        # Le service worker doit être servi depuis la racine pour couvrir tout le site.
        return FileResponse(
            FRONTEND_DIR / "sw.js",
            media_type="application/javascript",
            headers={"Cache-Control": "no-cache"},
        )

    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
