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
