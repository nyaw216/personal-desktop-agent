"""Ingatan Levian di SQLite. Setiap teks user dibersihkan dari data merah sebelum disimpan."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from collections.abc import Iterable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from levian.config import RETENTION_DAYS
from levian.privacy.red import scrub
from levian.router.timeparse import following

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, title TEXT NOT NULL, course TEXT NOT NULL DEFAULT '', due TEXT NOT NULL, done_at TEXT, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cards(id INTEGER PRIMARY KEY, at TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL DEFAULT '', urgent INTEGER NOT NULL, state TEXT NOT NULL DEFAULT 'menunggu', source TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY, at TEXT NOT NULL, text TEXT NOT NULL, action TEXT NOT NULL, status TEXT NOT NULL, source TEXT NOT NULL, ms INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS corrections(id INTEGER PRIMARY KEY, at TEXT NOT NULL, text TEXT NOT NULL, wrong TEXT NOT NULL, right TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(boot TEXT PRIMARY KEY, at TEXT NOT NULL, apps TEXT NOT NULL, project TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS routines(id INTEGER PRIMARY KEY, at TEXT NOT NULL, key TEXT NOT NULL UNIQUE, label TEXT NOT NULL, steps TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS opens(id INTEGER PRIMARY KEY, at TEXT NOT NULL, app TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS facts(id INTEGER PRIMARY KEY, at TEXT NOT NULL, text TEXT NOT NULL UNIQUE, until TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS choices(text TEXT PRIMARY KEY, at TEXT NOT NULL, action TEXT NOT NULL, item TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS chats(id INTEGER PRIMARY KEY, at TEXT NOT NULL, title TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, chat INTEGER NOT NULL REFERENCES chats(id) ON DELETE CASCADE, at TEXT NOT NULL, role TEXT NOT NULL, text TEXT NOT NULL, data TEXT NOT NULL DEFAULT '{}');
CREATE INDEX IF NOT EXISTS messages_chat ON messages(chat, id);
CREATE TABLE IF NOT EXISTS blocks(id INTEGER PRIMARY KEY, start TEXT NOT NULL, end TEXT NOT NULL, task INTEGER NOT NULL, odd INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS conditions(id INTEGER PRIMARY KEY, at TEXT NOT NULL, rules TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS moves(id INTEGER PRIMARY KEY, batch TEXT NOT NULL, source TEXT NOT NULL, target TEXT NOT NULL);
"""


def _clean(value: Any) -> Any:
    if isinstance(value, str):
        return scrub(value)
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    return [_clean(v) for v in value] if isinstance(value, (list, tuple)) else value


class Memory:
    def __init__(self, path: Path) -> None:
        self._lock = threading.RLock()
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None, timeout=5)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.execute("PRAGMA secure_delete=ON")  # obrolan yang dihapus user tidak boleh tersisa di berkas
        self._db.executescript(_SCHEMA)
        have = {r["name"] for r in self._db.execute("PRAGMA table_info(tasks)")}
        for column in ("minutes", "lasts"):  # kolom yang belum ada di data dari versi lama
            if column not in have:
                self._db.execute(f"ALTER TABLE tasks ADD COLUMN {column} INTEGER NOT NULL DEFAULT 0")
        if "every" not in {r["name"] for r in self._db.execute("PRAGMA table_info(cards)")}:
            self._db.execute("ALTER TABLE cards ADD COLUMN every TEXT NOT NULL DEFAULT ''")
        if "until" not in {r["name"] for r in self._db.execute("PRAGMA table_info(facts)")}:
            self._db.execute("ALTER TABLE facts ADD COLUMN until TEXT NOT NULL DEFAULT ''")
        self.prune()

    def _run(self, sql: str, *values: Any) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, values)]

    def _insert(self, sql: str, *values: Any) -> int:
        with self._lock:
            return int(self._db.execute(sql, values).lastrowid or 0)

    def prune(self, now: datetime | None = None) -> None:
        limit = ((now or datetime.now()) - timedelta(days=RETENTION_DAYS)).isoformat()
        for table, column in (("history", "at"), ("corrections", "at"), ("choices", "at"), ("sessions", "at"), ("opens", "at"), ("blocks", "end"), ("conditions", "at"), ("cards", "at"), ("messages", "at"), ("chats", "at"), ("tasks", "done_at")):
            self._run(f"DELETE FROM {table} WHERE {column} IS NOT NULL AND {column}<?", limit)

    # Tugas
    def add_task(self, title: str, course: str, due: datetime, lasts: int = 0) -> int:
        return self._insert("INSERT INTO tasks(title,course,due,created,lasts) VALUES(?,?,?,?,?)", scrub(title), course, due.isoformat(timespec="minutes"), datetime.now().isoformat(), lasts)

    def set_effort(self, task_id: int, minutes: int) -> None:
        self._run("UPDATE tasks SET minutes=? WHERE id=?", minutes, task_id)

    def tasks(self) -> list[dict[str, Any]]:
        return self._run("SELECT * FROM tasks WHERE done_at IS NULL ORDER BY due")

    def move_task(self, task_id: int, due: datetime) -> None:
        """Ganti tenggat. Peringatan untuk tenggat lama dibuang supaya yang baru dibuat ulang."""
        with self._lock:
            self._db.execute("DELETE FROM cards WHERE source LIKE ?", (f"tenggat-{int(task_id)}-%",))
            self._db.execute("UPDATE tasks SET due=? WHERE id=?", (due.isoformat(timespec="minutes"), task_id))

    def change_task(self, task_id: int, title: str, due: datetime, lasts: int) -> None:
        self.move_task(task_id, due)
        self._run("UPDATE tasks SET title=?, lasts=? WHERE id=?", scrub(title), lasts, task_id)

    def finish_task(self, task_id: int) -> bool:
        with self._lock:
            self._db.execute("UPDATE cards SET state='selesai' WHERE source LIKE ? OR source LIKE ?", (f"tenggat-{int(task_id)}-%", f"jadwal-{int(task_id)}-%"))
            self._db.execute("DELETE FROM blocks WHERE task=? AND start>?", (task_id, datetime.now().isoformat()))
            return self._db.execute("UPDATE tasks SET done_at=? WHERE id=? AND done_at IS NULL", (datetime.now().isoformat(), task_id)).rowcount == 1

    # Fakta tentang user, dari ceritanya sendiri. Bertahan sampai user menghapusnya, atau sampai `until` bila ia bilang hanya sementara.
    def facts(self, now: datetime | None = None) -> list[dict[str, Any]]:
        return self._run("SELECT * FROM facts WHERE until='' OR until>=? ORDER BY id", now.isoformat() if now else "")

    def add_fact(self, text: str, now: datetime, until: datetime | None = None) -> None:
        self._run("INSERT INTO facts(at,text,until) VALUES(?,?,?) ON CONFLICT(text) DO UPDATE SET at=excluded.at, until=excluded.until", now.isoformat(), scrub(text), until.isoformat() if until else "")
        self._run("DELETE FROM facts WHERE id NOT IN (SELECT id FROM facts ORDER BY id DESC LIMIT 200)")

    def delete_fact(self, fact_id: int) -> None:
        self._run("DELETE FROM facts WHERE id=?", fact_id)

    # Jadwal pengerjaan
    def blocks(self) -> list[dict[str, Any]]:
        return self._run("SELECT * FROM blocks ORDER BY start")

    def save_blocks(self, now: datetime, rows: list[tuple[datetime, datetime, int, bool, str]]) -> None:
        """Mengganti jadwal ke depan beserta pengingatnya. Sesi yang sudah lewat tetap tercatat."""
        with self._lock:
            self._db.execute("DELETE FROM blocks WHERE end>?", (now.isoformat(),))
            self._db.execute("DELETE FROM cards WHERE source LIKE 'jadwal-%' AND state='menunggu'")
            for start, end, task, odd, title in rows:
                self._db.execute("INSERT INTO blocks(start,end,task,odd) VALUES(?,?,?,?)", (start.isoformat(), end.isoformat(), task, int(odd)))
                self.add_card(start, f"Waktunya {title}", f"Sampai {end:%H.%M}.", urgent=False, source=f"jadwal-{task}-{start:%Y%m%d%H%M}")

    def drop_past_blocks(self, now: datetime, since: datetime) -> int:
        with self._lock:
            return self._db.execute("DELETE FROM blocks WHERE end<=? AND end>?", (now.isoformat(), since.isoformat())).rowcount

    def conditions(self) -> list[dict[str, Any]]:
        return self._run("SELECT at,rules FROM conditions ORDER BY id")

    def add_conditions(self, at: datetime, rules: list[str]) -> None:
        """Hanya tanggal dan jam hasil hitungan yang disimpan, bukan kalimat user."""
        for one in rules:
            self._insert("INSERT INTO conditions(at,rules) VALUES(?,?)", at.isoformat(timespec="seconds"), one)

    def clear_conditions(self) -> None:
        self._run("DELETE FROM conditions")

    # Kartu dan pengingat
    def add_card(self, at: datetime, title: str, body: str = "", urgent: bool = True, source: str | None = None, every: str = "") -> int:
        """`source` yang sama tidak dibuat dua kali, jadi peringatan tenggat tidak berulang."""
        return self._insert("INSERT OR IGNORE INTO cards(at,title,body,urgent,source,every) VALUES(?,?,?,?,?,?)", at.isoformat(timespec="seconds"), scrub(title), scrub(body), int(urgent), source, every)

    def due_cards(self, now: datetime) -> list[dict[str, Any]]:
        return self._run("SELECT * FROM cards WHERE state='menunggu' AND at<=? ORDER BY urgent DESC, at", now.isoformat(timespec="seconds"))

    def next_card(self, now: datetime) -> datetime | None:
        """Kartu berikutnya yang belum tiba waktunya. Yang sudah tampil tidak dihitung."""
        rows = self._run("SELECT min(at) AS at FROM cards WHERE state='menunggu' AND at>?", now.isoformat(timespec="seconds"))
        return datetime.fromisoformat(rows[0]["at"]) if rows[0]["at"] else None

    def card(self, card_id: int) -> dict[str, Any] | None:
        return next(iter(self._run("SELECT * FROM cards WHERE id=?", card_id)), None)

    def close_alerts(self, source: str) -> None:
        """Keadaan yang dikabarkannya sudah lewat."""
        self._run("UPDATE cards SET state='selesai' WHERE source LIKE ? AND state='menunggu'", f"{source}%")

    def close_card(self, card_id: int, now: datetime | None = None) -> None:
        """Pengingat yang berulang langsung menunggu giliran berikutnya."""
        card = self.card(card_id)
        self._run("UPDATE cards SET state='selesai' WHERE id=?", card_id)
        if card and card["every"] and card["state"] == "menunggu":
            self.add_card(following(card["every"], datetime.fromisoformat(card["at"]), now or datetime.now()), card["title"], card["body"], bool(card["urgent"]), every=card["every"])

    def reminders(self, now: datetime) -> list[dict[str, Any]]:
        """Pengingat yang diminta user dan belum muncul."""
        return self._run("SELECT * FROM cards WHERE state='menunggu' AND source IS NULL AND (at>? OR every!='') ORDER BY at", now.isoformat(timespec="seconds"))

    def cancel_card(self, card_id: int) -> None:
        self._run("UPDATE cards SET state='batal' WHERE id=?", card_id)

    # Riwayat
    def log(self, text: str, action: str, status: str, source: str, ms: int) -> int:
        return self._insert("INSERT INTO history(at,text,action,status,source,ms) VALUES(?,?,?,?,?,?)", datetime.now().isoformat(timespec="seconds"), scrub(text), action, status, source, ms)

    def correct(self, text: str, wrong: str, right: str) -> None:
        self._insert("INSERT INTO corrections(at,text,wrong,right) VALUES(?,?,?,?)", datetime.now().isoformat(timespec="seconds"), scrub(text), wrong, right)

    def corrected(self, text: str) -> str | None:
        """Aksi yang pernah kamu pilih untuk kalimat yang persis sama."""
        rows = self._run("SELECT right FROM corrections WHERE text=? ORDER BY id DESC LIMIT 1", scrub(text))
        return rows[0]["right"] if rows else None

    def remember_choice(self, text: str, action: str, item: str) -> None:
        self._run("INSERT INTO choices VALUES(?,?,?,?) ON CONFLICT(text) DO UPDATE SET at=excluded.at,action=excluded.action,item=excluded.item",
                  scrub(text.lower()), datetime.now().isoformat(timespec="seconds"), action, item)

    def choice(self, text: str) -> tuple[str, str] | None:
        """Benda yang pernah kamu pilih saat kalimat yang sama bermakna ganda."""
        rows = self._run("SELECT action,item FROM choices WHERE text=?", scrub(text.lower()))
        return (rows[0]["action"], rows[0]["item"]) if rows else None

    def forget_choice(self, text: str) -> bool:
        with self._lock:
            return self._db.execute("DELETE FROM choices WHERE text=?", (scrub(text.lower()),)).rowcount == 1

    # Rutinitas yang diajarkan user. Tidak ikut dihapus setelah 90 hari.
    def save_routine(self, key: str, label: str, steps: list[tuple[str, str, str]]) -> None:
        self._run("INSERT INTO routines(at,key,label,steps) VALUES(?,?,?,?) ON CONFLICT(key) DO UPDATE SET at=excluded.at,label=excluded.label,steps=excluded.steps",
                  datetime.now().isoformat(timespec="seconds"), key, label, json.dumps(steps, ensure_ascii=False))

    def routines(self) -> list[dict[str, Any]]:
        return [{**r, "steps": json.loads(r["steps"])} for r in self._run("SELECT * FROM routines ORDER BY label")]

    def routine(self, key: str) -> dict[str, Any] | None:
        return next((r for r in self.routines() if r["key"] == key), None)

    def delete_routine(self, routine_id: int) -> bool:
        with self._lock:
            return self._db.execute("DELETE FROM routines WHERE id=?", (routine_id,)).rowcount == 1

    # App yang dibuka user, untuk mengenali kebiasaannya. Hanya nama app dan jamnya.
    def add_opens(self, at: datetime, apps: list[str]) -> None:
        for app in apps:
            self._insert("INSERT INTO opens(at,app) VALUES(?,?)", at.isoformat(timespec="seconds"), app)

    def opens(self, since: datetime | None = None) -> list[tuple[datetime, str]]:
        return [(datetime.fromisoformat(r["at"]), r["app"]) for r in self._run("SELECT at,app FROM opens WHERE at>=? ORDER BY at", since.isoformat() if since else "")]

    def clear_opens(self) -> None:
        self._run("DELETE FROM opens")

    def history(self) -> list[dict[str, Any]]:
        return self._run("SELECT at,text FROM history ORDER BY id")

    # Sesi terakhir
    def save_session(self, boot: str, apps: list[str], project: str) -> None:
        self._run("INSERT INTO sessions VALUES(?,?,?,?) ON CONFLICT(boot) DO UPDATE SET at=excluded.at,apps=excluded.apps,project=excluded.project",
                  boot, datetime.now().isoformat(timespec="seconds"), json.dumps(apps), project)

    def last_session(self, boot: str) -> dict[str, Any] | None:
        rows = self._run("SELECT * FROM sessions WHERE boot<>? ORDER BY at DESC LIMIT 1", boot)
        return {**rows[0], "apps": json.loads(rows[0]["apps"])} if rows else None

    # Obrolan
    def new_chat(self, title: str, now: datetime | None = None) -> int:
        return self._insert("INSERT INTO chats(at,title) VALUES(?,?)", (now or datetime.now()).isoformat(timespec="seconds"), scrub(title)[:80])

    def chats(self, limit: int = 200) -> list[dict[str, Any]]:
        return self._run("SELECT id,at,title FROM chats ORDER BY at DESC, id DESC LIMIT ?", limit)

    def say(self, chat: int, role: str, text: str, data: dict[str, Any] | None = None, now: datetime | None = None) -> int:
        """Satu ucapan. Semua teksnya dibersihkan dulu, termasuk yang ada di dalam rinciannya."""
        at = (now or datetime.now()).isoformat(timespec="seconds")
        with self._lock:
            row = self._insert("INSERT INTO messages(chat,at,role,text,data) VALUES(?,?,?,?,?)", chat, at, role, scrub(text), json.dumps(_clean(data or {}), ensure_ascii=False))
            self._run("UPDATE chats SET at=? WHERE id=?", at, chat)
            return row

    def messages(self, chat: int, limit: int = 400) -> list[dict[str, Any]]:
        rows = self._run("SELECT * FROM (SELECT * FROM messages WHERE chat=? ORDER BY id DESC LIMIT ?) ORDER BY id", chat, limit)
        return [{**r, "data": json.loads(r["data"])} for r in rows]

    def said_before(self, chat: int, since: datetime, limit: int) -> list[dict[str, Any]]:
        """Ucapan user di obrolan lain, yang terbaru di akhir. Yang sudah diminta dilupakan, atau sudah menjadi ingatan, tidak ikut."""
        return self._run("SELECT * FROM (SELECT id,at,text FROM messages WHERE chat<>? AND role='user' AND at>=? AND COALESCE(json_extract(data,'$.lupa'),json_extract(data,'$.tersimpan')) IS NULL ORDER BY id DESC LIMIT ?) ORDER BY id", chat, since.isoformat(), limit)

    def settled_message(self, now: datetime) -> None:
        """Ucapan terakhir user sudah menjadi ingatan. Yang berlaku kini ingatannya, jadi kalimat lamanya tidak perlu dibaca lagi di hari lain."""
        self._run("UPDATE messages SET data=json_set(data,'$.tersimpan',1) WHERE id=(SELECT MAX(id) FROM messages WHERE role='user') AND at>=?", (now - timedelta(minutes=10)).isoformat())

    def spoken(self, ids: set[int]) -> list[dict[str, Any]]:
        return [r for n in ids for r in self._run("SELECT id,text FROM messages WHERE id=? AND role='user'", n)]

    def hide_messages(self, words: set[str], ids: Iterable[int] = ()) -> int:
        """Ucapan bernomor ini, dan yang memuat salah satu kata ini, tidak lagi diperlihatkan ke otak. Obrolannya sendiri tetap bisa dibaca user."""
        hit = [r["id"] for r in self._run("SELECT id,text,data FROM messages") if words & set(re.findall(r"\w+", f"{r['text']} {r['data']}".lower()))] if words else []
        for row in (*ids, *hit):
            self._run("UPDATE messages SET data=json_set(data,'$.lupa',1) WHERE id=?", row)
        return len(hit)

    def delete_chat(self, chat: int | None = None) -> int:
        """Satu obrolan, atau semuanya bila tidak disebut. Salinan kalimatnya di riwayat perintah ikut hilang, juga dari berkas jurnal."""
        only, which = ("", ()) if chat is None else (" WHERE {}=?", (chat,))
        with self._lock:
            self._db.execute(f"DELETE FROM history WHERE id IN (SELECT json_extract(data,'$.id') FROM messages{only.format('chat')})", which)
            gone = self._db.execute(f"DELETE FROM chats{only.format('id')}", which).rowcount
            self._db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            return gone

    # Pemindahan file, supaya bisa dikembalikan
    def add_move(self, batch: str, source: str, target: str) -> None:
        self._insert("INSERT INTO moves(batch,source,target) VALUES(?,?,?)", batch, source, target)

    def moves(self, batch: str) -> list[dict[str, Any]]:
        return self._run("SELECT * FROM moves WHERE batch=? ORDER BY id DESC", batch)

    def drop_move(self, move_id: int) -> None:
        self._run("DELETE FROM moves WHERE id=?", move_id)

    def close(self) -> None:
        with self._lock:
            self._db.close()
