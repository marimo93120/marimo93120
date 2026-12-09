"""Transcription de la bande son via une API compatible OpenAI (Groq ou OpenAI)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Awaitable, Callable

import httpx

from .config import Settings
from .media import merge_segments
from .transcript import Segment, Transcript

ProgressCb = Callable[[float, str], Awaitable[None]] | None

RETRYABLE_STATUS = {408, 409, 429, 500, 502, 503, 504}


class TranscriptionError(RuntimeError):
    pass


def _mime(path: Path) -> str:
    return {
        ".ogg": "audio/ogg",
        ".oga": "audio/ogg",
        ".mp3": "audio/mpeg",
        ".m4a": "audio/mp4",
        ".wav": "audio/wav",
        ".webm": "audio/webm",
        ".flac": "audio/flac",
    }.get(path.suffix.lower(), "application/octet-stream")


async def _post_chunk(
    client: httpx.AsyncClient, path: Path, settings: Settings
) -> tuple[list[Segment], str | None]:
    url = f"{settings.stt_url.rstrip('/')}/audio/transcriptions"
    headers = {"Authorization": f"Bearer {settings.stt_key}"}
    data = {
        "model": settings.stt_model_name,
        "response_format": "verbose_json",
        "temperature": "0",
    }
    if settings.source_lang:
        data["language"] = settings.source_lang

    last_error: Exception | None = None
    for attempt in range(4):
        try:
            with path.open("rb") as handle:
                files = {"file": (path.name, handle, _mime(path))}
                response = await client.post(url, headers=headers, data=data, files=files)
            if response.status_code in RETRYABLE_STATUS:
                raise httpx.HTTPStatusError(
                    f"HTTP {response.status_code}", request=response.request, response=response
                )
            if response.status_code >= 400:
                detail = response.text[:300]
                if response.status_code in (401, 403):
                    raise TranscriptionError(
                        "Clé API de transcription refusée. Vérifie GROQ_API_KEY / OPENAI_API_KEY."
                    )
                raise TranscriptionError(f"Transcription refusée ({response.status_code}) : {detail}")

            payload = response.json()
            raw_segments = payload.get("segments") or []
            segments = [
                Segment(
                    float(item.get("start") or 0.0),
                    float(item.get("end") or 0.0),
                    (item.get("text") or "").strip(),
                )
                for item in raw_segments
                if (item.get("text") or "").strip()
            ]
            if not segments and (payload.get("text") or "").strip():
                segments = [Segment(0.0, 0.0, payload["text"].strip())]
            return segments, payload.get("language")
        except (httpx.HTTPError, httpx.HTTPStatusError) as exc:
            last_error = exc
            if attempt == 3:
                break
            await asyncio.sleep(2**attempt)

    raise TranscriptionError(
        f"Le service de transcription ne répond pas ({last_error})."
    )


async def transcribe(
    chunks: list[tuple[Path, float]],
    settings: Settings,
    progress: ProgressCb = None,
    progress_range: tuple[float, float] = (0.0, 1.0),
) -> Transcript:
    if not settings.stt_key:
        raise TranscriptionError(
            "Aucune clé de transcription configurée "
            f"({'GROQ_API_KEY' if settings.stt_provider == 'groq' else 'OPENAI_API_KEY'})."
        )

    collected: list[tuple[list[Segment], float]] = []
    language: str | None = None
    low, high = progress_range

    async with httpx.AsyncClient(timeout=httpx.Timeout(settings.http_timeout, read=600.0)) as client:
        for index, (path, offset) in enumerate(chunks):
            if progress:
                ratio = index / max(1, len(chunks))
                await progress(
                    low + (high - low) * ratio,
                    f"Transcription {index + 1}/{len(chunks)}…",
                )
            segments, detected = await _post_chunk(client, path, settings)
            language = language or detected
            collected.append((segments, offset))

    merged = merge_segments(collected)
    if not merged:
        raise TranscriptionError(
            "Aucune parole détectée dans cette vidéo (bande son vide ou musique seule)."
        )
    if progress:
        await progress(high, "Transcription terminée")
    return Transcript(segments=merged, language=language, source="audio")
