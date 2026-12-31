"""Data merah: pola yang tidak pernah boleh keluar dari laptop, dan tidak disimpan di database atau log."""

from __future__ import annotations

import ipaddress
import re
import unicodedata

_W = r"[^\s,;]+"
PATTERNS: dict[str, re.Pattern[str]] = {k: re.compile(v, re.IGNORECASE) for k, v in {
    "kunci atau token": r"\b(?:sk|pk|rk)-[\w-]{8,}|\b(?:sk|pk|rk)_(?:live|test)_\w{8,}|\b\d{8,10}:[\w-]{30,}|\bgh[pousr]_\w{16,}|\bgithub_pat_\w{10,}|\bAIza[\w-]{20,}|\bAQ\.[\w-]{20,}|\bAKIA[A-Z0-9]{12,}|\bxox[abprs]-[\w-]{8,}"
                        r"|\bhf_\w{16,}|\bglpat-[\w-]{12,}|\beyJ[\w-]{8,}\.[\w-]+(?:\.[\w-]+)?|-----BEGIN[^-]*PRIVATE KEY-----",
    "kata sandi atau PIN": r"\b(?:pass(?:word)?|kata\s?sandi|sandi|pw|pwd|pin|otp|cvv|token|api\s?key|kunci\s?api)(?:nya|ku|mu)?\b[^\n]{0,120}",
    "tautan": rf"\b[a-z][a-z0-9+.-]*://{_W}|\bwww\.{_W}|\b(?:[a-z0-9-]+\.)+[a-z]{{2,}}/{_W}|\b(?:auth)?token={_W}",
    "alamat email": r"[\w.+-]+\s?@\s?[\w-]+(?:\.[\w-]+)+|\b[\w.+-]+\s*(?:\[at\]|\(at\)|\bat\b)\s*[\w-]+\s*(?:\[dot\]|\(dot\)|\bdot\b)\s*\w+",
    # Delapan angka atau lebih walau dipisah spasi, titik, atau strip: nomor HP, NIM, NIK, rekening, kartu.
    # Nomor HP dikenali dari awalannya, jadi pemisahnya boleh apa saja ("0812 / 3456 / 7890"). NIM berbentuk 21/478123/TK/52891.
    "nomor pribadi": r"(?<!\d)(?:\+?62|0)[\W_]{0,3}8(?:[\W_]{0,3}\d){7,11}|\b\d{2}/\d{5,6}/[a-z]{2}/\d{4,6}\b|\+?\d(?:[\s.\-()]{0,2}\d){7,}",
}.items()}

_CALENDAR = re.compile(r"(?:0?[1-9]|[12]\d|3[01])([-/. ])(?:0?[1-9]|1[0-2])\1(?:19|20)\d\d(?:\s+(?:[01]?\d|2[0-3])[.:][0-5]\d)?|(?:19|20)\d\d-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])(?:[ T](?:[01]?\d|2[0-3])[.:][0-5]\d)?"
                       r"|(?:[01]\d|2[0-3])[.:][0-5]\d(?:\W{1,3}(?:[01]\d|2[0-3])(?:[.:][0-5]?\d?)?)+")  # tanggal, atau deretan jam


def normalize(text: str) -> str:
    """Angka lebar penuh, Devanagari, dan sejenisnya menjadi ASCII; huruf tak terlihat dibuang."""
    text = "".join(c for c in unicodedata.normalize("NFKC", text) if unicodedata.category(c) != "Cf")
    return "".join(str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() else c for c in text)


def _lesson(said: str) -> bool:
    """Angka pelajaran, bukan nomor orang: alamat jaringan lokal, subnet mask, dan bilangan biner."""
    if not set(re.sub(r"\D", "", said)) - {"0", "1"}:
        return True
    try:
        address = ipaddress.IPv4Address(said)
    except ValueError:
        return False
    return not address.is_global


def _matches(text: str) -> list[tuple[str, int, int]]:
    return [(name, m.start(), m.end()) for name, pattern in PATTERNS.items() for m in pattern.finditer(text)
            if not (name == "nomor pribadi" and (_CALENDAR.fullmatch(m.group()) or _lesson(m.group())))]


def find(text: str) -> list[str]:
    """Nama jenis data merah yang ada. Isinya sengaja tidak dikembalikan supaya tidak ikut tercatat."""
    return sorted({name for name, _, _ in _matches(normalize(text))})


def scrub(text: str) -> str:
    """Untuk apa pun yang disimpan: data merah diganti keterangan."""
    text = normalize(text)
    out, last = [], 0
    for _, start, end in sorted(_matches(text), key=lambda m: m[1]):
        if start >= last:
            out += [text[last:start], "[disembunyikan]"]
        last = max(last, end)  # dua pola yang tumpang tindih ditutup sebagai satu rentang
    return "".join(out) + text[last:]
