"""Daftar aksi. Aksi tanpa fungsi verifikasi tidak bisa didaftarkan."""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from levian.config import Settings
from levian.contracts import ACTIONS, Catalog, Command
from levian.memory.db import Memory
from levian.router.resolve import PENGISI, SAMBUNG, match, tokens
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
    judge: Callable[[list[str]], dict[str, tuple[float, str]]] = lambda titles: {}
    """Otak lokal menimbang berat tugas: judul → (jam, alasan). Kosong bila otaknya tidak ada."""
    wish: Callable[[str, list[str], datetime, list[str]], dict[str, Any] | None] = lambda text, titles, now, ahead: None
    """Otak lokal memilah syarat jadwal dari satu pesan. None bila otaknya tidak ada."""
    last_file: Path | None = None
    """File yang terakhir disebut atau dibuka, untuk "tunjukin foldernya aja"."""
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
    plan: tuple[dict[str, Any], ...] = ()
    """Jadwal per hari, bila jawabannya sebuah jadwal."""
    content: str = ""
    """Bahan untuk otak lokal, tidak ditampilkan: isi berkas, atau keterangan yang terlalu rinci untuk layar."""


@dataclass(frozen=True)
class Choice:
    id: str
    label: str
    note: str
    checked: bool = True


@dataclass(frozen=True)
class Preview:
    label: str
    details: tuple[str, ...]
    message: str
    command: Command
    """Yang dijalankan bila disetujui: persis yang ditampilkan, bukan dihitung ulang."""
    choices: tuple[Choice, ...] = ()
    """Bila lebih dari satu benda: user boleh melepas centangnya."""
    plan: tuple[dict[str, Any], ...] = ()


class ActionError(Exception):
    """Aksi tidak bisa dimulai. Pesannya untuk user."""

    def __init__(self, message: str, options: tuple[Choice, ...] = ()) -> None:
        super().__init__(message)
        self.options = options
        """Jalan keluar yang bisa langsung diklik, misalnya membuka foldernya."""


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


_ABOUT_PLACE = re.compile(r"\b(?:semester|smt|sem)\s*(?:\d+|satu|dua|tiga|empat|lima|enam|tujuh|delapan)?\b|\b(?:mata\s*kuliah|matkul|mk|kuliah|folder|direktori|directory|dir|documents?|dokumen|proyek|project|repo|nya)\b", re.I)


def place(ctx: Context, text: str) -> tuple[Path | None, str]:
    """(folder mata kuliah atau proyek yang disebut, kata lain yang tersisa). Dua mata kuliah sekaligus berarti tidak ada yang mengunci."""
    pool = [(kind, e) for kind, homes in (("matkul", ctx.courses), ("proyek", ctx.projects)) for e in ctx.catalog.of(kind) if e.id in homes]
    hits = [(start, end, same[0]) for start, end, same in match(text, pool) if len(same) == 1]
    if len({(kind, e.id) for _, _, (kind, e) in hits}) != 1:
        return None, text
    kind, entry = hits[0][2]
    rest = text
    for start, end, _ in sorted(hits, key=lambda h: -h[0]):
        rest = f"{rest[:start]} {rest[end:]}"
    left = [w for w, _, _ in tokens(_ABOUT_PLACE.sub(" ", rest)) if w not in PENGISI | SAMBUNG and w not in ("di", "ke", "dari", "isi", "dalam")]
    return (ctx.courses if kind == "matkul" else ctx.projects)[entry.id], " ".join(left)


def empty(folder: Path) -> bool:
    return contents(folder) == "Isinya masih kosong."


def contents(folder: Path, limit: int = 8) -> str:
    """Isi folder dalam satu baris; subfolder lebih dulu."""
    try:
        found = sorted((e for e in os.scandir(folder) if not e.name.startswith((".", "~$", "$")) and e.name != "desktop.ini"), key=lambda e: (not e.is_dir(), e.name.lower()))
    except OSError:
        return "Isinya tidak bisa kubaca."
    more = f", dan {len(found) - limit} lagi" if len(found) > limit else ""
    return f"Isinya: {', '.join(e.name for e in found[:limit])}{more}" if found else "Isinya masih kosong."


def names(values: list[str]) -> str:
    return values[0] if len(values) == 1 else ", ".join(values[:-1]) + " dan " + values[-1] if values else ""
