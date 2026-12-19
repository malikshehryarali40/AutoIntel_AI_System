"""Runtime configuration shared by the CLI and Streamlit."""
from __future__ import annotations

import os
import re
from tempfile import TemporaryDirectory
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values
from pydantic import SecretStr

ROOT = Path(__file__).resolve().parent
DEFAULT_MODEL = "gemini/gemini-3.5-flash-lite"
KEYS = ("GEMINI_API_KEY", "SERPER_API_KEY", "GEMINI_MODEL")

# Set before CrewAI is imported. Never put credentials or topics in telemetry.
os.environ["CREWAI_DISABLE_TELEMETRY"] = "true"
os.environ["OTEL_SDK_DISABLED"] = "true"
os.environ["CREWAI_TRACING_ENABLED"] = "false"
# CrewAI requires writable local state even with memory disabled.
_runtime_storage = TemporaryDirectory(prefix="autointel-crewai-")
os.environ.setdefault("CREWAI_STORAGE_DIR", _runtime_storage.name)


class ConfigurationError(Exception):
    """Operator-facing setup error without credential values."""


@dataclass(frozen=True, slots=True)
class Settings:
    gemini_key: SecretStr = field(repr=False)
    serper_key: SecretStr = field(repr=False)
    model: str


def normalize_model(value: str) -> str:
    value = value.strip().removeprefix("gemini/").removeprefix("models/")
    if not re.fullmatch(r"gemini-[a-z0-9.-]+", value):
        raise ConfigurationError("Set GEMINI_MODEL to a Gemini text model ID, such as gemini-3.5-flash-lite.")
    return f"gemini/{value}"


def load_settings(
    secrets: Mapping[str, object] | None = None, *, dotenv_path: Path = ROOT / ".env"
) -> Settings:
    file_values = dotenv_values(dotenv_path, interpolate=False) if dotenv_path.is_file() else {}
    values = {}
    for key in KEYS:
        supplied = None if secrets is None else secrets.get(key)
        fallback = os.environ.get(key) or file_values.get(key)
        values[key] = str(supplied if supplied is not None else fallback or "").strip()
    invalid = [
        key for key in KEYS[:2]
        if len(values[key]) < 12 or values[key].lower().startswith(("replace_", "your_", "example_"))
    ]
    if invalid:
        raise ConfigurationError(f"Missing configuration: {', '.join(invalid)}. Set the keys in .env or Streamlit Secrets.")
    return Settings(
        SecretStr(values["GEMINI_API_KEY"]),
        SecretStr(values["SERPER_API_KEY"]),
        normalize_model(values["GEMINI_MODEL"] or DEFAULT_MODEL),
    )
