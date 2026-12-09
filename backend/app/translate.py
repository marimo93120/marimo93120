"""Traduction française, phrase par phrase, pour en faire des sous-titres."""

from __future__ import annotations

import re
from typing import Awaitable, Callable

import httpx

from . import groq
from .config import Settings
from .transcript import Segment

ProgressCb = Callable[[float, str], Awaitable[None]] | None

# Regroupement des fragments en phrases de sous-titres.
MIN_CUE_SECONDS = 1.2
MAX_CUE_SECONDS = 7.0
MAX_CUE_CHARS = 84  # deux lignes de ~42 caractères
# Taille des lots envoyés au modèle. L'offre gratuite de Groq limite les
# jetons par minute, réponse maximale comprise : on reste petit.
BATCH_LINES = 20
BATCH_CHARS = 1500
CONTEXT_LINES = 3
MAX_OUTPUT_TOKENS = 3000

SYSTEM = """Tu traduis des sous-titres de vidéo vers le français.
La langue source est le plus souvent l'arabe : littéraire (fusha) ou dialectal
(maghrébin, égyptien, levantin, golfe…), parfois mêlé de français ou d'anglais.

On te donne des lignes numérotées. Réponds avec EXACTEMENT les mêmes numéros,
une ligne par numéro, au format « 12. traduction ». Rien d'autre : pas de titre,
pas de commentaire, pas de texte avant ou après.

Règles :
- Français naturel et fluide, court et lisible comme un sous-titre.
- La transcription est automatique et imparfaite : rétablis le sens quand le
  contexte le rend clair. Une phrase peut être coupée entre deux lignes :
  traduis chaque morceau à sa place sans fusionner les numéros.
- Garde les noms propres, translittérés à la française (Mohammed, Aïcha…).
- Formules religieuses : tournure française consacrée. Après le nom du
  Prophète, « sallallahu alayhi wa sallam » / ﷺ devient « (paix et salut sur lui) ».
- Termes sans équivalent exact (tawhid, sunna, taqwa, ihsan…) : garde le
  terme translittéré, avec une glose courte entre parenthèses la première fois.
- N'invente jamais de référence de verset ou de hadith.
- Ligne inaudible ou incompréhensible : écris […].
- Texte brut uniquement : pas de markdown, pas d'astérisques."""

LINE_RE = re.compile(r"^\s*(\d+)\s*[.):|\-–]\s*(.*)$")
THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL)


class TranslationError(RuntimeError):
    pass


# --------------------------------------------------------------------------
# Préparation : fragments → phrases
# --------------------------------------------------------------------------


def regroup(segments: list[Segment]) -> list[Segment]:
    """Fusionne les fragments trop courts (sous-titres automatiques) en phrases."""
    grouped: list[Segment] = []
    for seg in segments:
        text = seg.text.strip()
        if not text:
            continue
        if grouped:
            last = grouped[-1]
            too_short = (last.end - last.start) < MIN_CUE_SECONDS or len(last.text) < 18
            fits = (
                seg.end - last.start <= MAX_CUE_SECONDS
                and len(last.text) + 1 + len(text) <= MAX_CUE_CHARS
            )
            ends_sentence = re.search(r"[.!?؟…]$", last.text)
            if fits and (too_short or not ends_sentence):
                grouped[-1] = Segment(last.start, max(last.end, seg.end), f"{last.text} {text}")
                continue
        grouped.append(Segment(seg.start, seg.end, text))
    return grouped


def _batches(lines: list[str]) -> list[tuple[int, int]]:
    """Découpe en lots (début, fin) de taille raisonnable."""
    batches: list[tuple[int, int]] = []
    start = 0
    size = 0
    for index, line in enumerate(lines):
        if index > start and (index - start >= BATCH_LINES or size + len(line) > BATCH_CHARS):
            batches.append((start, index))
            start, size = index, 0
        size += len(line)
    if start < len(lines):
        batches.append((start, len(lines)))
    return batches


def _prompt(lines: list[str], start: int, end: int, done: list[str]) -> str:
    parts: list[str] = []
    if start > 0:
        context = range(max(0, start - CONTEXT_LINES), start)
        parts.append("Contexte (déjà traduit, ne pas répéter) :")
        parts += [f"- {lines[i]} → {done[i]}" for i in context]
        parts.append("")
    parts.append(f"Lignes à traduire ({end - start}) :")
    parts += [f"{i - start + 1}. {lines[i]}" for i in range(start, end)]
    return "\n".join(parts)


def parse_numbered(text: str, expected: int) -> dict[int, str]:
    """Récupère les lignes « N. traduction » renvoyées par le modèle."""
    text = THINK_RE.sub("", text or "")
    found: dict[int, str] = {}
    for raw in text.splitlines():
        match = LINE_RE.match(raw)
        if not match:
            continue
        number = int(match.group(1))
        value = match.group(2).strip().strip("*").strip()
        if 1 <= number <= expected and number not in found:
            found[number] = value
    return found


def _reasoning_options(model: str) -> dict:
    """Réflexion minimale pour les modèles qui « pensent » : plus rapide, moins de quota."""
    if model.startswith("openai/gpt-oss"):
        return {"reasoning_effort": "low"}
    if model.startswith("qwen/qwen3"):
        return {"reasoning_effort": "none"}
    return {}


async def _chat(client: httpx.AsyncClient, settings: Settings, model: str, user: str) -> str:
    payload = {
        "model": model,
        "temperature": 0.2,
        "max_tokens": MAX_OUTPUT_TOKENS,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": user},
        ],
    }
    options = _reasoning_options(model)
    try:
        data = await groq.request(client, settings, "POST", "/chat/completions", json={**payload, **options})
    except groq.GroqError as exc:
        # Option refusée par ce modèle : on réessaie sans.
        if not options or exc.status != 400:
            raise
        data = await groq.request(client, settings, "POST", "/chat/completions", json=payload)
    choices = data.get("choices") or [{}]
    return (choices[0].get("message") or {}).get("content") or ""


# --------------------------------------------------------------------------
# Traduction
# --------------------------------------------------------------------------


class _Translator:
    """Envoie les lots au modèle ; change de modèle si son quota gratuit est épuisé."""

    def __init__(self, client: httpx.AsyncClient, settings: Settings, models: list[str]) -> None:
        self.client = client
        self.settings = settings
        self.models = models

    async def ask(self, user: str) -> str:
        while True:
            try:
                return await _chat(self.client, self.settings, self.models[0], user)
            except groq.GroqQuotaExceeded:
                # Chaque modèle a son propre quota gratuit : on passe au suivant.
                if len(self.models) == 1:
                    raise
                self.models = self.models[1:]

    async def batch(self, lines: list[str], start: int, end: int, done: list[str]) -> None:
        try:
            reply = await self.ask(_prompt(lines, start, end, done))
        except groq.GroqTooLarge:
            # Lot trop gros pour la limite par minute : on le coupe en deux.
            if end - start <= 1:
                raise
            middle = (start + end) // 2
            await self.batch(lines, start, middle, done)
            await self.batch(lines, middle, end, done)
            return
        found = parse_numbered(reply, end - start)

        # Lignes oubliées par le modèle : nouvel essai, uniquement pour elles.
        missing = [i for i in range(start, end) if not found.get(i - start + 1)]
        if missing:
            retry = "\n".join(f"{n + 1}. {lines[i]}" for n, i in enumerate(missing))
            try:
                again = parse_numbered(
                    await self.ask(f"Lignes à traduire ({len(missing)}) :\n{retry}"), len(missing)
                )
            except groq.GroqTooLarge:
                again = {}
            for n, i in enumerate(missing):
                if again.get(n + 1):
                    found[i - start + 1] = again[n + 1]

        for i in range(start, end):
            done[i] = found.get(i - start + 1, "") or "[…]"


async def translate_lines(
    lines: list[str],
    settings: Settings,
    progress: ProgressCb = None,
    progress_range: tuple[float, float] = (0.0, 1.0),
) -> list[str]:
    """Traduit chaque ligne ; le résultat a toujours la même longueur que l'entrée."""
    if not lines:
        return []
    low, high = progress_range
    done = [""] * len(lines)
    batches = _batches(lines)

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(settings.http_timeout, read=300.0)) as client:
            translator = _Translator(client, settings, await groq.translation_models(client, settings))
            for number, (start, end) in enumerate(batches):
                if progress:
                    await progress(low + (high - low) * number / len(batches), "Traduction…")
                await translator.batch(lines, start, end, done)
    except groq.GroqError as exc:
        raise TranslationError(str(exc)) from exc

    return done


# --------------------------------------------------------------------------
# Mise en forme : sous-titres et texte suivi
# --------------------------------------------------------------------------


def _split_text(text: str, max_chars: int) -> list[str]:
    """Coupe un texte trop long en morceaux, de préférence à la ponctuation."""
    pieces: list[str] = []
    rest = text.strip()
    while len(rest) > max_chars:
        window = rest[: max_chars + 1]
        cut = max(window.rfind(p) for p in (". ", "? ", "! ", "; ", ": ", ", "))
        if cut < max_chars * 0.4:
            cut = window.rfind(" ")
        if cut <= 0:
            cut = max_chars
        pieces.append(rest[: cut + 1].strip())
        rest = rest[cut + 1 :].strip()
    if rest:
        pieces.append(rest)
    return pieces


def build_cues(segments: list[Segment], french: list[str]) -> list[Segment]:
    """Associe chaque traduction à son minutage, en coupant les répliques trop longues."""
    cues: list[Segment] = []
    for seg, text in zip(segments, french):
        text = (text or "").strip()
        if not text:
            continue
        end = seg.end if seg.end > seg.start else seg.start + 3.0
        pieces = _split_text(text, MAX_CUE_CHARS)
        total = sum(len(p) for p in pieces) or 1
        cursor = seg.start
        for piece in pieces:
            length = (end - seg.start) * len(piece) / total
            cues.append(Segment(round(cursor, 3), round(cursor + length, 3), piece))
            cursor += length
    return cues


def to_paragraphs(segments: list[Segment], french: list[str]) -> str:
    """Texte français suivi, découpé en paragraphes aux pauses et tous les ~600 caractères."""
    paragraphs: list[str] = []
    current: list[str] = []
    previous_end: float | None = None
    for seg, text in zip(segments, french):
        text = (text or "").strip()
        if not text or text == "[…]":
            continue
        pause = previous_end is not None and seg.start - previous_end > 2.5
        long_enough = sum(len(t) for t in current) > 600 and re.search(r"[.!?…]$", current[-1])
        if current and (pause or long_enough):
            paragraphs.append(" ".join(current))
            current = []
        current.append(text)
        previous_end = seg.end
    if current:
        paragraphs.append(" ".join(current))
    return "\n\n".join(paragraphs)
