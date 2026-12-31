"""Yang dipakai otak untuk tahu, bukan untuk mengubah laptop: membaca isi berkas, menghitung, dan mengingat fakta tentang user."""

from __future__ import annotations

import ast
import math
import operator
import re
from datetime import date, datetime

from levian.contracts import Command
from levian.privacy import red
from levian.router import timeparse
from levian.router.resolve import PENGISI, SAMBUNG, tokens
from levian.sources import document, study

from . import work
from .base import ActionError, Context, Outcome, register

_THAT = re.compile(r"(?:(?:file|berkas|dokumen|isi)(?:nya)?\s*)?(?:yang\s+)?(?:itu|ini|tadi|barusan|tersebut)?", re.I)


_NOTE = re.compile(r"cat[ae]t|notes?", re.I)
_ANY_NOTE = re.compile(r"(?:(?:file|isi|buku|semua)\s+)*(?:cat[ae]t\w*|notes?)(?:\s*(?:ku|nya|ne|gw|gue|gua|aku|saya|user|kuliah|sendiri|itu|tadi))*", re.I)
"""Menyebut catatannya secara umum, bukan nama berkasnya."""


def _nearly(wanted: str, file: study.File) -> bool:
    """Semua kata yang disebut ada di namanya, kecuali paling banyak satu."""
    asked = set(study.words(wanted))
    shared = asked & set(study.words(file.path.stem))
    return len(shared) >= 2 and len(asked - shared) <= 1


def read_file(ctx: Context, cmd: Command) -> Outcome:
    wanted, alike = cmd.text.strip(), []
    if ctx.last_file and ctx.last_file.is_file() and _THAT.fullmatch(wanted):
        path, others = ctx.last_file, []
    else:
        exact = [f for f in work._files(ctx) if str(f.path) == wanted]
        found = exact or [f for f in work._look(ctx, wanted)[0] if study.named(wanted, f) or f.path.name.lower() == wanted.lower()]
        alike = study.search(wanted, work._files(ctx))[:4] if not found else []
        if len(close := [f for f in alike if _nearly(wanted, f)]) == 1:
            found = close  # membaca tidak mengubah apa pun, dan nama aslinya disebut di laporannya
        if not found:
            near = [f.path.name for f in alike]
            if _ANY_NOTE.fullmatch(wanted) and (mine := sorted((f for f in work._files(ctx) if _NOTE.search(f.path.stem)), key=lambda f: -f.modified)[:8]):
                raise ActionError(f"\"{wanted}\" bukan nama file. Berkas catatan yang ada: {', '.join(f.path.name for f in mine)}. Pilih yang sesuai topiknya, lalu baca atau buka dengan nama itu.")
            raise ActionError(f"Tidak ada file bernama \"{wanted}\" di Documents, Desktop, atau Downloads.{' Yang namanya mirip: ' + ', '.join(near) + '.' if near else ''}")
        found.sort(key=lambda f: f.suffix not in document.READABLE)
        path, others = found[0].path, [f.path.name for f in found[1:4]]
    inside = document.text(path)
    if not inside:
        raise ActionError(f"{path.name} ketemu, tapi tidak ada teks yang bisa kubaca di dalamnya. Mungkin isinya gambar hasil scan, atau jenis berkasnya belum bisa kubaca.")
    ctx.last_file = path
    unsure = "" if ctx.last_file == path and _THAT.fullmatch(wanted) or not alike else f" Tidak ada yang persis bernama \"{wanted}\"; ini yang paling mirip."
    return Outcome(f"{path.name} di {path.parent.name} sudah kubaca.{unsure}", (f"Yang namanya mirip: {', '.join(others)}",) if others else (), proof=path, content=inside)


def check_read(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    return outcome if outcome.proof.is_file() else None


# Menghitung

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow}
_CALLS = {"sqrt": math.sqrt, "abs": abs, "round": round, "min": min, "max": max, "log": lambda n, base=10: math.log(n, base), "log10": math.log10, "log2": math.log2, "ln": math.log}
_MOST = 1e15


def _value(node: ast.AST, x: float | None = None) -> float:
    """Hanya angka dan operasi hitung. Apa pun selain itu ditolak, bukan dijalankan."""
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.Name) and node.id == "x" and x is not None:
        return x
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        return -_value(node.operand, x) if isinstance(node.op, ast.USub) else _value(node.operand, x)
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _value(node.left, x), _value(node.right, x)
        if isinstance(node.op, ast.Pow) and (abs(left) > 1e6 or abs(right) > 64):
            raise ValueError("terlalu besar")
        return _within(_OPS[type(node.op)](left, right))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _CALLS and not node.keywords and len(node.args) <= 20:
        return _within(_CALLS[node.func.id](*(_value(a, x) for a in node.args)))
    raise ValueError("bukan hitungan")


def _solved(said: str) -> float:
    """Satu yang belum diketahui: "72*0.3 + x*0.4 = 80"."""
    left, right = re.sub(r"(?<=\d)\s*x\b", "*x", re.sub(r"\b[a-z]\b", "x", _formula(said.lower()))).split("=")
    tree = ast.parse(f"({left.strip()})-({right.strip()})", mode="eval").body
    at = [_value(tree, float(n)) for n in (0, 1, 2)]
    if math.isclose(at[0], at[1]) or not math.isclose(at[2] - at[1], at[1] - at[0], rel_tol=1e-9, abs_tol=1e-9):
        raise ValueError("bukan persamaan satu langkah")
    return -at[0] / (at[1] - at[0])


def _within(value: float) -> float:
    if isinstance(value, complex) or abs(value) > _MOST:
        raise ValueError("terlalu besar")
    return value


def _spelled(value: float) -> str:
    """82.25 menjadi 82,25 dan 1500000 menjadi 1.500.000."""
    digits = 2 if not value or abs(value) >= 0.1 else min(12, 2 - math.floor(math.log10(abs(value))))  # 0,008 bukan "0,01"
    whole = f"{round(value, digits):,.{digits}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return whole.rstrip("0").rstrip(",") if "," in whole else whole


def _formula(said: str) -> str:
    said = re.sub(r"\b\d{1,3}(?:\.\d{3}){2,}\b|\b\d{1,3}\.\d{3}\b(?=[^.\d]*\b\d{1,3}(?:\.\d{3}){2,})", lambda m: m[0].replace(".", ""), said)
    if re.search(r"\d{7,}", said):  # "1.500.000 + 250.000": titik di angka kedua juga pemisah ribuan
        said = re.sub(r"\b\d{1,3}\.\d{3}\b", lambda m: m[0].replace(".", ""), said)
    said = re.sub(r"(?<=\d),(?=\d{1,2}\b)", ".", said).replace("×", "*").replace("÷", "/").replace("^", "**").replace("−", "-")
    said = re.sub(r"(?<=[\d)])\s*[x:]\s*(?=[\d(])", lambda m: "*" if "x" in m[0] else "/", said)
    return re.sub(r"(\d+(?:\.\d+)?)\s*%(?!\s*[\d(])", r"(\1/100)", said)


def _day(ctx: Context, said: str) -> date | None:
    if m := re.fullmatch(r"\D*(\d{4})-(\d{1,2})-(\d{1,2})\D*", said):
        try:
            return date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            return None
    found = timeparse.parse(said, ctx.now()) if re.search(r"[a-z]{3}", said, re.I) else None
    return found.date() if found else None


_MOMENT = r"(\d{4}-\d{1,2}-\d{1,2})(?:[ T]+(?:jam\s*)?(\d{1,2})[.:](\d{2}))?"
_BETWEEN = re.compile(rf"\W*{_MOMENT}\s*(?:-|–|ke|sampai|hingga|s/?d)\s*{_MOMENT}\W*", re.I)


def _between(said: str) -> str:
    """Selisih dua waktu, dengan urutan mana pun: "2027-01-02 12.00 - 2026-12-31 19.00"."""
    if not (m := _BETWEEN.fullmatch(said)):
        return ""
    first, last = sorted(datetime.strptime(f"{d} {h or 0}.{n or 0}", "%Y-%m-%d %H.%M") for d, h, n in (m.groups()[:3], m.groups()[3:]))
    minutes = round((last - first).total_seconds() / 60)
    def spoken(*parts: tuple[int, str]) -> str:
        return " ".join(f"{n} {name}" for n, name in parts if n) or "0 menit"
    days = spoken((minutes // 1440, "hari"), (minutes // 60 % 24, "jam"), (minutes % 60, "menit"))
    whole = spoken((minutes // 60, "jam"), (minutes % 60, "menit"))
    return days if minutes < 1440 or not (m[2] or m[5]) else f"{whole} ({days})"


def calculate(ctx: Context, cmd: Command) -> Outcome:
    said, now = cmd.text.strip()[:200], ctx.now()
    if re.fullmatch(r"\W*(?:(?:jam|tanggal|hari|waktu)\s*)*(?:sekarang|hari ini|berapa)?\W*", said, re.I) and said:
        return Outcome(f"Sekarang {work._DAYS[now.weekday()]}, {now.day} {work._MONTHS[now.month - 1]} {now.year}, jam {now:%H.%M}.")
    try:
        if gap := _between(said):
            return Outcome(f"{said}: {gap}.")
    except ValueError:
        raise ActionError(f"Tanggal atau jam di \"{said[:60]}\" tidak ada.") from None
    if day := _day(ctx, said):
        left = (day - ctx.now().date()).days
        away = "hari ini" if left == 0 else f"{abs(left)} hari {'lagi' if left > 0 else 'yang lalu'}"
        return Outcome(f"{work._DAYS[day.weekday()]}, {day.day} {work._MONTHS[day.month - 1]} {day.year}: {away}.")
    try:
        if said.count("=") == 1 and re.search(r"\b\d*[a-z]\b", said, re.I):
            return Outcome(f"{said} → x = {_spelled(_solved(said))}")
        value = _value(ast.parse(_formula(said), mode="eval").body)
    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError, TypeError, RecursionError, MemoryError):
        raise ActionError(f"\"{said[:60]}\" tidak bisa kuhitung. Rumusnya hanya boleh berisi angka, tanda hitung, sqrt, log, ln, log2, dan paling banyak satu huruf x untuk yang dicari.") from None
    return Outcome(f"{said} = {_spelled(value)}")


# Mengingat

_NAMED = re.compile(r"[\"'“‘]([^\"'”’]{1,40})[\"'”’]\s*(?:=|artinya\b|berarti\b|adalah\b)", re.I)
"""'si ijo' = WhatsApp: satu sebutan hanya punya satu arti."""


def _secret(text: str) -> bool:
    return bool({"kunci atau token", "kata sandi atau PIN"} & set(red.find(text)))


_MACHINE_DATE = re.compile(r"\b(20\d\d)-(\d\d)-(\d\d)(?:[T ]+(?:jam |pukul )?(?=\d\d[.:]\d\d\b)|\b)")


def _as_day(m: re.Match[str]) -> str:
    """"2027-01-05" menjadi "Selasa 5 Jan 2027", supaya harinya ikut teringat dan enak dibaca di daftar ingatan."""
    try:
        day = datetime(int(m[1]), int(m[2]), int(m[3]))
    except ValueError:
        return m[0]
    return f"{work._DAYS[day.weekday()]} {day.day} {work._MONTHS[day.month - 1]} {day.year}{'' if m[0][-1].isdigit() else ' jam '}"


def spelled(fact: str) -> str:
    return _MACHINE_DATE.sub(_as_day, fact)


def remember(ctx: Context, cmd: Command) -> Outcome:
    said = " ".join(cmd.text.split())
    fact = re.sub(r"\s*\(?#\d+\)?", "", re.sub(r"^(?:ganti|perbarui|ubah)?\W*#\d+(?:\W+(?:dan\W+)?#\d+)*\W+", "", said, flags=re.I)).strip()[:300]
    fact = spelled(fact)
    if not fact:
        raise ActionError("Apa yang mau diingat?")
    if _secret(fact):
        raise ActionError("Itu kelihatannya kata sandi atau kunci, jadi tidak kuingat. Simpan di pengelola kata sandi, ya.")
    named = _NAMED.match(fact)
    old = [f for f in ctx.memory.facts() if f"#{f['id']}" in re.findall(r"#\d+", f"{cmd.where} {said}") or named and (n := _NAMED.match(f["text"])) and n[1].lower() == named[1].lower()]
    for row in old:
        ctx.memory.delete_fact(row["id"])
    ctx.memory.add_fact(fact, ctx.now(), cmd.when)
    ctx.memory.settled_message(ctx.now())
    return Outcome("Kuingat.", (fact,), (("Jangan diingat", Command("lupakan", text=fact, source="klik")),), proof=fact)


def check_remembered(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    return outcome if any(f["text"] == red.scrub(outcome.proof) for f in ctx.memory.facts()) else None


def _about(text: str) -> set[str]:
    return {w for w, _, _ in tokens(text) if len(w) > 2 and w not in PENGISI | SAMBUNG and w != "user"}


def forget(ctx: Context, cmd: Command) -> Outcome:
    asked, facts, numbers = _about(cmd.text), ctx.memory.facts(), {int(n) for n in re.findall(r"#(\d+)", cmd.text)}
    spoken = ctx.memory.spoken({int(n) for n in re.findall(r"\bu(\d+)\b", cmd.text)})
    if numbers or spoken:
        gone = [f for f in facts if f["id"] in numbers]
    else:
        best = max(facts, key=lambda f: len(asked & _about(f["text"])), default=None)
        gone = [best] if best and asked & _about(best["text"]) else []
    routine = next((r for r in ctx.memory.routines() if (name := _about(r["label"])) and name <= asked), None) if not gone else None
    if routine:
        ctx.memory.delete_routine(routine["id"])
        return Outcome(f"Oke, \"{routine['label']}\" kulupakan.", proof=())
    ctx.memory.hide_messages(set().union(*(_personal(ctx, r["text"]) for r in spoken)), {r["id"] for r in spoken})
    if not gone and not spoken and not ctx.memory.hide_messages(_personal(ctx, cmd.text)):
        raise ActionError("Aku memang tidak punya ingatan soal itu." if numbers else f"Aku tidak punya ingatan soal \"{cmd.text[:60]}\".")
    for fact in gone:
        ctx.memory.delete_fact(fact["id"])
        ctx.memory.hide_messages(_personal(ctx, fact["text"]))
    return Outcome("Oke, ini kulupakan." if gone else "Oke, itu kulupakan.", tuple(f["text"] for f in gone), tuple(("Ingat lagi", Command("ingat", text=f["text"], source="klik")) for f in gone[:1]), proof=tuple(f["id"] for f in gone))


def _personal(ctx: Context, text: str) -> set[str]:
    """Nama orang atau tempat di satu ingatan, supaya ucapan lama yang menyebutnya ikut tidak diperlihatkan ke otak. Nama app dan mata kuliah bukan rahasia."""
    common = {w for kind in ("app", "game", "situs", "matkul", "proyek") for e in ctx.catalog.of(kind) for n in (e.id, e.label, *e.aliases) for w in re.findall(r"\w+", n.lower())}
    return {w.lower() for w in re.findall(r"(?<!^)(?<![.!?]\s)\b[A-Z][a-z]{2,}\b", text)} - common


def check_forgotten(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    return outcome if not {f["id"] for f in ctx.memory.facts()} & set(outcome.proof) else None


register("baca_file", read_file, check_read)
register("hitung", calculate, work.always)
register("ingat", remember, check_remembered)
register("lupakan", forget, check_forgotten)
