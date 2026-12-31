"""Letak data dan setelan. Semua yang pribadi ada di profil Windows, tidak pernah di repo."""

from __future__ import annotations

import json
import os
import re
import sys
import threading
from pathlib import Path
from typing import Any

VERSION = "0.1.0"
APP = "Levian"
RETENTION_DAYS = 90
ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
HOME = Path.home()

DEFAULTS: dict[str, Any] = {
    "name": "", "brain_mode": "privat", "cloud": "haiku", "limit_usd": 3.0, "autostart": False, "panel": True, "wallpaper": False, "before_wallpaper": {}, "first_run": True,
    "courses_root": "", "browser": "", "editor": "", "tuner": "",
    # Yang dipelajari dari pemiliknya. Levian mulai kosong.
    "learn": True, "nicknames": {}, "habits_skipped": [], "effort": {}, "study_hours": [],
    # Alias pribadi, misalnya {"Kecerdasan Artifisial": ["ka", "kecerdasan buatan"]}.
    "course_aliases": {}, "app_aliases": {},
    "sites": {"lms": "", "gemini": "https://gemini.google.com/app", "claude": "https://claude.ai/new", "youtube": "https://www.youtube.com/",
              "github": "https://github.com/", "gmail": "https://mail.google.com/", "drive": "https://drive.google.com/", "whatsapp web": "https://web.whatsapp.com/",
              "chatgpt": "https://chatgpt.com/", "google classroom": "https://classroom.google.com/"},
    "modes": {
        # Isi kegiatan tiap orang berbeda: yang kosong ditanyakan saat pertama diminta, lalu diingat.
        "main": {}, "nugas": {}, "kuis": {},
        "ngoding": {"project": True},
        "bersih": {"disk": True},
        "presentasi": {"slides": True, "awake": True},
    },
}


def data_dir() -> Path:
    path = Path(os.environ.get("LEVIAN_HOME") or Path(os.environ["LOCALAPPDATA"]) / APP)
    path.mkdir(parents=True, exist_ok=True)
    return path


class Settings:
    """`config.json` yang boleh diedit tangan. Berkas rusak disisihkan, bukan ditimpa."""

    def __init__(self, folder: Path) -> None:
        self.path = folder / "config.json"
        self._lock = threading.Lock()
        saved: dict[str, Any] = {}
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8-sig"))
            if not isinstance(saved, dict):
                raise ValueError("isi setelan bukan objek")
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            saved = {}
            self.path.replace(self.path.with_suffix(".rusak.json"))
        self.values = {k: saved[k] if type(saved.get(k)) is type(v) or (isinstance(v, float) and type(saved.get(k)) is int) else json.loads(json.dumps(v))
                       for k, v in DEFAULTS.items()}
        self.values["sites"] = {**DEFAULTS["sites"], **self.values["sites"]}

    def __getitem__(self, key: str) -> Any:
        return self.values[key]

    def update(self, **changes: Any) -> None:
        with self._lock:
            self.values.update(changes)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(self.values, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary.replace(self.path)


def safe_url(url: str) -> bool:
    return bool(re.fullmatch(r"https://[\w.-]+\.[a-z]{2,}(?::\d+)?(?:/[^\s\"'<>|&^`]*)?", url, re.IGNORECASE))
