"""Kuliah, proyek, file, tugas, dan catatan."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from levian.actions import launch
from levian.actions.base import ActionError, Context, Outcome, Preview, names, register, with_message
from levian.contracts import Command, Item
from levian.privacy import red
from levian.sources import laptop, study, win

_DAYS = ("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des")


def when(moment: datetime, now: datetime) -> str:
    days = (moment.date() - now.date()).days
    clock = f"{moment:%H.%M}"
    if days in (0, 1, -1):
        return f"{('hari ini', 'besok', 'kemarin')[days]} {clock}"
    if 1 < days < 7:
        return f"{_DAYS[moment.weekday()]} {clock}"
    return f"{moment.day} {_MONTHS[moment.month - 1]} {clock}"


def _wait_title(words: list[str], seconds: float = 10) -> list[str]:
    """Judul jendela yang memuat salah satu kata. Bukti bahwa Windows benar-benar membukanya."""
    deadline, wanted = time.monotonic() + seconds, [w.lower() for w in words]
    while True:
        titles = [w.title.lower() for w in win.windows()]
        found = [w for w in wanted if any(w in t for t in titles)]
        if len(found) == len(wanted) or time.monotonic() > deadline:
            return found
        time.sleep(0.3)


def _open_file(path: Path) -> None:
    if path.suffix.lower() not in study.OPENABLE or not path.is_file():
        raise ActionError("Jenis file itu tidak kubuka.")
    os.startfile(path)


def open_work(ctx: Context, cmd: Command) -> Outcome:
    item = cmd.items[0]
    if item.kind == "proyek" and item.id in ctx.projects:
        launch._open_folder(ctx, item.id)
        return Outcome(f"{item.label} sudah kubuka di editor.", proof=[item.id], failed=f"Editor sudah kuminta membuka {item.label}, tapi jendelanya belum terlihat.")
    root = ctx.courses.get(item.id)
    if root is None or not root.is_dir():
        raise ActionError(f"Folder {item.label} tidak ditemukan.")
    files = sorted(study.scan(root), key=lambda f: -f.modified)
    if not files:
        os.startfile(root)
        return Outcome(f"Folder {item.label} kubuka. Isinya masih kosong.", proof=[root.name])
    top = files[0].path.relative_to(root).parts
    folder = root / top[0] if len(top) > 1 else root
    note = next((f.path for f in files if f.suffix == ".md"), None)
    material = next((f.path for f in files if f.suffix == ".pdf"), None)
    os.startfile(folder)
    for path in (note, material):
        if path:
            _open_file(path)
    details = [f"Folder: {folder.name}"] + [f"{label}: {p.name}" for label, p in (("Catatan", note), ("Materi", material)) if p]
    details += [f"Tugas: {t['title']}, {when(datetime.fromisoformat(t['due']), ctx.now())}" for t in ctx.memory.tasks() if t["course"] == item.id][:2]
    return Outcome(f"{item.label} siap dilanjutkan.", tuple(details), proof=[folder.name, *(p.stem for p in (note, material) if p)])


def check_titles(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    found = _wait_title(outcome.proof)
    if not found:
        return None
    if len(found) < len(outcome.proof):
        return with_message(outcome, f"{outcome.message} {len(found)} dari {len(outcome.proof)} jendela sudah terlihat.")
    return outcome


def _files(ctx: Context) -> list[study.File]:
    roots = [*ctx.courses.values(), Path.home() / "Downloads", Path.home() / "Desktop"]
    return [f for root in roots for f in study.scan(root) if f.suffix in study.OPENABLE]


def find_file(ctx: Context, cmd: Command) -> Outcome:
    found = study.search(cmd.text, _files(ctx))
    if not found:
        return Outcome(f"Tidak ada file yang cocok dengan \"{cmd.text}\" di folder kuliah, Downloads, atau Desktop.", proof=[])
    rows = tuple(f"{f.path.name}, di {f.path.parent.name}" for f in found)
    options = tuple((f.path.name, Command("buka_file", text=str(f.path), source="klik")) for f in found[:3])
    return Outcome(f"Ketemu {len(found)} yang paling cocok." if len(found) > 1 else "Ini yang paling cocok.", rows, options, proof=found)


def check_found(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    return outcome if all(f.path.exists() for f in outcome.proof) else None


def open_file(ctx: Context, cmd: Command) -> Outcome:
    files = _files(ctx)
    exact = [f for f in files if str(f.path) == cmd.text]
    found = exact or study.search(cmd.text, files)
    if not found:
        raise ActionError(f"Tidak ada file yang cocok dengan \"{cmd.text}\".")
    path = found[0].path
    _open_file(path)
    others = () if exact else tuple((f.path.name, Command("buka_file", text=str(f.path), source="klik")) for f in found[1:3])
    return Outcome(f"{path.name} sudah kubuka.", options=others, proof=[path.stem], failed=f"Windows sudah kuminta membuka {path.name}, tapi jendelanya belum terlihat.")


# Tugas dan pengingat

def list_tasks(ctx: Context, cmd: Command) -> Outcome:
    now, rows = ctx.now(), ctx.memory.tasks()
    if cmd.items:
        rows = [t for t in rows if t["course"] == cmd.items[0].id]
    if cmd.when:
        rows = [t for t in rows if datetime.fromisoformat(t["due"]) <= cmd.when.replace(hour=23, minute=59)]
    scope = f" {cmd.items[0].label}" if cmd.items else ""
    if not rows:
        return Outcome(f"Tidak ada tugas{scope} yang tercatat. Kasih tahu aku kalau ada, misalnya \"tubes dikumpul Jumat jam 23.59\".")
    late = [t for t in rows if datetime.fromisoformat(t["due"]) < now]
    soon = [t for t in rows if t not in late and datetime.fromisoformat(t["due"]) - now <= timedelta(days=3)]
    head = f"{len(late)} tugas{scope} sudah lewat tenggat." if late else f"{len(soon)} tugas{scope} dalam 3 hari ini." if soon else f"Tidak ada yang mendesak, {len(rows)} tugas{scope} masih jauh."
    quiz = any(re.search(r"\b(kuis|quiz|ujian|uts|uas)\b", t["title"], re.IGNORECASE) for t in soon)
    layout = (("Siapkan layar kuis", Command("jalankan_mode", (Item("mode", "kuis", "kuis"),), source="klik")),) if quiz else ()
    return Outcome(head, tuple(f"{t['title']}: {when(datetime.fromisoformat(t['due']), now)}" for t in rows[:8]), layout)


def _course_in(ctx: Context, text: str) -> Item | None:
    low = f" {text.lower()} "
    for e in ctx.catalog.matkul:
        if any(re.search(rf"(?<!\w){re.escape(a.lower())}(?!\w)", low) for a in (e.label, *e.aliases)):
            return Item("matkul", e.id, e.label)
    return None


def add_task(ctx: Context, cmd: Command) -> Outcome:
    if cmd.when is None or not cmd.text.strip():
        raise ActionError("Tugas apa dan kapan tenggatnya? Misalnya \"tubes NLP dikumpul Jumat jam 23.59\".")
    if cmd.when < ctx.now():
        raise ActionError(f"Tenggat itu sudah lewat ({when(cmd.when, ctx.now())}). Coba tulis tanggalnya lebih lengkap.")
    course = next((i for i in cmd.items if i.kind == "matkul"), None) or _course_in(ctx, cmd.text)
    task = ctx.memory.add_task(cmd.text.strip(), course.id if course else "", cmd.when)
    return Outcome(f"Dicatat: {cmd.text.strip()}, tenggat {when(cmd.when, ctx.now())}.", proof=task)


def check_task(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    return outcome if any(t["id"] == outcome.proof and t["due"] == cmd.when.isoformat(timespec="minutes") for t in ctx.memory.tasks()) else None


def finish(ctx: Context, cmd: Command) -> Outcome:
    rows = ctx.memory.tasks()
    exact = [t for t in rows if cmd.source == "klik" and str(t["id"]) == cmd.text]
    wanted = set(study.words(cmd.text)) or set(cmd.text.lower().split())
    scored = [(len(wanted & set((t["title"] + " " + t["course"]).lower().split())), t) for t in rows]
    best = max((s for s, _ in scored), default=0)
    found = exact or [t for s, t in scored if s == best and s > 0]
    if not found:
        raise ActionError("Tidak ada tugas tercatat yang cocok." if rows else "Belum ada tugas yang tercatat.")
    if len(found) > 1 or not exact and best < len(wanted):  # "kuis statistik" tidak boleh menandai "Kuis AI"
        return Outcome("Yang mana yang sudah selesai?" if len(found) > 1 else "Maksudmu yang ini?", options=tuple((t["title"], Command("tandai_selesai", text=str(t["id"]), source="klik")) for t in found[:3]), proof=None)
    ctx.memory.finish_task(found[0]["id"])
    return Outcome(f"Mantap, {found[0]['title']} kutandai selesai.", proof=found[0]["id"])


def check_finish(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    return outcome if outcome.proof is None or all(t["id"] != outcome.proof for t in ctx.memory.tasks()) else None


def remind(ctx: Context, cmd: Command) -> Outcome:
    if cmd.when is None:
        raise ActionError("Mau diingatkan jam berapa?")
    if cmd.when <= ctx.now():
        raise ActionError("Waktu itu sudah lewat. Coba sebut jamnya lagi.")
    text = cmd.text.strip() or "Pengingat"
    card = ctx.memory.add_card(cmd.when, text[:1].upper() + text[1:], f"Kamu minta diingatkan {cmd.when:%H.%M}.", urgent=True)
    return Outcome(f"Oke, kuingatkan {when(cmd.when, ctx.now())}: {text}.", proof=card)


def check_remind(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    card = ctx.memory.card(outcome.proof)
    return outcome if card and card["state"] == "menunggu" and card["at"] == cmd.when.isoformat(timespec="seconds") else None


def _notes_file(ctx: Context, course: Item | None) -> Path:
    if course and course.id in ctx.courses:
        return ctx.courses[course.id] / "Catatan Levian.md"
    return study.documents() / "Catatan Levian.md"


def note(ctx: Context, cmd: Command) -> Outcome:
    text = " ".join(cmd.text.split())
    if not text:
        raise ActionError("Apa yang mau dicatat?")
    if {"kunci atau token", "kata sandi atau PIN"} & set(red.find(text)):
        raise ActionError("Itu kelihatannya kata sandi atau kunci, jadi tidak kucatat. Simpan di pengelola kata sandi, ya.")
    course = next((i for i in cmd.items if i.kind == "matkul"), None) or _course_in(ctx, text)
    path = _notes_file(ctx, course)
    line = f"- {ctx.now():%Y-%m-%d %H:%M} {text}\n"
    with path.open("a", encoding="utf-8") as f:
        if f.tell() == 0:
            f.write("# Catatan Levian\n\n")
        f.write(line)
    return Outcome(f"Dicatat di {path.parent.name if course else 'Documents'}.", options=(), proof=(path, line))


def check_note(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    path, line = outcome.proof
    return outcome if path.read_text(encoding="utf-8").endswith(line) else None


# Laptop dan pekerjaan yang menggantung

def check_laptop(ctx: Context, cmd: Command) -> Outcome:
    state = laptop.read()
    message, details, hog = laptop.diagnose(state)
    if direct := laptop.answer(state, cmd.text):
        message = f"{direct} {message}" if message.startswith("Kemungkinan") else direct
    options = []
    app = next((a for a in ctx.apps.values() if hog and hog.lower() in a.name.lower()), None)
    if app:
        options.append((f"Tutup {app.name}", Command("tutup_app", (Item("app", app.id, app.name),))))
    if craft := launch._app_named(ctx, "FrameCraft"):
        options.append(("Buka FrameCraft", Command("buka_app", (Item("app", craft.id, craft.name),))))
    return Outcome(message, tuple(details), tuple(options), proof=state)


def _git(folder: Path, *arguments: str) -> str | None:
    git = shutil.which("git", path=os.pathsep.join((r"C:\Program Files\Git\cmd", os.environ.get("PATH", ""))))
    if not git:
        return None
    # Repo bisa berisi setelan yang menjalankan program; dimatikan karena kita hanya membaca.
    done = subprocess.run([git, "-c", "core.fsmonitor=false", "-c", "core.hooksPath=NUL", "--no-optional-locks", "-C", str(folder), *arguments],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=6, creationflags=subprocess.CREATE_NO_WINDOW)
    return done.stdout.strip() if done.returncode == 0 else None


def pending(folder: Path) -> tuple[int, int] | None:
    """(file belum di-commit, commit belum di-push). None bila bukan repo git."""
    if not (folder / ".git").exists():
        return None
    try:
        dirty, ahead = _git(folder, "status", "--porcelain"), _git(folder, "rev-list", "--count", "@{u}..HEAD")
    except subprocess.TimeoutExpired:
        return None
    return (len(dirty.splitlines()), int(ahead or 0)) if dirty is not None else None


def loose_ends(ctx: Context, limit: int = 12) -> list[tuple[str, int, int]]:
    from concurrent.futures import ThreadPoolExecutor

    recent = list(ctx.projects.items())[:limit]
    with ThreadPoolExecutor(4) as pool:
        found = pool.map(lambda p: pending(p[1]), recent)
    return [(name, *state) for (name, _), state in zip(recent, found) if state and any(state)]


def before_shutdown(ctx: Context, cmd: Command) -> Outcome:
    unsaved = [w.title for w in win.windows() if re.match(r"\s*[*●]", w.title)]
    rows = [f"Belum disimpan: {t.lstrip(' *●')}" for t in unsaved]
    for name, dirty, ahead in loose_ends(ctx):
        rows.append(f"{name}: " + ", ".join(p for p in (f"{dirty} file belum di-commit" if dirty else "", f"{ahead} commit belum di-push" if ahead else "") if p))
    message = f"Ada {len(rows)} hal yang belum beres." if rows else "Aman. Tidak ada commit yang tertinggal atau jendela bertanda belum disimpan."
    return Outcome(message, (*rows[:10], "Word, Excel, dan PowerPoint tidak bisa kucek dari luar, lihat sendiri ya."))


# Downloads

def plan_downloads(ctx: Context, cmd: Command) -> Outcome:
    if cmd.source == "klik" and cmd.text:
        return _undo(ctx, cmd.text)
    found = study.sort_downloads(Path.home() / "Downloads", ctx.courses, ctx.catalog.matkul)[:20]
    if not found:
        return Outcome("Tidak ada file baru di Downloads yang jelas mata kuliahnya.", proof=("lihat",))
    rows = tuple(f"{f.path.name} ke {course}" for f, course in found)
    return Outcome(f"{len(found)} file kelihatan punya folder kuliahnya. Pindahkan?", rows, (("Pindahkan semua", MoveCommand("rapikan_downloads", source="klik", moves=tuple((f.path, c) for f, c in found))),), proof=("lihat",))


class MoveCommand(Command):
    """Perintah yang membawa daftar file persis seperti yang ditampilkan."""
    def __init__(self, action: str, source: str, moves: tuple[tuple[Path, str], ...]) -> None:
        super().__init__(action, source=source)
        object.__setattr__(self, "moves", moves)


def _move(source: Path, folder: Path) -> Path:
    """Tidak pernah menimpa: nama yang sudah ada diberi nomor."""
    target, n = folder / source.name, 1
    while target.exists():
        n += 1
        target = folder / f"{source.stem} ({n}){source.suffix}"
    _shift(source, target)
    return target


def _shift(source: Path, target: Path) -> None:
    """Pindah utuh atau tidak sama sekali: file yang sedang terbuka tidak meninggalkan salinan."""
    try:
        shutil.move(source, target)
    except OSError:
        if source.is_file():
            target.unlink(missing_ok=True)
        raise


def sort_downloads(ctx: Context, cmd: Command) -> Outcome:
    if not isinstance(cmd, MoveCommand):
        return plan_downloads(ctx, cmd)
    batch, moved, failed = uuid.uuid4().hex, [], 0
    for source, course in cmd.moves:
        try:
            if source.parent != Path.home() / "Downloads" or not source.is_file():
                raise OSError
            folder = ctx.courses[course] / "Dari Downloads"
            folder.mkdir(exist_ok=True)
            target = _move(source, folder)
            ctx.memory.add_move(batch, str(source), str(target))
            moved.append(target)
        except (OSError, KeyError):
            failed += 1
    note = f" {failed} file tidak bisa dipindah, mungkin sedang terbuka." if failed else ""
    return Outcome(f"{len(moved)} file sudah kupindah ke folder \"Dari Downloads\" di tiap mata kuliah.{note}", options=(("Kembalikan", Command("rapikan_downloads", text=batch, source="klik")),),
                   proof=("pindah", moved), failed="Tidak ada file yang berhasil dipindah.")


def _undo(ctx: Context, batch: str) -> Outcome:
    back, stuck = [], 0
    for move in ctx.memory.moves(batch):
        source, target = Path(move["source"]), Path(move["target"])
        if target.is_file() and not source.exists():
            try:
                _shift(target, source)
            except OSError:
                stuck += 1
                continue
            ctx.memory.drop_move(move["id"])
            back.append(source)
    note = f" {stuck} file masih terbuka. Tutup dulu, lalu coba lagi." if stuck else ""
    again = (("Coba lagi sisanya", Command("rapikan_downloads", text=batch, source="klik")),) if stuck else ()
    return Outcome(f"{len(back)} file sudah kukembalikan ke Downloads.{note}", options=again, proof=("pindah", back), failed="Tidak ada yang bisa dikembalikan. Filenya mungkin sudah dipindah lagi.")


def check_moved(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    kind, *rest = outcome.proof
    return outcome if kind == "lihat" or (rest[0] and all(p.is_file() for p in rest[0])) else None


# Tugas berat

def _claude() -> Path:
    path = Path.home() / ".local/bin/claude.exe"
    if not path.is_file():
        raise ActionError("Claude Code tidak ditemukan di laptop ini.")
    return path


def preview_claude(ctx: Context, cmd: Command) -> Preview:
    if ctx.private():
        raise ActionError("Mode Privat menyala, jadi tidak ada yang kuserahkan ke Claude. Matikan dulu di Setelan kalau memang mau.")
    _claude()
    text = " ".join(cmd.text.split())
    if kinds := red.find(text):
        raise ActionError(f"Kalimatnya memuat {names(kinds)}, jadi tidak kuserahkan ke Claude.")
    project = next((i for i in cmd.items if i.id in ctx.projects), None) or next((Item("proyek", n, n) for n in ctx.projects), None)
    if project is None:
        raise ActionError("Belum ada proyek yang pernah dibuka di editor.")
    return Preview("Buka Claude Code", (f"Folder: {project.label}", f"Yang dikirim: {text}"), "Serahkan ke Claude Code? Ini memakai jatah mingguan Claude-mu.",
                   Command("serahkan_ke_claude", (project,), text, source=cmd.source))


def hand_over(ctx: Context, cmd: Command) -> Outcome:
    if ctx.private():
        raise ActionError("Mode Privat menyala, jadi tidak ada yang kuserahkan ke Claude.")
    ctx.sent(cmd.text)
    # Kata pembuka tetap mencegah teks user terbaca sebagai opsi baris perintah.
    process = subprocess.Popen([str(_claude()), f"Tugas: {cmd.text}"], cwd=ctx.projects[cmd.items[0].id], creationflags=subprocess.CREATE_NEW_CONSOLE)
    return Outcome(f"Claude Code sudah terbuka di {cmd.items[0].label}.", proof=process)


def check_process(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    time.sleep(1.5)
    return outcome if outcome.proof.poll() is None else None


def always(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome:
    """Untuk aksi yang hanya membaca: hasil bacaannya sendiri adalah buktinya."""
    return outcome


register("buka_proyek", open_work, check_titles)
register("buka_file", open_file, check_titles)
register("cari_file", find_file, check_found)
register("cek_tugas", list_tasks, always)
register("tambah_tugas", add_task, check_task)
register("tandai_selesai", finish, check_finish)
register("ingatkan", remind, check_remind)
register("catat", note, check_note)
register("cek_laptop", check_laptop, always)
register("status_git", before_shutdown, always)
register("rapikan_downloads", sort_downloads, check_moved)
register("serahkan_ke_claude", hand_over, check_process, preview_claude)
