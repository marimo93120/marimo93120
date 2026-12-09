"""Configuration de l'application, lue depuis l'environnement / le fichier .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = REPO_ROOT / ".env"

GROQ_BASE_URL = "https://api.groq.com/openai/v1"

# Modèles essayés dans cet ordre. L'application interroge Groq au démarrage
# et prend le premier réellement disponible : la liste de Groq évolue, l'app
# continue de marcher sans qu'on touche au code.
STT_PREFERENCES = ("whisper-large-v3", "whisper-large-v3-turbo")
TRANSLATION_PREFERENCES = (
    "openai/gpt-oss-120b",
    "moonshotai/kimi-k2-instruct-0905",
    "moonshotai/kimi-k2-instruct",
    "llama-3.3-70b-versatile",
    "qwen/qwen3-32b",
    "meta-llama/llama-4-maverick-17b-128e-instruct",
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", Path(".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Groq : transcription ET traduction, offre gratuite ------------
    groq_api_key: str = ""
    groq_base_url: str = GROQ_BASE_URL
    # Vide = choix automatique parmi les modèles disponibles.
    stt_model: str = ""
    translation_model: str = ""

    # Langue parlée dans les vidéos (vide = détection automatique).
    source_language: str = "ar"

    # --- Accès ------------------------------------------------------------
    # Si renseignée, l'interface demande ce mot de passe une fois.
    app_api_key: str = ""

    # --- Stockage -------------------------------------------------------
    data_dir: Path = REPO_ROOT / "data"
    # Les vidéos prennent de la place : elles sont effacées au bout de N jours.
    job_retention_days: int = 3
    max_concurrent_jobs: int = 1

    # --- Extraction média ----------------------------------------------
    # auto      : sous-titres publiés dans la langue parlée, sinon audio
    # audio     : toujours transcrire la bande son
    transcript_source: Literal["auto", "audio"] = "auto"
    max_duration_seconds: int = 3600
    # Taille maximale de la vidéo (plus grand côté) : 1280 = qualité 720p,
    # en paysage comme en vertical (Reels, Shorts, TikTok).
    max_video_side: int = 1280
    chunk_seconds: int = 600
    audio_bitrate: str = "24k"
    ytdlp_cookies_file: str = ""
    ytdlp_cookies_from_browser: str = ""
    http_timeout: float = 120.0

    @property
    def source_lang(self) -> str:
        return self.source_language.strip().split("-")[0].lower()

    @property
    def jobs_dir(self) -> Path:
        return self.data_dir / "jobs"

    @property
    def work_dir(self) -> Path:
        return self.data_dir / "work"

    def job_dir(self, job_id: str) -> Path:
        return self.jobs_dir / job_id


def read_env_value(name: str, env_file: Path = ENV_FILE) -> str:
    """Valeur de NAME dans le fichier .env ("" si absente)."""
    if not env_file.exists():
        return ""
    value = ""
    for line in env_file.read_text("utf-8").splitlines():
        key, sep, rest = line.partition("=")
        if sep and key.strip() == name:
            value = rest.strip().strip('"').strip("'")
    return value


def save_env_value(name: str, value: str, env_file: Path = ENV_FILE) -> None:
    """Écrit (ou remplace) NAME=valeur dans le fichier .env, sans toucher au reste."""
    lines = env_file.read_text("utf-8").splitlines() if env_file.exists() else []
    kept = [line for line in lines if line.partition("=")[0].strip() != name]
    kept.append(f"{name}={value}")
    env_file.write_text("\n".join(kept) + "\n", encoding="utf-8")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.jobs_dir.mkdir(parents=True, exist_ok=True)
    settings.work_dir.mkdir(parents=True, exist_ok=True)
    return settings
