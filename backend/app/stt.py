"""Transcription de la bande son avec Whisper sur Groq (gratuit)."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Awaitable, Callable

import httpx

from . import groq
from .config import Settings
from .media import merge_segments
from .transcript import Segment, Transcript

ProgressCb = Callable[[float, str], Awaitable[None]] | None


class TranscriptionError(RuntimeError):
    pass


async def _transcribe_chunk(
    client: httpx.AsyncClient, path: Path, settings: Settings, model: str
) -> tuple[list[Segment], str | None]:
    data = {"model": model, "response_format": "verbose_json", "temperature": "0"}
    if settings.source_lang:
        data["language"] = settings.source_lang

    @contextmanager
    def files():
        with path.open("rb") as handle:
            yield {"file": (path.name, handle, "audio/ogg")}

    payload = await groq.request(
        client, settings, "POST", "/audio/transcriptions", data=data, files_factory=files
    )
    segments = [
        Segment(float(s.get("start") or 0.0), float(s.get("end") or 0.0), (s.get("text") or "").strip())
        for s in payload.get("segments") or []
        if (s.get("text") or "").strip()
    ]
    if not segments and (payload.get("text") or "").strip():
        segments = [Segment(0.0, 0.0, payload["text"].strip())]
    return segments, payload.get("language")


async def transcribe(
    chunks: list[tuple[Path, float]],
    settings: Settings,
    progress: ProgressCb = None,
    progress_range: tuple[float, float] = (0.0, 1.0),
) -> Transcript:
    low, high = progress_range
    collected: list[tuple[list[Segment], float]] = []
    language: str | None = None

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(settings.http_timeout, read=600.0)) as client:
            models = await groq.stt_models(client, settings)
            for index, (path, offset) in enumerate(chunks):
                if progress:
                    await progress(low + (high - low) * index / max(1, len(chunks)), "Écoute de la vidéo…")
                while True:
                    try:
                        segments, detected = await _transcribe_chunk(client, path, settings, models[0])
                        break
                    except groq.GroqQuotaExceeded:
                        # Chaque modèle a son propre quota gratuit : on passe au suivant.
                        if len(models) == 1:
                            raise
                        models = models[1:]
                language = language or detected
                collected.append((segments, offset))
    except groq.GroqError as exc:
        raise TranscriptionError(str(exc)) from exc

    merged = merge_segments(collected)
    if not merged:
        raise TranscriptionError("Aucune parole détectée dans cette vidéo.")
    return Transcript(segments=merged, language=language, source="audio")
