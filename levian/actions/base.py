"""Daftar aksi. Aksi tanpa fungsi verifikasi tidak bisa didaftarkan."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from levian.config import Settings
from levian.contracts import ACTIONS, Catalog, Command
from levian.memory.db import Memory
from levian.sources.apps import App


@dataclass
class Context:
    """Benda nyata di laptop. Aksi hanya boleh memakai yang terdaftar di sini, bukan lokasi dari luar."""
    settings: Settings
    memory: Memory
    catalog: Catalog = field(default_factory=Catalog)
    apps: dict[str, App] = field(default_factory=dict)
    games: dict[str, App] = field(default_factory=dict)
    courses: dict[str, Path] = field(default_factory=dict)
    projects: dict[str, Path] = field(default_factory=dict)
    boot: str = ""
    now: Callable[[], datetime] = datetime.now
    private: Callable[[], bool] = lambda: False
    sent: Callable[[str], None] = lambda text: None
    """Mencatat kalimat yang diserahkan ke program di luar gerbang privasi."""


@dataclass(frozen=True)
class Outcome:
    message: str
    """Hanya ditampilkan bila verifikasi lulus."""
    details: tuple[str, ...] = ()
    options: tuple[tuple[str, Command], ...] = ()
    failed: str = ""
    """Ditampilkan bila verifikasi gagal. Kosong: kalimat baku."""
    proof: Any = None
    """Bahan untuk fungsi verifikasi."""
    partial: bool = False
    """Sebagian berhasil. Tidak boleh dilaporkan sebagai selesai."""


@dataclass(frozen=True)
class Preview:
    label: str
    details: tuple[str, ...]
    message: str
    command: Command
    """Yang dijalankan bila disetujui: persis yang ditampilkan, bukan dihitung ulang."""


class ActionError(Exception):
    """Aksi tidak bisa dimulai. Pesannya untuk user."""


@dataclass(frozen=True)
class Action:
    run: Callable[[Context, Command], Outcome]
    verify: Callable[[Context, Command, Outcome], Outcome | None]
    """Memeriksa keadaan sebenarnya. Mengembalikan hasil yang boleh diklaim, atau None bila gagal."""
    preview: Callable[[Context, Command], Preview] | None = None


REGISTRY: dict[str, Action] = {}


def register(name: str, run: Callable, verify: Callable, preview: Callable | None = None) -> None:
    if name not in ACTIONS:
        raise ValueError(f"aksi tidak dikenal: {name}")
    if not callable(verify):
        raise ValueError(f"aksi {name} belum punya verifikasi")
    if ACTIONS[name].permission == "kuning" and preview is None:
        raise ValueError(f"aksi kuning {name} belum punya pratinjau")
    REGISTRY[name] = Action(run, verify, preview)


def with_message(outcome: Outcome, message: str) -> Outcome:
    return replace(outcome, message=message)


def names(values: list[str]) -> str:
    return values[0] if len(values) == 1 else ", ".join(values[:-1]) + " dan " + values[-1] if values else ""
