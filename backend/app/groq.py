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


def _headers(settings: Settings) -> dict:
    if not settings.groq_api_key:
        raise GroqError(
            "Clé Groq manquante. Crée-la gratuitement sur console.groq.com "
            "puis mets-la dans le fichier .env (GROQ_API_KEY=…)."
        )
    return {"Authorization": f"Bearer {settings.groq_api_key}"}


def _wait_time(response: httpx.Response, attempt: int) -> float:
    """Délai conseillé par Groq quand la limite gratuite est atteinte."""
    header = response.headers.get("retry-after")
    if header:
        try:
            return min(MAX_WAIT_SECONDS, float(header) + 0.5)
        except ValueError:
            pass
    match = re.search(r"try again in (?:(\d+)m)?([\d.]+)s", response.text)
    if match:
        minutes = float(match.group(1) or 0)
        return min(MAX_WAIT_SECONDS, minutes * 60 + float(match.group(2)) + 0.5)
    return min(MAX_WAIT_SECONDS, 2.0 * 2**attempt)


async def request(
    client: httpx.AsyncClient, settings: Settings, method: str, path: str, **kwargs
) -> dict:
    """Appel Groq avec reprise automatique sur limite de débit / erreur passagère.

    `kwargs` peut contenir `files_factory`, appelé à chaque tentative pour rouvrir
    les fichiers envoyés.
    """
    url = f"{settings.groq_base_url.rstrip('/')}/{path.lstrip('/')}"
    files_factory = kwargs.pop("files_factory", None)
    last: str = ""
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
            last = str(exc)
            await asyncio.sleep(min(MAX_WAIT_SECONDS, 2.0 * 2**attempt))
            continue

        if response.status_code in (401, 403):
            raise GroqError("Clé Groq refusée. Vérifie GROQ_API_KEY dans le fichier .env.")
        if response.status_code in RETRYABLE_STATUS:
            last = f"HTTP {response.status_code}"
            await asyncio.sleep(_wait_time(response, attempt))
            continue
        if response.status_code >= 400:
            raise GroqError(f"Groq a refusé la demande ({response.status_code}) : {response.text[:300]}")
        return response.json()

    raise GroqError(
        "Groq ne répond pas ou la limite gratuite est atteinte pour le moment "
        f"({last}). Réessaie dans quelques minutes."
    )


async def available_models(client: httpx.AsyncClient, settings: Settings) -> list[str]:
    global _models_cache
    if _models_cache is None:
        data = await request(client, settings, "GET", "/models")
        _models_cache = [m.get("id", "") for m in data.get("data", []) if m.get("active", True)]
    return _models_cache


def _pick(preferences: tuple[str, ...], available: list[str], *, speech: bool) -> str | None:
    for model in preferences:
        if model in available:
            return model
    # Rien de connu : on prend un modèle de la bonne famille.
    family = [m for m in available if ("whisper" in m) == speech]
    if not speech:
        family = [m for m in family if not re.search(r"guard|tts|playai|orpheus|prompt", m)]
    return family[0] if family else None


async def stt_model(client: httpx.AsyncClient, settings: Settings) -> str:
    if settings.stt_model:
        return settings.stt_model
    model = _pick(STT_PREFERENCES, await available_models(client, settings), speech=True)
    if not model:
        raise GroqError("Aucun modèle de transcription disponible sur Groq.")
    return model


async def translation_model(client: httpx.AsyncClient, settings: Settings) -> str:
    if settings.translation_model:
        return settings.translation_model
    model = _pick(TRANSLATION_PREFERENCES, await available_models(client, settings), speech=False)
    if not model:
        raise GroqError("Aucun modèle de traduction disponible sur Groq.")
    return model


def reset_cache() -> None:
    global _models_cache
    _models_cache = None
