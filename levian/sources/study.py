"""Folder kuliah, proyek editor, dan isi folder. Hanya nama dan tanggal file yang dibaca, kecuali halaman pertama PDF di Downloads."""

from __future__ import annotations

import json
import os
import re
import sqlite3
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from math import log
from pathlib import Path
from urllib.parse import unquote, urlparse

from levian.contracts import Entry

DOCUMENTS = {".pdf", ".docx", ".doc", ".pptx", ".ppt", ".xlsx", ".xls", ".csv", ".md", ".txt", ".ipynb", ".drawio"}
OPENABLE = DOCUMENTS | {".png", ".jpg", ".jpeg", ".mp4", ".mp3"}  # tidak pernah yang bisa dijalankan
SLIDES = {".pptx", ".ppt"}
_SKIP_DIRS = {"node_modules", ".git", "venv", ".venv", "__pycache__", "dataset", "datasets", "build", "dist", "site-packages", ".idea", ".vscode"}
_CROWDED = 400  # folder berisi ratusan gambar adalah dataset, bukan materi


@dataclass(frozen=True)
class File:
    path: Path
    modified: float

    @property
    def suffix(self) -> str:
        return self.path.suffix.lower()


def scan(root: Path, depth: int = 5, limit: int = 20_000) -> Iterator[File]:
    """Terbaru tidak dijamin urut. Tautan dan folder dataset dilewati."""
    stack, seen = [(root, 0)], 0
    while stack:
        folder, level = stack.pop()
        try:
            children = list(os.scandir(folder))
        except OSError:
            continue
        images = sum(c.name.lower().endswith((".png", ".jpg", ".jpeg", ".wav")) for c in children)
        for child in children:
            seen += 1
            if seen > limit:
                return
            try:
                if child.is_symlink() or child.is_junction():
                    continue
                if child.is_dir():
                    if level < depth and child.name.lower() not in _SKIP_DIRS and not child.name.startswith("."):
                        stack.append((Path(child.path), level + 1))
                elif images <= _CROWDED or not child.name.lower().endswith((".png", ".jpg", ".jpeg", ".wav")):
                    if not child.name.startswith(("~$", ".")):
                        yield File(Path(child.path), child.stat().st_mtime)
            except OSError:
                continue


def documents() -> Path:
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
        return Path(os.path.expandvars(winreg.QueryValueEx(key, "Personal")[0]))


def courses_root(configured: str) -> Path | None:
    if configured:
        return Path(configured) if Path(configured).is_dir() else None
    try:
        terms = [(int(m.group(1)), Path(e.path)) for e in os.scandir(documents()) if e.is_dir() and (m := re.fullmatch(r"semester\s*(\d+)", e.name, re.IGNORECASE))]
    except OSError:
        return None
    return max(terms)[1] if terms else None


def courses(root: Path | None, extra: dict[str, list[str]]) -> tuple[list[Entry], dict[str, Path]]:
    if root is None:
        return [], {}
    folders = {e.name: Path(e.path) for e in os.scandir(root) if e.is_dir() and not e.name.startswith(".")}
    personal = {k.lower(): v for k, v in extra.items() if isinstance(v, list)}
    initials = Counter("".join(w[0] for w in name.lower().split()) for name in folders)
    result = []
    for name in folders:
        words = name.lower().split()
        short = "".join(w[0] for w in words)
        aliases = [short] if len(words) > 1 and initials[short] == 1 else []
        if words[0] == "bismillah" and len(words) > 1:
            aliases.append(" ".join(words[1:]))
        if len(words) > 2 and len(words[-1]) <= 3:
            aliases.append(" ".join(words[:-1]))
        result.append(Entry(name, name, (*aliases, *personal.get(name.lower(), ()))))
    return result, folders


def projects() -> tuple[list[Entry], dict[str, Path]]:
    """Folder yang terakhir dibuka di Antigravity atau VS Code, terbaru lebih dulu."""
    found: dict[str, Path] = {}
    for editor in ("Antigravity IDE", "Antigravity", "Code"):
        store = Path(os.environ["APPDATA"]) / editor / "User/globalStorage/state.vscdb"
        if not store.is_file():
            continue
        try:
            database = sqlite3.connect(f"file:{store.as_posix()}?mode=ro", uri=True, timeout=1)
            try:
                row = database.execute("SELECT value FROM ItemTable WHERE key='history.recentlyOpenedPathsList'").fetchone()
            finally:
                database.close()
            for entry in json.loads(row[0])["entries"] if row else []:
                uri = urlparse(entry.get("folderUri", ""))
                path = Path(unquote(uri.path).lstrip("/"))
                if uri.scheme == "file" and not uri.netloc and path.is_dir() and path.name not in found:
                    found[path.name] = path
        except (sqlite3.Error, ValueError, KeyError, OSError):
            continue
    return [Entry(n, n, tuple({n.lower().replace("_", " ").replace("-", " ")})) for n in found], found


def last_touched(folder: Path) -> datetime | None:
    newest = max((f.modified for f in scan(folder)), default=None)
    return datetime.fromtimestamp(newest) if newest else None


def words(text: str) -> list[str]:
    """Kata bermakna dari nama file: `NLP13_babEvaluasi_v12` → nlp, bab, evaluasi."""
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    return [w for w in re.findall(r"[a-z]{2,}", text.lower()) if w not in _STOP]


_STOP = set("dan di ke yang untuk dari pada dengan final fix revisi rev tugas file copy salinan new baru pdf docx pptx the of and bab kelompok kelas dokumen laporan materi".split())


def search(query: str, files: list[File], limit: int = 5) -> list[File]:
    """Semua kata harus cocok dengan nama file atau foldernya; bila tidak ada, yang paling banyak cocok."""
    wanted = words(query) or query.lower().split()
    scored = []
    for f in files:
        name, folder = f.path.stem.lower(), f.path.parent.name.lower()
        hits = sum(2 if w in name else 1 if w in folder else 0 for w in wanted)
        matched = sum(w in name or w in folder for w in wanted)
        if matched and matched >= len(wanted) / 2:
            scored.append((matched, hits, f.modified, f))
    best = max((s[0] for s in scored), default=0)
    return [s[3] for s in sorted((s for s in scored if s[0] == best), key=lambda s: s[:3], reverse=True)[:limit]]


def first_page(path: Path) -> str:
    """Isi file luar: hanya dipakai untuk menghitung kata, tidak pernah dibaca sebagai perintah."""
    try:
        if path.suffix.lower() == ".pdf" and path.stat().st_size < 60_000_000:
            from pypdf import PdfReader

            return (PdfReader(path).pages[0].extract_text() or "")[:4000]
        if path.suffix.lower() in (".md", ".txt"):
            with path.open(encoding="utf-8", errors="ignore") as f:
                return f.read(4000)
    except Exception:  # berkas rusak atau terkunci; pypdf melempar banyak tipe galat
        pass
    return ""


def sort_downloads(downloads: Path, folders: dict[str, Path], entries: list[Entry], days: int = 30) -> list[tuple[File, str]]:
    """Pasangan file dan mata kuliah yang cukup yakin saja. Dua mata kuliah yang bersaing ketat dilewati."""
    profile = {}
    for entry in entries:
        counts = Counter({w for f in scan(folders[entry.id]) if f.suffix in DOCUMENTS for w in set(words(f.path.stem))})
        for w in words(" ".join((entry.label, *entry.aliases))):
            counts[w] += 25
        profile[entry.id] = counts
    spread = Counter(w for counts in profile.values() for w in counts)
    since = datetime.now().timestamp() - days * 86400
    result = []
    for f in sorted(scan(downloads, depth=0), key=lambda f: -f.modified):
        if f.suffix not in DOCUMENTS or f.modified < since:
            continue
        name, body = set(words(f.path.stem)), set(words(first_page(f.path)))
        scores = sorted(((sum((3 if w in name else 1) * min(counts[w], 25) ** 0.5 * log(1 + len(profile) / spread[w]) for w in name | body if w in counts), key)
                         for key, counts in profile.items()), reverse=True)
        if scores and scores[0][0] >= 14 and (len(scores) == 1 or scores[0][0] >= 1.6 * scores[1][0]):
            result.append((f, scores[0][1]))
    return result
