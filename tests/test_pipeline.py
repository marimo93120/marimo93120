"""Test d'orchestration : lien → sous-titres → traduction → résultat.

Les appels réseau (yt-dlp, Whisper, Claude) sont simulés.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app import media, pipeline, translate  # noqa: E402
from backend.app.config import Settings  # noqa: E402
from backend.app.media import VideoInfo  # noqa: E402
from backend.app.transcript import Segment, Transcript  # noqa: E402


@pytest.fixture
def settings(tmp_path):
    return Settings(
        data_dir=tmp_path,
        anthropic_api_key="test-key",
        groq_api_key="test-key",
        make_summary=True,
        _env_file=None,
    )


@pytest.fixture
def fake_apis(monkeypatch):
    info = VideoInfo(
        url="https://www.youtube.com/watch?v=demo",
        title="How to bake bread",
        duration=125.0,
        uploader="Baker Channel",
        thumbnail="https://img/thumb.jpg",
        extractor="Youtube",
        webpage_url="https://www.youtube.com/watch?v=demo",
        subtitles={"en": [{"ext": "vtt", "url": "https://sub"}]},
        automatic_captions={},
        raw={},
    )

    transcript = Transcript(
        segments=[
            Segment(0.0, 4.0, "Today we are baking bread."),
            Segment(4.0, 9.0, "You need flour, water, salt and yeast."),
            Segment(9.0, 14.0, "Let the dough rest for one hour."),
        ],
        language="en",
        source="subtitles",
    )

    async def fake_probe(url, settings):
        return info

    async def fake_subtitles(info, settings, *, automatic):
        return None if automatic else transcript

    async def fake_claude(client, settings, *, system, user, max_tokens):
        if system.startswith("Tu résumes"):
            return "**En bref :** une recette de pain.\n\n**Points clés :**\n- farine\n- repos"
        if system.startswith("Traduis en français le titre"):
            return "Comment faire du pain"
        body = user.split("Bloc à traiter :\n<<<")[-1].rstrip(">")
        return "[FR] " + body

    monkeypatch.setattr(pipeline, "probe", fake_probe)
    monkeypatch.setattr(pipeline, "fetch_subtitles", fake_subtitles)
    monkeypatch.setattr(translate, "_call_claude", fake_claude)
    return info, transcript


def test_pipeline_end_to_end(settings, fake_apis):
    steps: list[tuple[float, str]] = []

    async def progress(value, step):
        steps.append((value, step))

    result = asyncio.run(
        pipeline.run_pipeline(
            "Regarde https://www.youtube.com/watch?v=demo", settings, progress
        )
    )

    # Métadonnées
    assert result["video"]["title"] == "How to bake bread"
    assert result["video"]["title_fr"] == "Comment faire du pain"
    assert result["video"]["duration_label"] == "2:05"
    assert result["video"]["platform"] == "Youtube"

    # Transcription source
    assert result["transcript"]["language"] == "en"
    assert result["transcript"]["source"] == "subtitles"
    assert "baking bread" in result["transcript"]["text"]

    # Traduction
    french = result["french"]
    assert french["text"].startswith("[FR] ")
    assert "flour, water, salt" in french["text"]  # contenu bien transmis au traducteur
    assert french["blocks"][0]["timecode"] == "0:00"
    assert french["summary"].startswith("**En bref :**")

    # Progression monotone jusqu'à 100 %
    values = [v for v, _ in steps]
    assert values == sorted(values)
    assert values[-1] == 1.0

    # Le dossier de travail temporaire est nettoyé.
    assert not list((settings.work_dir).glob("*"))


def test_pipeline_exports(settings, fake_apis):
    async def progress(value, step):
        return None

    result = asyncio.run(
        pipeline.run_pipeline("https://www.youtube.com/watch?v=demo", settings, progress)
    )

    txt, _ = pipeline.render_export(result, "txt")
    srt, _ = pipeline.render_export(result, "srt")
    md, _ = pipeline.render_export(result, "md")

    assert txt.startswith("[FR]")
    assert "-->" in srt
    assert md.startswith("# Comment faire du pain")


def test_pipeline_rejects_too_long_video(settings, monkeypatch, fake_apis):
    info, _ = fake_apis
    info.duration = 99999
    settings.transcript_source = "audio"

    async def progress(value, step):
        return None

    with pytest.raises(media.MediaError, match="trop longue"):
        asyncio.run(
            pipeline.run_pipeline("https://www.youtube.com/watch?v=demo", settings, progress)
        )


def test_french_video_is_cleaned_not_translated(settings, monkeypatch, fake_apis):
    """Une vidéo déjà en français passe par le prompt de mise au propre."""
    captured = {}

    async def fake_claude(client, settings, *, system, user, max_tokens):
        captured.setdefault("systems", []).append(system)
        return "texte propre"

    monkeypatch.setattr(translate, "_call_claude", fake_claude)
    transcript = Transcript(
        segments=[Segment(0, 3, "bonjour à tous bienvenue")], language="fr", source="audio"
    )

    async def run():
        return await translate.translate_transcript(transcript, settings, None)

    blocks = asyncio.run(run())
    assert blocks[0].translated == "texte propre"
    assert any("rédacteur" in s for s in captured["systems"])
