"""Yang dipakai otak untuk tahu, bukan untuk mengubah laptop: membaca isi berkas, menghitung, dan mengingat fakta tentang user."""

from __future__ import annotations

import ast
import math
import operator
import re
from datetime import date

from levian.contracts import Command
from levian.privacy import red
from levian.router import timeparse
from levian.router.resolve import PENGISI, SAMBUNG, tokens
from levian.sources import document, study

from . import work
from .base import ActionError, Context, Outcome, register

_THAT = re.compile(r"(?:(?:file|berkas|dokumen|isi)(?:nya)?\s*)?(?:yang\s+)?(?:itu|ini|tadi|barusan|tersebut)?", re.I)


def read_file(ctx: Context, cmd: Command) -> Outcome:
    wanted = cmd.text.strip()
    if ctx.last_file and ctx.last_file.is_file() and _THAT.fullmatch(wanted):
        path, others = ctx.last_file, []
    else:
        exact = [f for f in work._files(ctx) if str(f.path) == wanted]
        found = exact or [f for f in work._look(ctx, wanted)[0] if study.named(wanted, f) or f.path.name.lower() == wanted.lower()]
        if not found:
            near = [f.path.name for f in study.search(wanted, work._files(ctx))[:4]]
            raise ActionError(f"Tidak ada file bernama \"{wanted}\" di Documents, Desktop, atau Downloads.{' Yang namanya mirip: ' + ', '.join(near) + '.' if near else ''}")
        found.sort(key=lambda f: f.suffix not in document.READABLE)
        path, others = found[0].path, [f.path.name for f in found[1:4]]
    inside = document.text(path)
    if not inside:
        raise ActionError(f"{path.name} ketemu, tapi tidak ada teks yang bisa kubaca di dalamnya. Mungkin isinya gambar hasil scan, atau jenis berkasnya belum bisa kubaca.")
    ctx.last_file = path
    return Outcome(f"{path.name} di {path.parent.name} sudah kubaca.", (f"Yang namanya mirip: {', '.join(others)}",) if others else (), proof=path, content=inside)


def check_read(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    return outcome if outcome.proof.is_file() else None


# Menghitung

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow}
_CALLS = {"sqrt": math.sqrt, "abs": abs, "round": round, "min": min, "max": max}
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
    whole = f"{round(value, 2):,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return whole.removesuffix(",00") if whole.endswith(",00") else whole.rstrip("0")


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


def calculate(ctx: Context, cmd: Command) -> Outcome:
    said, now = cmd.text.strip()[:200], ctx.now()
    if re.fullmatch(r"\W*(?:(?:jam|tanggal|hari|waktu)\s*)*(?:sekarang|hari ini|berapa)?\W*", said, re.I) and said:
        return Outcome(f"Sekarang {work._DAYS[now.weekday()]}, {now.day} {work._MONTHS[now.month - 1]} {now.year}, jam {now:%H.%M}.")
    if day := _day(ctx, said):
        left = (day - ctx.now().date()).days
        away = "hari ini" if left == 0 else f"{abs(left)} hari {'lagi' if left > 0 else 'yang lalu'}"
        return Outcome(f"{work._DAYS[day.weekday()]}, {day.day} {work._MONTHS[day.month - 1]} {day.year}: {away}.")
    try:
        if said.count("=") == 1 and re.search(r"\b\d*[a-z]\b", said, re.I):
            return Outcome(f"{said} → x = {_spelled(_solved(said))}")
        value = _value(ast.parse(_formula(said), mode="eval").body)
    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError, TypeError, RecursionError, MemoryError):
        raise ActionError(f"\"{said[:60]}\" tidak bisa kuhitung. Rumusnya hanya boleh berisi angka, tanda hitung, dan paling banyak satu huruf x untuk yang dicari.") from None
    return Outcome(f"{said} = {_spelled(value)}")


# Mengingat

def _secret(text: str) -> bool:
    return bool({"kunci atau token", "kata sandi atau PIN"} & set(red.find(text)))


def remember(ctx: Context, cmd: Command) -> Outcome:
    fact = " ".join(cmd.text.split())[:300]
    if not fact:
        raise ActionError("Apa yang mau diingat?")
    if _secret(fact):
        raise ActionError("Itu kelihatannya kata sandi atau kunci, jadi tidak kuingat. Simpan di pengelola kata sandi, ya.")
    ctx.memory.add_fact(fact, ctx.now())
    return Outcome("Kuingat.", (fact,), (("Jangan diingat", Command("lupakan", text=fact, source="klik")),), proof=fact)


def check_remembered(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    return outcome if any(f["text"] == red.scrub(outcome.proof) for f in ctx.memory.facts()) else None


def _about(text: str) -> set[str]:
    return {w for w, _, _ in tokens(text) if len(w) > 2 and w not in PENGISI | SAMBUNG and w != "user"}


def forget(ctx: Context, cmd: Command) -> Outcome:
    asked, facts = _about(cmd.text), ctx.memory.facts()
    best = max(facts, key=lambda f: len(asked & _about(f["text"])), default=None)
    if best is None or not asked & _about(best["text"]):
        raise ActionError(f"Aku tidak punya ingatan soal \"{cmd.text[:60]}\".")
    ctx.memory.delete_fact(best["id"])
    return Outcome("Oke, ini kulupakan.", (best["text"],), (("Ingat lagi", Command("ingat", text=best["text"], source="klik")),), proof=best["id"])


def check_forgotten(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    return outcome if all(f["id"] != outcome.proof for f in ctx.memory.facts()) else None


register("baca_file", read_file, check_read)
register("hitung", calculate, work.always)
register("ingat", remember, check_remembered)
register("lupakan", forget, check_forgotten)
