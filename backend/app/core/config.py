"""Configuración de la aplicación, leída de variables de entorno (prefijo KAPSUL_)."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="KAPSUL_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://postgres@localhost:5432/kapsul"
    # Carpeta donde se guardan fotos, datasheets, modelos 3D, etc.
    storage_dir: Path = Path("./data/files")
    # Duración de la sesión en días.
    session_days: int = 30
    session_cookie_name: str = "kapsul_session"
    # En producción (detrás de Caddy con HTTPS) debe ser True.
    cookie_secure: bool = False
    # URL pública para los QR de las etiquetas (p. ej. https://kapsul.lan).
    # Vacío = se toma de la petición.
    public_url: str = ""
    # Orígenes permitidos para CORS (solo desarrollo del frontend con Vite).
    cors_origins: list[str] = []


@lru_cache
def get_settings() -> Settings:
    return Settings()
