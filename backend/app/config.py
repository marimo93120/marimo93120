"""Configuration de l'application, lue depuis l'environnement / le fichier .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]

# Réglages par défaut selon le fournisseur de transcription.
STT_DEFAULTS = {
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        # large-v3 (et non la version turbo) : nettement plus fiable en arabe.
        "model": "whisper-large-v3",
    },
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "model": "whisper-1",
    },
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", Path(".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Sécurité -------------------------------------------------------
    # Si renseignée, chaque appel API doit porter l'en-tête X-API-Key
    # (ou le paramètre ?key=, pratique pour le Raccourci iOS).
    app_api_key: str = ""
    cors_origins: str = "*"

    # --- Stockage -------------------------------------------------------
    data_dir: Path = REPO_ROOT / "data"
    job_retention_days: int = 14
    max_concurrent_jobs: int = 2

    # --- Transcription (Whisper) ---------------------------------------
    stt_provider: Literal["groq", "openai"] = "groq"
    stt_model: str = ""
    stt_base_url: str = ""
    groq_api_key: str = ""
    openai_api_key: str = ""
    # Langue parlée dans les vidéos (code ISO 639-1). « ar » par défaut :
    # Whisper n'a plus à deviner la langue, et les sous-titres originaux en
    # arabe passent avant les pistes traduites automatiquement.
    # Laisse vide pour la détection automatique.
    source_language: str = "ar"

    # --- Traduction (Claude) -------------------------------------------
    anthropic_api_key: str = ""
    anthropic_base_url: str = "https://api.anthropic.com"
    translation_model: str = "claude-opus-5-5"
    # low / medium / high : profondeur de réflexion de Claude pendant la traduction.
    translation_effort: Literal["low", "medium", "high"] = "medium"
    make_summary: bool = True

    # --- Extraction média ----------------------------------------------
    # auto      : sous-titres manuels > audio (Whisper) > sous-titres auto
    # subtitles : uniquement les sous-titres publiés par la plateforme
    # audio     : toujours transcrire la bande son
    transcript_source: Literal["auto", "subtitles", "audio"] = "auto"
    max_duration_seconds: int = 5400  # 90 minutes
    chunk_seconds: int = 600  # découpage audio envoyé à Whisper
    audio_bitrate: str = "24k"
    ytdlp_cookies_file: str = ""
    ytdlp_cookies_from_browser: str = ""
    http_timeout: float = 120.0

    # --- Divers ---------------------------------------------------------
    request_timeout_seconds: int = 3600

    @property
    def stt_key(self) -> str:
        return self.groq_api_key if self.stt_provider == "groq" else self.openai_api_key

    @property
    def stt_url(self) -> str:
        return self.stt_base_url or STT_DEFAULTS[self.stt_provider]["base_url"]

    @property
    def stt_model_name(self) -> str:
        return self.stt_model or STT_DEFAULTS[self.stt_provider]["model"]

    @property
    def source_lang(self) -> str:
        return self.source_language.strip().split("-")[0].lower()

    @property
    def jobs_dir(self) -> Path:
        return self.data_dir / "jobs"

    @property
    def work_dir(self) -> Path:
        return self.data_dir / "work"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.jobs_dir.mkdir(parents=True, exist_ok=True)
    settings.work_dir.mkdir(parents=True, exist_ok=True)
    return settings
