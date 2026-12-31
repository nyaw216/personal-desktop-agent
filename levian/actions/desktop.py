"""Folder, jendela, suara, pencarian web, dan kunci layar."""

from __future__ import annotations

import ctypes
import os
import re
import time
from collections import defaultdict
from dataclasses import replace
from pathlib import Path
from urllib.parse import quote, quote_plus

import psutil

from levian.actions import launch
from levian.actions.base import ActionError, Context, Outcome, contents, empty, names, place, register, with_message
from levian.actions.work import _files
from levian.contracts import Command, Item, Question
from levian.privacy import red
from levian.router.steps import SOUNDS
from levian.sources import study, volume, win

_EDITORS = re.compile(r"antigravity|visual studio code|cursor|windsurf|vscodium|sublime|webstorm|pycharm|intellij", re.I)


_SPOTS = re.compile(r"(?:folder\s+)?(?:(?P<unduhan>downloads?|unduhan)|(?P<meja>desktop)|(?:my\s+)?(?:documents?|dokumen))(?:nya|ku)?", re.I)


def _written(text: str, spots: dict[str, Path]) -> Path | None:
    """Folder yang letaknya ditulis lengkap: "Documents/Klien/Kopi Senja". Dicocokkan ke folder yang benar-benar ada, yang paling dalam menang."""
    said = text.lower().replace("\\", "/")
    if "/" not in said:
        return None
    paths = ((f"{name}/{p.relative_to(root).as_posix()}".lower(), p) for name, root in spots.items() for p in study.folders([(root, 5)]))
    hits = [(len(path), p) for path, p in paths if re.search(rf"(?<![\w.]){re.escape(path)}(?![\w/-])", said)]
    return max(hits, default=(0, None), key=lambda h: h[0])[1]


_WITHIN = re.compile(r"\b(?:sub)?folder\s+(?P<leaf>\S.{0,40}?)\s+(?:(?:yang|yg)\s+)?(?:ada\s+)?(?:di\s?dalam|dalam|di|punya)\s*(?:(?:folder|direktori)\s+)?(?P<home>\S.{0,40}?)(?:\s+(?:dong|ya+|aja|deh|nih|tolong|please|pls|sekarang|lah|itu))*\W*$", re.I)


def _within(text: str, known: list[Path]) -> list[Path]:
    """"Folder Hardcover yang di dalam DesainUndangan": kedua namanya harus benar-benar ada, yang satu di dalam yang lain."""
    if not (m := _WITHIN.search(text)):
        return []
    tight = lambda s: re.sub(r"[\W_]+", "", s).lower()  # noqa: E731
    leaf, home = tight(m["leaf"]), tight(m["home"])
    return [p for p in known if len(home) > 2 and tight(p.name) == leaf and any(tight(a) == home for a in p.parts[:-1])][:3]


def locate(ctx: Context, cmd: Command, said: str = "") -> Command | Question:
    """Nama folder dari user menjadi folder yang benar-benar ada. Lokasinya selalu dari pemindaian ini, tidak pernah dari teks."""
    desk, downloads, documents = (study.spot(n) for n in ("Desktop", "Downloads", "Documents"))
    if exact := _written(said, {"Desktop": desk, "Downloads": downloads, "Documents": documents}):
        return _one(cmd, [exact])
    if nested := _within(said, study.folders([(desk, 3), (downloads, 2), (documents, 4)])):
        return _one(cmd, nested)
    if not cmd.where and (home := _SPOTS.fullmatch(cmd.text.strip())):  # foldernya sendiri: "buka folder downloads"
        return _one(cmd, [downloads if home["unduhan"] else desk if home["meja"] else documents])
    root, rest = place(ctx, f"{cmd.text} {cmd.where}")
    if root:
        inside = study.folders([(root, 4)])
        elsewhere = [p for p in study.folders([(desk, 2), (downloads, 1)]) if place(ctx, p.name)[0] == root]
        found = (study.find_folders(rest, "", [*inside, *elsewhere], {}) if rest else []) or [root]
        return _one(cmd, found)
    known = [*ctx.projects.values(), *ctx.courses.values(), *study.folders([(desk, 2), (downloads, 1), (documents, 4)])]
    nicknames = {e.label: list(e.aliases) for e in (*ctx.catalog.matkul, *ctx.catalog.proyek)}
    found = study.find_folders(cmd.text, cmd.where, list(dict.fromkeys(known)), nicknames)
    if not found:
        spot = f" di {cmd.where}" if cmd.where else ""
        return Question(f"Aku tidak menemukan folder \"{cmd.text[:50]}\"{spot}. Yang kucari: Documents, Desktop, Downloads, dan proyek yang pernah kamu buka. Coba sebut nama foldernya persis.", needs="nama")
    return _one(cmd, found)


def called_exactly(ctx: Context, name: str) -> Command | None:
    """"Buka LabelBarcode" padahal itu nama folder, dan tidak ada file yang namanya begitu."""
    joined = lambda s: re.sub(r"[\W_]+", "", s).lower()  # noqa: E731
    wanted = joined(name)
    if len(wanted) < 4 or Path(name).suffix or any(joined(f.path.stem) == wanted for f in _files(ctx)):
        return None
    places = study.folders([(study.spot("Desktop"), 2), (study.spot("Downloads"), 1), (study.spot("Documents"), 4)])
    same = [p for p in places if joined(p.name) == wanted]
    return Command("buka_folder", (Item("folder", str(same[0]), same[0].name),)) if len(same) == 1 else None


def _one(cmd: Command, found: list[Path]) -> Command | Question:
    ready = [replace(cmd, items=(Item("folder", str(p), p.name),)) for p in found]
    if len(ready) > 1:
        return Question(f"Ada {len(ready)} folder yang cocok. Yang mana?", tuple(ready))
    return ready[0]


def _opener(ctx: Context, cmd: Command) -> tuple[launch.App | None, str]:
    """(app pembuka, catatan). None berarti File Explorer."""
    if cmd.using is None or cmd.using.label == "File Explorer":
        return None, ""
    app = ctx.apps.get(cmd.using.id)
    if app and app.name == "Antigravity" and (ide := launch._app_named(ctx, "Antigravity IDE")):
        app = ide  # folder dibuka di editornya; app "Antigravity" adalah pengelola agennya
    if app and app.exe and _EDITORS.search(app.name):
        return app, ""
    return None, f" {cmd.using.label} tidak bisa membuka folder, jadi kupakai File Explorer."


def open_folder(ctx: Context, cmd: Command) -> Outcome:
    if not cmd.items:
        found = locate(ctx, cmd)
        if isinstance(found, Question):
            raise ActionError(found.message)
        cmd = found
    path = Path(cmd.items[0].id)
    if not path.is_dir():
        raise ActionError(f"Folder {path.name} sudah tidak ada di tempatnya.")
    app, note = _opener(ctx, cmd)
    if app:
        launch._spawn(app.exe, str(path))
    else:
        os.startfile(path)
    where = app.name if app else "File Explorer"
    root, rest = place(ctx, f"{cmd.text} {cmd.where}")
    if rest and path == root:
        note += f" Di dalamnya tidak ada folder \"{rest}\"."
    bare = empty(path)
    return Outcome(f"Folder {path.name} sudah kubuka di {where}{', tapi isinya kosong' if bare else ''}.{note}", (f"Lokasi: {path.parent.name} › {path.name}", *(() if bare else (contents(path),))), proof=(path.name, app),
                   failed=f"{where} sudah kuminta membuka folder {path.name}, tapi jendelanya belum terlihat setelah 10 detik. Mungkin masih memuat, cek sebentar lagi.")


def check_folder(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    name, app = outcome.proof
    deadline = time.monotonic() + (10 if launch._WAIT else 0)
    while True:
        processes = win.processes()
        for w in win.windows():
            exe = processes.get(w.pid, "")
            if name.lower() in w.title.lower() and (app.owns(exe) if app else exe.endswith("explorer.exe")):
                return outcome
        if time.monotonic() >= deadline:
            return None
        time.sleep(0.25)


def _verdict(ctx: Context, app: launch.App, visible: list[launch.App], hidden: list[launch.App]) -> str:
    if app in visible:
        title = next((w.title for w in launch._closable(ctx, [app]) if w.title != app.name), "") if not launch.is_browser(app) else ""
        return f"{app.name} terbuka" + (f" (jendelanya \"{title[:60]}\")" if title else "")
    return f"{app.name} {'jalan di latar, tanpa jendela' if app in hidden else 'tidak jalan'}"


def list_apps(ctx: Context, cmd: Command) -> Outcome:
    visible, hidden = launch.running(ctx)
    asked = [_verdict(ctx, ctx.apps[i.id], visible, hidden) for i in cmd.items if i.id in ctx.apps]
    told = f"Sudah kuperiksa langsung: {', '.join(asked)}." if asked else ""
    used: dict[str, float] = defaultdict(float)
    for process in psutil.process_iter(["exe", "memory_info"]):
        exe, memory = os.path.normcase(process.info["exe"] or ""), process.info["memory_info"]
        owner = next((a for a in (*visible, *hidden) if exe and a.owns(exe)), None)
        if owner and memory:
            used[owner.id] += memory.rss / 2**30
    rows = [f"{a.name}{f': RAM {used[a.id]:.1f} GB'.replace('.', ',') if used[a.id] >= 0.05 else ''}" for a in sorted(visible, key=lambda a: -used[a.id])]
    rows += [f"{a.name} (di latar){f': RAM {used[a.id]:.1f} GB'.replace('.', ',') if used[a.id] >= 0.05 else ''}" for a in sorted(hidden, key=lambda a: -used[a.id])[:8]]
    if not rows:
        return Outcome(f"{told} Tidak ada app yang sedang terbuka.".strip())
    return Outcome(" ".join(p for p in (told, launch.open_now(ctx) or "Tidak ada jendela app yang terbuka.", f"{len(hidden)} lagi jalan di latar." if hidden else "") if p), tuple(rows))


def shrink(ctx: Context, cmd: Command) -> Outcome:
    windows = launch._closable(ctx, launch._chosen(ctx, cmd))
    if not windows:
        alive = launch.alive([ctx.apps[i.id] for i in cmd.items if i.id in ctx.apps])
        state = "jalan di latar tanpa jendela, jadi tidak ada yang bisa dikecilkan" if any(alive.values()) else "tidak sedang jalan, jadi tidak ada yang bisa dikecilkan"
        raise ActionError(f"{names([i.label for i in cmd.items])} {state}. {launch.open_now(ctx)}".strip())
    for w in windows:
        win.u32.ShowWindow(w.handle, 6)
    return Outcome(f"{names([i.label for i in cmd.items])} sudah kukecilkan.", proof=windows, failed="Jendelanya menolak dikecilkan.")


def check_shrunk(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    time.sleep(0.2 if launch._WAIT else 0)
    return outcome if all(win.u32.IsIconic(w.handle) for w in outcome.proof) else None


_KEYS = {"berikutnya": (0xB0, "Lagu berikutnya"), "sebelumnya": (0xB1, "Lagu sebelumnya"), "jeda": (0xB3, "Jeda"), "lanjut": (0xB3, "Lanjut")}


def sound(ctx: Context, cmd: Command) -> Outcome:
    wanted = cmd.text.lower()
    number = re.search(r"\d{1,3}", wanted)
    kind = next((k for k, pattern in SOUNDS if re.search(pattern, wanted)), "")
    if kind in _KEYS:
        code, label = _KEYS[kind]
        win.u32.keybd_event(code, 0, 1, 0)
        win.u32.keybd_event(code, 0, 3, 0)
        return Outcome(f"{label}: tombol medianya sudah kutekan. Kalau tidak ada yang berubah, berarti pemutarnya belum terbuka.", proof=None)
    app = ctx.apps.get(cmd.using.id) if cmd.using else None
    pids = {pid for pid, exe in win.processes().items() if app.owns(exe)} if app else set()
    now = volume.read_app(pids) if app else volume.read()
    if app and now is None:
        raise ActionError(f"{app.name} {'sedang tidak mengeluarkan suara' if pids else 'belum jalan'}, jadi volumenya belum bisa kuatur. {'Putar dulu sesuatu' if pids else 'Buka dulu'}, atau minta volume laptopnya saja.")
    level, muted = now  # type: ignore[misc]
    if kind in ("senyap", "bunyikan"):
        target, mute = level, kind == "senyap"
    elif number:
        value = min(100, int(number[0]))
        relative = kind in ("naik", "turun") and re.search(r"\d\s*%?\s*(?:lagi|poin)|\bsebanyak\b", wanted)
        target, mute = (level + (value if kind == "naik" else -value) if relative else value), False
    elif kind:
        step = 25 if app else 10  # volume app dihitung terhadap volume laptop, jadi 10 poin nyaris tidak terdengar
        target, mute = level + (step if kind == "naik" else -step), False
    else:
        raise ActionError("Volumenya mau diapakan? Misalnya \"kecilin\", \"senyapkan\", atau \"30 persen\".")
    target = max(0, min(100, target))
    if app:
        volume.write_app(pids, target, mute)
        told = f"{app.name} kusenyapkan, app lain tetap bersuara." if mute else f"Volume {app.name} sudah {target}%, paling besar yang bisa." if target == level == 100 else f"Volume {app.name} sekarang {target}%, tadinya {level}%. App lain tidak berubah."
    else:
        volume.write(target, mute)
        told = "Suaranya kusenyapkan." if mute else f"Volume laptop sekarang {target}%, tadinya {level}%."
    return Outcome(told, proof=(target, mute, pids if app else None), failed="Windows belum mengubah volumenya.")


def check_sound(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    if outcome.proof is None:
        return outcome
    level, muted = (volume.read_app(outcome.proof[2]) if outcome.proof[2] else volume.read()) or (-9, False)
    return outcome if abs(level - outcome.proof[0]) <= 1 and muted == outcome.proof[1] else None


def search_web(ctx: Context, cmd: Command) -> Outcome:
    text = " ".join(cmd.text.split())[:200]
    if kinds := red.find(text):
        raise ActionError(f"Kalimatnya memuat {names(kinds)}, jadi tidak kukirim ke Google.")
    app, note = launch.chosen_browser(ctx, cmd)
    before = {w.handle: w.title for w in win.windows()}
    launch._spawn(app.exe, f"https://www.google.com/search?q={quote_plus(text)}")
    return Outcome(f"Hasil pencarian \"{text}\" sudah kubuka di {app.name.removeprefix('Google ')}.{note}", proof=(app, before), failed="Browsernya sudah kuminta membuka pencarian, tapi jendelanya belum berubah.")


def find_song(ctx: Context, cmd: Command) -> Outcome:
    text = " ".join(cmd.text.split())[:120]
    if kinds := red.find(text):
        raise ActionError(f"Kalimatnya memuat {names(kinds)}, jadi tidak kucarikan di luar laptop.")
    if spotify := launch._app_named(ctx, "Spotify"):
        os.startfile(f"spotify:search:{quote(text, safe='')}")
        return Outcome(f"Hasil pencarian \"{text}\" sudah kubuka di Spotify. Tinggal klik yang kamu mau.", proof=spotify, failed="Spotify sudah kuminta mencari, tapi jendelanya belum terlihat.")
    launch._spawn(launch.browser(ctx).exe, f"https://www.youtube.com/results?search_query={quote_plus(text)}")
    return Outcome(f"Spotify tidak ada di laptop ini, jadi \"{text}\" kucarikan di YouTube.", proof=launch.browser(ctx), failed="Browsernya sudah kuminta membuka YouTube, tapi jendelanya belum terlihat.")


def check_song(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    return outcome if outcome.proof.id in launch._wait_alive([outcome.proof]) else None


def lock(ctx: Context, cmd: Command) -> Outcome:
    if not ctypes.WinDLL("user32").LockWorkStation():
        raise ActionError("Windows menolak mengunci layar.")
    return Outcome("Layarnya kukunci.")


def always(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome:
    return with_message(outcome, outcome.message)


register("buka_folder", open_folder, check_folder)
register("cek_app", list_apps, always)
register("kecilkan", shrink, check_shrunk)
register("atur_suara", sound, check_sound)
register("cari_web", search_web, launch.check_sites)
register("putar_lagu", find_song, check_song)
register("kunci_layar", lock, always)
