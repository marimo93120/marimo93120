"""Modèle de transcription + parseurs de sous-titres (VTT, SRT, json3)."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field


@dataclass
class Segment:
    start: float
    end: float
    text: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Transcript:
    segments: list[Segment] = field(default_factory=list)
    language: str | None = None
    # "subtitles" (sous-titres publiés), "auto-captions" ou "audio" (Whisper)
    source: str = "audio"

    @property
    def text(self) -> str:
        return " ".join(s.text.strip() for s in self.segments if s.text.strip())

    @property
    def duration(self) -> float:
        return self.segments[-1].end if self.segments else 0.0

    def to_dict(self) -> dict:
        return {
            "language": self.language,
            "source": self.source,
            "text": self.text,
            "segments": [s.to_dict() for s in self.segments],
        }


# --------------------------------------------------------------------------
# Utilitaires de temps
# --------------------------------------------------------------------------

_TS = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})")


def parse_timestamp(value: str) -> float:
    m = _TS.search(value)
    if not m:
        return 0.0
    hours, minutes, seconds, millis = m.groups()
    return (
        int(hours or 0) * 3600
        + int(minutes) * 60
        + int(seconds)
        + int(millis.ljust(3, "0")) / 1000
    )


def format_timestamp(seconds: float, separator: str = ",") -> str:
    seconds = max(0.0, seconds)
    hours, rest = divmod(int(seconds), 3600)
    minutes, secs = divmod(rest, 60)
    millis = int(round((seconds - int(seconds)) * 1000))
    return f"{hours:02d}:{minutes:02d}:{secs:02d}{separator}{millis:03d}"


def format_clock(seconds: float) -> str:
    """Horodatage court pour l'affichage : 3:07 ou 1:03:07."""
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


# --------------------------------------------------------------------------
# Nettoyage du texte des sous-titres
# --------------------------------------------------------------------------

_TAGS = re.compile(r"<[^>]+>")
_CUE_SETTINGS = re.compile(r"\s+(align|position|size|line|vertical):\S+")


def clean_cue_text(raw: str) -> str:
    text = _TAGS.sub("", raw)
    text = text.replace("&nbsp;", " ")
    text = (
        text.replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&#39;", "'")
        .replace("&quot;", '"')
    )
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _dedupe(cues: list[Segment]) -> list[Segment]:
    """Supprime la répétition « en rouleau » des sous-titres automatiques.

    YouTube publie chaque ligne deux fois : une version partielle puis la
    version complète qui reprend la précédente. On ne garde que le texte neuf.
    """
    out: list[Segment] = []
    last = ""
    for cue in cues:
        text = cue.text
        if not text:
            continue
        if text == last:
            continue
        if last and text.startswith(last):
            new = text[len(last) :].strip()
            last = text
            if not new:
                continue
            text = new
        elif last and last.endswith(text):
            # Fragment déjà couvert par la ligne précédente.
            continue
        else:
            last = text
        out.append(Segment(cue.start, cue.end, text))
    return out


# --------------------------------------------------------------------------
# Parseurs
# --------------------------------------------------------------------------


def parse_vtt(content: str) -> list[Segment]:
    cues: list[Segment] = []
    blocks = re.split(r"\n\s*\n", content.replace("\r\n", "\n").strip())
    for block in blocks:
        lines = [line for line in block.split("\n") if line.strip()]
        if not lines:
            continue
        if lines[0].startswith("WEBVTT") or lines[0].startswith(("NOTE", "STYLE", "REGION")):
            continue
        arrow_index = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if arrow_index is None:
            continue
        timing = _CUE_SETTINGS.sub("", lines[arrow_index])
        start_raw, _, end_raw = timing.partition("-->")
        text = clean_cue_text(" ".join(lines[arrow_index + 1 :]))
        if not text:
            continue
        cues.append(Segment(parse_timestamp(start_raw), parse_timestamp(end_raw), text))
    return _dedupe(cues)


def parse_srt(content: str) -> list[Segment]:
    # La structure d'un SRT est compatible avec notre parseur VTT.
    return parse_vtt(content)


def parse_json3(content: str) -> list[Segment]:
    data = json.loads(content)
    cues: list[Segment] = []
    for event in data.get("events") or []:
        segs = event.get("segs")
        if not segs:
            continue
        text = clean_cue_text("".join(seg.get("utf8", "") for seg in segs))
        if not text:
            continue
        start = (event.get("tStartMs") or 0) / 1000
        end = start + (event.get("dDurationMs") or 0) / 1000
        cues.append(Segment(start, end, text))
    return _dedupe(cues)


def parse_subtitles(content: str, ext: str) -> list[Segment]:
    ext = (ext or "").lower()
    if ext == "json3" or content.lstrip().startswith("{"):
        return parse_json3(content)
    if ext == "srt":
        return parse_srt(content)
    return parse_vtt(content)


# --------------------------------------------------------------------------
# Export
# --------------------------------------------------------------------------


def to_srt(segments: list[Segment]) -> str:
    lines = []
    for index, seg in enumerate(segments, start=1):
        lines.append(str(index))
        lines.append(f"{format_timestamp(seg.start)} --> {format_timestamp(seg.end)}")
        lines.append(seg.text)
        lines.append("")
    return "\n".join(lines)


def to_vtt(segments: list[Segment]) -> str:
    lines = ["WEBVTT", ""]
    for seg in segments:
        lines.append(
            f"{format_timestamp(seg.start, '.')} --> {format_timestamp(seg.end, '.')}"
        )
        lines.append(seg.text)
        lines.append("")
    return "\n".join(lines)
