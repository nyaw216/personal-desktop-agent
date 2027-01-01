"""Kuliah, proyek, file, tugas, dan catatan."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
import uuid
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from levian import planner
from levian.actions import launch
from levian.actions.base import ActionError, Context, Outcome, Preview, names, place, register, with_message
from levian.contracts import Command, Item
from levian.privacy import red
from levian.router import timeparse
from levian.router.resolve import PENGISI, SAMBUNG
from levian.sources import document, laptop, study, win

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


_PAGES = {".html", ".htm", ".svg"}
"""Berisi skrip bila dibuka di browser."""


_RUNNERS = re.compile(r"(?:python|py|node|deno|bun|cmd|powershell|pwsh|wt|windowsterminal|conhost|openconsole|bash|git-bash|git-cmd|sh|mintty|wsl|ubuntu|debian|[wc]script|mshta|ruby|irb|perl|php|java|r(?:script|term|gui)?|lua|julia|msiexec|rundll32|regsvr32|regedit)[\w.-]*", re.I)
_CODE_EDITORS = re.compile(r"\b(?:vs ?code|visual studio|cursor|windsurf|antigravity|notepad\+*|sublime|atom|vim|neovim|zed|pycharm|intellij|webstorm|phpstorm|clion|rider|goland|datagrip|android studio|rstudio|spyder|arduino|eclipse|netbeans|brackets|dreamweaver|wordpad)(?!\w)", re.I)


def _may_open(app: Any, suffix: str) -> bool:
    """App yang menjalankan berkas yang diberikan kepadanya tidak pernah dipakai. Kode hanya boleh masuk ke editor yang dikenal."""
    return not _RUNNERS.fullmatch(Path(app.exe.replace("\\", "/")).stem) and (suffix not in study.CODE or bool(_CODE_EDITORS.search(app.name)))


def _open_file(ctx: Context, path: Path, using: Item | None = None) -> str:
    """Catatan untuk user bila dibuka dengan cara lain. Kode selalu ditampilkan di editor, tidak pernah dijalankan."""
    suffix = path.suffix.lower()
    if suffix not in study.SEEN or not path.is_file():
        raise ActionError(f"Jenis file {suffix or 'itu'} tidak kubuka, karena bisa menjalankan sesuatu. Buka sendiri dari foldernya, ya.")
    app, note = ctx.apps.get(using.id) if using else None, ""
    if app and app.exe and not _may_open(app, suffix):
        app, note = None, f" {app.name} tidak kupakai karena bisa menjalankan isinya, jadi kubuka dengan app lain."
    elif using and not (app and app.exe):
        note = f" {using.label} tidak bisa kupakai untuk itu, jadi kubuka dengan app bawaannya."
    if suffix in _PAGES and study.spot("Downloads") in path.parents and (not (app and app.exe) or launch.is_browser(app)):
        raise ActionError(f"{path.name} dari Downloads akan terbuka di browser, dan bisa saja menyamar jadi halaman login, jadi tidak kubuka. Sebut app lain untuk membukanya, atau buka sendiri dari foldernya kalau kamu yakin.")
    if not (app and app.exe) and suffix in study.CODE:
        app = launch._editor(ctx)
        if not (app and app.exe):
            launch._spawn(str(Path(os.environ["SYSTEMROOT"]) / "System32/notepad.exe"), str(path))
            return note
    if app and app.exe:
        launch._spawn(app.exe, str(path))
        return note
    try:
        os.startfile(path)
    except OSError as error:
        if getattr(error, "winerror", 0) == 1155:
            raise ActionError(f"{path.name} ada, tapi laptop ini belum punya app untuk membuka {suffix}. Pasang dulu app pembacanya. Sementara itu foldernya bisa kubuka.", (_home_of(path),)) from error
        raise
    return note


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
    due = [set(study.words(t["title"])) for t in ctx.memory.tasks() if t["course"] == item.id]  # yang terdekat lebih dulu
    fitting = next((f.path for title in due for f in files if f.suffix in (".pdf", ".pptx", ".docx", ".xlsx") and title & set(study.words(f.path.stem))), None)
    material = fitting or next((f.path for f in files if f.suffix == ".pdf"), None)
    os.startfile(folder)
    for path in (note, material):
        if path:
            _open_file(ctx, path)
    details = [f"Folder: {folder.name}"] + [f"{label}: {p.name}" for label, p in (("Catatan", note), ("Materi", material)) if p]
    details += [f"Tugas: {t['title']}, {when(datetime.fromisoformat(t['due']), ctx.now())}" for t in ctx.memory.tasks() if t["course"] == item.id][:2]
    opened = " dan ".join(p.name for p in (note, material) if p)
    return Outcome(f"Folder {folder.name}{' dan ' if opened and ' dan ' not in opened else ', ' if opened else ''}{opened} sudah kubuka.", tuple(details), proof=[folder.name, *(p.stem for p in (note, material) if p)])


def check_titles(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    if outcome.proof is None:  # tidak ada yang dibuka, baru menawarkan
        return outcome
    found = _wait_title(outcome.proof)
    if not found:
        return None
    if len(found) < len(outcome.proof):
        return with_message(outcome, f"{outcome.message} {len(found)} dari {len(outcome.proof)} jendela sudah terlihat.")
    return outcome


def _files(ctx: Context) -> list[study.File]:
    roots = [*ctx.courses.values(), *(study.spot(n) for n in ("Downloads", "Desktop", "Documents"))]
    return list({f.path: f for root in roots for f in study.scan(root) if f.suffix in study.SEEN}.values())


def has_file(ctx: Context, name: str) -> bool:
    return any(f.path.name.lower() == name.lower() for f in _files(ctx))


def file_called(ctx: Context, name: str) -> str:
    """Lokasi file yang namanya jelas disebut, walau tanpa kata "file". Kosong bila tidak pasti."""
    files = _files(ctx)
    if same := [f for f in files if f.path.name.lower() == name.lower()]:
        return str(max(same, key=lambda f: f.modified).path)
    if len(study.words(name)) < 2 and len(name) < 8:
        return ""
    found = [f for f in study.search(name, files) if study.named(name, f) and study.exactly(name, f)]
    return str(found[0].path) if found else ""


def only_file(ctx: Context, name: str) -> str:
    """Lokasi satu-satunya file yang namanya memuat semua kata itu."""
    found = [f for f in study.search(name, _files(ctx)) if study.named(name, f) and all(study._in(w, f.path.stem.lower()) for w in study.words(name))]
    return str(found[0].path) if len(found) == 1 else ""


def sure(ctx: Context, name: str) -> bool:
    """Nama ini langsung menunjuk satu berkas yang ada, jadi tidak perlu dicari atau ditanyakan dulu."""
    if any(str(f.path) == name for f in _files(ctx)):
        return True
    found, rest, root, inside = _look(ctx, name)
    if not found:
        return _any_kind(name) is not None
    if root and rest and not study.named(rest, found[0]):
        return _only_one(inside, rest) is not None
    return (bool(rest) or len(found) == 1) and study.exactly(name, found[0])


def on_hand(ctx: Context, name: str, limit: int = 40) -> str:
    """Nama berkas yang benar-benar ada, yang paling mungkin dimaksud lebih dulu, supaya otak memilih dan bukan menebak."""
    wanted, kinds, root = {w for w in study.words(name) if len(w) > 2}, _kinds(name), place(ctx, name)[0]
    near = lambda f: (2 * len(wanted & set(study.words(f.path.stem))) + 2 * (f.suffix in kinds) + (root is not None and root in f.path.parents), f.modified)  # noqa: E731
    return "; ".join(f"{f.path.name} ({f.path.parent.name})" for f in sorted(_files(ctx), key=near, reverse=True)[:limit])


def told_file(ctx: Context, name: str) -> str:
    """"tugas erd basdat": mata kuliahnya disebut bersama nama tugasnya. Lokasi satu-satunya file di sana yang memuat nama itu."""
    root, rest = place(ctx, name)
    wanted = [w for w in study.words(rest) if len(w) > 2] if root else []
    found = [f for f in _files(ctx) if wanted and root in f.path.parents and all(study._in(w, f.path.stem.lower()) for w in wanted)]
    return str(found[0].path) if len(found) == 1 else ""


_KINDS = ((r"pdf", (".pdf",)), (r"pptx?|slides?|powerpoint", (".ppt", ".pptx")), (r"docx?|word", (".doc", ".docx")), (r"xlsx?|excel|spreadsheet", (".xls", ".xlsx")))
_ANY_FILE = re.compile(r"\b(?:file|berkas|dokumen|materi|bahan|semua|apa|apa aja|slides?|pptx?|pdf|docx?|xlsx?|word|excel|powerpoint|nya)\b", re.I)


def _kinds(text: str) -> list[str]:
    return [s for pattern, suffixes in _KINDS if re.search(rf"\b(?:{pattern})\b", text, re.I) for s in suffixes]


def _look(ctx: Context, text: str) -> tuple[list[study.File], str, Path | None, list[study.File]]:
    """(yang cocok, kata yang dicari, folder yang disebut, isi folder itu). Folder yang disebut mengunci pencarian: "materi jarkom" tidak pernah berisi file NLP."""
    text = re.sub(r"\bcat[ae]t[ae]n", "catatan", text, flags=re.I)
    root, rest = place(ctx, text)
    files, asked = _files(ctx), text.lower().strip()
    if whole := [f for f in files if f.path.name.lower() in asked or "." in asked and len(asked) > 4 and f.path.name.lower().endswith(asked)]:
        return whole, text, None, []  # nama lengkapnya disebut, jadi tidak perlu ditafsirkan
    kinds = _kinds(rest if root else text)
    if root is None:
        same = [f for f in files if f.suffix in kinds]
        topic = " ".join(w for w in study.words(_ANY_FILE.sub(" ", text)) if len(w) > 2)
        if same and not topic and not re.search(r"\d", text):
            left = [w for w in re.findall(r"[a-z]{3,}", _JUST_KIND.sub(" ", asked)) if w not in PENGISI | SAMBUNG]
            told = [f for f in same if left and all(w in f.path.stem.lower() for w in left)]  # "ppt kelompok": kata umum pun cukup bila hanya satu yang memuatnya
            return sorted(told or same, key=lambda f: -f.modified)[:5], "", None, []
        return study.search(text, same) or study.search(text, files), text, None, []
    mine = [f for f in files if root in f.path.parents or place(ctx, f.path.stem)[0] == root]
    if root not in ctx.courses.values():
        mine += [f for f in study.scan(root) if f.suffix in study.SEEN]
    typed = [f for f in mine if f.suffix in kinds] if kinds else mine
    exact = study.search(rest, typed) if rest else []
    left = " ".join(_ANY_FILE.sub(" ", rest).split())
    return exact or (study.search(left, typed) if left else [] if kinds and not typed else sorted(typed, key=lambda f: -f.modified)[:5]), rest, root, sorted(mine, key=lambda f: -f.modified)


def _instead(ctx: Context, root: Path, inside: list[study.File], rest: str) -> Outcome:
    """Yang dicari tidak ada, jadi sebutkan yang ada, termasuk yang namanya cocok di tempat lain."""
    missing = f"Tidak ada file \"{rest}\" di {root.name}." if rest else f"Belum ada dokumen di {root.name}."
    elsewhere = [f for f in study.search(rest, _files(ctx)) if study.named(rest, f) and f not in inside][:3] if rest else []
    if elsewhere:
        options = tuple((f.path.name, Command("buka_file", text=str(f.path), source="klik")) for f in elsewhere)
        return Outcome(f"{missing} Yang namanya cocok ada di tempat lain. Yang ini?", tuple(f"{f.path.name}, di {f.path.parent.name}" for f in elsewhere), options, proof=None)
    options = tuple((f.path.name, Command("buka_file", text=str(f.path), source="klik")) for f in inside[:3])
    return Outcome(f"{missing} Yang ada di sana ini. Mau kubuka salah satunya?" if inside and rest else f"Di {root.name} ada {len(inside)} file. Yang mana yang kubuka?" if inside else missing, tuple(f"{f.path.name}, di {f.path.parent.name}" for f in inside[:6]), options, proof=None)


def find_file(ctx: Context, cmd: Command) -> Outcome:
    found, rest, root, inside = _look(ctx, cmd.text)
    if not found and (path := _any_kind(cmd.text)):
        ctx.last_file = path
        return Outcome(f"{path.name} ada di folder {path.parent.name}.", options=(_home_of(path),), proof=None)
    if not found and (within := document.containing(rest or cmd.text, inside if root else _files(ctx))):
        ctx.last_file = within[0].path
        return Outcome(f"Dari namanya tidak ada, tapi ini yang isinya memuat \"{(rest or cmd.text)[:60]}\".", tuple(f"{f.path.name}, di {f.path.parent.name}" for f in within),
                       tuple((f.path.name, Command("buka_file", text=str(f.path), source="klik")) for f in within), proof=within)
    if not found and root:
        return _instead(ctx, root, inside, rest)
    if not found and (places := study.find_folders(cmd.text, "", study.folders([(r, 3) for r in {*(p.parent for p in ctx.courses.values()), *(study.spot(n) for n in ("Desktop", "Downloads", "Documents"))}]), {}, 5)):
        options = tuple((f"Buka {p.name} ({p.parent.name})", Command("buka_folder", (Item("folder", str(p), p.name),), text=p.name, source="klik")) for p in places[:3])
        return Outcome(f"Tidak ada file bernama \"{cmd.text}\", tapi ada foldernya. Mau kubuka?", tuple(f"{p.name}, di {p.parent.name}" for p in places), options, proof=None)
    if not found:
        return Outcome(f"Tidak ada file yang cocok dengan \"{cmd.text}\" di Documents, Desktop, atau Downloads.", proof=[])
    ctx.last_file = found[0].path
    rows = tuple(f"{f.path.name}, di {f.path.parent.name}" for f in found)
    dated = "; ".join(f"{f.path.name} di {f.path.parent.name}, diubah {datetime.fromtimestamp(f.modified):%Y-%m-%d %H.%M}" for f in sorted(found, key=lambda f: -f.modified))
    options = tuple((f.path.name, Command("buka_file", text=str(f.path), source="klik")) for f in found[:3])
    return Outcome(f"Ketemu {len(found)} yang paling cocok." if len(found) > 1 else "Ini yang paling cocok.", rows, options, proof=found, content=f"{dated}. (Baru namanya, isinya belum dibaca. Bila yang ditanya user ada di dalam berkasnya: baca_file.)")


def check_found(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    return outcome if all(f.path.exists() for f in outcome.proof or ()) else None


def _any_kind(text: str) -> Path | None:
    """File bernama persis begitu, apa pun jenisnya. Hanya untuk ditunjukkan letaknya."""
    if not re.search(r"\.\w{1,12}$", text.strip()):
        return None
    name = Path(text.strip()).name.lower()
    return next((f.path for n in ("Downloads", "Desktop", "Documents") for f in study.scan(study.spot(n)) if f.path.name.lower() == name), None)


def _home_of(path: Path) -> tuple[str, Command]:
    return f"Buka folder {path.parent.name}", Command("buka_folder", (Item("folder", str(path.parent), path.parent.name),), text=path.parent.name, source="klik")


def _sealed(text: str) -> str:
    """File yang ada tetapi jenisnya sengaja tidak dibuka. Lebih jujur daripada "tidak ada"."""
    path = _any_kind(text)
    if not path:
        return ""
    why = "tidak kubuka karena bisa menjalankan sesuatu" if path.suffix.lower() in _RUNS else "belum kukenal, jadi tidak kubuka supaya aman"
    return f"{path.name} ada di {path.parent.name}, tapi jenis {path.suffix} {why}. Buka sendiri dari foldernya, ya."


_RUNS = {f".{s}" for s in "exe msi bat cmd com scr lnk pif ps1 vbs vbe js jse wsf wsh hta jar reg cpl msc dll sys appx msix url inf chm application gadget".split()}


_JUST_KIND = re.compile(rf"(?:{_ANY_FILE.pattern})|\b(?:materi|bahan|file|berkas|dokumen|slides?|pptx?|pdf|docx?|xlsx?|word|excel|powerpoint)(?:nya|ne|ku|e)\b|\b(?:ne|e|ku|skalian|sekalian|sisan|tadi|itu)\b", re.I)


def likely(ctx: Context, name: str, said: str) -> str:
    """"Bukain ppt-nya", "materi sisop": hanya jenis atau mata kuliahnya yang disebut. Lokasi satu file yang paling cocok dengan yang sedang dibicarakan; kosong bila tidak pasti."""
    root, rest = place(ctx, name)
    left = re.findall(r"\w+", _JUST_KIND.sub(" ", (rest if root else name).lower()))
    if re.search(r"\.\w{2,5}\b|\d", name) or any(w not in PENGISI | SAMBUNG for w in left):  # ada nama lainnya, walau sependek "cv" atau "AI"
        return ""
    kinds = _kinds(name)
    pool = [f for f in _files(ctx) if (not kinds or f.suffix in kinds) and (root is None or root in f.path.parents)]
    if root and len(pool) == 1:
        return str(pool[0].path)
    topic = {w for w in study.words(_ANY_FILE.sub(" ", said)) if len(w) > 2}
    ranked = sorted(((len(topic & set(study.words(f.path.stem))), str(f.path)) for f in pool), reverse=True)
    return ranked[0][1] if ranked and ranked[0][0] and (len(ranked) == 1 or ranked[0][0] > ranked[1][0]) else ""


def _only_one(inside: list[study.File], rest: str) -> study.File | None:
    """Judul tugas dipakai sebagai nama file ("gambar ERD perpustakaan"): satu-satunya file di folder itu yang berbagi kata khasnya, "tugas erd.docx"."""
    wanted = {w for w in study.words(rest) if len(w) > 2}
    alike = [f for f in inside if wanted & set(study.words(f.path.stem)) and study.exactly(rest, f)]
    return alike[0] if len(alike) == 1 else None


def open_file(ctx: Context, cmd: Command) -> Outcome:
    files = _files(ctx)
    exact = [f for f in files if str(f.path) == cmd.text]
    found, rest, root, inside = (exact, "", None, []) if exact else _look(ctx, cmd.text)
    if not found and (sealed := _any_kind(cmd.text)):
        ctx.last_file = sealed
        raise ActionError(_sealed(cmd.text), (_home_of(sealed),))
    if root and (not found or not study.named(rest, found[0])):
        if (only := _only_one(inside, rest)) is None:
            return _instead(ctx, root, inside, rest)
        found = [only]
    if not found:
        raise ActionError(f"Tidak ada file yang cocok dengan \"{cmd.text}\" di Documents, Desktop, atau Downloads.")
    if not exact and not rest and len(found) > 1:
        return Outcome("Yang mana yang kubuka?", tuple(f"{f.path.name}, di {f.path.parent.name}" for f in found[:3]), tuple((f.path.name, Command("buka_file", text=str(f.path), source="klik", using=cmd.using)) for f in found[:3]), proof=None)
    if not exact and not study.exactly(cmd.text, found[0]):
        options = tuple((f.path.name, Command("buka_file", text=str(f.path), source="klik", using=cmd.using)) for f in found[:3])
        return Outcome(f"{cmd.text.strip()[:60]} tidak ada. Yang paling mirip {'ini' if len(options) > 1 else options[0][0]}. Mau kubuka?", tuple(f"{f.path.name}, di {f.path.parent.name}" for f in found[:3]), options, proof=None)
    path = found[0].path
    seen = next((w.title for w in win.windows() if not w.folder and len(path.stem) > 3 and path.stem.lower() in w.title.lower()), "")
    ctx.last_file = path
    note = _open_file(ctx, path, cmd.using)
    where = f" di {cmd.using.label}" if cmd.using and not note else ""
    said = f"{path.name} sebenarnya sudah terbuka, judul jendelanya \"{seen[:80]}\". Kubuka lagi{where} supaya muncul di depan." if seen else f"{path.name} sudah kubuka{where}."
    others = () if exact else tuple((f.path.name, Command("buka_file", text=str(f.path), source="klik")) for f in found[1:3])
    return Outcome(f"{said}{note}", options=others, proof=[path.stem], failed=f"Windows sudah kuminta membuka {path.name}, tapi jendelanya belum terlihat.")


# Tugas dan pengingat

def list_tasks(ctx: Context, cmd: Command) -> Outcome:
    reminders = [] if cmd.items else [c for c in ctx.memory.reminders(ctx.now()) if not cmd.when or datetime.fromisoformat(c["at"]) <= cmd.when.replace(hour=23, minute=59)]
    told = tuple(reminder_row(ctx, c) for c in reminders[:6])
    if cmd.text == "pengingat":
        return Outcome(f"{len(reminders)} pengingat menunggu." if reminders else "Belum ada pengingat. Minta saja, misalnya \"ingetin minum obat tiap hari jam 8\".", tuple(t.removeprefix("Pengingat ") for t in told))
    found = _list_tasks(ctx, cmd)
    if told and not ctx.memory.tasks():
        return Outcome(f"Belum ada tugas bertenggat, tapi ada pengingat {told[0].removeprefix('Pengingat ')}." if len(told) == 1 else f"Belum ada tugas bertenggat, tapi ada {len(reminders)} pengingat ini.", told if len(told) > 1 else ())
    return replace(found, details=(*found.details, *told)) if told else found


def _list_tasks(ctx: Context, cmd: Command) -> Outcome:
    now, rows = ctx.now(), ctx.memory.tasks()
    if cmd.items:
        rows = [t for t in rows if t["course"] == cmd.items[0].id]
    scope, every = f" {cmd.items[0].label}" if cmd.items else "", rows
    if cmd.when:
        rows = [t for t in rows if datetime.fromisoformat(t["due"]) <= cmd.when.replace(hour=23, minute=59)]
    if not rows and every:  # "tidak ada" harus jelas tidak ada yang mana
        return Outcome(f"Sampai {when(cmd.when.replace(hour=23, minute=59), now)} tidak ada tugas{scope} yang jatuh tempo. Yang paling dekat ini.", tuple(f"{t['title']}: {when(datetime.fromisoformat(t['due']), now)}" for t in every[:3]))
    if not rows:
        return Outcome(f"Tidak ada tugas{scope} yang tercatat. Kasih tahu aku kalau ada, misalnya \"laporan dikumpul Jumat jam 23.59\".")
    late = [t for t in rows if datetime.fromisoformat(t["due"]) < now]
    soon = [t for t in rows if t not in late and datetime.fromisoformat(t["due"]) - now <= timedelta(days=3)]
    if cmd.when:  # saringannya disebut, supaya user tahu masih ada yang di luar itu
        after = len(every) - len(rows)
        head = f"Sampai {when(cmd.when, now).rsplit(' ', 1)[0]} ada {len(rows)} tugas{scope}{f', {len(late)} sudah lewat tenggat' if late else ''}." + (f" Setelah itu masih ada {after} lagi." if after else "")
    count = f"{len(rows)} tugas{scope} belum selesai"
    head = head if cmd.when else f"{count}, {len(late)} sudah lewat tenggat." if late else f"{count}, {len(soon)} di antaranya dalam 3 hari ini." if len(soon) < len(rows) and soon else f"{len(soon)} tugas{scope} dalam 3 hari ini." if soon else f"Tidak ada yang mendesak, {len(rows)} tugas{scope} masih jauh."
    quiz = any(re.search(r"\b(kuis|quiz|ujian|uts|uas)\b", t["title"], re.IGNORECASE) for t in soon)
    layout = (("Siapkan layar kuis", Command("jalankan_mode", (Item("mode", "kuis", "kuis"),), source="klik")),) if quiz else ()
    todo = [t for t in every if datetime.fromisoformat(t["due"]) > now and not planner.is_event(t["title"], t["lasts"])]
    arrange = (("Susun jadwalnya", Command("susun_jadwal", source="klik")),) if len(todo) > 1 and not any(b["end"] > now.isoformat() for b in ctx.memory.blocks()) else ()
    return Outcome(head, tuple(f"{t['title']}: {when(datetime.fromisoformat(t['due']), now)}" for t in rows[:12]), (*layout, *arrange))


def _course_in(ctx: Context, text: str) -> Item | None:
    low = f" {text.lower()} "
    for e in ctx.catalog.matkul:
        if any(re.search(rf"(?<!\w){re.escape(a.lower())}(?!\w)", low) for a in (e.label, *e.aliases)):
            return Item("matkul", e.id, e.label)
    return None


def span(moment: datetime, lasts: int, now: datetime) -> str:
    """"besok 20.00 sampai 03.00" bila lamanya diketahui."""
    return when(moment, now) + (f" sampai {moment + timedelta(minutes=lasts):%H.%M}" if lasts else "")


def other_kind(a: str, b: str) -> bool:
    """"Laporan jarkom" dan "tugas jarkom" itu dua hal, walau kata khasnya sama. Bila salah satunya tidak menyebut jenisnya, dianggap sama."""
    kinds = [set(re.findall(r"\b(?:tugas|laporan|dokumen|materi|revisi|slide|presentasi|kuis|ujian)\b", t.lower())) for t in (a, b)]
    return bool(kinds[0] and kinds[1]) and not kinds[0] & kinds[1]


def add_task(ctx: Context, cmd: Command) -> Outcome:
    if cmd.when is None or not cmd.text.strip():
        raise ActionError("Tugas apa dan kapan tenggatnya? Misalnya \"laporan dikumpul Jumat jam 23.59\".")
    if cmd.when < ctx.now():
        raise ActionError(f"Tenggat itu sudah lewat ({when(cmd.when, ctx.now())}). Coba tulis tanggalnya lebih lengkap.")
    if (old := re.fullmatch(r"ganti (\d+)", cmd.where)) and (row := next((t for t in ctx.memory.tasks() if t["id"] == int(old[1])), None)):  # ralat atas yang barusan dicatat
        ctx.memory.change_task(row["id"], cmd.text.strip(), cmd.when, cmd.lasts)
        return Outcome(f"Kubetulkan: {cmd.text.strip()}, {span(cmd.when, cmd.lasts, ctx.now())}.", proof=(row["id"], cmd.when))
    course = next((i for i in cmd.items if i.kind == "matkul"), None) or _course_in(ctx, cmd.text)
    aside = f" Tanggal yang kamu tulis bukan hari {_DAYS[cmd.when.weekday()]}, melainkan {_DAYS[(cmd.when + timedelta(days=int(gap[1]))).weekday()]}; kuikuti nama harinya." if (gap := re.search(r"nama (-?\d)", cmd.where)) else ""
    count = study._numbers(cmd.text)  # "praktikum 3" dan "praktikum 4" dua tugas
    same = next((t for t in ctx.memory.tasks() if set(study.words(cmd.text)) and set(study.words(cmd.text)) == set(study.words(t["title"])) and not other_kind(cmd.text, t["title"]) and (not count or study._numbers(t["title"]) in (count, set()))), None)
    if same:
        old = datetime.fromisoformat(same["due"])
        due = cmd.when.replace(hour=old.hour, minute=old.minute) if cmd.where.startswith("hari") else cmd.when  # yang diralat harinya, jamnya tetap
        ctx.memory.change_task(same["id"], same["title"], due, cmd.lasts or same["lasts"])
        return Outcome(f"{same['title']} sudah tercatat, jadi {'waktunya' if planner.is_event(same['title'], same['lasts']) else 'tenggatnya'} kuganti ke {span(due, cmd.lasts, ctx.now())}.{aside}", proof=(same["id"], due))
    event = planner.is_event(cmd.text, cmd.lasts)
    task = ctx.memory.add_task(cmd.text.strip(), course.id if course else "", cmd.when, cmd.lasts)
    fit = (("Masukkan ke jadwal", Command("susun_jadwal", source="klik")),) if any(b["end"] > ctx.now().isoformat() for b in ctx.memory.blocks()) else ()
    if event and not cmd.lasts and f"{cmd.when:%H.%M}" == "23.59":
        return Outcome(f"Dicatat: {cmd.text.strip()}, {when(cmd.when, ctx.now()).rsplit(' ', 1)[0]}. Jamnya belum ada; kalau sudah tahu, bilang saja.{aside}", proof=(task, cmd.when), options=fit)
    return Outcome(f"Dicatat: {cmd.text.strip()}, {'mulai' if event else 'tenggat'} {span(cmd.when, cmd.lasts, ctx.now())}.{aside}", proof=(task, cmd.when), options=fit)


def check_task(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    return outcome if any((t["id"], t["due"]) == (outcome.proof[0], outcome.proof[1].isoformat(timespec="minutes")) for t in ctx.memory.tasks()) else None


_DONE_WORDS = set("yang udah sudah dah kelar beres selesai done rampung dikumpul kukumpul kumpul dikumpulin ngumpulin tuntas finish barusan kok tugas".split()) | {""}


def finish(ctx: Context, cmd: Command) -> Outcome:
    if cmd.where == "pengingat":
        card = ctx.memory.card(int(cmd.text)) if cmd.text.isdigit() else None
        if not card or card["state"] != "menunggu":
            raise ActionError("Pengingat itu sudah tidak ada.")
        ctx.memory.cancel_card(card["id"])
        return Outcome(f"Pengingat {card['title']} kubatalkan.")
    rows, drop = ctx.memory.tasks(), cmd.where == "coret"
    if drop and (listed := re.fullmatch(r"semua((?: \d+)*)", cmd.text)):
        gone = [t for t in rows if str(t["id"]) in listed[1].split()] if cmd.source == "klik" else rows if len(rows) == 1 else []
        if not rows:
            raise ActionError("Belum ada tugas yang tercatat.")
        if not gone:  # daftarnya ditunjukkan dulu, dan yang dicatat sesudahnya tidak ikut
            return Outcome(f"Ada {len(rows)} di daftar. Coret semuanya?", tuple(f"{t['title']}: {when(datetime.fromisoformat(t['due']), ctx.now())}" for t in rows[:8]),
                           (("Coret semuanya", Command("tandai_selesai", text=f"semua {' '.join(str(t['id']) for t in rows)}", source="klik", where="coret")),), proof=None)
        for t in gone:
            ctx.memory.finish_task(t["id"])
        return Outcome(f"{gone[0]['title'] if len(gone) == 1 else f'{len(gone)} catatan'} kucoret dari daftar tugas.", proof=gone[0]["id"])
    if drop and cmd.text == "terakhir" and rows:
        cmd = replace(cmd, text=str(max(t["id"] for t in rows)), source="klik")
    ask = "Yang mana yang mau dicoret?" if drop else "Yang mana yang sudah selesai?"
    pick = lambda some: tuple((f"{t['title']}, {when(datetime.fromisoformat(t['due']), ctx.now())}", Command("tandai_selesai", text=str(t["id"]), source="klik", where=cmd.where)) for t in some[:4])  # noqa: E731
    exact = [t for t in rows if cmd.source == "klik" and str(t["id"]) == cmd.text]
    wanted = set(study.words(cmd.text)) or set(cmd.text.lower().split())
    wanted = {w.removesuffix("nya") for w in wanted} - PENGISI - _DONE_WORDS or wanted
    scored = [(len(wanted & set((t["title"] + " " + t["course"]).lower().split())), t) for t in rows]
    best = max((s for s, _ in scored), default=0)
    found = exact or [t for s, t in scored if s == best and s > 0]
    if not found and rows:
        return Outcome(ask, options=pick(rows), proof=None)
    if not found:
        raise ActionError("Belum ada tugas yang tercatat.")
    if len(found) > 1 or not exact and best < len(wanted):  # "kuis statistik" tidak boleh menandai "Kuis AI"
        return Outcome(ask if len(found) > 1 else "Maksudmu yang ini?", options=pick(found), proof=None)
    ctx.memory.finish_task(found[0]["id"])
    return Outcome(f"{found[0]['title']} kucoret dari daftar tugas." if drop else f"Mantap, {found[0]['title']} kutandai selesai.", proof=found[0]["id"])


def check_finish(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    return outcome if outcome.proof is None or all(t["id"] != outcome.proof for t in ctx.memory.tasks()) else None


def remind(ctx: Context, cmd: Command) -> Outcome:
    if cmd.when is None:
        raise ActionError("Mau diingatkan jam berapa?")
    if cmd.when <= ctx.now():
        raise ActionError("Waktu itu sudah lewat. Coba sebut jamnya lagi.")
    text = cmd.text.strip() or "Pengingat"
    if cmd.where.startswith("hari") and (planned := next((datetime.fromisoformat(t["due"]) for t in ctx.memory.tasks() if (own := set(study.words(t["title"]))) and own <= set(study.words(text)) and t["due"][:10] == cmd.when.date().isoformat()), None)) and planned > ctx.now():
        cmd = replace(cmd, when=planned)  # "ingetin pas telepon klien": jamnya sudah ada di daftar
    card = ctx.memory.add_card(cmd.when, text[:1].upper() + text[1:], f"Kamu minta diingatkan {how_often(cmd.every, cmd.when)}.", urgent=True, every=cmd.every)
    if cmd.every:
        return Outcome(f"Oke, kuingatkan {how_often(cmd.every, cmd.when)}: {text}. Yang pertama {when(cmd.when, ctx.now())}. Untuk berhenti, bilang \"batalin pengingat {text[:30].lower()}\".", proof=card)
    return Outcome(f"Oke, kuingatkan {when(cmd.when, ctx.now())}: {text}.", proof=card)


REMIND = re.compile(r"\b(?:ku|di)?ing[ae]t(?:in|kan)\b|\bremind\w*\b|\b(?:pengingat|alarm)\w*\b", re.I)


def how_often(rule: str, at: datetime) -> str:
    return f"{timeparse.spoken(rule)}{'' if rule[0] == 'm' else f' jam {at:%H.%M}'}" if rule else f"{at:%H.%M}"


def reminder_row(ctx: Context, card: dict[str, Any]) -> str:
    at = datetime.fromisoformat(card["at"])
    return f"Pengingat {card['title']}: {how_often(card['every'], at) if card['every'] else when(at, ctx.now())}"


def check_remind(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    card = ctx.memory.card(outcome.proof)
    return outcome if card and card["state"] == "menunggu" and (card["at"] == cmd.when.isoformat(timespec="seconds") or cmd.where.startswith("hari") and card["at"][:10] == cmd.when.date().isoformat()) else None


def _notes_file(ctx: Context, course: Item | None) -> Path:
    if course and course.id in ctx.courses:
        return ctx.courses[course.id] / "Catatan Levian.md"
    return study.spot("Documents") / "Catatan Levian.md"


def notes(ctx: Context) -> list[str]:
    """Isi catatan Levian, dari yang terlama."""
    paths = {_notes_file(ctx, None), *(folder / "Catatan Levian.md" for folder in ctx.courses.values())}
    lines = [line[2:] for p in paths if p.is_file() for line in p.read_text(encoding="utf-8", errors="ignore").splitlines() if line.startswith("- ")]
    return sorted(lines)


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
    at = timeparse.parse(text, ctx.now()) if timeparse.find(text) else None
    remind = ((f"Ingatkan juga {when(at, ctx.now())}", Command("ingatkan", text=text, when=at, source="klik")),) if at and at > ctx.now() else ()
    into = f" Di {cmd.using.label if cmd.using else 'app lain'} harus kamu sendiri yang menulis, karena aku tidak bisa mengetik di app lain." if cmd.using or cmd.where == "ketik" else ""
    return Outcome(f"Dicatat di {path.parent.name if course else 'Documents'}, file {path.name}.{into}" if into else f"Dicatat di {path.parent.name if course else 'Documents'}.", options=remind, proof=(path, line))


def check_note(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    path, line = outcome.proof
    return outcome if path.read_text(encoding="utf-8").endswith(line) else None


# Laptop dan pekerjaan yang menggantung

_TUNERS = re.compile(r"armou?ry crate|g-?helper|msi (?:center|afterburner)|lenovo vantage|legion (?:space|zone)|nitrosense|predatorsense|omen gaming hub|dell power manager|myasus|hwinfo", re.IGNORECASE)


def check_laptop(ctx: Context, cmd: Command) -> Outcome:
    state = laptop.read()
    message, details, hog = laptop.diagnose(state)
    if direct := laptop.answer(state, cmd.text):
        message = f"{direct} {message}" if message.startswith("Kemungkinan") else direct
    options = []
    if direct and message == direct:  # "baterai berapa persen" tidak butuh penyetel laptop
        return Outcome(message, tuple(details), proof=state)
    app = next((a for a in ctx.apps.values() if hog and hog.lower() in a.name.lower()), None)
    if app:
        options.append((f"Tutup {app.name}", Command("tutup_app", (Item("app", app.id, app.name),))))
    own = launch._app_named(ctx, ctx.settings["tuner"]) if ctx.settings["tuner"] else None
    if tuner := own or next((a for a in ctx.apps.values() if _TUNERS.search(a.name)), None):
        options.append((f"Buka {tuner.name}", Command("buka_app", (Item("app", tuner.id, tuner.name),))))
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
    found = study.sort_downloads(study.spot("Downloads"), ctx.courses, ctx.catalog.matkul)[:20]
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
            if source.parent != study.spot("Downloads") or not source.is_file():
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

_BY_HAND = "Yang bisa kubantu: bukakan AI di browser (\"buka chatgpt\", \"buka gemini\") atau bukakan bahannya (\"buka file laporan\")."


_HELPER = ".local/bin/claude.exe"


def has_claude() -> bool:
    return (Path.home() / _HELPER).is_file()


def _claude() -> Path:
    if not has_claude():
        raise ActionError(f"Membuatkan isinya belum bisa kulakukan sendiri. Biasanya kuserahkan ke Claude Code, tapi itu belum terpasang di laptop ini. {_BY_HAND}")
    return Path.home() / _HELPER


def preview_claude(ctx: Context, cmd: Command) -> Preview:
    if ctx.private():
        raise ActionError("Mode Privat menyala, jadi tidak ada yang kuserahkan ke Claude. Matikan dulu di Setelan kalau memang mau.")
    _claude()
    text = " ".join(cmd.text.split())
    if kinds := red.find(text):
        raise ActionError(f"Kalimatnya memuat {names(kinds)}, jadi tidak kuserahkan ke Claude.")
    project = next((i for i in cmd.items if i.id in ctx.projects), None) or next((Item("proyek", n, n) for n in ctx.projects), None)
    if project is None:
        raise ActionError(f"Claude Code bekerja di dalam folder proyek, dan belum ada proyek yang pernah dibuka di editor laptop ini. {_BY_HAND}")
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
