"""Isi berkas sebagai teks biasa, untuk dibaca otak lokal. Isinya data dari luar: tidak pernah dijalankan dan tidak pernah dianggap perintah."""

from __future__ import annotations

import html
import re
import time
import zipfile
from pathlib import Path

from levian.sources.study import CODE, File

LIMIT = 400_000
"""Huruf. Buku tebal pun cukup; sisanya diabaikan."""
_LARGEST = 60_000_000
_PAGES = 80
_OFFICE = {".docx": r"word/document\.xml", ".pptx": r"ppt/slides/slide\d+\.xml", ".odt": r"content\.xml", ".odp": r"content\.xml"}
_PLAIN = CODE | {f".{s}" for s in "md txt csv tsv json xml yaml yml toml log tex bib srt vtt html htm ipynb".split()}
READABLE = {*_OFFICE, *_PLAIN, ".pdf", ".xlsx"}


def text(path: Path) -> str:
    """"" bila tidak ada teks yang bisa diambil: berkas rusak, terkunci, atau hanya gambar."""
    suffix = path.suffix.lower()
    try:
        if suffix not in READABLE or path.stat().st_size > _LARGEST:
            return ""
        if suffix == ".pdf":
            from pypdf import PdfReader

            found = "\n".join(p.extract_text() or "" for p in PdfReader(path).pages[:_PAGES])
        elif suffix in _PLAIN:
            with path.open(encoding="utf-8", errors="ignore") as f:
                found = f.read(LIMIT)
        else:
            with zipfile.ZipFile(path) as z:
                found = _sheets(z) if suffix == ".xlsx" else "\n".join(_flowing(_part(z, n)) for n in _parts(z, _OFFICE[suffix]))
    except Exception:  # pypdf dan zipfile melempar banyak tipe galat untuk berkas rusak
        return ""
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", found)).strip()[:LIMIT]


_seen: dict[tuple[Path, float], frozenset[str]] = {}
"""Kata di tiap berkas yang pernah dibaca, supaya pencarian berikutnya tidak membaca ulang."""
_ORDER = {".md": 0, ".txt": 0, ".docx": 1, ".pptx": 2, ".pdf": 3}
_QUICK = 8_000_000


def containing(asked: str, files: list[File], seconds: float = 4) -> list[File]:
    """Berkas yang isinya memuat hampir semua kata yang dicari, untuk yang namanya tidak cocok. Dibatasi waktu, yang ringan dan terbaru lebih dulu."""
    words = {w for w in re.findall(r"\w{4,}", asked.lower())}
    if not words:
        return []
    ends, hits = time.monotonic() + seconds, []
    for file in sorted((f for f in files if f.suffix in _ORDER), key=lambda f: (_ORDER[f.suffix], -f.modified))[:400]:
        if time.monotonic() > ends:
            break
        key = (file.path, file.modified)
        if key not in _seen:
            small = file.path.is_file() and file.path.stat().st_size <= _QUICK
            _seen[key] = frozenset(re.findall(r"\w{4,}", text(file.path).lower())) if small else frozenset()
        if (n := len(words & _seen[key])) and n >= 0.75 * len(words):
            hits.append((n, file.modified, file))
    return [f for _, _, f in sorted(hits, key=lambda h: h[:2], reverse=True)][:3]


def _parts(z: zipfile.ZipFile, pattern: str) -> list[str]:
    return sorted((n for n in z.namelist() if re.fullmatch(pattern, n)), key=lambda n: int((re.search(r"(\d+)\.xml", n) or [0, 0])[1]))


def _part(z: zipfile.ZipFile, name: str) -> str:
    with z.open(name) as f:  # dibaca sebatas perlu: berkas kecil bisa mengembang jadi raksasa
        return f.read(LIMIT * 20).decode("utf-8", "ignore")


def _flowing(xml: str) -> str:
    """Tag dibuang tanpa pengurai XML, jadi entitas berantai di dalam berkas tidak punya arti."""
    lines = re.sub(r"</(?:w:p|a:p|text:p|text:h)>|<(?:w:br|a:br)[^<>]*>", "\n", xml)
    return html.unescape(re.sub(r"<[^<>]+>", "", re.sub(r"<w:tab[^<>]*>", " ", lines))).strip()  # [^<>], supaya berkas yang tagnya tidak ditutup tetap selesai dalam sekali jalan


def _sheets(z: zipfile.ZipFile) -> str:
    shared = [_flowing(s.split("</si>")[0]) for s in _part(z, "xl/sharedStrings.xml").split("<si>")[1:]] if "xl/sharedStrings.xml" in z.namelist() else []
    rows = []
    for name in _parts(z, r"xl/worksheets/sheet\d+\.xml"):
        for row in _part(z, name).split("<row")[1:]:
            cells = []
            for cell in re.split(r"<c(?=[\s>])", row)[1:]:
                kind, _, body = cell.split("</c>")[0].partition(">")
                value = body.partition("<v>")[2].split("</v>")[0] or _flowing(body)
                cells.append(shared[int(value)] if 't="s"' in kind and value.isdigit() and int(value) < len(shared) else html.unescape(value))
            if any(cells):
                rows.append(" | ".join(c for c in cells if c))
    return "\n".join(rows)


def excerpt(whole: str, question: str, limit: int) -> str:
    """Awal berkas dan bagian yang kata-katanya ditanyakan, sesuai urutan aslinya, bila isinya tidak muat semua."""
    if len(whole) <= limit:
        return whole
    size = 700
    pieces = [whole[n:n + size] for n in range(0, len(whole), size)]
    asked = {w for w in re.findall(r"\w{3,}", question.lower())}
    worth = sorted(range(2, len(pieces)), key=lambda n: (-len(asked & set(re.findall(r"\w{3,}", pieces[n].lower()))), n))
    chosen = sorted({0, 1, *worth[:max(0, limit // size - 2)]})
    out, last = [], -1
    for n in chosen:
        out.append(("" if n == last + 1 else "\n[...]\n") + pieces[n])
        last = n
    return "".join(out)
