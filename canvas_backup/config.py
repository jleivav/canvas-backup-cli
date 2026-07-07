from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


DEFAULT_TOKEN_PLACEHOLDER = "pega_aqui_tu_token_nuevo"


@dataclass(frozen=True)
class Settings:
    """Runtime settings loaded from environment variables."""

    canvas_url: str
    canvas_token: str
    default_course_id: str | None
    download_dir: Path
    request_timeout: int = 30
    download_timeout: int = 60

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()

        return cls(
            canvas_url=os.getenv("CANVAS_URL", "").strip(),
            canvas_token=os.getenv("CANVAS_TOKEN", "").strip(),
            default_course_id=os.getenv("DEFAULT_COURSE_ID", "").strip() or None,
            download_dir=Path(os.getenv("DOWNLOAD_DIR", "downloads").strip() or "downloads"),
            request_timeout=_env_int("REQUEST_TIMEOUT", default=30),
            download_timeout=_env_int("DOWNLOAD_TIMEOUT", default=60),
        )

    def validate(self) -> list[str]:
        """Return configuration errors instead of raising, so CLI output stays friendly."""
        errors: list[str] = []

        if not self.canvas_url:
            errors.append("Falta CANVAS_URL en tu archivo .env.")

        if not self.canvas_token or self.canvas_token == DEFAULT_TOKEN_PLACEHOLDER:
            errors.append(
                "Falta CANVAS_TOKEN en tu archivo .env. Copia .env.example como .env "
                "y pega ahí tu token nuevo."
            )

        if self.request_timeout <= 0:
            errors.append("REQUEST_TIMEOUT debe ser un entero positivo.")

        if self.download_timeout <= 0:
            errors.append("DOWNLOAD_TIMEOUT debe ser un entero positivo.")

        return errors


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default

    try:
        return int(raw)
    except ValueError:
        return default
