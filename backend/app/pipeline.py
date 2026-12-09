"""Chaîne de traitement : lien → média → transcription → traduction française."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Awaitable, Callable

from .config import Settings
from .media import (
    MediaError,
    download_audio,
    fetch_subtitles,
    is_supported,
    normalize_url,
    prepare_chunks,
    probe,
)
from .stt import transcribe
from .transcript import Transcript, format_clock, to_srt, to_vtt
from .translate import summarize, translate_title, translate_transcript

ProgressCb = Callable[[float, str], Awaitable[None]]


def _humanize_duration(seconds: float | None) -> str:
    if not seconds:
        return ""
    return format_clock(seconds)


async def _pick_transcript(
    info, settings: Settings, progress: ProgressCb, workdir: Path
) -> Transcript:
    """Choisit la meilleure source de texte disponible."""
    strategy = settings.transcript_source
    duration = info.duration or 0

    if strategy in ("auto", "subtitles"):
        await progress(0.12, "Recherche de sous-titres publiés…")
        subs = await fetch_subtitles(info, settings, automatic=False)
        if subs:
            await progress(0.55, "Sous-titres officiels récupérés")
            return subs

    if strategy == "subtitles":
        await progress(0.15, "Recherche de sous-titres automatiques…")
        auto = await fetch_subtitles(info, settings, automatic=True)
        if auto:
            await progress(0.55, "Sous-titres automatiques récupérés")
            return auto
        raise MediaError(
            "Aucun sous-titre disponible pour cette vidéo. "
            "Passe TRANSCRIPT_SOURCE en « auto » pour transcrire la bande son."
        )

    # Transcription de la bande son.
    if duration and duration > settings.max_duration_seconds:
        raise MediaError(
            f"Vidéo trop longue ({_humanize_duration(duration)}). "
            f"Limite actuelle : {_humanize_duration(settings.max_duration_seconds)}."
        )

    try:
        await progress(0.18, "Téléchargement de la bande son…")
        audio = await download_audio(info.webpage_url, workdir, settings)
        await progress(0.30, "Préparation de l'audio…")
        chunks = await prepare_chunks(audio, workdir, settings)
        return await transcribe(chunks, settings, progress, progress_range=(0.32, 0.62))
    except MediaError:
        if strategy == "auto":
            await progress(0.20, "Repli sur les sous-titres automatiques…")
            auto = await fetch_subtitles(info, settings, automatic=True)
            if auto:
                await progress(0.55, "Sous-titres automatiques récupérés")
                return auto
        raise


async def run_pipeline(raw_url: str, settings: Settings, progress: ProgressCb) -> dict:
    url = normalize_url(raw_url)

    await progress(0.04, "Lecture du lien…")
    info = await probe(url, settings)

    if not is_supported(url):
        # yt-dlp gère bien plus de sites que notre liste : on avertit sans bloquer.
        await progress(0.06, f"Source détectée : {info.extractor}")

    workdir = settings.work_dir / _safe_name(info.webpage_url)
    workdir.mkdir(parents=True, exist_ok=True)

    try:
        transcript = await _pick_transcript(info, settings, progress, workdir)

        await progress(0.64, "Traduction en français…")
        blocks = await translate_transcript(
            transcript, settings, progress, progress_range=(0.64, 0.92)
        )
        french_text = "\n\n".join(b.translated.strip() for b in blocks if b.translated.strip())

        await progress(0.94, "Titre et résumé…")
        title_fr = await translate_title(info.title, settings)
        summary = await summarize(french_text, settings)

        await progress(1.0, "Terminé")
        return {
            "video": {
                "url": info.webpage_url,
                "title": info.title,
                "title_fr": title_fr,
                "uploader": info.uploader,
                "duration": info.duration,
                "duration_label": _humanize_duration(info.duration),
                "thumbnail": info.thumbnail,
                "platform": info.extractor,
            },
            "transcript": {
                "language": transcript.language,
                "source": transcript.source,
                "text": transcript.text,
                "segments": [s.to_dict() for s in transcript.segments],
            },
            "french": {
                "text": french_text,
                "summary": summary,
                "blocks": [
                    {
                        "start": b.start,
                        "end": b.end,
                        "timecode": format_clock(b.start),
                        "source": b.source,
                        "fr": b.translated,
                    }
                    for b in blocks
                ],
            },
        }
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def _safe_name(value: str) -> str:
    import hashlib

    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


# --------------------------------------------------------------------------
# Exports texte
# --------------------------------------------------------------------------


def render_export(result: dict, fmt: str) -> tuple[str, str]:
    """Retourne (contenu, content-type) pour un format d'export donné."""
    video = result.get("video", {})
    french = result.get("french", {})
    title = video.get("title_fr") or video.get("title") or "Traduction"

    if fmt == "srt":
        from .transcript import Segment

        segments = [
            Segment(b["start"], b["end"], b["fr"].replace("\n", " "))
            for b in french.get("blocks", [])
        ]
        return to_srt(segments), "application/x-subrip; charset=utf-8"

    if fmt == "vtt":
        from .transcript import Segment

        segments = [
            Segment(b["start"], b["end"], b["fr"].replace("\n", " "))
            for b in french.get("blocks", [])
        ]
        return to_vtt(segments), "text/vtt; charset=utf-8"

    if fmt == "md":
        lines = [f"# {title}", ""]
        if video.get("uploader"):
            lines.append(f"*{video['uploader']} — {video.get('duration_label', '')}*")
        lines.append(f"<{video.get('url', '')}>")
        lines.append("")
        if french.get("summary"):
            lines += ["## Résumé", "", french["summary"], ""]
        lines += ["## Traduction", ""]
        for block in french.get("blocks", []):
            lines.append(f"**[{block['timecode']}]** {block['fr']}")
            lines.append("")
        return "\n".join(lines), "text/markdown; charset=utf-8"

    if fmt == "timecoded":
        lines = [title, ""]
        for block in french.get("blocks", []):
            lines.append(f"[{block['timecode']}] {block['fr']}")
            lines.append("")
        return "\n".join(lines), "text/plain; charset=utf-8"

    if fmt == "original":
        blocks = french.get("blocks", [])
        if blocks:
            text = "\n\n".join(b["source"] for b in blocks)
        else:
            text = result.get("transcript", {}).get("text", "")
        return text, "text/plain; charset=utf-8"

    if fmt == "bilingual":
        lines = [title, ""]
        for block in french.get("blocks", []):
            lines += [f"[{block['timecode']}]", block["source"], block["fr"], ""]
        return "\n".join(lines), "text/plain; charset=utf-8"

    return french.get("text", ""), "text/plain; charset=utf-8"
