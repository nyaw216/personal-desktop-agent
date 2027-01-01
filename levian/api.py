"""API lokal: hanya loopback, wajib token sesi, dan hanya menerima token pilihan buatan server."""

from __future__ import annotations

import hmac
import json
import logging
import mimetypes
import queue
import re
import threading
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal

import keyring
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from levian import config, routines
from levian.actions import work
from levian.privacy.gateway import Blocked, Label, Piece, Unavailable
from levian.privacy.providers import ALL as PROVIDERS
from levian.runtime import _SERVICES, _USER, Runtime, read_key
from levian.shell import lively

log = logging.getLogger("levian")
mimetypes.add_type("text/javascript", ".js")  # registry Windows kadang mengisinya text/plain, lalu modulnya ditolak
TOKEN_HEADER = "x-levian-token"
_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'",
    "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store", "Cross-Origin-Resource-Policy": "same-origin",
}
_MAX_BODY = 16_384
_WALLPAPER = re.compile(r"https://[0-9a-f]{8,64}\.localhost")
"""Asal halaman yang ditampilkan Lively dari folder paketnya."""
_DOOR = frozenset({("GET", "/api/home"), ("POST", "/api/command"), ("POST", "/api/choose"), ("POST", "/api/cancel"), ("POST", "/api/correct"), ("POST", "/api/stop"), ("POST", "/api/paste"), ("POST", "/api/warm"), ("POST", "/api/touch")})
"""Yang boleh dipakai wallpaper: ngobrol dan keadaan maskot. Setelan, kunci, dan obrolan lama tidak."""


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


_Skip = Annotated[list[Annotated[str, Field(max_length=300)]], Field(max_length=100)]


class Text(_Body):
    text: Annotated[str, Field(max_length=5000)]
    skip: _Skip | None = None


class Token(_Body):
    token: Annotated[str, Field(max_length=64)]


class Choose(Token):
    skip: _Skip = []


class ReplyId(_Body):
    reply_id: int


class Key(_Body):
    key: Annotated[str, StringConstraints(strip_whitespace=True, min_length=20, max_length=220)]


class Changes(_Body):
    brain_mode: Literal["privat", "otomatis", "luar"] | None = None
    cloud: Literal["haiku", "gemini"] | None = None
    limit_usd: Annotated[float, Field(ge=0, le=50)] | None = None
    autostart: bool | None = None
    panel: bool | None = None
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=30)] | None = None
    lms_url: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None = None
    learn: bool | None = None
    wallpaper: bool | None = None


def _error(status: int, code: str, reason: str, action: str) -> JSONResponse:
    return JSONResponse({"code": code, "friendly_reason": reason, "suggested_action": action}, status, headers=_HEADERS)


def _bad_key() -> JSONResponse:
    return _error(422, "KUNCI", "Kuncinya belum tersimpan, karena bentuknya tidak sesuai.",
                  "Kunci Claude diawali sk-ant-, kunci Gemini diawali AIza atau AQ. Kalau ada titik-titik di tengahnya, itu versi yang disamarkan: buat kunci baru, lalu salin saat pertama kali ditampilkan.")


def create_app(token: str, port: int, runtime: Runtime, door: str = "") -> FastAPI:
    """`door`: token khusus wallpaper. Kosong berarti pintunya tertutup."""
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    origins = {f"http://{h}" for h in hosts}

    @app.middleware("http")
    async def border(request: Request, call_next: Any) -> Response:
        """Situs lain di browser bisa mencoba port ini, jadi asal, alamat, dan token diperiksa sebelum apa pun."""
        if request.headers.get("host", "").lower() not in hosts:
            return _error(403, "HOST", "Permintaan ini bukan dari Levian.", "Pakai jendela Levian.")
        origin, mine, extra = request.headers.get("origin"), token, {}
        if door and runtime.settings["wallpaper"] and origin and _WALLPAPER.fullmatch(origin):
            asking = request.method == "OPTIONS"
            if (request.headers.get("access-control-request-method", "") if asking else request.method, request.url.path) not in _DOOR:
                return _error(403, "PINTU", "Itu tidak bisa dibuka dari wallpaper.", "Pakai jendela Levian.")
            extra = {"Access-Control-Allow-Origin": origin, "Vary": "Origin"}
            if asking:
                return Response(status_code=204, headers={**_HEADERS, **extra, "Access-Control-Allow-Methods": "GET, POST", "Access-Control-Allow-Headers": f"content-type, {TOKEN_HEADER}",
                                                          "Access-Control-Allow-Private-Network": "true", "Access-Control-Max-Age": "600"})
            mine = door
        elif (origin is not None and origin not in origins) or request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
            return _error(403, "ASAL", "Permintaan dari situs lain ditolak.", "Pakai jendela Levian.")
        if request.url.path.startswith("/api/"):
            if not hmac.compare_digest(request.headers.get(TOKEN_HEADER, "").encode(), mine.encode()):
                return _error(403, "TOKEN", "Sesi ini tidak dikenal.", "Tutup lalu buka lagi Levian.")
            if request.method not in ("GET", "HEAD"):
                size = request.headers.get("content-length", "0")
                if "transfer-encoding" in request.headers or not size.isdigit() or int(size) > _MAX_BODY:
                    return _error(413, "UKURAN", "Teksnya terlalu panjang.", "Coba kalimat yang lebih pendek.")
                if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
                    return _error(415, "BENTUK", "Bentuk permintaannya tidak dikenal.", "Tutup lalu buka lagi Levian.")
        elif request.method not in ("GET", "HEAD"):
            return _error(405, "METODE", "Permintaan ini tidak dikenal.", "Pakai jendela Levian.")
        try:
            reply = await call_next(request)
        except Exception as error:
            log.error("galat API %s: %s", request.url.path, type(error).__name__)
            return _error(500, "GALAT", "Ada yang salah di sisiku.", "Coba sekali lagi.")
        reply.headers.update({**_HEADERS, **extra})
        return reply

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, error: RequestValidationError) -> JSONResponse:
        # Isi yang dikirim tidak diulang di jawaban atau log: bisa jadi kunci yang salah ketik.
        if request.url.path.startswith("/api/settings/keys/"):
            return _bad_key()
        return _error(422, "ISIAN", "Isiannya tidak sesuai.", "Periksa lagi, lalu coba simpan.")

    @app.get("/api/home")
    def home() -> dict[str, Any]:
        return runtime.home()

    def answered(reply: dict[str, Any]) -> dict[str, Any]:
        if reply["status"] == "selesai" and reply["id"] and runtime.settings["first_run"]:  # sapaan belum dihitung sudah mencoba
            runtime.settings.update(first_run=False)
        runtime.wake()
        runtime.on_change()
        return reply

    def flowing(deed: Callable[[Callable[[dict[str, Any]], None]], dict[str, Any]]) -> StreamingResponse:
        """Satu baris JSON per kejadian, supaya user melihat prosesnya. Baris terakhir selalu jawabannya.

        Pekerjaannya tetap diselesaikan walau jendelanya ditutup di tengah jalan; hasilnya tersimpan di obrolan."""
        events: queue.SimpleQueue[dict[str, Any] | None] = queue.SimpleQueue()

        def work_() -> None:
            try:
                events.put({"type": "akhir", "reply": answered(deed(events.put))})
            except Exception as error:
                log.error("aliran jawaban putus: %s", type(error).__name__)
            finally:
                events.put(None)

        def lines() -> Iterator[str]:
            while (event := events.get()) is not None:
                yield json.dumps(event, ensure_ascii=False) + "\n"

        threading.Thread(target=work_, name="levian-jawab", daemon=True).start()
        return StreamingResponse(lines(), media_type="application/x-ndjson")

    @app.post("/api/command")
    def command(body: Text) -> StreamingResponse:
        return flowing(lambda emit: runtime.engine.command(body.text, emit, body.skip))

    @app.post("/api/choose")
    def choose(body: Choose) -> StreamingResponse:
        return flowing(lambda emit: runtime.engine.choose(body.token, body.skip, emit))

    @app.post("/api/stop")
    def stop() -> dict[str, Any]:
        runtime.engine.stop()
        return {"ok": True}

    @app.post("/api/warm")
    def warm() -> dict[str, bool]:
        """User mulai mengetik di wallpaper: otaknya disiapkan sebelum pesannya terkirim."""
        runtime.warm()
        return {"ok": True}

    @app.post("/api/touch")
    def touch() -> dict[str, bool]:
        """Klik pertama di wallpaper sesudah memakai app lain tidak sampai ke halamannya."""
        return {"ok": lively.touch()}

    @app.post("/api/paste")
    def paste() -> dict[str, str]:
        return {"text": lively.clipboard()[:5000]}

    @app.get("/api/chats")
    def chats() -> dict[str, Any]:
        return {"chats": runtime.memory.chats(), "current": runtime.engine.talk.chat}

    @app.get("/api/chats/{chat_id}")
    def chat(chat_id: int) -> dict[str, Any]:
        rows = [{"id": m["id"], "at": m["at"], "role": m["role"], "text": m["text"], "data": m["data"]} for m in runtime.memory.messages(chat_id)]
        return {"messages": rows, "waiting": runtime.engine.talk.asking() if chat_id == runtime.engine.talk.chat else None}

    def moved(chat_id: int | None) -> dict[str, Any]:
        runtime.engine.open_chat(chat_id)
        runtime.on_change()
        return {"current": runtime.engine.talk.chat}

    @app.post("/api/chats")
    def new_chat() -> dict[str, Any]:
        return moved(None)

    @app.post("/api/chats/{chat_id}/open")
    def open_chat(chat_id: int) -> dict[str, Any]:
        return moved(chat_id if runtime.memory.messages(chat_id, 1) else None)

    @app.delete("/api/chats/{chat_id}")
    def delete_chat(chat_id: int) -> dict[str, Any]:
        return {"deleted": runtime.engine.forget_chat(chat_id), "current": runtime.engine.talk.chat}

    @app.delete("/api/chats")
    def delete_chats() -> dict[str, Any]:
        return {"deleted": runtime.engine.forget_chat(None), "current": None}

    @app.post("/api/cancel")
    def cancel(body: Token) -> dict[str, Any]:
        return runtime.engine.cancel(body.token)

    @app.post("/api/correct")
    def correct(body: ReplyId) -> dict[str, Any]:
        return runtime.engine.correct(body.reply_id)

    @app.get("/api/tasks")
    def tasks() -> dict[str, Any]:
        now, rows = datetime.now(), []
        for t in runtime.memory.tasks():
            due = datetime.fromisoformat(t["due"])
            rows.append({"id": t["id"], "title": t["title"], "course": t["course"], "due_text": work.when(due, now), "due_iso": t["due"],
                         "urgent": now <= due <= now + timedelta(days=2), "overdue": due < now})
        return {"tasks": rows}

    @app.post("/api/tasks/{task_id}/done")
    def done(task_id: int) -> dict[str, Any]:
        ok = runtime.memory.finish_task(task_id)
        runtime.on_change()
        return {"ok": ok}

    @app.get("/api/card")
    def card() -> dict[str, Any]:
        return {"card": runtime.current_card()}

    @app.post("/api/card/{card_id}/dismiss")
    def dismiss(card_id: int) -> dict[str, Any]:
        runtime.dismiss(card_id)
        return {"ok": True}

    def settings_view() -> dict[str, Any]:
        s, b = runtime.settings, runtime.brain
        return {"brain_mode": s["brain_mode"], "cloud": {"chosen": runtime.gateway.provider.id, "has_key": bool(read_key(runtime.gateway.provider.id)), "month_usd": round(runtime.gateway.month_usd(), 4), "limit_usd": s["limit_usd"]},
                "model": {"id": b.model.id, "label": b.model.label, "size_mb": b.model.size_mb, "state": "belum_ada" if not b.installed and b.state != "mengunduh" else b.state, "percent": b.percent, "error": b.error, "spare": "" if b.installed or b.state == "belum_ada" else b.spare.label if b.spare else ""},
                "autostart": autostart.enabled(), "panel": s["panel"], "wallpaper": {"on": s["wallpaper"], "found": runtime.wall.found, "typing": runtime.wall.typing}, "hotkey": runtime.hotkey, "hotkey_ok": runtime.hotkey_ok, "name": s["name"], "learn": s["learn"],
                "retention_days": config.RETENTION_DAYS, "lms_url": s["sites"].get("lms", "")}

    from levian.shell import autostart

    @app.get("/api/settings")
    def settings() -> dict[str, Any]:
        return settings_view()

    @app.put("/api/settings")
    def change(body: Changes) -> Any:
        changes = body.model_dump(exclude_none=True)
        if (url := changes.pop("lms_url", None)) is not None:
            if url and not config.safe_url(url):
                return _error(422, "ALAMAT", "Alamat LMS-nya tidak sah.", "Salin alamat halaman depannya saja, diawali https://.")
            if re.search(r"[?&#]|token|key=", url, re.IGNORECASE):
                return _error(422, "ALAMAT", "Alamat itu memuat token atau parameter pribadi.", "Pakai alamat halaman depannya saja.")
            changes["sites"] = {**runtime.settings["sites"], "lms": url}
        if (on := changes.pop("autostart", None)) is not None:
            autostart.enable(on)
        if changes.get("wallpaper"):
            before = runtime.settings["before_wallpaper"] if runtime.settings["wallpaper"] else {"panel": runtime.settings["panel"], "icons": lively.icons_shown()}
            try:
                runtime.wall.show()
            except lively.NotReady as error:
                return _error(409, "LIVELY", "Wallpapernya belum bisa dipasang.", str(error))
            changes |= {"panel": False, "before_wallpaper": before}  # tempat ngobrolnya pindah ke wallpaper
        elif changes.get("wallpaper") is False and runtime.settings["wallpaper"]:
            before = runtime.settings["before_wallpaper"]
            runtime.wall.remove(before.get("icons", True))
            changes |= {"panel": before.get("panel", True), "before_wallpaper": {}}
        if changes.get("learn") is False:
            runtime.memory.clear_opens()
        if "limit_usd" in changes:
            changes["limit_usd"] = float(changes["limit_usd"])
        runtime.settings.update(**changes)
        runtime.on_change()
        return settings_view()

    @app.put("/api/settings/keys/{provider}")
    def save_key(provider: Literal["haiku", "gemini"], body: Key) -> Any:
        if not re.fullmatch(PROVIDERS[provider].key_pattern, body.key):
            return _bad_key()
        keyring.set_password(_SERVICES[provider], _USER, body.key)
        return {"has_key": True}

    @app.delete("/api/settings/keys/{provider}")
    def drop_key(provider: Literal["haiku", "gemini"]) -> dict[str, Any]:
        if read_key(provider):
            keyring.delete_password(_SERVICES[provider], _USER)
        return {"has_key": False}

    @app.post("/api/settings/cloud-test")
    def test_key() -> dict[str, Any]:
        try:
            runtime.gateway.send("tes kunci", [Piece(Label.HIJAU, "Balas dengan satu kata: siap")])
            return {"ok": True, "message": "Kuncinya bekerja."}
        except (Blocked, Unavailable) as error:
            return {"ok": False, "message": str(error)}

    @app.post("/api/model/download")
    def download() -> dict[str, Any]:
        runtime.brain.download()
        return {"state": runtime.brain.state}

    @app.post("/api/model/cancel")
    def cancel_download() -> dict[str, Any]:
        runtime.brain.cancel()
        return {"state": runtime.brain.state}

    @app.delete("/api/model")
    def delete_model() -> dict[str, Any]:
        runtime.brain.delete()
        return {"state": runtime.brain.state}

    @app.get("/api/routines")
    def taught() -> dict[str, Any]:
        return {"routines": [{"id": r["id"], "label": r["label"], "opens": routines.shown(r)} for r in runtime.memory.routines()]}

    @app.delete("/api/routines/{routine_id}")
    def forget(routine_id: int) -> dict[str, Any]:
        return {"ok": runtime.memory.delete_routine(routine_id)}

    @app.get("/api/outbox")
    def outbox() -> dict[str, Any]:
        return {"entries": runtime.gateway.outbox()}

    @app.delete("/api/outbox")
    def clear() -> dict[str, Any]:
        return {"deleted": runtime.gateway.clear_outbox()}

    app.mount("/", StaticFiles(directory=config.ROOT / "levian/ui", html=True))
    return app
