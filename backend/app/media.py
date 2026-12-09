"""Extraction média : métadonnées, sous-titres et audio via yt-dlp + ffmpeg."""

from __future__ import annotations

import asyncio
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import httpx
from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

from .config import Settings
from .transcript import Segment, Transcript, parse_subtitles

SUPPORTED_HOSTS = (
    "youtube.com",
    "youtu.be",
    "m.youtube.com",
    "music.youtube.com",
    "facebook.com",
    "fb.watch",
    "fb.com",
    "m.facebook.com",
    "instagram.com",
    "instagr.am",
    "tiktok.com",
    "x.com",
    "twitter.com",
    "vimeo.com",
    "dailymotion.com",
)

# Ordre de préférence des formats de sous-titres.
SUBTITLE_EXTS = ("json3", "vtt", "srt", "srv3", "srv1")


class MediaError(RuntimeError):
    """Erreur « attendue » que l'on peut montrer telle quelle à l'utilisateur."""


@dataclass
class VideoInfo:
    url: str
    title: str
    duration: float | None
    uploader: str | None
    thumbnail: str | None
    extractor: str
    webpage_url: str
    subtitles: dict
    automatic_captions: dict
    raw: dict


def normalize_url(raw: str) -> str:
    url = (raw or "").strip()
    if not url:
        raise MediaError("Aucun lien fourni.")
    # Les partages iOS collent parfois du texte autour du lien.
    match = re.search(r"https?://\S+", url)
    if match:
        url = match.group(0).rstrip(".,;)]\"'")
    elif not url.startswith("http"):
        url = "https://" + url
    parsed = urlparse(url)
    if not parsed.netloc:
        raise MediaError("Ce lien ne semble pas valide.")
    return url


def is_supported(url: str) -> bool:
    host = (urlparse(url).netloc or "").lower().removeprefix("www.")
    return any(host == h or host.endswith("." + h) for h in SUPPORTED_HOSTS)


def _deno_config() -> dict:
    """Chemin du deno installé par pip (il n'est pas forcément dans le PATH)."""
    try:
        import deno

        return {"path": deno.find_deno_bin()}
    except Exception:
        return {}


def _ydl_options(settings: Settings, **extra) -> dict:
    options: dict = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "noprogress": True,
        "skip_download": True,
        "extract_flat": False,
        "socket_timeout": 30,
        "retries": 3,
    }
    # YouTube exige un moteur JavaScript : deno (installé avec les dépendances),
    # sinon node ou bun s'ils sont présents sur la machine.
    options["js_runtimes"] = {"deno": _deno_config(), "node": {}, "bun": {}}
    if settings.ytdlp_cookies_file:
        options["cookiefile"] = settings.ytdlp_cookies_file
    if settings.ytdlp_cookies_from_browser:
        options["cookiesfrombrowser"] = (settings.ytdlp_cookies_from_browser,)
    options.update(extra)
    return options


def _friendly_download_error(exc: Exception) -> MediaError:
    message = str(exc)
    lowered = message.lower()
    if "login" in lowered or "cookies" in lowered or "rate-limit" in lowered:
        return MediaError(
            "La plateforme demande d'être connecté pour cette vidéo. Sur l'ordinateur, "
            "ouvre le fichier Traducteur/.env, ajoute la ligne "
            "YTDLP_COOKIES_FROM_BROWSER=firefox (ou chrome, safari, edge : le navigateur "
            "où tu es connecté à ce site), puis relance le Traducteur."
        )
    if "unsupported url" in lowered:
        return MediaError("Ce site n'est pas pris en charge.")
    if "video unavailable" in lowered or "not available" in lowered:
        return MediaError("La vidéo est indisponible (supprimée, privée ou géobloquée).")
    if "unable to download webpage" in lowered:
        return MediaError("Impossible de joindre la plateforme. Réessaie dans un instant.")
    # On garde la dernière ligne utile de yt-dlp.
    tail = message.strip().splitlines()[-1][:300]
    return MediaError(f"Échec de l'extraction : {tail}")


def _probe_sync(url: str, settings: Settings) -> VideoInfo:
    with YoutubeDL(_ydl_options(settings)) as ydl:
        try:
            info = ydl.extract_info(url, download=False)
        except DownloadError as exc:  # pragma: no cover - dépend du réseau
            raise _friendly_download_error(exc) from exc
    if info is None:
        raise MediaError("Aucune vidéo trouvée derrière ce lien.")
    if info.get("_type") == "playlist":
        entries = [e for e in (info.get("entries") or []) if e]
        if not entries:
            raise MediaError("Ce lien pointe vers une playlist vide.")
        info = entries[0]
    return VideoInfo(
        url=url,
        title=info.get("title") or "Vidéo sans titre",
        duration=info.get("duration"),
        uploader=info.get("uploader") or info.get("channel") or info.get("uploader_id"),
        thumbnail=info.get("thumbnail"),
        extractor=info.get("extractor_key") or info.get("extractor") or "inconnu",
        webpage_url=info.get("webpage_url") or url,
        subtitles=info.get("subtitles") or {},
        automatic_captions=info.get("automatic_captions") or {},
        raw=info,
    )


async def probe(url: str, settings: Settings) -> VideoInfo:
    return await asyncio.to_thread(_probe_sync, url, settings)


# --------------------------------------------------------------------------
# Sous-titres
# --------------------------------------------------------------------------


def _pick_track(
    tracks: dict, preferred: tuple[str, ...] = (), *, automatic: bool = False
) -> tuple[str, dict] | None:
    """Choisit la piste de sous-titres à transcrire.

    Priorité à la langue réellement parlée : traduire une traduction fait perdre
    du sens. Sur YouTube, les sous-titres automatiques existent dans toutes les
    langues mais une seule est issue de la parole (suffixe « -orig ») ; les
    autres sont des traductions machine qu'il faut éviter.
    """
    if not tracks:
        return None

    def normalized(code: str) -> str:
        return code.split("-")[0].lower()

    available = {lang: formats for lang, formats in tracks.items() if formats}
    if not available:
        return None

    if automatic:
        for lang, formats in available.items():
            if lang.lower().endswith("-orig"):
                return lang, formats

    wanted = [code for code in preferred if code]
    # Pistes manuelles : on accepte ensuite le français ou l'anglais publiés par
    # l'auteur. Pistes automatiques : uniquement la langue parlée, sinon on
    # préfère transcrire l'audio.
    if not automatic:
        wanted += ["fr", "en"]
    for code in wanted:
        for lang, formats in available.items():
            if normalized(lang) == code:
                return lang, formats
    if automatic and wanted:
        return None
    return next(iter(available.items()))


async def fetch_subtitles(
    info: VideoInfo, settings: Settings, *, automatic: bool
) -> Transcript | None:
    tracks = info.automatic_captions if automatic else info.subtitles
    spoken = (info.raw.get("language") or "").split("-")[0].lower()
    preferred = tuple(dict.fromkeys(c for c in (settings.source_lang, spoken) if c))
    picked = _pick_track(tracks, preferred, automatic=automatic)
    if not picked:
        return None
    lang, formats = picked

    by_ext = {f.get("ext"): f for f in formats if f.get("url")}
    chosen = next((by_ext[ext] for ext in SUBTITLE_EXTS if ext in by_ext), None)
    if chosen is None:
        chosen = next((f for f in formats if f.get("url")), None)
    if chosen is None:
        return None

    headers = dict(info.raw.get("http_headers") or {})
    try:
        async with httpx.AsyncClient(timeout=settings.http_timeout, follow_redirects=True) as client:
            response = await client.get(chosen["url"], headers=headers)
            response.raise_for_status()
            content = response.text
    except httpx.HTTPError:
        return None

    segments = parse_subtitles(content, chosen.get("ext", ""))
    if not segments:
        return None
    return Transcript(
        segments=segments,
        language=lang.split("-")[0].lower(),
        source="auto-captions" if automatic else "subtitles",
    )


# --------------------------------------------------------------------------
# Audio
# --------------------------------------------------------------------------


def ffmpeg_path() -> str:
    """ffmpeg du système s'il existe, sinon celui fourni par le paquet imageio-ffmpeg."""
    path = shutil.which("ffmpeg")
    if path:
        return path
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:  # pragma: no cover - dépend de l'installation
        raise MediaError("ffmpeg est introuvable. Relance le script d'installation.") from exc


def video_format(side: int) -> str:
    """Sélecteur yt-dlp : H.264 (lisible sur iPhone sans conversion), au plus `side`
    pixels de côté — 1280 garde la qualité 720p en paysage comme en vertical."""
    box = f"[width<=?{side}][height<=?{side}]"
    h264 = "[vcodec~='^(avc|h264)']"
    return f"bv*{h264}{box}+ba[ext=m4a]/b{h264}{box}/bv*{box}+ba/b{box}/bv*+ba/b"


def scale_filter(side: int) -> str:
    """Réduit la vidéo pour tenir dans un carré de `side` pixels (dimensions paires)."""
    return (
        f"scale='min({side},iw)':'min({side},ih)'"
        ":force_original_aspect_ratio=decrease:force_divisible_by=2"
    )


def _download_video_sync(url: str, dest: Path, settings: Settings) -> Path:
    """Télécharge la vidéo en MP4 (H.264 de préférence : lisible partout, iPhone compris)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    side = settings.max_video_side
    options = _ydl_options(
        settings,
        skip_download=False,
        format=video_format(side),
        merge_output_format="mp4",
        ffmpeg_location=ffmpeg_path(),
        outtmpl=str(dest.parent / "download.%(ext)s"),
    )
    with YoutubeDL(options) as ydl:
        try:
            ydl.extract_info(url, download=True)
        except DownloadError as exc:  # pragma: no cover - dépend du réseau
            raise _friendly_download_error(exc) from exc

    files = sorted(dest.parent.glob("download.*"), key=lambda p: p.stat().st_size, reverse=True)
    if not files:
        raise MediaError("Le téléchargement de la vidéo a échoué.")
    source = files[0]

    streams = _streams(source)
    if not streams["audio"]:
        raise MediaError("Cette vidéo n'a pas de son : il n'y a rien à traduire.")

    ffmpeg = ffmpeg_path()
    has_video = bool(streams["video"])
    maps = (["-map", "0:v:0"] if has_video else []) + ["-map", "0:a:0"]
    playable = streams["video"] <= {"h264"} and streams["audio"] <= {"aac", "mp3"}
    if playable:
        # Simple réécriture du conteneur : l'index passe en tête du fichier,
        # l'iPhone peut commencer la lecture sans tout télécharger.
        try:
            _run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(source),
                  *maps, "-c", "copy", "-movflags", "+faststart", str(dest)])
        except MediaError:
            playable = False
    if not playable:
        # Codec exotique (VP9, AV1, Opus…) : conversion pour rester lisible partout.
        video_args = (
            ["-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p",
             "-vf", scale_filter(side)]
            if has_video
            else []
        )
        _run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(source),
              *maps, *video_args, "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(dest)])
    source.unlink(missing_ok=True)
    for leftover in dest.parent.glob("download.*"):
        leftover.unlink(missing_ok=True)
    return dest


def _streams(path: Path) -> dict[str, set[str]]:
    """Codecs des flux vidéo et audio d'un fichier, lus dans la sortie de `ffmpeg -i`."""
    result = subprocess.run(
        [ffmpeg_path(), "-hide_banner", "-i", str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    found: dict[str, set[str]] = {"video": set(), "audio": set()}
    for kind, codec in re.findall(r"Stream #\S+.*?: (Video|Audio): (\w+)", result.stderr):
        # Les pochettes d'album (mjpeg/png en « attached pic ») ne sont pas de la vidéo.
        if kind == "Video" and codec in ("mjpeg", "png"):
            continue
        found[kind.lower()].add(codec)
    return found


async def download_video(url: str, dest: Path, settings: Settings) -> Path:
    return await asyncio.to_thread(_download_video_sync, url, dest, settings)


def _run(cmd: list[str]) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        tail = (result.stderr or "").strip().splitlines()[-3:]
        raise MediaError("ffmpeg a échoué : " + " ".join(tail)[:300])


def _prepare_chunks_sync(
    source: Path, workdir: Path, settings: Settings
) -> list[tuple[Path, float]]:
    """Convertit en opus mono 16 kHz puis découpe en tranches régulières."""
    ffmpeg = ffmpeg_path()
    chunks_dir = workdir / "chunks"
    chunks_dir.mkdir(exist_ok=True)

    normalized = workdir / "audio.ogg"
    _run(
        [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(source),
            "-vn", "-ac", "1", "-ar", "16000",
            "-c:a", "libopus", "-b:a", settings.audio_bitrate,
            str(normalized),
        ]
    )

    _run(
        [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(normalized),
            "-f", "segment",
            "-segment_time", str(settings.chunk_seconds),
            "-c", "copy",
            str(chunks_dir / "part_%04d.ogg"),
        ]
    )

    parts = sorted(chunks_dir.glob("part_*.ogg"))
    if not parts:
        return [(normalized, 0.0)]
    return [(part, index * settings.chunk_seconds) for index, part in enumerate(parts)]


async def prepare_chunks(
    source: Path, workdir: Path, settings: Settings
) -> list[tuple[Path, float]]:
    return await asyncio.to_thread(_prepare_chunks_sync, source, workdir, settings)


def merge_segments(parts: list[tuple[list[Segment], float]]) -> list[Segment]:
    """Recolle les segments des tranches audio en décalant les horodatages."""
    merged: list[Segment] = []
    for segments, offset in parts:
        for seg in segments:
            merged.append(Segment(seg.start + offset, seg.end + offset, seg.text))
    return merged
