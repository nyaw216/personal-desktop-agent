"""Penyamaran sebelum kalimat dikirim ke AI luar. Kamusnya hanya hidup di memori selama satu permintaan.

Bawaannya menolak: kata yang tidak ada di kosakata umum ikut disamarkan (KATA_n), jadi nama yang belum dikenal
tidak bergantung pada daftar nama. Batasnya: nama yang sama dengan kata umum ("Bunga") bisa lolos.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from levian.config import DEFAULTS
from levian.contracts import MODES, Catalog
from levian.privacy.red import normalize

_FILE = re.compile(r"(?:[A-Za-z]:|\\\\)[^\n\"]*|[\w()&+-]+(?:[ .][\w()&+-]+){0,8}\.(?:pdf|docx?|pptx?|xlsx?|md|txt|ipynb|py|csv|zip|png|jpe?g|mp4|js|ts|html)\b", re.IGNORECASE)
_PERSON = re.compile(r"\b(bareng|sama|ama|sm|bersama|dengan|dgn|pak|bapak|bu|ibu|mas|mbak|kak|bang|dosen|ke|dari|si|temen|teman)\s+(?=[A-Za-z])([\w'-]+)", re.IGNORECASE)
_CODE = re.compile(r"\b(?:MATKUL|PROYEK|FILE|ORANG|KATA|ANGKA)_\d+\b")
_TOKEN = re.compile(r"[^\W\d_][\w'-]*|\d[\d.,]*\w*")
_NUMBER = re.compile(r"\d{1,4}(?:[.,:]\d{1,2})?(?:rb|ribu|jt|juta|k|x|gb|mb|tb|am|pm|an|menit|jam|hari|hz|fps)?[.,]*", re.IGNORECASE)
"""Angka yang boleh keluar. "2024_skripsi_dewi" berawalan angka, tetapi tetap nama."""
_TITLES = {"pak", "bapak", "bu", "ibu", "mas", "mbak", "kak", "bang", "si"}


@lru_cache(1)
def vocabulary() -> frozenset[str]:
    """Kata umum yang boleh keluar apa adanya. Dibuat dari kalimat latih tanpa nama orang."""
    path = Path(__file__).with_name("vocab.txt")
    words = set(path.read_text(encoding="utf-8").split()) if path.exists() else set()
    return frozenset(words | {w for aliases in MODES.values() for a in aliases for w in a.split()})


class Mask:
    def __init__(self, catalog: Catalog) -> None:
        self._catalog = catalog
        self._real: dict[str, str] = {}

    def _code(self, kind: str, original: str) -> str:
        for code, real in self._real.items():
            if real.lower() == original.lower() and code.startswith(kind):
                return code
        code = f"{kind}_{sum(c.startswith(kind) for c in self._real) + 1}"
        self._real[code] = original
        return code

    def hide(self, text: str) -> str:
        text = _FILE.sub(lambda m: self._code("FILE", m.group()), normalize(text))
        for kind, entries in (("MATKUL", self._catalog.matkul), ("PROYEK", self._catalog.proyek)):
            names = {n for e in entries for n in (e.label, e.label.replace("_", " "), e.label.replace("-", " "), *e.aliases) if len(n) > 1}
            for name in sorted(names, key=len, reverse=True):
                text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", lambda m: self._code(kind, m.group()), text, flags=re.IGNORECASE)
        public = vocabulary() | {w for e in (*self._catalog.app, *self._catalog.game, *(s for s in self._catalog.situs if s.id in DEFAULTS["sites"]))
                                 for n in (e.label, *e.aliases) for w in re.findall(r"[^\W_]+", n.lower())}

        def person(m: re.Match[str]) -> str:
            lead, name = m.groups()
            if _CODE.fullmatch(name) or (name.lower() in public and lead.lower() not in _TITLES):
                return m.group()
            return f"{lead} {self._code('ORANG', name)}"

        text = _PERSON.sub(person, text)
        out, last = [], 0
        for m in re.finditer(rf"{_CODE.pattern}|{_TOKEN.pattern}", text):
            word = m.group()
            out.append(text[last:m.start()])
            last = m.end()
            if _CODE.fullmatch(word) or word.lower() in public:
                out.append(word)
            elif word[0].isdigit():
                out.append(word if _NUMBER.fullmatch(word) else self._code("ANGKA", word))
            else:
                out.append(self._code("KATA", word))
        return "".join(out) + text[last:]

    def show(self, text: str) -> str:
        return _CODE.sub(lambda m: self._real.get(m.group(), m.group()), text)
