"""Test d'orchestration : lien → vidéo → transcription → sous-titres français.

Les appels réseau (yt-dlp, Groq) sont simulés.
"""

from __future__ import annotations

import asyncio
import importlib
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app import groq, media, pipeline, stt  # noqa: E402
from backend.app.config import Settings  # noqa: E402
from backend.app.media import VideoInfo  # noqa: E402
from backend.app.transcript import Segment, Transcript  # noqa: E402

ARABIC = [
    Segment(0.0, 3.0, "بسم الله الرحمن الرحيم."),
    Segment(3.0, 7.0, "اليوم نتكلم عن الإحسان."),
    Segment(10.0, 13.0, "أن تعبد الله كأنك تراه."),
]


@pytest.fixture
def settings(tmp_path):
    return Settings(data_dir=tmp_path, groq_api_key="test-key", _env_file=None)


@pytest.fixture
def fake_network(monkeypatch):
    """Simule yt-dlp, Whisper et le modèle de traduction de Groq."""
    calls = {"chat": 0}
    info = VideoInfo(
        url="https://www.youtube.com/watch?v=demo",
        title="الإحسان",
        duration=13.0,
        uploader="Chaîne",
        thumbnail=None,
        extractor="Youtube",
        webpage_url="https://www.youtube.com/watch?v=demo",
        subtitles={},
        automatic_captions={},
        raw={},
    )

    async def fake_probe(url, settings):
        return info

    async def fake_download(url, dest, settings):
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"\x00" * 2048)
        return dest

    async def fake_subtitles(info, settings, *, automatic):
        return None

    async def fake_chunks(source, workdir, settings):
        return [(source, 0.0)]

    async def fake_transcribe(chunks, settings, progress=None, progress_range=(0, 1)):
        return Transcript(segments=list(ARABIC), language="arabic", source="audio")

    async def fake_request(client, settings, method, path, **kwargs):
        if path == "/models":
            return {"data": [{"id": "whisper-large-v3"}, {"id": "llama-3.3-70b-versatile"}]}
        calls["chat"] += 1
        calls["model"] = kwargs["json"]["model"]
        user = kwargs["json"]["messages"][-1]["content"]
        lines = re.findall(r"^(\d+)\. (.*)$", user, flags=re.M)
        # Au premier appel, le modèle « oublie » la dernière ligne : l'app doit la redemander.
        if calls["chat"] == 1:
            lines = lines[:-1]
        return {"choices": [{"message": {"content": "\n".join(f"{n}. FR:{t}" for n, t in lines)}}]}

    groq.reset_cache()
    monkeypatch.setattr(pipeline, "probe", fake_probe)
    monkeypatch.setattr(pipeline, "download_video", fake_download)
    monkeypatch.setattr(pipeline, "fetch_subtitles", fake_subtitles)
    monkeypatch.setattr(pipeline, "prepare_chunks", fake_chunks)
    monkeypatch.setattr(pipeline, "transcribe", fake_transcribe)
    monkeypatch.setattr(groq, "request", fake_request)
    yield info, calls
    groq.reset_cache()


def _run(settings, url="https://www.youtube.com/watch?v=demo"):
    steps: list[float] = []

    async def progress(value, step):
        steps.append(value)

    job_dir = settings.job_dir("job1")
    job_dir.mkdir(parents=True)
    result = asyncio.run(pipeline.run_pipeline(url, job_dir, settings, progress))
    return result, job_dir, steps


def test_pipeline_produces_video_subtitles_and_text(settings, fake_network):
    _, calls = fake_network
    result, job_dir, steps = _run(settings)

    # Vidéo et sous-titres prêts à être servis.
    assert (job_dir / pipeline.VIDEO_FILE).exists()
    vtt = (job_dir / pipeline.SUBTITLES_FILE).read_text("utf-8")
    assert vtt.startswith("WEBVTT")
    assert "00:00:00.000 --> 00:00:03.000" in vtt

    # Chaque phrase traduite, y compris celle oubliée au premier essai.
    assert [c["text"] for c in result["cues"]] == [f"FR:{s.text}" for s in ARABIC]
    assert calls["chat"] == 2
    assert calls["model"] == "llama-3.3-70b-versatile"

    # Texte suivi : nouveau paragraphe après la pause de 2,5 s.
    assert result["text"].count("\n\n") == 1

    assert steps == sorted(steps) and steps[-1] == 1.0
    assert not list(settings.work_dir.glob("*"))


def test_pipeline_rejects_too_long_video(settings, fake_network):
    info, _ = fake_network
    info.duration = 99999
    with pytest.raises(media.MediaError, match="trop longue"):
        _run(settings)


def test_missing_groq_key_gives_clear_message(tmp_path):
    settings = Settings(data_dir=tmp_path, groq_api_key="", _env_file=None)
    with pytest.raises(groq.GroqError, match="console.groq.com"):
        groq._headers(settings)


def test_whisper_receives_arabic_language(settings, monkeypatch, tmp_path):
    sent = {}
    audio = tmp_path / "a.ogg"
    audio.write_bytes(b"x")

    async def fake_request(client, settings, method, path, **kwargs):
        if path == "/models":
            return {"data": [{"id": "whisper-large-v3"}]}
        sent.update(kwargs["data"])
        with kwargs["files_factory"]() as files:
            assert files["file"][1].read() == b"x"
        return {"language": "arabic", "segments": [{"start": 0, "end": 2, "text": " سلام "}]}

    groq.reset_cache()
    monkeypatch.setattr(groq, "request", fake_request)
    transcript = asyncio.run(stt.transcribe([(audio, 0.0)], settings))
    groq.reset_cache()

    assert sent["language"] == "ar" and sent["model"] == "whisper-large-v3"
    assert transcript.segments[0].text == "سلام"


def test_server_streams_video_with_range_requests(tmp_path, monkeypatch):
    """Safari iOS ne lit une vidéo que si le serveur accepte les requêtes partielles."""
    from fastapi.testclient import TestClient

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("GROQ_API_KEY", "k")
    from backend.app import config

    config.get_settings.cache_clear()
    main = importlib.reload(importlib.import_module("backend.app.main"))

    job = main.store.jobs.setdefault(
        "abc", main.store.jobs.get("abc") or __import__("backend.app.jobs", fromlist=["Job"]).Job(id="abc", url="u", status="done")
    )
    job_dir = main.settings.job_dir(job.id)
    job_dir.mkdir(parents=True)
    (job_dir / pipeline.VIDEO_FILE).write_bytes(bytes(range(256)) * 8)
    (job_dir / pipeline.SUBTITLES_FILE).write_text("WEBVTT\n", encoding="utf-8")

    client = TestClient(main.app)
    partial = client.get("/api/jobs/abc/video.mp4", headers={"Range": "bytes=0-99"})
    assert partial.status_code == 206 and len(partial.content) == 100
    assert client.get("/api/jobs/abc/fr.vtt").text.startswith("WEBVTT")
    assert client.get("/").status_code == 200
    config.get_settings.cache_clear()
