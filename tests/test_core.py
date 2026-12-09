"""Tests des briques déterministes : parsing des sous-titres, découpage, export."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.media import MediaError, is_supported, normalize_url  # noqa: E402
from backend.app.pipeline import render_export  # noqa: E402
from backend.app.transcript import (  # noqa: E402
    Segment,
    format_clock,
    parse_json3,
    parse_subtitles,
    parse_vtt,
    to_srt,
)
from backend.app.translate import build_blocks  # noqa: E402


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


def test_build_blocks_respects_size_and_sentences():
    segments = [Segment(i, i + 1, "phrase numéro %d." % i) for i in range(40)]
    blocks = build_blocks(segments, max_chars=100)
    assert len(blocks) > 1
    assert all(len(b.source) <= 220 for b in blocks)
    # Rien ne doit être perdu.
    rebuilt = " ".join(b.source for b in blocks)
    assert rebuilt.count("phrase numéro") == 40
    assert blocks[0].start == 0.0
    assert blocks[-1].end == 40.0


def test_build_blocks_single_short_input():
    blocks = build_blocks([Segment(0, 2, "Court.")])
    assert len(blocks) == 1
    assert blocks[0].source == "Court."


def test_build_blocks_empty():
    assert build_blocks([]) == []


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


RESULT = {
    "video": {"title": "Title", "title_fr": "Titre", "url": "https://x/1", "uploader": "Chaîne", "duration_label": "2:00"},
    "transcript": {"text": "original text"},
    "french": {
        "text": "Bonjour\n\nAu revoir",
        "summary": "**En bref :** test.",
        "blocks": [
            {"start": 0, "end": 2, "timecode": "0:00", "source": "hi", "fr": "Bonjour"},
            {"start": 2, "end": 4, "timecode": "0:02", "source": "bye", "fr": "Au revoir"},
        ],
    },
}


def test_export_txt():
    content, media_type = render_export(RESULT, "txt")
    assert content == "Bonjour\n\nAu revoir"
    assert "text/plain" in media_type


def test_export_original_is_split_in_passages():
    assert render_export(RESULT, "original")[0] == "hi\n\nbye"


def test_export_original_without_blocks_falls_back_to_transcript():
    result = {**RESULT, "french": {"blocks": []}}
    assert render_export(result, "original")[0] == "original text"


def test_export_bilingual_pairs_source_and_translation():
    content, _ = render_export(RESULT, "bilingual")
    assert "[0:00]\nhi\nBonjour" in content
    assert "[0:02]\nbye\nAu revoir" in content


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


def test_export_srt_uses_translation():
    content, media_type = render_export(RESULT, "srt")
    assert "Bonjour" in content and "00:00:00,000 --> 00:00:02,000" in content
    assert "subrip" in media_type


def test_export_markdown_has_title_and_summary():
    content, _ = render_export(RESULT, "md")
    assert content.startswith("# Titre")
    assert "## Résumé" in content
    assert "**[0:02]** Au revoir" in content


def test_export_timecoded():
    content, _ = render_export(RESULT, "timecoded")
    assert "[0:00] Bonjour" in content
