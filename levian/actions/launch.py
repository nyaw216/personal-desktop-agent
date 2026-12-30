"""Membuka dan menutup app, game, situs, dan mode."""

from __future__ import annotations

import ctypes
import os
import subprocess
import time
from ctypes import wintypes
from dataclasses import replace

from levian.actions.base import ActionError, Context, Outcome, Preview, names, register, with_message
from levian.config import safe_url
from levian.contracts import Command, Item
from levian.sources import laptop, study, win
from levian.sources.apps import App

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
        os.startfile(f"shell:AppsFolder\\{app.id}")  # sekitar 0,4 detik lebih cepat daripada lewat explorer.exe
    except OSError:
        raise ActionError(f"Windows menolak membuka {app.name}.") from None


def alive(apps: list[App]) -> dict[str, str]:
    """id → 'jendela' bila terlihat, 'latar' bila hanya prosesnya yang hidup."""
    running = win.processes()
    shown = {running.get(w.pid, "") for w in win.windows()}
    # Jendela app Store dimiliki ApplicationFrameHost, jadi judulnya ikut dicocokkan.
    framed = [w.title.lower() for w in win.windows() if running.get(w.pid, "").endswith("applicationframehost.exe")]
    state = {}
    for app in apps:
        if any(app.owns(exe) for exe in shown) or any(app.name.lower() in t for t in framed):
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
    apps = [ctx.apps[i.id] for i in cmd.items if i.kind == "app" and i.id in ctx.apps]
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
    discord = [a for a in ctx.apps.values() if a.name == "Discord"]
    for app in discord:
        _open(app)
    return Outcome("", proof=(game, discord), failed=f"Steam sudah kuminta menjalankan {game.name}, tapi gamenya belum terlihat jalan. Cek jendela Steam, mungkin sedang memperbarui.")


def check_play(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    game, discord = outcome.proof
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        if game.id in alive([game]):
            extra = " Discord juga." if discord and alive(discord) else ""
            return with_message(outcome, f"{game.name} sudah jalan.{extra} Selamat main.")
        time.sleep(0.5)
    return None


def _closable(ctx: Context, apps: list[App]) -> list[win.Window]:
    running = win.processes()
    result = []
    for w in win.windows():
        exe = running.get(w.pid, "")
        if w.pid in (os.getpid(), os.getppid()) or w.pid <= 4 or os.path.basename(exe) in _PROTECTED:
            continue
        if any(a.owns(exe) for a in apps):
            result.append(w)
    return result


def preview_close(ctx: Context, cmd: Command) -> Preview:
    apps = _chosen(ctx, cmd)
    targets = _closable(ctx, apps)
    if not targets:
        raise ActionError(f"{names([a.name for a in apps])} tidak punya jendela yang terbuka.")
    rows = tuple(w.title if len(w.title) < 90 else w.title[:87] + "..." for w in targets[:8])
    more = (f"dan {len(targets) - 8} jendela lain",) if len(targets) > 8 else ()
    return Preview("Tutup", rows + more, f"Tutup {names([a.name for a in apps])}? Kalau ada yang belum disimpan, appnya akan bertanya dulu.", cmd)


def close_apps(ctx: Context, cmd: Command) -> Outcome:
    apps = _chosen(ctx, cmd)
    for w in _closable(ctx, apps):
        win.u32.PostMessageW(w.handle, 0x0010, 0, 0)  # WM_CLOSE, sama dengan menekan X. Tidak pernah dimatikan paksa.
    return Outcome("", proof=apps, failed=f"{names([a.name for a in apps])} belum tertutup. Mungkin ada yang belum disimpan, cek jendelanya.")


def check_close(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    apps, deadline = outcome.proof, time.monotonic() + 6
    while _closable(ctx, apps):
        if time.monotonic() > deadline:
            return None
        time.sleep(0.2)
    background = [a.name for a in apps if alive([a])]
    return with_message(outcome, f"{names([a.name for a in apps])} sudah kututup." + (f" {names(background)} masih jalan di latar." if background else ""))


def browser(ctx: Context) -> App:
    found = next((a for a in ctx.apps.values() if a.name == ctx.settings["browser"]), None) or next((a for a in ctx.apps.values() if a.name == "Microsoft Edge"), None)
    if found is None or not found.exe:
        raise ActionError("Browser yang dipilih di setelan tidak ditemukan.")
    return found


def site_url(ctx: Context, key: str) -> str:
    url = ctx.settings["sites"].get(key, "")
    if not url:
        raise ActionError(f"Alamat {key.upper() if len(key) < 4 else key} belum diisi. Isi sekali di Setelan, bagian Umum.")
    if not safe_url(url):
        raise ActionError(f"Alamat {key} di setelan tidak sah. Harus diawali https://.")
    return url


def open_sites(ctx: Context, cmd: Command) -> Outcome:
    keys = [i.id for i in cmd.items if i.kind == "situs"]
    urls = [site_url(ctx, k) for k in keys]
    app = browser(ctx)
    before = {w.handle: w.title for w in win.windows()}
    _spawn(app.exe, *urls)
    return Outcome(f"{names([i.label for i in cmd.items])} sudah kubuka di {app.name.removeprefix('Google ')}.", proof=(app, before))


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
        files = [f for folder in ctx.courses.values() for f in study.scan(folder) if f.suffix in study.SLIDES]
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


def _open_folder(ctx: Context, project: str) -> None:
    editor = _app_named(ctx, ctx.settings["editor"]) if ctx.settings["editor"] else _app_named(ctx, "Antigravity IDE") or _app_named(ctx, "Visual Studio Code")
    if editor is None or not editor.exe:
        raise ActionError("Editor kode tidak ditemukan.")
    _spawn(editor.exe, str(ctx.projects[project]))


def check_mode(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    kind, value = outcome.proof
    if kind == "split":
        return outcome if value else None
    if not value:
        return with_message(outcome, f"Mode {cmd.items[0].label} siap.")
    checked = check_open(ctx, cmd, Outcome("", outcome.details, outcome.options, proof=(value, {})))
    return checked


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
