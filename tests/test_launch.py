"""Tests du lanceur (tunnel, QR, mot de passe), de la clé Groq et des limites gratuites."""

from __future__ import annotations

import asyncio
import importlib
import re
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app import config, groq, launch, translate  # noqa: E402
from backend.app.config import Settings, read_env_value, save_env_value  # noqa: E402


# --- .env -------------------------------------------------------------------


def test_env_values_are_replaced_without_touching_the_rest(tmp_path):
    env = tmp_path / ".env"
    env.write_text("# commentaire\nSOURCE_LANGUAGE=ar\nGROQ_API_KEY=ancienne\n", encoding="utf-8")
    save_env_value("GROQ_API_KEY", "gsk_nouvelle", env)
    save_env_value("APP_API_KEY", "secret", env)
    content = env.read_text("utf-8")
    assert content.count("GROQ_API_KEY=") == 1
    assert "# commentaire" in content and "SOURCE_LANGUAGE=ar" in content
    assert read_env_value("GROQ_API_KEY", env) == "gsk_nouvelle"
    assert read_env_value("APP_API_KEY", env) == "secret"
    assert read_env_value("ABSENT", env) == ""


# --- Tunnel -----------------------------------------------------------------

REAL_LOOKING_LOG = """\
2026-12-09T10:00:00Z INF Thank you for trying Cloudflare Tunnel.
2026-12-09T10:00:00Z INF Requesting new quick Tunnel on trycloudflare.com...
2026-12-09T10:00:02Z INF +--------------------------------------------------------------------------------------------+
2026-12-09T10:00:02Z INF |  Your quick Tunnel has been created! Visit it at (it may take some time to be reachable):  |
2026-12-09T10:00:02Z INF |  https://quiet-river-maple-stone.trycloudflare.com                                         |
2026-12-09T10:00:02Z INF +--------------------------------------------------------------------------------------------+
2026-12-09T10:00:03Z INF Registered tunnel connection connIndex=0 protocol=quic
"""


def _fake_cloudflared(tmp_path: Path, log: str, *, stay_alive: bool) -> Path:
    script = tmp_path / "cloudflared"
    lines = "\n".join(f"print({line!r}, flush=True)" for line in log.splitlines())
    tail = "import time\ntime.sleep(60)" if stay_alive else ""
    script.write_text(f"#!{sys.executable}\nimport sys\n{lines}\n{tail}\n", encoding="utf-8")
    script.chmod(0o755)
    return script


def test_tunnel_reads_public_address(tmp_path):
    tunnel = launch.Tunnel(_fake_cloudflared(tmp_path, REAL_LOOKING_LOG, stay_alive=True), 8000)
    try:
        assert tunnel.start() == "https://quiet-river-maple-stone.trycloudflare.com"
        assert tunnel.alive()
    finally:
        tunnel.stop()
    assert not tunnel.alive()


def test_tunnel_ignores_api_address_in_errors(tmp_path, monkeypatch):
    failing = (
        'ERR failed to request quick Tunnel: Post "https://api.trycloudflare.com/tunnel": dial tcp: no route\n'
        "ERR error=\"failed to unmarshal quick Tunnel\"\n"
    )
    monkeypatch.setattr(launch, "TUNNEL_TIMEOUT", 5.0)
    tunnel = launch.Tunnel(_fake_cloudflared(tmp_path, failing, stay_alive=False), 8000)
    assert tunnel.start() is None
    assert any("api.trycloudflare.com" in line for line in tunnel.log)


def test_cloudflared_asset_matches_platform(monkeypatch):
    cases = {
        ("Windows", "AMD64"): ("cloudflared-windows-amd64.exe", "cloudflared.exe"),
        ("Darwin", "arm64"): ("cloudflared-darwin-arm64.tgz", "cloudflared"),
        ("Darwin", "x86_64"): ("cloudflared-darwin-amd64.tgz", "cloudflared"),
        ("Linux", "x86_64"): ("cloudflared-linux-amd64", "cloudflared"),
        ("Linux", "aarch64"): ("cloudflared-linux-arm64", "cloudflared"),
    }
    for (system, machine), expected in cases.items():
        monkeypatch.setattr(launch.platform, "system", lambda s=system: s)
        monkeypatch.setattr(launch.platform, "machine", lambda m=machine: m)
        assert launch.cloudflared_asset() == expected


def test_connect_page_contains_qr_and_address():
    url = "https://quiet-river-maple-stone.trycloudflare.com/?key=AbC-123_xyz"
    html = launch.connect_page_html(url, public=True)
    assert "<svg" in html and "</svg>" in html
    assert url in html
    assert "4G/5G" in html


def test_free_port_skips_busy_port():
    import socket

    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        taken = busy.getsockname()[1]
        assert launch.free_port(taken) != taken


def test_app_key_is_created_once(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    monkeypatch.setattr(launch, "read_env_value", lambda name: read_env_value(name, env))
    monkeypatch.setattr(launch, "save_env_value", lambda name, value: save_env_value(name, value, env))
    first = launch.ensure_app_key()
    assert len(first) >= 16 and re.fullmatch(r"[A-Za-z0-9_-]+", first)
    assert launch.ensure_app_key() == first


# --- Limites gratuites de Groq ---------------------------------------------


def test_parse_delay_handles_all_units():
    assert groq.parse_delay("Please try again in 14m24.5s. Visit") == pytest.approx(864.5)
    assert groq.parse_delay("try again in 580ms.") == pytest.approx(0.58)
    assert groq.parse_delay("try again in 1h2m3s") == pytest.approx(3723)
    assert groq.parse_delay("rien à voir") is None


def _settings(tmp_path) -> Settings:
    return Settings(data_dir=tmp_path, groq_api_key="gsk_test", _env_file=None)


REAL_SLEEP = asyncio.sleep
REAL_ASYNC_CLIENT = httpx.AsyncClient


def _run_request(handler, settings, monkeypatch):
    monkeypatch.setattr(groq.asyncio, "sleep", lambda s: REAL_SLEEP(0))

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await groq.request(client, settings, "POST", "/chat/completions", json={})

    return asyncio.run(go())


def test_short_rate_limit_waits_then_succeeds(tmp_path, monkeypatch):
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, text='{"error":{"message":"Please try again in 2.1s."}}')
        return httpx.Response(200, json={"ok": True})

    assert _run_request(handler, _settings(tmp_path), monkeypatch) == {"ok": True}
    assert len(calls) == 2


def test_daily_quota_fails_fast_with_clear_message(tmp_path, monkeypatch):
    body = '{"error":{"message":"Rate limit reached on tokens per day (TPD): Limit 100000. Please try again in 14m24.5s."}}'
    with pytest.raises(groq.GroqQuotaExceeded, match="aujourd'hui.*14 min"):
        _run_request(lambda r: httpx.Response(429, text=body), _settings(tmp_path), monkeypatch)


def test_too_large_is_reported(tmp_path, monkeypatch):
    with pytest.raises(groq.GroqTooLarge):
        _run_request(lambda r: httpx.Response(413, text="Request too large"), _settings(tmp_path), monkeypatch)


def test_translation_switches_model_when_quota_is_exhausted(tmp_path, monkeypatch):
    used = []

    async def fake_request(client, settings, method, path, **kwargs):
        if path == "/models":
            return {"data": [{"id": "moonshotai/kimi-k2-instruct-0905"}, {"id": "llama-3.3-70b-versatile"}]}
        model = kwargs["json"]["model"]
        used.append(model)
        if model.startswith("moonshotai"):
            raise groq.GroqQuotaExceeded("quota", 429)
        lines = re.findall(r"^(\d+)\. (.*)$", kwargs["json"]["messages"][-1]["content"], flags=re.M)
        return {"choices": [{"message": {"content": "\n".join(f"{n}. FR {t}" for n, t in lines)}}]}

    groq.reset_cache()
    monkeypatch.setattr(groq, "request", fake_request)
    out = asyncio.run(translate.translate_lines(["سطر واحد", "سطر اثنان"], _settings(tmp_path)))
    groq.reset_cache()
    assert out == ["FR سطر واحد", "FR سطر اثنان"]
    assert used[0].startswith("moonshotai") and used[-1] == "llama-3.3-70b-versatile"


def test_translation_splits_batches_that_are_too_large(tmp_path, monkeypatch):
    refused, accepted = [], []

    async def fake_request(client, settings, method, path, **kwargs):
        if path == "/models":
            return {"data": [{"id": "llama-3.3-70b-versatile"}]}
        lines = re.findall(r"^(\d+)\. (.*)$", kwargs["json"]["messages"][-1]["content"], flags=re.M)
        if len(lines) > 2:
            refused.append(len(lines))
            raise groq.GroqTooLarge("trop gros", 413)
        accepted.append(len(lines))
        return {"choices": [{"message": {"content": "\n".join(f"{n}. FR {t}" for n, t in lines)}}]}

    groq.reset_cache()
    monkeypatch.setattr(groq, "request", fake_request)
    source = [f"ligne {i}" for i in range(7)]
    out = asyncio.run(translate.translate_lines(source, _settings(tmp_path)))
    groq.reset_cache()
    assert out == [f"FR ligne {i}" for i in range(7)]
    assert refused[0] == 7 and sum(accepted) == 7 and max(accepted) <= 2


def test_reasoning_option_is_dropped_if_refused(tmp_path, monkeypatch):
    payloads = []

    async def fake_request(client, settings, method, path, **kwargs):
        payloads.append(kwargs["json"])
        if "reasoning_effort" in kwargs["json"]:
            raise groq.GroqError("unknown parameter reasoning_effort", 400)
        return {"choices": [{"message": {"content": "1. Bonjour"}}]}

    monkeypatch.setattr(groq, "request", fake_request)
    reply = asyncio.run(translate._chat(None, _settings(tmp_path), "openai/gpt-oss-120b", "1. مرحبا"))
    assert reply == "1. Bonjour"
    assert "reasoning_effort" in payloads[0] and "reasoning_effort" not in payloads[1]


# --- Clé Groq collée depuis l'iPhone ---------------------------------------


@pytest.fixture
def server(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("APP_API_KEY", "motdepasse")
    monkeypatch.setenv("GROQ_API_KEY", "")
    env = tmp_path / ".env"
    monkeypatch.setattr(config, "ENV_FILE", env)
    config.get_settings.cache_clear()
    main = importlib.reload(importlib.import_module("backend.app.main"))
    monkeypatch.setattr(main, "save_env_value", lambda name, value: save_env_value(name, value, env))
    yield main, TestClient(main.app), env
    config.get_settings.cache_clear()


def test_setup_requires_app_password(server):
    _, client, _ = server
    assert client.post("/api/setup", json={"groq_api_key": "gsk_" + "x" * 20}).status_code == 401


def test_setup_saves_a_valid_key(server, monkeypatch):
    main, client, env = server

    async def ok(key, settings):
        assert key == "gsk_abcdefghijklmnop"  # espaces et retour à la ligne retirés
        return None

    monkeypatch.setattr(groq, "check_key", ok)
    assert client.get("/api/health").json()["groq_key"] is False
    response = client.post("/api/setup?key=motdepasse", json={"groq_api_key": "  gsk_abcdefgh\nijklmnop "})
    assert response.status_code == 200
    assert client.get("/api/health").json()["groq_key"] is True
    assert read_env_value("GROQ_API_KEY", env) == "gsk_abcdefghijklmnop"
    assert main.settings.groq_api_key == "gsk_abcdefghijklmnop"


def test_setup_rejects_a_refused_key(server, monkeypatch):
    _, client, env = server

    async def refused(key, settings):
        raise groq.GroqError("Cette clé est refusée par Groq.")

    monkeypatch.setattr(groq, "check_key", refused)
    response = client.post("/api/setup?key=motdepasse", json={"groq_api_key": "gsk_mauvaise_cle_123"})
    assert response.status_code == 400 and "refusée" in response.json()["detail"]
    assert read_env_value("GROQ_API_KEY", env) == ""


def test_check_key_reads_groq_answer(tmp_path, monkeypatch):
    settings = _settings(tmp_path)

    def run(status):
        def handler(request):
            assert request.headers["authorization"] == "Bearer gsk_essai"
            return httpx.Response(status, json={"data": []})

        monkeypatch.setattr(
            groq.httpx, "AsyncClient", lambda **kw: REAL_ASYNC_CLIENT(transport=httpx.MockTransport(handler), **kw)
        )
        return asyncio.run(groq.check_key("gsk_essai", settings))

    assert run(200) is None
    with pytest.raises(groq.GroqError, match="refusée"):
        run(401)


def test_installer_scripts_point_to_this_branch():
    root = Path(__file__).resolve().parents[1]
    for name in ("install.sh", "install.ps1"):
        content = (root / "installer" / name).read_text("utf-8")
        assert 'BRANCH="claude/modest-fermat-rl5v7d"' in content or '$Branch = "claude/modest-fermat-rl5v7d"' in content
        assert "codeload.github.com/$REPO" in content or "codeload.github.com/$Repo" in content


def test_stopped_tunnel_is_never_reopened(tmp_path):
    tunnel = launch.Tunnel(_fake_cloudflared(tmp_path, REAL_LOOKING_LOG, stay_alive=True), 8000)
    assert tunnel.start() is not None
    tunnel.stop()
    assert not tunnel.alive()
    assert tunnel.start() is None
    assert not tunnel.alive()


def test_same_link_resumes_the_running_job_and_video_is_not_cached(server):
    main, client, _ = server
    from backend.app.jobs import Job

    running = Job(id="encours", url="https://www.youtube.com/watch?v=abc", status="running")
    main.store.jobs[running.id] = running
    response = client.post("/api/jobs?key=motdepasse", json={"url": "https://www.youtube.com/watch?v=abc"})
    assert response.json() == {"id": "encours"}
    assert len(main.store.jobs) == 1

    done = Job(id="fini", url="https://youtu.be/z", status="done")
    main.store.jobs[done.id] = done
    folder = main.settings.job_dir(done.id)
    folder.mkdir(parents=True)
    (folder / "video.mp4").write_bytes(b"\x00" * 1000)
    (folder / "fr.vtt").write_text("WEBVTT\n", encoding="utf-8")
    for path in ("video.mp4", "fr.vtt"):
        answer = client.get(f"/api/jobs/fini/{path}?key=motdepasse")
        assert answer.status_code == 200
        assert answer.headers["cache-control"] == "no-store"
