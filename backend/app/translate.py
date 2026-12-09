"""Traduction française de la transcription, via l'API Claude d'Anthropic."""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from typing import Awaitable, Callable

import anthropic

from .config import Settings
from .transcript import Segment, Transcript

ProgressCb = Callable[[float, str], Awaitable[None]] | None

BLOCK_CHARS = 1400
CONTEXT_CHARS = 400
MAX_PARALLEL = 3
# Si Claude décline une requête, l'API la rejoue sur un modèle de repli adapté.
FALLBACK_BETA = "server-side-fallback-2026-07-01"

SYSTEM_TRANSLATE = """Tu es traducteur professionnel vers le français, spécialiste de l'arabe.
On te donne la transcription automatique d'une vidéo, découpée en blocs successifs.
La langue source est le plus souvent l'arabe : littéraire (fusha) ou dialectal
(maghrébin, égyptien, levantin, golfe…), parfois mêlé de français ou d'anglais.

Règles générales :
- Traduis en français naturel et fluide, pas en mot-à-mot.
- Rends le texte lisible : ponctuation, majuscules, paragraphes courts.
- La transcription est imparfaite (pas de ponctuation, mots mal reconnus) :
  rétablis le sens quand il est clair d'après le contexte.
- Garde les noms propres, chiffres et unités. Translittère les noms arabes
  de façon usuelle en français (Mohammed, Abou Bakr, Aïcha…).
- Conserve le registre de l'orateur (familier reste familier, solennel reste solennel).
- Ne résume pas, n'ajoute rien, ne commente pas.

Contenu religieux :
- Formules : traduis-les avec la tournure française consacrée, la première
  fois suivie du terme arabe translittéré entre parenthèses si utile
  (ex. « Au nom d'Allah, le Tout Miséricordieux, le Très Miséricordieux »).
  Après le nom du Prophète, ﷺ / « sallallahu alayhi wa sallam » devient
  « (paix et salut sur lui) ».
- Termes techniques sans équivalent exact (tawhid, sunna, fiqh, taqwa, ihsan…) :
  garde le terme translittéré, suivi d'une brève glose entre parenthèses
  à sa première apparition dans le bloc. Texte brut uniquement : ni
  markdown, ni astérisques, ni italique.
- Versets du Coran : traduis le sens et ajoute la référence entre crochets
  [sourate, verset] UNIQUEMENT si tu es certain de l'identifier ; sinon
  traduis sans référence. N'invente jamais de référence ni de source de hadith.

Si un passage est inaudible ou incompréhensible, écris […] plutôt que d'inventer.
Réponds UNIQUEMENT avec la traduction du bloc courant, sans préambule."""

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


def make_client(settings: Settings) -> anthropic.AsyncAnthropic:
    return anthropic.AsyncAnthropic(
        api_key=settings.anthropic_api_key,
        base_url=settings.anthropic_base_url,
        timeout=settings.http_timeout * 3,
        max_retries=3,
    )


async def _call_claude(
    client: anthropic.AsyncAnthropic,
    settings: Settings,
    *,
    system: str,
    user: str,
    max_tokens: int,
) -> str:
    try:
        async with client.beta.messages.stream(
            model=settings.translation_model,
            max_tokens=max_tokens,
            thinking={"type": "adaptive"},
            output_config={"effort": settings.translation_effort},
            betas=[FALLBACK_BETA],
            fallbacks="default",
            system=system,
            messages=[{"role": "user", "content": user}],
        ) as stream:
            message = await stream.get_final_message()
    except anthropic.AuthenticationError as exc:
        raise TranslationError("Clé API Anthropic refusée. Vérifie ANTHROPIC_API_KEY.") from exc
    except anthropic.PermissionDeniedError as exc:
        raise TranslationError(
            f"Accès refusé par l'API Anthropic : {exc.message}"
        ) from exc
    except anthropic.NotFoundError as exc:
        raise TranslationError(
            f"Modèle inconnu « {settings.translation_model} ». Vérifie TRANSLATION_MODEL."
        ) from exc
    except anthropic.RateLimitError as exc:
        raise TranslationError(
            "Limite d'utilisation de l'API Anthropic atteinte, réessaie dans un moment."
        ) from exc
    except anthropic.APIStatusError as exc:
        raise TranslationError(
            f"Traduction refusée ({exc.status_code}) : {exc.message}"
        ) from exc
    except anthropic.APIConnectionError as exc:
        raise TranslationError(f"Le service de traduction ne répond pas ({exc}).") from exc

    if message.stop_reason == "refusal":
        raise TranslationError("Claude a refusé de traduire ce passage.")
    parts = [block.text for block in message.content if block.type == "text"]
    return "".join(parts).strip()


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

    async with make_client(settings) as client:

        async def run(index: int, block: Block) -> None:
            nonlocal done
            previous = blocks[index - 1] if index > 0 else None
            async with semaphore:
                text = await _call_claude(
                    client,
                    settings,
                    system=system,
                    user=_user_prompt(block, previous, index, len(blocks)),
                    # Marge pour la réflexion adaptative + le texte (l'arabe est
                    # plus compact que sa traduction française).
                    max_tokens=16000,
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
        async with make_client(settings) as client:
            result = await _call_claude(
                client,
                settings,
                system=(
                    "Traduis en français le titre de vidéo fourni. "
                    "Réponds uniquement par le titre traduit, sans guillemets. "
                    "S'il est déjà en français, renvoie-le tel quel."
                ),
                user=title,
                max_tokens=4000,
            )
        return result.strip() or title
    except TranslationError:
        return title


async def summarize(french_text: str, settings: Settings) -> str:
    if not settings.make_summary or not settings.anthropic_api_key:
        return ""
    excerpt = french_text[:60000]
    try:
        async with make_client(settings) as client:
            return await _call_claude(
                client,
                settings,
                system=SYSTEM_SUMMARY,
                user=excerpt,
                max_tokens=8000,
            )
    except TranslationError:
        return ""
