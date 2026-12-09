"""Chaîne de traitement : lien → vidéo → transcription → sous-titres français."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Awaitable, Callable

from .config import Settings
from .media import (
    MediaError,
    download_video,
    fetch_subtitles,
    normalize_url,
    prepare_chunks,
    probe,
)
from .stt import transcribe
from .transcript import Transcript, format_clock, to_vtt
from .translate import build_cues, regroup, to_paragraphs, translate_lines

ProgressCb = Callable[[float, str], Awaitable[None]]

VIDEO_FILE = "video.mp4"
SUBTITLES_FILE = "fr.vtt"


async def _transcript(info, video: Path, settings: Settings, progress: ProgressCb, workdir: Path) -> Transcript:
    """Sous-titres publiés par l'auteur s'il y en a, sinon écoute de la bande son."""
    if settings.transcript_source == "auto":
        subs = await fetch_subtitles(info, settings, automatic=False)
        if subs:
            return subs

    try:
        await progress(0.35, "Écoute de la vidéo…")
        chunks = await prepare_chunks(video, workdir, settings)
        return await transcribe(chunks, settings, progress, progress_range=(0.35, 0.6))
    except MediaError:
        # Dernier recours : sous-titres automatiques dans la langue parlée.
        auto = await fetch_subtitles(info, settings, automatic=True)
        if auto:
            return auto
        raise


async def run_pipeline(raw_url: str, job_dir: Path, settings: Settings, progress: ProgressCb) -> dict:
    url = normalize_url(raw_url)

    await progress(0.03, "Lecture du lien…")
    info = await probe(url, settings)
    if info.duration and info.duration > settings.max_duration_seconds:
        raise MediaError(
            f"Vidéo trop longue ({format_clock(info.duration)}). "
            f"Limite : {format_clock(settings.max_duration_seconds)}."
        )

    workdir = settings.work_dir / job_dir.name
    workdir.mkdir(parents=True, exist_ok=True)
    try:
        await progress(0.08, "Téléchargement de la vidéo…")
        video = await download_video(info.webpage_url, job_dir / VIDEO_FILE, settings)

        transcript = await _transcript(info, video, settings, progress, workdir)

        segments = regroup(transcript.segments)
        french = await translate_lines(
            [s.text for s in segments], settings, progress, progress_range=(0.62, 0.97)
        )

        cues = build_cues(segments, french)
        (job_dir / SUBTITLES_FILE).write_text(to_vtt(cues), encoding="utf-8")

        await progress(1.0, "Terminé")
        return {
            "video": {
                "url": info.webpage_url,
                "title": info.title,
                "duration": info.duration,
                "platform": info.extractor,
            },
            "language": transcript.language,
            "source": transcript.source,
            "text": to_paragraphs(segments, french),
            "cues": [c.to_dict() for c in cues],
        }
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
