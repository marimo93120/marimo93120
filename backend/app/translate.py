"""Traduction française de la transcription, via l'API Claude d'Anthropic."""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from typing import Awaitable, Callable

import httpx

from .config import Settings
from .transcript import Segment, Transcript

ProgressCb = Callable[[float, str], Awaitable[None]] | None

BLOCK_CHARS = 1400
CONTEXT_CHARS = 400
MAX_PARALLEL = 3
RETRYABLE_STATUS = {408, 409, 429, 500, 502, 503, 504, 529}

SYSTEM_TRANSLATE = """Tu es traducteur professionnel vers le français.
On te donne la transcription d'une vidéo, découpée en blocs successifs.

Règles :
- Traduis en français naturel et fluide, pas en mot-à-mot.
- Rends le texte lisible : ponctuation, majuscules, paragraphes courts.
- Corrige les évidentes erreurs de transcription phonétique quand le sens est clair.
- Garde les noms propres, marques, chiffres et unités tels quels.
- Conserve le registre de langue de l'orateur (familier reste familier).
- Ne résume pas, n'ajoute rien, ne commente pas.
- Réponds UNIQUEMENT avec la traduction du bloc courant, sans préambule."""

SYSTEM_CLEANUP = """Tu es rédacteur professionnel francophone.
On te donne la transcription brute d'une vidéo déjà en français, découpée en blocs.

Règles :
- Restitue le texte avec une ponctuation et une mise en forme correctes.
- Corrige les évidentes erreurs de transcription, garde les mots de l'orateur.
- Ne résume pas, ne reformule pas, n'ajoute rien, ne commente pas.
- Réponds UNIQUEMENT avec le texte mis au propre du bloc courant."""

SYSTEM_SUMMARY = """Tu résumes le contenu d'une vidéo pour un lecteur francophone pressé.
Réponds en français, en markdown, avec exactement cette structure :

**En bref :** une phrase.

**Points clés :**
- 3 à 6 puces factuelles.

Pas d'introduction, pas de conclusion, pas de commentaire sur la vidéo elle-même."""


class TranslationError(RuntimeError):
    pass


@dataclass
class Block:
    start: float
    end: float
    source: str
    translated: str = ""


def build_blocks(segments: list[Segment], max_chars: int = BLOCK_CHARS) -> list[Block]:
    """Regroupe les segments en blocs d'environ `max_chars`, coupés aux phrases."""
    blocks: list[Block] = []
    buffer: list[str] = []
    start = segments[0].start if segments else 0.0
    end = start

    for seg in segments:
        text = seg.text.strip()
        if not text:
            continue
        if not buffer:
            start = seg.start
        buffer.append(text)
        end = seg.end
        joined = " ".join(buffer)
        long_enough = len(joined) >= max_chars
        sentence_end = len(joined) >= max_chars * 0.6 and re.search(r"[.!?…][\"')\]]?$", text)
        if long_enough or sentence_end:
            blocks.append(Block(start, end, joined))
            buffer = []

    if buffer:
        blocks.append(Block(start, end, " ".join(buffer)))
    return blocks


async def _call_claude(
    client: httpx.AsyncClient,
    settings: Settings,
    *,
    system: str,
    user: str,
    max_tokens: int,
) -> str:
    payload = {
        "model": settings.translation_model,
        "max_tokens": max_tokens,
        "temperature": 0.2,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    headers = {
        "x-api-key": settings.anthropic_api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    url = f"{settings.anthropic_base_url.rstrip('/')}/v1/messages"

    last_error: Exception | None = None
    for attempt in range(4):
        try:
            response = await client.post(url, headers=headers, json=payload)
            if response.status_code in RETRYABLE_STATUS:
                raise httpx.HTTPStatusError(
                    f"HTTP {response.status_code}", request=response.request, response=response
                )
            if response.status_code in (401, 403):
                raise TranslationError(
                    "Clé API Anthropic refusée. Vérifie ANTHROPIC_API_KEY."
                )
            if response.status_code >= 400:
                raise TranslationError(
                    f"Traduction refusée ({response.status_code}) : {response.text[:300]}"
                )
            data = response.json()
            parts = [
                block.get("text", "")
                for block in data.get("content", [])
                if block.get("type") == "text"
            ]
            return "".join(parts).strip()
        except (httpx.HTTPError, httpx.HTTPStatusError) as exc:
            last_error = exc
            if attempt == 3:
                break
            await asyncio.sleep(2**attempt)

    raise TranslationError(f"Le service de traduction ne répond pas ({last_error}).")


def _user_prompt(block: Block, previous: Block | None, index: int, total: int) -> str:
    parts = [f"Bloc {index + 1} sur {total}."]
    if previous is not None:
        tail = previous.source[-CONTEXT_CHARS:]
        parts.append(f"\nContexte (fin du bloc précédent, à NE PAS retraduire) :\n<<<{tail}>>>")
    parts.append(f"\nBloc à traiter :\n<<<{block.source}>>>")
    return "\n".join(parts)


async def translate_transcript(
    transcript: Transcript,
    settings: Settings,
    progress: ProgressCb = None,
    progress_range: tuple[float, float] = (0.0, 1.0),
) -> list[Block]:
    if not settings.anthropic_api_key:
        raise TranslationError("Aucune clé ANTHROPIC_API_KEY configurée.")

    blocks = build_blocks(transcript.segments)
    if not blocks:
        raise TranslationError("Transcription vide, rien à traduire.")

    already_french = (transcript.language or "").lower().startswith("fr")
    system = SYSTEM_CLEANUP if already_french else SYSTEM_TRANSLATE

    low, high = progress_range
    done = 0
    lock = asyncio.Lock()
    semaphore = asyncio.Semaphore(MAX_PARALLEL)

    async with httpx.AsyncClient(timeout=httpx.Timeout(settings.http_timeout, read=300.0)) as client:

        async def run(index: int, block: Block) -> None:
            nonlocal done
            previous = blocks[index - 1] if index > 0 else None
            async with semaphore:
                text = await _call_claude(
                    client,
                    settings,
                    system=system,
                    user=_user_prompt(block, previous, index, len(blocks)),
                    max_tokens=min(8000, 400 + len(block.source) * 2),
                )
            block.translated = text or block.source
            async with lock:
                done += 1
                if progress:
                    await progress(
                        low + (high - low) * (done / len(blocks)),
                        f"Traduction {done}/{len(blocks)}…",
                    )

        await asyncio.gather(*(run(i, b) for i, b in enumerate(blocks)))

    return blocks


async def translate_title(title: str, settings: Settings) -> str:
    if not title.strip() or not settings.anthropic_api_key:
        return title
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(60.0)) as client:
            result = await _call_claude(
                client,
                settings,
                system=(
                    "Traduis en français le titre de vidéo fourni. "
                    "Réponds uniquement par le titre traduit, sans guillemets. "
                    "S'il est déjà en français, renvoie-le tel quel."
                ),
                user=title,
                max_tokens=200,
            )
        return result.strip() or title
    except TranslationError:
        return title


async def summarize(french_text: str, settings: Settings) -> str:
    if not settings.make_summary or not settings.anthropic_api_key:
        return ""
    excerpt = french_text[:60000]
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(120.0)) as client:
            return await _call_claude(
                client,
                settings,
                system=SYSTEM_SUMMARY,
                user=excerpt,
                max_tokens=1200,
            )
    except TranslationError:
        return ""
