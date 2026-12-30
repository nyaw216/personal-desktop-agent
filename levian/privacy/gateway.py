"""Gerbang keluar. Semua yang menuju AI luar lewat sini, dan bawaannya menolak."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any

from levian.brain import prompt
from levian.contracts import Catalog
from levian.privacy import egress, red
from levian.privacy.redact import Mask

MODEL = "claude-haiku-5-5"
_USD_IN, _USD_OUT = 0.10 / 1e6, 0.50 / 1e6
_MAX_TOKENS = 200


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


class Gateway:
    def __init__(self, db: Path, private: Callable[[], bool], limit_usd: Callable[[], float], key: Callable[[], str | None]) -> None:
        self._path, self._private, self._limit, self._key = db, private, limit_usd, key
        with self._db() as c:
            c.execute("CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY, at TEXT NOT NULL, purpose TEXT NOT NULL, body TEXT NOT NULL, usd REAL NOT NULL)")
            c.execute("CREATE TABLE IF NOT EXISTS spend(month TEXT PRIMARY KEY, usd REAL NOT NULL)")

    def _db(self) -> Any:
        connection = sqlite3.connect(self._path, isolation_level=None, timeout=5)
        connection.execute("PRAGMA secure_delete=ON")  # kiriman yang dihapus user tidak boleh tersisa di berkas
        return closing(connection)

    def understand(self, text: str, catalog: Catalog) -> dict[str, str]:
        """Minta Haiku memilih aksi. Kalimat disamarkan di sini, jawabannya dikembalikan ke nama asli di sini juga."""
        if kinds := red.find(text):
            raise Blocked(f"Kalimatmu memuat {', '.join(kinds)}, jadi tidak kukirim ke luar.")
        mask = Mask(catalog)
        reply = self.send("memahami perintah", [Piece(Label.KUNING, mask.hide(text))], system=prompt.system(), schema=prompt.SCHEMA)
        try:
            answer = json.loads(reply)
            return {k: mask.show(str(answer[k])) for k in ("aksi", "target", "waktu")}
        except (ValueError, KeyError, TypeError):
            raise Unavailable("Jawaban Haiku tidak sesuai bentuknya.") from None

    def send(self, purpose: str, pieces: Sequence[Piece], *, consent: bool = False, system: str = "", schema: dict[str, Any] | None = None) -> str:
        if self._private():
            raise Blocked("Mode Privat menyala, jadi tidak ada yang dikirim ke luar.")
        for piece in pieces:
            if not isinstance(piece, Piece) or not isinstance(piece.label, Label):
                raise Blocked("Ada data tanpa label privasi.")
            if piece.label is Label.MERAH or red.find(piece.text):
                raise Blocked("Ada data merah, jadi tidak kukirim ke luar.")
            if piece.label is Label.KUNING_TUA and not consent:
                raise Blocked("Isi file hanya dikirim setelah kamu izinkan.")
        key = self._key()
        if not key:
            raise Blocked("Kunci Haiku belum dipasang.")
        payload: dict[str, Any] = {"model": MODEL, "max_tokens": _MAX_TOKENS, "thinking": {"type": "disabled"},
                                   "messages": [{"role": "user", "content": "\n\n".join(p.text for p in pieces)}]}
        if system:
            payload["system"] = system
        if schema:
            payload["output_config"] = {"format": {"type": "json_schema", "schema": schema}}
        body = json.dumps(payload, ensure_ascii=False)
        # Batas atas biaya kiriman ini: satu byte paling banyak satu token.
        ceiling = len(body.encode()) * _USD_IN + _MAX_TOKENS * _USD_OUT
        if self.month_usd() + ceiling > self._limit():
            raise Blocked("Batas biaya Haiku bulan ini sudah tercapai.")
        # Dicatat sebelum dikirim: permintaan yang putus di tengah jalan mungkin sudah sampai.
        row = self._record(purpose, body, ceiling)
        try:
            reply = egress.post_ai(body.encode(), key)
            usage = reply["usage"]
            self._settle(row, ceiling, usage["input_tokens"] * _USD_IN + usage["output_tokens"] * _USD_OUT)
            if reply["stop_reason"] != "end_turn":
                raise Unavailable("Haiku tidak menyelesaikan jawabannya.")
            return next(b["text"] for b in reply["content"] if b["type"] == "text")
        except egress.Refused as error:
            self._settle(row, ceiling, 0)
            reason = {401: "Kunci Haiku ditolak.", 402: "Saldo Haiku habis.", 403: "Kunci Haiku ditolak.", 429: "Haiku sedang membatasi permintaan."}
            raise Unavailable(reason.get(error.status, f"Haiku sedang bermasalah (kode {error.status}).")) from None
        except (OSError, ValueError, KeyError, StopIteration, TypeError):
            raise Unavailable("Haiku tidak bisa dihubungi.") from None
        except Exception as error:
            if type(error).__module__.split(".")[0] in ("httpx", "httpcore"):  # rantai galatnya dibuang karena memuat header berisi kunci
                raise Unavailable("Haiku tidak bisa dihubungi.") from None
            raise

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
        today = f"{datetime.now():%Y-%m-%d}"
        with self._db() as c:
            c.execute("DELETE FROM outbox WHERE at<?", (today,))
            return [dict(zip(("id", "at", "purpose", "body", "usd"), r)) for r in c.execute("SELECT * FROM outbox ORDER BY id")]

    def clear_outbox(self) -> int:
        with self._db() as c:
            return c.execute("DELETE FROM outbox").rowcount
