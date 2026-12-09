"""Accès à Groq (offre gratuite) : choix des modèles, appels et limites de débit."""

from __future__ import annotations

import asyncio
import re

import httpx

from .config import STT_PREFERENCES, TRANSLATION_PREFERENCES, Settings

RETRYABLE_STATUS = {408, 409, 429, 500, 502, 503, 504}
MAX_ATTEMPTS = 6
MAX_WAIT_SECONDS = 90.0

_models_cache: list[str] | None = None


class GroqError(RuntimeError):
    """Erreur montrée telle quelle à l'utilisateur."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class GroqTooLarge(GroqError):
    """Requête trop grosse pour la limite par minute de l'offre gratuite."""


class GroqQuotaExceeded(GroqError):
    """Quota gratuit épuisé pour ce modèle (pour l'heure ou la journée)."""


def _headers(settings: Settings) -> dict:
    if not settings.groq_api_key:
        raise GroqError(
            "Clé Groq manquante. Crée-la gratuitement sur console.groq.com "
            "puis colle-la dans l'appli."
        )
    return {"Authorization": f"Bearer {settings.groq_api_key}"}


UNITS = {"h": 3600.0, "m": 60.0, "s": 1.0, "ms": 0.001}


def parse_delay(text: str) -> float | None:
    """« try again in 14m24.5s » → 864.5 ; gère aussi h et ms."""
    match = re.search(r"try again in ((?:[\d.]+(?:h|ms|m|s))+)", text)
    if not match:
        return None
    total = 0.0
    for number, unit in re.findall(r"([\d.]+)(h|ms|m|s)", match.group(1)):
        try:
            total += float(number) * UNITS[unit]
        except ValueError:
            return None
    return total


def _wait_time(response: httpx.Response, attempt: int) -> float:
    """Délai demandé par Groq avant de réessayer (en secondes)."""
    delay = parse_delay(response.text)
    if delay is not None:
        return delay + 0.5
    header = response.headers.get("retry-after")
    if header:
        try:
            return float(header) + 0.5
        except ValueError:
            pass
    return min(MAX_WAIT_SECONDS, 2.0 * 2**attempt)


def _quota_message(response: httpx.Response, wait: float) -> str:
    minutes = max(1, round(wait / 60))
    delay = f"{minutes} min" if minutes < 90 else f"{round(minutes / 60)} h"
    period = "aujourd'hui" if "per day" in response.text else "pour le moment"
    return f"La limite gratuite de Groq est atteinte {period}. Réessaie dans environ {delay}."


async def request(
    client: httpx.AsyncClient, settings: Settings, method: str, path: str, **kwargs
) -> dict:
    """Appel Groq avec reprise automatique sur limite de débit / erreur passagère.

    `kwargs` peut contenir `files_factory`, appelé à chaque tentative pour rouvrir
    les fichiers envoyés.
    """
    url = f"{settings.groq_base_url.rstrip('/')}/{path.lstrip('/')}"
    files_factory = kwargs.pop("files_factory", None)
    last = ""
    for attempt in range(MAX_ATTEMPTS):
        try:
            if files_factory:
                with files_factory() as files:
                    response = await client.request(
                        method, url, headers=_headers(settings), files=files, **kwargs
                    )
            else:
                response = await client.request(method, url, headers=_headers(settings), **kwargs)
        except httpx.HTTPError as exc:
            last = str(exc) or type(exc).__name__
            await asyncio.sleep(min(MAX_WAIT_SECONDS, 2.0 * 2**attempt))
            continue

        status = response.status_code
        if status in (401, 403):
            raise GroqError("Clé Groq refusée. Recolle ta clé dans l'appli (console.groq.com/keys).")
        if status == 413:
            raise GroqTooLarge(f"Requête trop grosse pour Groq : {response.text[:200]}", status)
        if status in RETRYABLE_STATUS:
            wait = _wait_time(response, attempt)
            if status == 429 and wait > MAX_WAIT_SECONDS:
                raise GroqQuotaExceeded(_quota_message(response, wait), status)
            last = f"HTTP {status}"
            await asyncio.sleep(min(wait, MAX_WAIT_SECONDS))
            continue
        if status >= 400:
            raise GroqError(f"Groq a refusé la demande ({status}) : {response.text[:300]}", status)
        return response.json()

    raise GroqError(f"Groq ne répond pas ({last}). Réessaie dans quelques minutes.")


async def check_key(key: str, settings: Settings) -> None:
    """Vérifie une clé Groq avant de l'enregistrer (erreur explicite sinon)."""
    url = f"{settings.groq_base_url.rstrip('/')}/models"
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(url, headers={"Authorization": f"Bearer {key}"})
    except httpx.HTTPError as exc:
        raise GroqError(f"Impossible de joindre Groq pour vérifier la clé ({exc}).") from exc
    if response.status_code in (401, 403):
        raise GroqError("Cette clé est refusée par Groq. Vérifie que tu l'as copiée en entier.")
    if response.status_code >= 400:
        raise GroqError(f"Groq a répondu {response.status_code} en vérifiant la clé.")


async def available_models(client: httpx.AsyncClient, settings: Settings) -> list[str]:
    global _models_cache
    if _models_cache is None:
        data = await request(client, settings, "GET", "/models")
        _models_cache = [m.get("id", "") for m in data.get("data", []) if m.get("active", True)]
    return _models_cache


def _ranked(preferences: tuple[str, ...], available: list[str], *, speech: bool) -> list[str]:
    """Modèles utilisables, du préféré au moins bon."""
    ranked = [m for m in preferences if m in available]
    # Modèles inconnus de la bonne famille, en dernier recours.
    family = [m for m in available if ("whisper" in m) == speech and m not in ranked]
    if not speech:
        family = [m for m in family if not re.search(r"guard|tts|playai|orpheus|prompt|compound", m)]
    return ranked + family


def _pick(preferences: tuple[str, ...], available: list[str], *, speech: bool) -> str | None:
    ranked = _ranked(preferences, available, speech=speech)
    return ranked[0] if ranked else None


async def stt_models(client: httpx.AsyncClient, settings: Settings) -> list[str]:
    if settings.stt_model:
        return [settings.stt_model]
    models = _ranked(STT_PREFERENCES, await available_models(client, settings), speech=True)
    if not models:
        raise GroqError("Aucun modèle de transcription disponible sur Groq.")
    return models


async def translation_models(client: httpx.AsyncClient, settings: Settings) -> list[str]:
    if settings.translation_model:
        return [settings.translation_model]
    models = _ranked(TRANSLATION_PREFERENCES, await available_models(client, settings), speech=False)
    if not models:
        raise GroqError("Aucun modèle de traduction disponible sur Groq.")
    return models


def reset_cache() -> None:
    global _models_cache
    _models_cache = None
