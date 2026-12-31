"""Gerbang keluar. Semua yang menuju AI luar lewat sini, dan bawaannya menolak."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Sequence
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any

from levian.brain import prompt
from levian.contracts import Catalog, Plan
from levian.privacy import egress, red
from levian.privacy.providers import ALL, MAX_TOKENS, Provider
from levian.privacy.redact import Mask


class Label(Enum):
    HIJAU = "hijau"
    KUNING = "kuning"          # sudah disamarkan lewat Mask
    KUNING_TUA = "kuning tua"  # hanya dengan izin untuk kiriman ini
    MERAH = "merah"            # tidak pernah


@dataclass(frozen=True)
class Piece:
    label: Label
    text: str


class Blocked(Exception):
    """Gerbang menolak. Tidak ada satu byte pun yang keluar."""


class Unavailable(Exception):
    """Sudah dicoba, tetapi AI luar tidak menjawab dengan benar."""


def _shown(plan: Plan, mask: Mask) -> Plan:
    show = mask.show
    return Plan(show(plan.meaning), tuple(replace(s, target=show(s.target), exclude=show(s.exclude), where=show(s.where), using=show(s.using), time=show(s.time)) for s in plan.steps), show(plan.say))


class Gateway:
    def __init__(self, db: Path, private: Callable[[], bool], limit_usd: Callable[[], float], key: Callable[[str], str | None], chosen: Callable[[], str] = lambda: "haiku") -> None:
        self._path, self._private, self._limit, self._key, self._chosen = db, private, limit_usd, key, chosen
        with self._db() as c:
            c.execute("CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY, at TEXT NOT NULL, purpose TEXT NOT NULL, body TEXT NOT NULL, usd REAL NOT NULL)")
            c.execute("CREATE TABLE IF NOT EXISTS spend(month TEXT PRIMARY KEY, usd REAL NOT NULL)")

    def _db(self) -> Any:
        connection = sqlite3.connect(self._path, isolation_level=None, timeout=5)
        connection.execute("PRAGMA secure_delete=ON")  # kiriman yang dihapus user tidak boleh tersisa di berkas
        return closing(connection)

    @property
    def provider(self) -> Provider:
        return ALL[self._chosen()]

    def plan(self, text: str, catalog: Catalog) -> Plan:
        """Minta AI luar menyusun rencana. Hanya kalimat ini yang dikirim, sudah disamarkan: keadaan laptop dan obrolan sebelumnya tidak ikut."""
        if kinds := red.find(text):
            raise Blocked(f"Kalimatmu memuat {', '.join(kinds)}, jadi tidak kukirim ke luar.")
        mask = Mask(catalog)
        reply = self.send("memahami perintah", [Piece(Label.KUNING, prompt.message(mask.hide(text)))], system=prompt.system(), schema=prompt.SCHEMA)
        try:
            return _shown(prompt.read(json.loads(reply), self.provider.id), mask)
        except (ValueError, KeyError, TypeError):
            raise Unavailable(f"Jawaban {self.provider.label} tidak sesuai bentuknya.") from None

    def send(self, purpose: str, pieces: Sequence[Piece], *, consent: bool = False, system: str = "", schema: dict[str, Any] | None = None) -> str:
        if self._private():
            raise Blocked("Mode Privat menyala, jadi tidak ada yang dikirim ke luar.")
        to = self.provider
        for piece in pieces:
            if not isinstance(piece, Piece) or not isinstance(piece.label, Label):
                raise Blocked("Ada data tanpa label privasi.")
            if piece.label is Label.MERAH or red.find(piece.text):
                raise Blocked("Ada data merah, jadi tidak kukirim ke luar.")
            if piece.label is Label.KUNING_TUA and to.trains:
                raise Blocked(f"Isi file tidak pernah dikirim ke {to.label}, karena boleh dipakai untuk melatih modelnya.")
            if piece.label is Label.KUNING_TUA and not consent:
                raise Blocked("Isi file hanya dikirim setelah kamu izinkan.")
        key = self._key(to.id)
        if not key:
            raise Blocked(f"Kunci {to.label} belum dipasang.")
        body = json.dumps(to.build("\n\n".join(p.text for p in pieces), system, schema), ensure_ascii=False)
        # Batas atas biaya kiriman ini: satu byte paling banyak satu token.
        ceiling = len(body.encode()) * to.usd_in + MAX_TOKENS * to.usd_out
        if self.month_usd() + ceiling > self._limit():
            raise Blocked("Batas biaya AI luar bulan ini sudah tercapai.")
        # Dicatat sebelum dikirim: permintaan yang putus di tengah jalan mungkin sudah sampai.
        row = self._record(purpose, body, ceiling)
        try:
            text, used, made, finished = to.read(egress.post_ai(body.encode(), key, to))
            self._settle(row, ceiling, used * to.usd_in + made * to.usd_out)
            if not finished or not text:
                raise Unavailable(f"{to.label} tidak menyelesaikan jawabannya.")
            return text
        except egress.Refused as error:
            self._settle(row, ceiling, 0)
            reason = {400: "Kunci atau permintaannya ditolak.", 401: "Kuncinya ditolak.", 402: "Saldo API-nya kosong (terpisah dari langganan).", 403: "Kuncinya ditolak.", 429: "Jatahnya sedang habis, coba lagi nanti."}
            raise Unavailable(f"{to.label}: {reason.get(error.status, f'sedang bermasalah (kode {error.status}).')}") from None
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            raise Unavailable(f"{to.label} tidak bisa dihubungi.") from None
        except Exception as error:
            if type(error).__module__.split(".")[0] in ("httpx", "httpcore"):  # rantai galatnya dibuang karena memuat header berisi kunci
                raise Unavailable(f"{to.label} tidak bisa dihubungi.") from None
            raise

    def handed_over(self, text: str) -> None:
        """Serahan ke Claude Code dijalankan user di jendelanya sendiri, tanpa samaran. Tetap dicatat supaya halaman kiriman lengkap."""
        if self._private() or red.find(text):
            raise Blocked("Kalimat ini tidak boleh keluar dari laptop.")
        self._record("serahkan ke Claude Code", text, 0.0)

    def prune(self) -> None:
        with self._db() as c:
            c.execute("DELETE FROM outbox WHERE at<?", (f"{datetime.now():%Y-%m-%d}",))

    def _record(self, purpose: str, body: str, usd: float) -> int:
        now = datetime.now()
        with self._db() as c:
            c.execute("INSERT INTO spend VALUES(?,?) ON CONFLICT(month) DO UPDATE SET usd=usd+excluded.usd", (f"{now:%Y-%m}", usd))
            return c.execute("INSERT INTO outbox(at,purpose,body,usd) VALUES(?,?,?,?)", (now.isoformat(timespec="seconds"), purpose, body, usd)).lastrowid

    def _settle(self, row: int, ceiling: float, usd: float) -> None:
        with self._db() as c:
            c.execute("UPDATE outbox SET usd=? WHERE id=?", (usd, row))
            c.execute("UPDATE spend SET usd=max(0,usd+?) WHERE month=?", (usd - ceiling, f"{datetime.now():%Y-%m}"))

    def month_usd(self) -> float:
        with self._db() as c:
            row = c.execute("SELECT usd FROM spend WHERE month=?", (f"{datetime.now():%Y-%m}",)).fetchone()
        return row[0] if row else 0.0

    def outbox(self) -> list[dict[str, Any]]:
        """Isi persis kiriman hari ini. Yang lebih lama dibuang."""
        self.prune()
        with self._db() as c:
            return [dict(zip(("id", "at", "purpose", "body", "usd"), r)) for r in c.execute("SELECT * FROM outbox ORDER BY id")]

    def clear_outbox(self) -> int:
        with self._db() as c:
            return c.execute("DELETE FROM outbox").rowcount
