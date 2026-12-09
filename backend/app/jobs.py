"""File d'attente des traductions : exécution en tâche de fond + persistance disque."""

from __future__ import annotations

import asyncio
import json
import shutil
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .config import Settings
from .media import MediaError
from .pipeline import VIDEO_FILE, run_pipeline
from .stt import TranscriptionError
from .translate import TranslationError

EXPECTED_ERRORS = (MediaError, TranscriptionError, TranslationError, ValueError)


@dataclass
class Job:
    id: str
    url: str
    status: str = "queued"  # queued | running | done | error | cancelled
    progress: float = 0.0
    step: str = "En attente…"
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    error: str | None = None
    result: dict | None = None

    def summary(self) -> dict:
        """Version allégée pour la liste d'historique."""
        data = asdict(self)
        result = data.pop("result", None)
        if result:
            data["video"] = result.get("video")
            data["preview"] = (result.get("text") or "")[:220]
        return data


class JobStore:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.jobs: dict[str, Job] = {}
        self.tasks: dict[str, asyncio.Task] = {}
        self.semaphore = asyncio.Semaphore(max(1, settings.max_concurrent_jobs))
        self._load()

    # -- persistance ----------------------------------------------------
    def _path(self, job_id: str) -> Path:
        return self.settings.jobs_dir / f"{job_id}.json"

    def _load(self) -> None:
        cutoff = time.time() - self.settings.job_retention_days * 86400
        for path in self.settings.jobs_dir.glob("*.json"):
            try:
                data = json.loads(path.read_text("utf-8"))
            except (OSError, json.JSONDecodeError):
                path.unlink(missing_ok=True)
                continue
            if data.get("created_at", 0) < cutoff:
                path.unlink(missing_ok=True)
                shutil.rmtree(self.settings.job_dir(data.get("id", "_")), ignore_errors=True)
                continue
            # Un travail interrompu par un redémarrage ne peut pas reprendre.
            if data.get("status") in ("queued", "running"):
                data["status"] = "error"
                data["error"] = "Traitement interrompu par un redémarrage du serveur."
            self.jobs[data["id"]] = Job(**data)

    def _save(self, job: Job) -> None:
        try:
            self._path(job.id).write_text(
                json.dumps(asdict(job), ensure_ascii=False), encoding="utf-8"
            )
        except OSError:
            pass

    # -- API ------------------------------------------------------------
    def create(self, url: str) -> Job:
        job = Job(id=uuid.uuid4().hex[:12], url=url)
        self.jobs[job.id] = job
        self._save(job)
        self.tasks[job.id] = asyncio.create_task(self._run(job))
        return job

    def get(self, job_id: str) -> Job | None:
        return self.jobs.get(job_id)

    def list(self, limit: int = 50) -> list[dict]:
        ordered = sorted(self.jobs.values(), key=lambda j: j.created_at, reverse=True)
        return [job.summary() for job in ordered[:limit]]

    def delete(self, job_id: str) -> bool:
        task = self.tasks.pop(job_id, None)
        if task and not task.done():
            task.cancel()
        self._path(job_id).unlink(missing_ok=True)
        shutil.rmtree(self.settings.job_dir(job_id), ignore_errors=True)
        return self.jobs.pop(job_id, None) is not None

    def find_active(self, url: str) -> Job | None:
        for job in self.jobs.values():
            if job.url == url and job.status in ("queued", "running"):
                return job
        return None

    def find_recent_success(self, url: str) -> Job | None:
        for job in sorted(self.jobs.values(), key=lambda j: j.created_at, reverse=True):
            if (
                job.url == url
                and job.status == "done"
                and (self.settings.job_dir(job.id) / VIDEO_FILE).exists()
            ):
                return job
        return None

    # -- exécution ------------------------------------------------------
    async def _run(self, job: Job) -> None:
        async def progress(value: float, step: str) -> None:
            job.progress = max(0.0, min(1.0, value))
            job.step = step
            job.updated_at = time.time()

        try:
            async with self.semaphore:
                job.status = "running"
                await progress(0.02, "Démarrage…")
                self._save(job)
                job_dir = self.settings.job_dir(job.id)
                job_dir.mkdir(parents=True, exist_ok=True)
                job.result = await run_pipeline(job.url, job_dir, self.settings, progress)
            job.status = "done"
            job.step = "Terminé"
            job.progress = 1.0
        except asyncio.CancelledError:
            job.status = "cancelled"
            job.step = "Annulé"
            self._save(job)
            raise
        except EXPECTED_ERRORS as exc:
            shutil.rmtree(self.settings.job_dir(job.id), ignore_errors=True)
            job.status = "error"
            job.error = str(exc)
            job.step = "Échec"
        except Exception as exc:  # pragma: no cover - filet de sécurité
            job.status = "error"
            job.error = f"Erreur inattendue : {type(exc).__name__} — {exc}"
            job.step = "Échec"
        finally:
            job.finished_at = time.time()
            job.updated_at = job.finished_at
            self.tasks.pop(job.id, None)
            self._save(job)
