"""The user's preferences that live outside any world and outside the configuration file (v10 §17.1)."""
import json
import os
from pathlib import Path

from chronicler.textio import write_text

UNITS = ("SI", "US")
PREFS_ENV = "CHRONICLER_PREFS"


def prefs_path() -> Path:
    env = os.environ.get(PREFS_ENV)
    return Path(env) if env else Path.home() / ".chronicler" / "preferences.json"


def load_units(path: Path) -> str:
    """The saved measuring system; "SI" when the file is missing, unreadable or names an unknown one."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "SI"
    units = data.get("units") if isinstance(data, dict) else None
    return units if units in UNITS else "SI"


def save_units(path: Path, units: str) -> None:
    if units not in UNITS:
        raise ValueError(f"unknown units {units!r}; expected one of {', '.join(UNITS)}")
    write_text(Path(path), json.dumps({"units": units}) + "\n")
