"""Tests des briques déterministes : parsing des sous-titres, découpage, export."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.media import MediaError, is_supported, normalize_url  # noqa: E402
from backend.app.transcript import (  # noqa: E402
    Segment,
    format_clock,
    parse_json3,
    parse_subtitles,
    parse_vtt,
    to_srt,
)


# --- URLs ------------------------------------------------------------------


def test_normalize_extracts_url_from_shared_text():
    shared = "Regarde ça 😀 https://www.youtube.com/watch?v=abc123 , c'est fou"
    assert normalize_url(shared) == "https://www.youtube.com/watch?v=abc123"


def test_normalize_adds_scheme():
    assert normalize_url("youtu.be/xyz").startswith("https://")


def test_normalize_rejects_empty():
    with pytest.raises(MediaError):
        normalize_url("   ")


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/watch?v=1",
        "https://youtu.be/1",
        "https://www.facebook.com/reel/1",
        "https://fb.watch/abc/",
        "https://www.instagram.com/reel/xyz/",
    ],
)
def test_supported_hosts(url):
    assert is_supported(url)


def test_unsupported_host():
    assert not is_supported("https://exemple.invalide/video")


# --- Sous-titres -----------------------------------------------------------

VTT = """WEBVTT

00:00:01.000 --> 00:00:03.000
Hello everyone

00:00:03.000 --> 00:00:05.500
Hello everyone and welcome

00:00:05.500 --> 00:00:07.000
<c>to the show</c>
"""


def test_parse_vtt_deduplicates_rolling_captions():
    segments = parse_vtt(VTT)
    texts = [s.text for s in segments]
    assert texts == ["Hello everyone", "and welcome", "to the show"]
    assert segments[0].start == 1.0
    assert segments[1].end == 5.5


def test_parse_vtt_ignores_headers_and_cue_settings():
    content = "WEBVTT\n\nNOTE ceci est un commentaire\n\n00:00:00.000 --> 00:00:02.000 align:start position:10%\nBonjour\n"
    segments = parse_vtt(content)
    assert [s.text for s in segments] == ["Bonjour"]


def test_parse_json3():
    payload = (
        '{"events":[{"tStartMs":1500,"dDurationMs":2000,'
        '"segs":[{"utf8":"Bon"},{"utf8":"jour"}]},'
        '{"tStartMs":4000,"dDurationMs":1000,"segs":[{"utf8":"\\n"}]}]}'
    )
    segments = parse_json3(payload)
    assert len(segments) == 1
    assert segments[0].text == "Bonjour"
    assert segments[0].start == 1.5
    assert segments[0].end == 3.5


def test_parse_subtitles_detects_json_without_extension():
    payload = '{"events":[{"tStartMs":0,"dDurationMs":1000,"segs":[{"utf8":"Salut"}]}]}'
    assert [s.text for s in parse_subtitles(payload, "")] == ["Salut"]


def test_parse_srt_via_common_parser():
    srt = "1\n00:00:02,000 --> 00:00:04,000\nPremière ligne\n\n2\n00:00:04,000 --> 00:00:06,000\nSeconde ligne\n"
    segments = parse_subtitles(srt, "srt")
    assert [s.text for s in segments] == ["Première ligne", "Seconde ligne"]
    assert segments[0].start == 2.0


# --- Découpage en blocs ----------------------------------------------------








# --- Formatage et export ---------------------------------------------------


@pytest.mark.parametrize(
    "seconds,expected", [(0, "0:00"), (61, "1:01"), (3661, "1:01:01"), (599, "9:59")]
)
def test_format_clock(seconds, expected):
    assert format_clock(seconds) == expected


def test_to_srt():
    srt = to_srt([Segment(0, 1.5, "Bonjour"), Segment(1.5, 3, "Au revoir")])
    assert "00:00:00,000 --> 00:00:01,500" in srt
    assert srt.startswith("1\n")
    assert "Au revoir" in srt












# --- Choix de la piste de sous-titres ------------------------------------

from backend.app.media import _pick_track  # noqa: E402

FMT = [{"ext": "vtt", "url": "https://sub"}]


def test_manual_subtitles_prefer_spoken_arabic_over_french():
    tracks = {"fr": FMT, "en": FMT, "ar": FMT}
    assert _pick_track(tracks, ("ar",))[0] == "ar"


def test_manual_subtitles_fall_back_to_french_then_english():
    assert _pick_track({"en": FMT, "fr": FMT}, ("ar",))[0] == "fr"


def test_auto_captions_use_original_track_not_machine_translation():
    tracks = {"fr": FMT, "en": FMT, "ar-orig": FMT, "ar": FMT}
    assert _pick_track(tracks, ("ar",), automatic=True)[0] == "ar-orig"


def test_auto_captions_without_spoken_language_are_skipped():
    # Uniquement des traductions machine : mieux vaut transcrire l'audio.
    assert _pick_track({"fr": FMT, "en": FMT}, ("ar",), automatic=True) is None








# --- Traduction : préparation et mise en forme ------------------------------

from backend.app.groq import _pick  # noqa: E402
from backend.app.translate import (  # noqa: E402
    _batches,
    build_cues,
    parse_numbered,
    regroup,
    to_paragraphs,
)


def test_regroup_merges_short_fragments():
    fragments = [Segment(0, 0.8, "بسم"), Segment(0.8, 1.6, "الله"), Segment(1.6, 3, "الرحمن الرحيم.")]
    merged = regroup(fragments)
    assert len(merged) == 1
    assert merged[0].text == "بسم الله الرحمن الرحيم."
    assert (merged[0].start, merged[0].end) == (0, 3)


def test_regroup_keeps_long_sentences_apart():
    a = Segment(0, 4, "Une première phrase assez longue pour tenir seule.")
    b = Segment(4, 8, "Une seconde phrase tout aussi longue que la première.")
    assert len(regroup([a, b])) == 2


def test_regroup_never_exceeds_cue_limits():
    words = [Segment(i * 0.5, i * 0.5 + 0.5, "كلمة") for i in range(60)]
    for cue in regroup(words):
        assert cue.end - cue.start <= 7.0
        assert len(cue.text) <= 84


def test_parse_numbered_tolerates_formats_and_thinking():
    reply = "<think>je réfléchis</think>\n1. Bonjour\n2) Au revoir\n3 - **Merci**\nbruit\n9. hors limite"
    assert parse_numbered(reply, 3) == {1: "Bonjour", 2: "Au revoir", 3: "Merci"}


def test_batches_cover_every_line_once():
    lines = ["x" * 300] * 30
    batches = _batches(lines)
    covered = [i for start, end in batches for i in range(start, end)]
    assert covered == list(range(30))
    assert all(sum(len(lines[i]) for i in range(s, e)) <= 2500 + 300 for s, e in batches)


def test_build_cues_splits_long_lines_and_keeps_timing():
    seg = Segment(10, 16, "x")
    long_fr = "Ceci est une phrase française assez longue, qui dépasse la limite, et doit donc être coupée en deux sous-titres."
    cues = build_cues([seg], [long_fr])
    assert len(cues) == 2
    assert cues[0].start == 10 and abs(cues[-1].end - 16) < 0.01
    assert all(len(c.text) <= 84 for c in cues)
    assert " ".join(c.text for c in cues) == long_fr


def test_paragraphs_break_on_pauses():
    segs = [Segment(0, 2, "a"), Segment(2, 4, "b"), Segment(10, 12, "c")]
    assert to_paragraphs(segs, ["Un.", "Deux.", "Trois."]) == "Un. Deux.\n\nTrois."


def test_model_choice_follows_preferences_then_family():
    available = ["whisper-large-v3-turbo", "llama-3.3-70b-versatile", "llama-guard-4"]
    assert _pick(("whisper-large-v3", "whisper-large-v3-turbo"), available, speech=True) == "whisper-large-v3-turbo"
    assert _pick(("absent",), available, speech=False) == "llama-3.3-70b-versatile"


# --- Téléchargement : choix du format et préparation pour l'iPhone ----------

import re  # noqa: E402
import subprocess  # noqa: E402

from yt_dlp import YoutubeDL  # noqa: E402

from backend.app import media  # noqa: E402
from backend.app.config import Settings  # noqa: E402


def _fmt(fid, ext, vcodec, acodec, w=None, h=None, tbr=None):
    return {"format_id": fid, "url": f"https://x/{fid}", "ext": ext, "vcodec": vcodec,
            "acodec": acodec, "width": w, "height": h, "tbr": tbr, "protocol": "https"}


def _chosen(formats):
    info = {"id": "x", "title": "t", "extractor": "generic", "extractor_key": "Generic",
            "webpage_url": "https://x", "formats": formats}
    with YoutubeDL({"format": media.video_format(1280), "quiet": True, "simulate": True}) as ydl:
        result = ydl.process_ie_result(info, download=False)
    return [f["format_id"] for f in (result.get("requested_formats") or [result])]


def test_format_keeps_720p_for_vertical_videos():
    # YouTube Short 1080x1920 : on veut la version 720x1280, pas 360x640.
    short = [_fmt("137", "mp4", "avc1.640028", "none", 1080, 1920, 4000),
             _fmt("136", "mp4", "avc1.4d401f", "none", 720, 1280, 2000),
             _fmt("134", "mp4", "avc1.4d401e", "none", 360, 640, 600),
             _fmt("140", "m4a", "none", "mp4a.40.2", tbr=128)]
    assert _chosen(short) == ["136", "140"]


def test_format_prefers_h264_720p_for_landscape_videos():
    landscape = [_fmt("137", "mp4", "avc1.640028", "none", 1920, 1080, 4000),
                 _fmt("247", "webm", "vp9", "none", 1280, 720, 1500),
                 _fmt("136", "mp4", "avc1.4d401f", "none", 1280, 720, 2000),
                 _fmt("140", "m4a", "none", "mp4a.40.2", tbr=128),
                 _fmt("251", "webm", "none", "opus", tbr=130)]
    assert _chosen(landscape) == ["136", "140"]


def test_format_picks_h264_on_tiktok_and_unknown_codecs_on_facebook():
    tiktok = [_fmt("h265", "mp4", "h265", "aac", 1080, 1920, 3000),
              _fmt("h264", "mp4", "h264", "aac", 720, 1280, 1500)]
    assert _chosen(tiktok) == ["h264"]
    facebook = [_fmt("sd", "mp4", None, None, tbr=800), _fmt("hd", "mp4", None, None, tbr=2000)]
    assert _chosen(facebook) == ["hd"]


FFMPEG = media.ffmpeg_path()


def _make_clip(path, *, size="1080x1920", vcodec="libvpx-vp9", acodec="libopus", audio=True):
    cmd = [FFMPEG, "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size={size}:rate=25:duration=1"]
    if audio:
        cmd += ["-f", "lavfi", "-i", "sine=duration=1"]
    cmd += ["-c:v", vcodec]
    if vcodec == "libvpx-vp9":
        cmd += ["-deadline", "realtime"]
    if audio:
        cmd += ["-c:a", acodec]
    subprocess.run(cmd + [str(path)], check=True)


class _FakeYDL:
    """Remplace yt-dlp : « télécharge » un fichier préparé à l'avance."""

    source: Path | None = None

    def __init__(self, options):
        self.target = Path(options["outtmpl"].replace("%(ext)s", self.source.suffix.lstrip(".")))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def extract_info(self, url, download):
        self.target.write_bytes(self.source.read_bytes())


def _download(tmp_path, monkeypatch, source):
    _FakeYDL.source = source
    monkeypatch.setattr(media, "YoutubeDL", _FakeYDL)
    dest = tmp_path / "job" / "video.mp4"
    media._download_video_sync("https://x", dest, Settings(data_dir=tmp_path, _env_file=None))
    return dest


def _faststart(path):
    data = path.read_bytes()
    return data.find(b"moov") < data.find(b"mdat")


def test_vp9_vertical_video_is_converted_for_iphone(tmp_path, monkeypatch):
    source = tmp_path / "src.webm"
    _make_clip(source)
    dest = _download(tmp_path, monkeypatch, source)
    assert media._streams(dest) == {"video": {"h264"}, "audio": {"aac"}}
    probe = subprocess.run([FFMPEG, "-hide_banner", "-i", str(dest)], capture_output=True, text=True).stderr
    assert re.search(r"Video: h264.*? 720x1280", probe)
    assert _faststart(dest)
    assert sorted(p.name for p in dest.parent.iterdir()) == ["video.mp4"]


def test_h264_video_is_only_remuxed(tmp_path, monkeypatch):
    source = tmp_path / "src.mp4"
    _make_clip(source, size="640x360", vcodec="libx264", acodec="aac")
    dest = _download(tmp_path, monkeypatch, source)
    assert media._streams(dest) == {"video": {"h264"}, "audio": {"aac"}}
    assert _faststart(dest)


def test_video_without_sound_is_refused_clearly(tmp_path, monkeypatch):
    source = tmp_path / "src.mp4"
    _make_clip(source, size="640x360", vcodec="libx264", audio=False)
    with pytest.raises(MediaError, match="pas de son"):
        _download(tmp_path, monkeypatch, source)
