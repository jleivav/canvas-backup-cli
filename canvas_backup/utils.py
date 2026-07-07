from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def safe_name(value: str, max_length: int = 120) -> str:
    """Return a cross-platform safe file/folder name."""
    value = str(value).strip()
    value = re.sub(r'[<>:"/\\|?*\n\r\t]+', " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    value = value.rstrip(". ")

    if not value:
        value = "sin_nombre"

    if value.upper() in WINDOWS_RESERVED_NAMES:
        value = f"_{value}"

    return value[:max_length].rstrip(". ") or "sin_nombre"


def ensure_unique_path(path: Path) -> Path:
    """Return a non-existing path by appending a numeric suffix if needed."""
    if not path.exists():
        return path

    stem = path.stem
    suffix = path.suffix
    parent = path.parent

    counter = 1
    while True:
        candidate = parent / f"{stem} ({counter}){suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def write_text(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


def course_display_name(course: dict[str, Any]) -> str:
    return str(course.get("name") or course.get("course_code") or "Sin nombre")


def positive_int(value: str) -> int | None:
    try:
        parsed = int(value)
    except ValueError:
        return None
    return parsed if parsed > 0 else None
