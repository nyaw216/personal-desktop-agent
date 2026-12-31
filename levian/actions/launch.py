"""Membuka dan menutup app, game, situs, dan mode."""

from __future__ import annotations

import ctypes
import os
import re
import subprocess
import time
from ctypes import wintypes
from dataclasses import replace

from levian.actions.base import ActionError, Choice, Context, Outcome, Preview, names, register, with_message
from levian.config import safe_url
from levian.contracts import Command, Item
from levian.sources import laptop, study, win
from levian.habits import favourites
from levian.sources.apps import EXPLORER, App, default_browser

_WAIT = 12.0
_PROTECTED = frozenset(n + ".exe" for n in (
    "smss csrss wininit winlogon services lsass svchost msmpeng mpdefendercoreservice securityhealthservice smartscreen dwm explorer fontdrvhost sihost "
    "taskhostw ctfmon searchhost searchindexer startmenuexperiencehost shellexperiencehost shellhost textinputhost applicationframehost backgroundtaskhost "
    "audiodg conhost runtimebroker wmiprvse spoolsv wudfhost dllhost dashost nvdisplay.container tiworker trustedinstaller officeclicktorun widgets "
    "widgetservice wlanext taskmgr msedgewebview2 levian easyanticheat beservice vgc vgtray").split())


def _spawn(*arguments: str) -> None:
    """Tanpa shell. Argumen pertama selalu lokasi exe dari daftar app, bukan teks user."""
    subprocess.Popen(arguments, close_fds=True, creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _open(app: App) -> None:
    try:
        os.startfile(app.id if app.id.startswith("ms-settings:") else f"shell:AppsFolder\\{app.id}")  # sekitar 0,4 detik lebih cepat daripada lewat explorer.exe
    except OSError:
        raise ActionError(f"Windows menolak membuka {app.name}.") from None


TITLED = "jendela:"
"""App palsu untuk satu jendela yang tadi dibuka Levian (file, folder, atau game), dikenali dari judulnya."""
_BROWSERS = frozenset({"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe"})


def _mine(app: App, window: win.Window, exe: str) -> bool:
    if app.id.startswith(TITLED):
        name = os.path.basename(exe)
        return app.id.removeprefix(TITLED).lower() in window.title.lower() and (window.folder or name not in _PROTECTED and name not in _BROWSERS)
    return app.id == EXPLORER if window.folder else app.owns(exe)


def _item(app: App) -> Item:
    return Item("jendela", app.id.removeprefix(TITLED), app.name) if app.id.startswith(TITLED) else Item("app", app.id, app.name)


def alive(apps: list[App]) -> dict[str, str]:
    """id → 'jendela' bila terlihat, 'latar' bila hanya prosesnya yang hidup."""
    running = win.processes()
    shown = {running.get(w.pid, "") for w in win.windows()}
    # Jendela app Store dimiliki ApplicationFrameHost, jadi judulnya ikut dicocokkan.
    framed = [w.title.lower() for w in win.windows() if running.get(w.pid, "").endswith("applicationframehost.exe")]
    state = {}
    for app in apps:
        if app.id.startswith(TITLED):
            state |= {app.id: "jendela"} if any(_mine(app, w, running.get(w.pid, "")) for w in win.windows()) else {}
        elif app.id == EXPLORER or app.id.startswith("ms-settings:"):
            if any(w.folder for w in win.windows()) if app.id == EXPLORER else any(t in ("settings", "setelan", "pengaturan") for t in framed):
                state[app.id] = "jendela"
        elif any(app.owns(exe) for exe in shown) or any(app.name.lower() in t for t in framed):
            state[app.id] = "jendela"
        elif any(app.owns(exe) for exe in running.values()):
            state[app.id] = "latar"
    return state


def _wait_alive(apps: list[App]) -> dict[str, str]:
    deadline, state = time.monotonic() + _WAIT, alive(apps)
    while time.monotonic() < deadline and any(state.get(a.id) != "jendela" for a in apps):
        time.sleep(0.05)
        state = alive(apps)
    return state


def _chosen(ctx: Context, cmd: Command) -> list[App]:
    apps = [App(TITLED + i.id, i.label) if i.kind == "jendela" else ctx.apps[i.id] for i in cmd.items if i.kind == "jendela" or i.kind == "app" and i.id in ctx.apps]
    if not apps:
        raise ActionError("App itu tidak ada di daftar app laptop ini.")
    return apps


def open_apps(ctx: Context, cmd: Command) -> Outcome:
    apps = _chosen(ctx, cmd)
    before = alive(apps)
    for app in apps:
        _open(app)
    return Outcome("", proof=(apps, before))


def check_open(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    apps, before = outcome.proof
    state = _wait_alive(apps)
    fresh = [a.name for a in apps if state.get(a.id) == "jendela"]
    hidden = [a.name for a in apps if state.get(a.id) == "latar"]
    missing = [a.name for a in apps if a.id not in state]
    parts = []
    if fresh:
        already = all(before.get(a.id) == "jendela" for a in apps if a.name in fresh)
        parts.append(f"{names(fresh)} {'sudah terbuka' if already else 'sudah kubuka'}.")
    if any(a.id.startswith("ms-settings:") and a.id in state for a in apps):
        parts.append("Tombolnya kamu yang geser, aku hanya bisa membukakan halamannya.")
    if hidden:
        parts.append(f"{names(hidden)} jalan, tapi jendelanya belum terlihat.")
    if missing:
        parts.append(f"{names(missing)} belum berhasil terbuka.")
        outcome = replace(outcome, partial=True)
    return with_message(outcome, " ".join(parts)) if fresh or hidden else None


def play(ctx: Context, cmd: Command) -> Outcome:
    game = ctx.games.get(cmd.items[0].id) if cmd.items else None
    if game is None:
        raise ActionError("Game itu tidak ada di Steam laptop ini.")
    os.startfile(f"steam://rungameid/{int(game.id)}")
    discord = [ctx.apps[i.id] for i in usual(ctx, "main") if i.id in ctx.apps and _VOICE.search(i.label)]  # teman mabar, kalau memang bagian dari kebiasaannya
    for app in discord:
        _open(app)
    return Outcome("", proof=(game, discord), failed=f"Steam sudah kuminta menjalankan {game.name}, tapi gamenya belum terlihat jalan. Cek jendela Steam, mungkin sedang memperbarui.")


def check_play(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    game, discord = outcome.proof
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        if game.id in alive([game]):
            extra = f" {names([a.name for a in discord])} juga." if discord and alive(discord) else ""
            return with_message(outcome, f"{game.name} sudah jalan.{extra} Selamat main.")
        time.sleep(0.5)
    return None


_QUIET = re.compile(r"nvidia|geforce|armou?ry|asus|\bmsi\b|dragon center|lenovo|vantage|razer|logi(?:tech)?\b|realtek|dolby|\bintel|\bamd\b|radeon|security|antivirus|\bvpn\b|forti|cloudflare|tailscale", re.I)
"""Pengatur perangkat dan jaringan. Jendelanya boleh ditutup, tetapi centangnya mulai kosong."""
_LOUNGE = re.compile(r"steam|discord|spotify|whatsapp|telegram|zoom|teams|slack|epic games|riot|\bea\b|ubisoft|battle\.net|roblox|minecraft|chrome|edge|firefox|brave|opera|\bobs\b|vlc|word|excel|powerpoint|notion|obsidian|figma|canva|tiktok|instagram|netflix|line\b", re.I)
"""App sehari-hari yang suka tinggal di latar. Selain ini, app latar ditawarkan tanpa centang: bisa saja VPN atau alat kerja."""


def is_tool(name: str) -> bool:
    return bool(_QUIET.search(name))


def running(ctx: Context) -> tuple[list[App], list[App]]:
    """(app yang punya jendela, app yang hanya jalan di latar). Satu proses hanya milik satu app."""
    processes, windows = win.processes(), win.windows()
    shown = {processes.get(w.pid, "") for w in windows}
    framed = [w.title.lower() for w in windows if processes.get(w.pid, "").endswith("applicationframehost.exe")]
    visible: dict[str, App] = {a.id: a for a in ctx.apps.values() if a.folder and any(a.name.lower() in t for t in framed)}
    if EXPLORER in ctx.apps and any(w.folder for w in windows):
        visible[EXPLORER] = ctx.apps[EXPLORER]
    hidden: dict[str, App] = {}
    for exe in set(processes.values()):
        if os.path.basename(exe) in _PROTECTED:
            continue
        owners = [a for a in ctx.apps.values() if a.owns(exe)]
        owner = next((a for a in owners if a.exe == exe), None) or max(owners, key=lambda a: len(a.folder), default=None)
        if owner and os.path.basename(owner.exe) not in _PROTECTED and not owner.name.startswith("Levian"):
            if exe in shown:
                visible[owner.id] = owner
            elif not owner.exe or owner.exe == exe:  # python.exe milik editor bukan berarti "Python Docs" sedang dibuka
                hidden[owner.id] = owner
    by_name = lambda a: a.name.lower()  # noqa: E731
    return sorted(visible.values(), key=by_name), sorted((a for k, a in hidden.items() if k not in visible), key=by_name)


def _closable(ctx: Context, apps: list[App]) -> list[win.Window]:
    running = win.processes()
    result = []
    for w in win.windows():
        exe = running.get(w.pid, "")
        if w.pid in (os.getpid(), os.getppid()) or w.pid <= 4 or not w.folder and os.path.basename(exe) in _PROTECTED:
            continue
        if any(_mine(a, w, exe) for a in apps):
            result.append(w)
    return result


def open_now(ctx: Context) -> str:
    """"Yang terbuka sekarang: ...", supaya user bisa mencocokkan sendiri."""
    visible, _ = running(ctx)
    more = f", dan {len(visible) - 6} lagi" if len(visible) > 6 else ""
    return f"Yang terbuka sekarang: {names([a.name for a in visible]) if not more else ', '.join(a.name for a in visible[:6]) + more}." if visible else ""


def preview_close(ctx: Context, cmd: Command) -> Preview:
    apps = _chosen(ctx, cmd)
    state, counts = alive(apps), {a.id: len(_closable(ctx, [a])) for a in apps}
    tabs = [a.name for a in apps if a.id.startswith(TITLED) and not counts[a.id] and any(a.id.removeprefix(TITLED).lower() in w.title.lower() for w in win.windows())]
    apps = [a for a in apps if counts[a.id] or a.id in state]
    if not apps and tabs:
        raise ActionError(f"{names(tabs)} terbuka sebagai tab di browser. Kalau jendelanya kututup, tab lain ikut hilang. Klik tab itu lalu tekan Ctrl+W, ya.")
    if not apps:
        raise ActionError(f"{names([i.label for i in cmd.items])} memang tidak sedang jalan, jadi tidak ada yang perlu ditutup. {open_now(ctx)}".strip())
    ready = replace(cmd, items=tuple(_item(a) for a in apps))
    unsaved = "Kalau ada yang belum disimpan, appnya akan bertanya dulu."
    if len(apps) == 1:
        targets = _closable(ctx, apps)
        rows = tuple(w.title if len(w.title) < 90 else w.title[:87] + "..." for w in targets[:8]) or ("Jalan di latar, tanpa jendela.",)
        more = (f"dan {len(targets) - 8} jendela lain",) if len(targets) > 8 else ()
        return Preview("Tutup", rows + more, f"Tutup {apps[0].name}? {unsaved}", ready)
    choices = tuple(Choice(_item(a).id, a.name, f"{counts[a.id]} jendela" if counts[a.id] else "di latar", not _QUIET.search(a.name) if counts[a.id] else bool(_LOUNGE.search(a.name))) for a in apps)
    return Preview("Tutup yang dicentang", (), f"Yang mau kututup ini. {unsaved}", ready, choices)


def playing(ctx: Context) -> str:
    """Judul lagu dari jendela Spotify. Judul jendela app lain tidak dibaca: isinya bisa pribadi."""
    spotify = next((a for a in ctx.apps.values() if a.name == "Spotify"), None)
    if spotify is None:
        return ""
    processes = win.processes()
    return next((w.title[:80] for w in win.windows() if " - " in w.title and spotify.owns(processes.get(w.pid, ""))), "")


def close_apps(ctx: Context, cmd: Command) -> Outcome:
    apps = _chosen(ctx, cmd)
    for w in _closable(ctx, apps):
        win.u32.PostMessageW(w.handle, 0x0010, 0, 0)  # WM_CLOSE, sama dengan menekan X. Tidak pernah dimatikan paksa.
    return Outcome("", proof=apps)


def check_close(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    apps, deadline = outcome.proof, time.monotonic() + (6 if _WAIT else 0)
    while (waiting := _closable(ctx, apps)) and time.monotonic() < deadline:
        time.sleep(0.2)
    processes = win.processes()
    asking = {a.id for a in apps if any(_mine(a, w, processes.get(w.pid, "")) for w in waiting)}
    # Yang jendelanya sudah tertutup tetapi masih tinggal di latar (Steam, Discord, Spotify) diminta keluar juga.
    leftover = [pid for pid, exe in processes.items() if os.path.basename(exe) not in _PROTECTED and any(a.owns(exe) for a in apps if a.id not in asking)]
    if leftover:
        win.ask_to_end(leftover)
        deadline = time.monotonic() + (4 if _WAIT else 0)
        while alive([a for a in apps if a.id not in asking]) and time.monotonic() < deadline:
            time.sleep(0.2)
    left = alive(apps)
    closed = [a.name for a in apps if a.id not in left]
    stuck, background = [a.name for a in apps if a.id in asking], [a.name for a in apps if a.id in left and a.id not in asking]
    parts = [f"{names(closed + background)} sudah kututup."] if closed or background else []
    if background:
        parts.append(f"{names(background)} masih jalan di latar karena appnya menolak keluar. Bisa kamu keluarkan dari ikon di pojok kanan bawah.")
    if stuck:
        parts.append(f"{names(stuck)} belum tertutup, kemungkinan sedang menanyakan soal menyimpan. Cek jendelanya, ya.")
    return with_message(replace(outcome, partial=bool(stuck)), " ".join(parts))


def browser(ctx: Context) -> App:
    found = _app_named(ctx, ctx.settings["browser"]) or default_browser(ctx.apps) or _app_named(ctx, "Google Chrome") or _app_named(ctx, "Microsoft Edge")
    if found is None or not found.exe:
        raise ActionError("Browser yang dipilih di setelan tidak ditemukan.")
    return found


def is_browser(app: App) -> bool:
    return bool(re.search(r"chrom|\bedge\b|firefox|mozilla|brave|opera|vivaldi|browser", f"{app.name} {app.exe}", re.I))


def chosen_browser(ctx: Context, cmd: Command) -> tuple[App, str]:
    """(browser yang dipakai, catatan). Yang disebut user didahulukan."""
    asked = cmd.using and ctx.apps.get(cmd.using.id)
    app = asked if asked and asked.exe else browser(ctx)
    return app, f" {cmd.using.label} tidak ada di laptop ini, jadi kupakai yang ini." if cmd.using and app is not asked else ""


def site_url(ctx: Context, key: str) -> str:
    url = ctx.settings["sites"].get(key, "") or (f"https://{key}" if "." in key else "")  # alamat yang ditulis user
    if not url:
        raise ActionError(f"Alamat {key.upper() if len(key) < 4 else key} belum diisi. Isi sekali di Setelan, bagian Umum.")
    if not safe_url(url):
        raise ActionError(f"Alamat {key} di setelan tidak sah. Harus diawali https://.")
    return url


def open_sites(ctx: Context, cmd: Command) -> Outcome:
    keys = [i.id for i in cmd.items if i.kind == "situs"]
    urls = [site_url(ctx, k) for k in keys]
    app, note = chosen_browser(ctx, cmd)
    before = {w.handle: w.title for w in win.windows()}
    _spawn(app.exe, *urls)
    return Outcome(f"{names([i.label for i in cmd.items])} sudah kubuka di {app.name.removeprefix('Google ')}.{note}", proof=(app, before))


def check_sites(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    """Tab baru terlihat dari judul jendela browser yang muncul atau berubah."""
    app, before = outcome.proof
    deadline = time.monotonic() + _WAIT
    while time.monotonic() < deadline:
        running = win.processes()
        if any(before.get(w.handle) != w.title for w in win.windows() if app.owns(running.get(w.pid, ""))):
            return outcome
        time.sleep(0.3)
    return None


def _split(ctx: Context, urls: list[str]) -> bool:
    """Dua jendela browser baru, kiri dan kanan. Jendela browser yang sudah terbuka tidak disentuh."""
    app, placed = browser(ctx), []
    for url in urls:
        before = {w.handle for w in win.windows()}
        _spawn(app.exe, "--new-window", url)
        deadline = time.monotonic() + _WAIT
        while time.monotonic() < deadline and len(placed) < urls.index(url) + 1:
            time.sleep(0.2)
            running = win.processes()
            placed += [w.handle for w in win.windows() if w.handle not in before and app.owns(running.get(w.pid, ""))][:1]
    if len(placed) != len(urls):
        return False
    area = wintypes.RECT()
    win.u32.SystemParametersInfoW(0x0030, 0, ctypes.byref(area), 0)
    half = (area.right - area.left) // 2
    for i, handle in enumerate(placed):
        win.u32.ShowWindow(wintypes.HWND(handle), 9)
        win.u32.SetWindowPos(wintypes.HWND(handle), None, area.left + i * half, area.top, half, area.bottom - area.top, 0x0040)
    time.sleep(0.4)
    for i, handle in enumerate(placed):
        rect = wintypes.RECT()
        win.u32.GetWindowRect(wintypes.HWND(handle), ctypes.byref(rect))
        if abs(rect.left - (area.left + i * half)) > 40:
            return False
    return True


def _app_named(ctx: Context, name: str) -> App | None:
    return next((a for a in ctx.apps.values() if a.name.lower() == name.lower()), None)


_VOICE = re.compile(r"discord|teamspeak|mumble|guilded", re.I)


def recipe_items(ctx: Context, mode: str) -> tuple[Item, ...]:
    """App dan situs di setelan untuk satu mode."""
    recipe = ctx.settings["modes"].get(mode, {})
    found = [_item(a) for n in recipe.get("apps", []) if (a := _app_named(ctx, n))]
    found += [Item("situs", s, s.upper() if len(s) < 4 else s.capitalize()) for s in (*recipe.get("sites", []), *recipe.get("split", []))]
    return tuple(found)


def usual(ctx: Context, mode: str) -> tuple[Item, ...]:
    """Yang dibuka untuk satu mode, termasuk yang diajarkan user lewat obrolan."""
    taught = ctx.memory.routine(f"jalankan_mode:{mode}")
    return tuple(dict.fromkeys((*recipe_items(ctx, mode), *(Item(*s) for s in (taught["steps"] if taught else ())))))


def knows_mode(ctx: Context, mode: str) -> bool:
    """Apakah isi mode ini sudah pasti. Yang belum ditanyakan dulu, bukan dilaporkan "siap" padahal kosong."""
    recipe = ctx.settings["modes"].get(mode, {})
    return (mode == "kemarin" or any(recipe.get(k) for k in ("disk", "slides", "awake", "split")) or any(_app_named(ctx, n) for n in recipe.get("apps", []))
            or any(ctx.settings["sites"].get(s) for s in recipe.get("sites", [])) or bool(recipe.get("project") and ctx.projects and _editor(ctx)))


def run_mode(ctx: Context, cmd: Command) -> Outcome:
    mode = cmd.items[0].id
    recipe = ctx.settings["modes"].get(mode, {})
    notes: list[str] = []
    options: list[tuple[str, Command]] = []
    apps = [a for n in recipe.get("apps", []) if (a := _app_named(ctx, n))]
    notes += [f"{n} tidak terpasang, kulewati." for n in recipe.get("apps", []) if not _app_named(ctx, n)]
    if mode == "kemarin":
        last = ctx.memory.last_session(ctx.boot)
        if not last:
            raise ActionError("Belum ada catatan sesi sebelumnya. Mulai besok ini sudah bisa dipakai.")
        apps = [ctx.apps[i] for i in last["apps"] if i in ctx.apps]
        if last["project"] in ctx.projects:
            _open_folder(ctx, last["project"])
            notes.append(f"Proyek terakhir: {last['project']}")
    if recipe.get("split"):
        urls, missing = [], []
        for key in recipe["split"]:
            try:
                urls.append(site_url(ctx, key))
            except ActionError as error:
                missing.append(str(error))
        if missing:
            raise ActionError(missing[0])
        return Outcome(f"Layar kuis siap: {recipe['split'][0].upper()} di kiri, {recipe['split'][1].capitalize()} di kanan.", proof=("split", _split(ctx, urls)),
                       failed="Jendelanya sudah kubuka, tapi belum tertata kiri dan kanan.")
    for app in apps:
        _open(app)
    if recipe.get("project") and ctx.projects:
        latest = next(iter(ctx.projects))
        _open_folder(ctx, latest)
        notes.append(f"Proyek terakhir: {latest}")
    for key in recipe.get("sites", []):
        try:
            _spawn(browser(ctx).exe, site_url(ctx, key))
        except ActionError as error:
            notes.append(str(error))
    if recipe.get("disk"):
        s = laptop.read(0.1)
        notes.append(f"Disk C sisa {s.disk_free_gb:.0f} GB, terpakai {s.disk_pct:.0f}%.")
    if recipe.get("slides"):
        files = [f for folder in ctx.courses.values() or [study.spot(n) for n in ("Documents", "Desktop", "Downloads")] for f in study.scan(folder) if f.suffix in study.SLIDES]
        if files:
            newest = max(files, key=lambda f: f.modified)
            os.startfile(newest.path)
            notes.append(f"Slide terbaru: {newest.path.name}")
        else:
            notes.append("Tidak ada file PowerPoint di folder kuliah.")
    if recipe.get("awake"):
        AWAKE.set()
        s = laptop.read(0.1)
        notes.append("Layar tidak akan tidur sampai Levian ditutup. Notifikasi: nyalakan Jangan Ganggu dengan Win+N.")
        if s.battery is not None:
            notes.append(f"Baterai {s.battery}%{', sedang dicas' if s.plugged else ', belum dicas'}.")
    if mode == "main" and (docker := _app_named(ctx, "Docker Desktop")) and alive([docker]):
        options.append(("Tutup Docker", Command("tutup_app", (Item("app", docker.id, docker.name),))))
    return Outcome("", tuple(notes), tuple(options), proof=("apps", apps))


_EDITORS = ("Antigravity IDE", "Visual Studio Code", "Cursor", "Windsurf")
"""Editor yang membuka folder lewat argumen. Yang paling sering dipakai user didahulukan."""


def _editor(ctx: Context) -> App | None:
    if ctx.settings["editor"]:
        return _app_named(ctx, ctx.settings["editor"])
    here = [a for n in _EDITORS if (a := _app_named(ctx, n)) and a.exe]
    if len(here) > 1:
        liked = favourites(ctx.memory.opens())
        here.sort(key=lambda a: liked.index(a.id) if a.id in liked else len(liked))
    return next(iter(here), None)


def editor(ctx: Context) -> App:
    found = _editor(ctx)
    if found is None or not found.exe:
        raise ActionError("Editor kode tidak ditemukan di laptop ini. Yang kukenal: VS Code, Cursor, Windsurf, dan Antigravity IDE.")
    return found


def _open_folder(ctx: Context, project: str) -> None:
    _spawn(editor(ctx).exe, str(ctx.projects[project]))


def check_mode(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    kind, value = outcome.proof
    if kind == "split":
        return outcome if value else None
    if not value:
        return with_message(outcome, f"Mode {cmd.items[0].label} siap.")
    checked = check_open(ctx, cmd, Outcome("", outcome.details, outcome.options, proof=(value, {})))
    return checked and with_message(checked, f"Mode {cmd.items[0].label}: {checked.message}")  # user tahu kenapa app itu ikut terbuka


class _Awake:
    """Thread kecil yang menahan layar tetap menyala; berhenti bersama app."""
    def __init__(self) -> None:
        self._on = False

    def set(self) -> None:
        if not self._on:
            import threading

            self._on = True
            threading.Thread(target=self._hold, name="levian-awake", daemon=True).start()

    @staticmethod
    def _hold() -> None:
        laptop.keep_awake(True)
        while True:
            time.sleep(3600)


AWAKE = _Awake()

register("buka_app", open_apps, check_open)
register("tutup_app", close_apps, check_close, preview_close)
register("main_game", play, check_play)
register("buka_situs", open_sites, check_sites)
register("jalankan_mode", run_mode, check_mode)
