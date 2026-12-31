"""Memeriksa hitungan yang ditulis otak: "256 - 192 = 32" ketahuan salah tanpa bertanya kepadanya lagi."""

from __future__ import annotations

import math
import re

_NUMBER = r"\d++(?:[.,]\d++)*+"
_SUM = re.compile(rf"(?:(?<=Rp)|(?<![\w.,)]))({_NUMBER}(?:\s*[-−–+*/x×÷^]\s*{_NUMBER})+)\s*=\s*(-?{_NUMBER})(?=[^\d%])(?!\s*(?:[-−–+*/x×÷^(]\s*\d|%|sisa))")
"""Harus diikuti sesuatu, supaya angka yang masih separuh tertulis tidak dinilai."""
_UNIT = r"(?:juta|ribu|rb|jt|miliar|milyar|triliun|k|jam|menit|detik|hari|minggu|bulan|tahun|[KMGT]i?B|[kcm]?m|kg|lusin)"
_AFTER = re.compile(rf"\s*(?:\\+(?:text|mathrm)\w*\{{\s*)?(?:(?P<unit>{_UNIT})\b(?=.)|\w+\W|[^\w\s\\]|\\+[a-z]+\W|\s*\n)", re.S)
"""Kata sesudah hasilnya, bila sudah selesai ditulis. "= 1" bisa jadi "1 juta", dan "75" menit sama dengan "1 jam 15 menit"."""
_TOKEN = re.compile(rf"{_NUMBER}|[-−–+*/x×÷^]")
_CLOCK = re.compile(r"[0-2]?\d\.[0-5]\d")


def _value(number: str, comma: bool) -> float | None:
    """`comma`: koma sebagai tanda desimal, titik sebagai pemisah ribuan."""
    point, group = (",", ".") if comma else (".", ",")
    whole, _, rest = number.partition(point)
    if point in rest or group in rest or group in whole and not re.fullmatch(rf"\d{{1,3}}(?:{re.escape(group)}\d{{3}})+", whole):
        return None
    return float(whole.replace(group, "") + ("." + rest if rest else ""))


def _worked(expression: str, comma: bool) -> float | None:
    values: list[float] = []
    signs: list[str] = []
    for token in _TOKEN.findall(expression):
        if token[0].isdigit():
            if (value := _value(token, comma)) is None:
                return None
            values.append(value)
        else:
            signs.append({"−": "-", "–": "-", "x": "*", "×": "*", "÷": "/"}.get(token, token))
    try:
        for level in ("^", "*/", "+-"):
            order = range(len(signs) - 1, -1, -1) if level == "^" else range(len(signs))
            left = 0
            for n in order:
                i = n - left if level != "^" else n
                if signs[i] not in level:
                    continue
                a, b, sign = values[i], values[i + 1], signs.pop(i)
                values[i:i + 2] = [a ** b if sign == "^" and abs(b) <= 64 and abs(a) <= 1e4 else a * b if sign == "*" else a / b if sign == "/" else a + b if sign == "+" else a - b if sign == "-" else math.nan]
                left += level != "^"
    except (ZeroDivisionError, OverflowError):
        return None
    return values[0] if len(values) == 1 and math.isfinite(values[0]) else None


def _fits(value: float, written: str, comma: bool) -> bool:
    if (shown := _value(written.lstrip("-"), comma)) is None:
        return False
    shown = -shown if written.startswith("-") else shown
    digits = len(re.split(r"[.,]", written)[-1]) if re.search(r"[.,]", written) else 0
    gap = min(abs(value - shown), abs(-value - shown))  # "jam 8 - 10 = 2 jam"
    return gap <= max(1.01 * 10 ** -digits if value != int(value) else 1e-9, abs(value) * 1e-9)


def wrong(said: str, quoted: str = "") -> str:
    """Hitungan pertama yang salah beserta hasil yang benar. `quoted`: pesan user, yang hitungannya boleh dikutip apa adanya. Kosong bila semuanya cocok, atau bila angkanya tidak pasti terbaca."""
    for m in _SUM.finditer(said):
        before, numbers = said[:m.start()].rstrip(), re.findall(_NUMBER, m[0])
        if before[-1:] in tuple("-−–+*/x×÷^(") or all(set(n) <= {"0", "1"} for n in numbers) or all(_CLOCK.fullmatch(n) for n in re.findall(_NUMBER, m[1])):
            continue  # potongan rumus yang lebih panjang, bilangan biner, atau selisih jam
        if "".join(m[0].split()) in "".join(quoted.split()):
            continue
        if not (after := _AFTER.match(said, m.end())) or after["unit"]:
            continue
        results = [(value, comma) for comma in (True, False) if (value := _worked(m[1], comma)) is not None]
        if results and not any(_fits(value, m[2], comma) for value, comma in results):
            return f"{m[1]} = {f'{results[0][0]:.6g}'.replace('.', ',')}, bukan {m[2]}"
    return ""
