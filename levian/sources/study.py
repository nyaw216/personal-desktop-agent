"""Folder kuliah, proyek editor, dan isi folder. Hanya nama dan tanggal file yang dibaca, kecuali halaman pertama PDF di Downloads."""

from __future__ import annotations

import json
import os
import re
import sqlite3
from collections import Counter, deque
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher
from math import log
from pathlib import Path
from urllib.parse import unquote, urlparse

from levian.contracts import Entry

DOCUMENTS = {".pdf", ".docx", ".doc", ".pptx", ".ppt", ".xlsx", ".xls", ".csv", ".md", ".txt", ".ipynb", ".drawio"}
OPENABLE = DOCUMENTS | {f".{s}" for s in (
    "rtf odt ods odp xlsm xlsb tsv tex bib epub mobi pub vsdx mpp one pages numbers key json xml yaml yml toml log srt vtt html htm "
    "png jpg jpeg gif webp bmp tif tiff heic svg raw cr2 cr3 raf orf rw2 nef arw dng mp4 mov mkv avi webm wmv m4v mp3 wav flac m4a aac ogg wma mid "
    "ai psd psb eps indd idml xd fig sketch cdr afdesign afphoto afpub kra clip procreate blend skp dwg dxf rvt stl obj fbx step "
    "prproj aep drp veg kdenlive mlt aup3 flp als sav dta zip rar 7z").split()}
"""Berkas kerja dari berbagai pekerjaan. Yang bisa menjalankan sesuatu (exe, bat, lnk, js, py, dan sejenisnya) sengaja tidak ada."""
CODE = {f".{s}" for s in "py js mjs ts tsx jsx css scss vue svelte java kt kts swift dart c cc cpp h hpp cs go rs php rb lua r sql sh bash ps1 bat cmd ini cfg conf env gradle tf ino".split()}
"""Hanya ditampilkan di editor, tidak pernah dijalankan."""
SEEN = OPENABLE | CODE
NAMED = "|".join(sorted({s[1:] for s in SEEN} - {"ai", "one", "key", "pages", "numbers", "js", "mjs", "ts", "c", "h", "r", "go"}, key=len, reverse=True))
"""Akhiran yang di dalam kalimat pasti nama file. Sisanya juga dipakai kata lain, misalnya "node.js" dan "claude.ai"."""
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
    """Yang dangkal lebih dulu, jadi batas jumlahnya tidak habis di satu folder yang dalam. Tautan dan folder dataset dilewati."""
    stack, seen = deque([(root, 0)]), 0
    while stack:
        folder, level = stack.popleft()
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


def folders(roots: list[tuple[Path, int]], limit: int = 6000) -> list[Path]:
    """Folder di bawah tiap akar sampai kedalaman tertentu. Hanya nama yang dibaca."""
    found: dict[str, Path] = {}
    stack = [(root, depth) for root, depth in roots if root.is_dir()]
    while stack and len(found) < limit:
        folder, depth = stack.pop(0)
        try:
            children = [c for c in os.scandir(folder) if c.is_dir() and not c.is_symlink() and not c.is_junction()]
        except OSError:
            continue
        for child in children:
            if child.name.lower() in _SKIP_DIRS or child.name.startswith((".", "$")):
                continue
            found.setdefault(os.path.normcase(child.path), Path(child.path))
            if depth > 1:
                stack.append((Path(child.path), depth - 1))
    return list(found.values())


def _alike(word: str, name: str) -> bool:
    return word == name or len(word) >= 4 and word[0] == name[:1] and SequenceMatcher(None, word, name).ratio() >= 0.8


def find_folders(target: str, where: str, known: list[Path], nicknames: dict[str, list[str]], limit: int = 3) -> list[Path]:
    """Folder yang paling cocok, terbaik lebih dulu. Kata boleh cocok dengan nama foldernya atau induknya, jadi "manpro yang bismillah presentasi" tetap ketemu.

    Lebih dari satu hasil berarti sama-sama kuat dan user harus memilih."""
    def parts(name: str) -> list[str]:
        return [w for w in re.split(r"[\W_]+", re.sub(r"([a-z])([A-Z])|(?<=[A-Za-z])(?=\d)|(?<=\d)(?=[A-Za-z])", lambda m: f"{m[1]} {m[2]}" if m[1] else " ", name).lower()) if w]  # "kelas 11" itu Kelas11

    leaf_words, parent_words = parts(target), parts(where)
    scored = []
    for path in known:
        leaf = parts(path.name) + ["".join(parts(path.name))] + [w for n in nicknames.get(path.name, []) for w in parts(n)]
        above = [w for p in path.parts[-5:-1] for w in (*parts(p), "".join(parts(p)), *(x for n in nicknames.get(p, []) for x in parts(n)))]
        own = [w for w in leaf_words if any(_alike(w, n) for n in leaf)]
        upper = [w for w in leaf_words if w not in own and any(_alike(w, n) for n in above)]
        placed = sum(any(_alike(w, n) for n in (*above, *leaf)) for w in parent_words)
        if not own or len(own) + len(upper) < len(leaf_words) * 0.6:
            continue
        spare = sum(not any(_alike(w, n) for w in own) for n in parts(path.name))  # "Bismillah" saja tidak seyakin "Bismillah Presentasi"
        scored.append((len(own) + 0.6 * len(upper) + 0.8 * placed - 0.3 * spare, path))
    best = max((s for s, _ in scored), default=0)
    return [p for s, p in sorted(scored, key=lambda x: (-x[0], len(x[1].parts))) if s >= best - 0.05][:limit]


_SHELL = {"Documents": "Personal", "Desktop": "Desktop", "Downloads": "{374DE290-123F-4565-9164-39C4925E467B}"}


def spot(name: str) -> Path:
    """Letak Documents, Desktop, atau Downloads menurut Windows. Di banyak laptop isinya dipindahkan ke OneDrive atau drive lain."""
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
            found = Path(os.path.expandvars(winreg.QueryValueEx(key, _SHELL[name])[0]))
    except OSError:
        found = Path()
    return found if found.is_absolute() and found.is_dir() else Path.home() / name


_TERM = re.compile(r"(?:semester|smt|sem)[\s._-]*(\d{1,2})(?!\d)", re.IGNORECASE)
_SCHOOL = re.compile(r"(?:\w+ )?(?:kuliah|kuliahan|matkul|kampus|sekolah|pelajaran|mapel)", re.IGNORECASE)


def courses_root(configured: str, places: list[Path] | None = None) -> Path | None:
    """Folder yang isinya satu folder per mata kuliah: semester terbesar, atau folder "Kuliah"/"Sekolah" bila tidak ada folder semester."""
    if configured:
        return Path(configured) if Path(configured).is_dir() else None

    def inside(folder: Path) -> list[Path]:
        try:
            return [Path(e.path) for e in os.scandir(folder) if e.is_dir()]
        except OSError:
            return []
    near = [f for place in (places or [spot("Documents"), spot("Desktop")]) for f in inside(place)]
    schools = [f for f in near if _SCHOOL.fullmatch(f.name)]
    terms = [(int(m[1]), f) for f in [*near, *(c for s in schools for c in inside(s))] if (m := _TERM.match(f.name))]
    if terms:
        return max(terms, key=lambda t: t[0])[1]
    return next((s for s in schools if inside(s)), None)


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
    """Folder yang terakhir dibuka di editor kode, terbaru lebih dulu."""
    found: dict[str, Path] = {}
    for editor in ("Antigravity IDE", "Antigravity", "Code", "Cursor", "Windsurf"):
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


def _numbers(text: str) -> set[int]:
    return {int(n) for n in re.findall(r"\d{1,4}", text)}


_SPOTS = {"documents", "desktop", "downloads", "dokumen", "unduhan"}


def _above(path: Path) -> str:
    """Nama folder di atasnya, berhenti di Documents, Desktop, atau Downloads."""
    outer: list[str] = []
    for folder in path.parent.parents:
        if len(outer) == 3 or folder.name.lower() in _SPOTS or path.parent.name.lower() in _SPOTS:
            break
        outer.append(folder.name.lower())
    return " / ".join(outer)


def _in(word: str, name: str) -> bool:
    """Kata dua huruf harus berdiri sendiri: "ne" bukan bagian dari "subnetting"."""
    return word in name if len(word) > 2 else bool(re.search(rf"(?<![a-z]){re.escape(word)}(?![a-z])", name))


def search(query: str, files: list[File], limit: int = 5) -> list[File]:
    """Semua kata dan nomor harus cocok dengan nama file atau foldernya; bila tidak ada, yang paling banyak cocok. "bab 4 skripsi" bukan Bab_1."""
    bare = re.sub(rf"\.(?:{NAMED})\b", " ", query, flags=re.I)
    wanted, numbers = words(bare), _numbers(bare)
    wanted = wanted or ([] if numbers else query.lower().split())
    scored = []
    chapters = [re.compile(rf"{m[1]}[\W_]*0*{m[2]}(?!\d)", re.I) for m in re.finditer(r"\b(bab|modul|kelas|semester|pertemuan)\s*(\d+)", bare, re.I)]
    for f in files:
        name, folder, above = f.path.stem.lower(), f.path.parent.name.lower(), _above(f.path)
        numbered = numbers & _numbers(name) or (numbers & _numbers(folder) if wanted or any(c.search(folder) for c in chapters) else set())
        hits = sum(0.5 if w in _KINDS and _in(w, name) else 2 if _in(w, name) else 1 if _in(w, folder) else 0.5 if _in(w, above) else 0 for w in wanted) + sum(w in name for w in _plain_words(bare)) + 2 * len(numbered)
        matched = sum(_in(w, name) or _in(w, folder) or _in(w, above) for w in wanted) + len(numbered)
        if matched and matched >= (len(wanted) + len(numbers)) / 2:
            scored.append((matched, hits, f.modified, f))
    best = max((s[0] for s in scored), default=0)
    ranked = [s[3] for s in sorted((s for s in scored if s[0] == best), key=lambda s: (s[1], s[3].suffix not in _NOTES, s[2]), reverse=True)]
    return (ranked or [f for f in files if _joined(query, f)])[:limit]


_KINDS = set("modul slide slides ppt catatan catetan bahan buku jurnal soal latihan ringkasan rangkuman resume template materi".split())
"""Jenis berkas: "modul subnetting" lebih dekat ke subnetting.pdf daripada ke modul 7 routing.pdf."""
_NOTES = {".txt", ".md", ".log"}
"""Catatan kecil di samping dokumennya: hanya menang bila namanya memang lebih cocok."""


def _joined(query: str, file: File) -> bool:
    """"kertaskerjacashopname": folder dan nama file diketik menyatu."""
    tight = lambda s: re.sub(r"[\W_]+", "", s).lower()  # noqa: E731
    typed, stem = re.sub(r"^(?:tolong)?(?:buka|cari|lihat|liat)(?:in|kan)?(?=\w{6})", "", tight(query)), tight(file.path.stem)
    return len(query.split()) == 1 and len(typed) >= 6 and typed in (stem, tight(file.path.parent.name) + stem)


def _plain_words(text: str) -> list[str]:
    """Kata umum seperti "bab" atau "laporan": tidak menentukan, tetapi memecah nilai seri."""
    return [w for w in re.findall(r"[a-z]{3,}", text.lower()) if w in _STOP]


def exactly(query: str, file: File) -> bool:
    """Bukan sekadar mirip: nomor dan akhiran yang disebut sama dengan filenya. "bab 4" bukan Bab_1, "data.xlsx" bukan data.docx."""
    typed = re.search(rf"\.({NAMED})$", query.strip(), re.I)
    numbers = _numbers(query[:typed.start()] if typed else query)
    return numbers <= _numbers(f"{_above(file.path)} {file.path.parent.name} {file.path.stem}") and (not typed or file.suffix[:4] == f".{typed[1].lower()}"[:4])


def named(query: str, file: File) -> bool:
    """Setiap kata yang bermakna ada di nama file atau foldernya. "laporan akhir" tidak boleh membuka "modul 7 routing"."""
    wanted, name = words(query) or [w for w in query.lower().split() if len(w) > 1], f"{file.path.parent.name} {file.path.name}".lower()
    return bool(wanted) and all(_in(w, name) for w in wanted) or _joined(query, file)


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
