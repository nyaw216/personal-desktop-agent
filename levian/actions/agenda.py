"""Jadwal: menyusun, menyimpan, dan menunjukkan kapan mengerjakan apa. Hitungannya ada di `planner`; di sini bahannya dikumpulkan dan hasilnya dijelaskan."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from typing import Any

from levian import planner
from levian.actions.base import ActionError, Context, Outcome, Preview, names, register
from levian.actions.work import _DAYS, _MONTHS, always, when
from levian.contracts import Command
from levian.planner import Block, Rules, Task
from levian.router import timeparse

_HOURS = re.compile(rf"(?<!jam )(?<!pukul )\b(\d{{1,2}}|{'|'.join(timeparse._ANGKA)})(?:[.,](5))?\s*jam(?:an)?\b(?!\s*(?:lagi|\d|sehari|per|se\s?hari|tiap|setiap))", re.I)
_MINUTES = re.compile(r"\b(\d{1,3})\s*(?:menit|mnt)\b(?!\s*lagi)", re.I)
_SHARE = ((re.compile(r"\b(?:tinggal (?:dikit|sedikit|finishing|revisi|rapi\w*)|hampir (?:selesai|kelar|beres|jadi)|dikit lagi|sedikit lagi|udah (?:mau )?(?:kelar|beres))\b", re.I), 0.25),
          (re.compile(r"\b(?:setengah|separ[uo]h?|50 ?%)(?: jalan| jadi| selesai| kelar)?\b(?!\s*\d)", re.I), 0.5),
          (re.compile(r"\b(?:gampang|ringan|enteng|cepet|cepat|bentar|simpel|santai aja)\b", re.I), 0.5),
          (re.compile(r"\b(?:berat|susah|ribet|sulit|banyak banget|lama banget|pusing|numpuk)\b", re.I), 1.5))
_FIRST = re.compile(r"\b(?:dahulukan|duluan|duluin|dulukan|prioritas(?:in|kan)?|utamakan|utamain|paling penting|dulu)\b", re.I)
_CLAUSE = re.compile(r"\s*(?:[,;\n]|\.(?=\s|$)|\b(?:tapi|tp|terus|trus|sama|dan|sedangkan|kalau|kalo)\b)\s*", re.I)
_NUMBER = re.compile(rf"\d|\b(?:{'|'.join(timeparse._ANGKA)}|setengah|sejam|semenit)\b", re.I)
_DEFAULT_LASTS = 60


def _spent(ctx: Context) -> dict[int, int]:
    """Sesi terjadwal yang sudah lewat dianggap dikerjakan, kecuali user bilang belum."""
    now, done = ctx.now(), {}
    for b in ctx.memory.blocks():
        if (end := datetime.fromisoformat(b["end"])) <= now:
            done[b["task"]] = done.get(b["task"], 0) + int((end - datetime.fromisoformat(b["start"])).total_seconds() // 60)
    return done


def _mentioned(ctx: Context, clause: str, rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Tugas yang dimaksud satu potongan kalimat: kata yang hanya dimiliki satu tugas sudah cukup."""
    said = {w.removesuffix("nya") for w in re.findall(r"\w+", clause.lower())}
    scores = []
    for row in rows:
        entry = next((e for e in ctx.catalog.matkul if e.id == row["course"]), None)
        own = set(re.findall(r"\w{2,}", row["title"].lower())) - {"dan", "di", "ke", "yang", "tugas"}
        if entry:
            own |= {a.lower() for a in entry.aliases if " " not in a}
        scores.append((len(own & said), row))
    best = max((s for s, _ in scores), default=0)
    found = [r for s, r in scores if s == best and s]
    return found[0] if len(found) == 1 else None


def corrections(ctx: Context, text: str, rows: list[dict[str, Any]]) -> tuple[dict[int, int], dict[int, float], list[int]]:
    """(menit yang disebut user, pengali, yang didahulukan) per tugas."""
    minutes, share, first = {}, {}, []
    last = None
    for clause in filter(None, _CLAUSE.split(text)):
        row = _mentioned(ctx, clause, rows) or (last if re.search(r"\b(?:itu|nya|yang tadi)\b|nya\b", clause, re.I) else None)
        if not row:
            continue
        last = row
        if m := _HOURS.search(clause):
            number = timeparse._ANGKA.get(m[1].lower()) or int(m[1])
            minutes[row["id"]] = int(number * 60) + (30 if m[2] else 0)
        elif m := _MINUTES.search(clause):
            minutes[row["id"]] = int(m[1])
        elif part := next((p for pattern, p in _SHARE if pattern.search(clause)), None):
            share[row["id"]] = part
        if _FIRST.search(clause):
            first.append(row["id"])
    return minutes, share, first


@dataclass(frozen=True)
class Wish:
    """Yang diminta satu pesan soal jadwal."""
    rules: Rules
    minutes: dict[int, int]
    share: dict[int, float]
    first: list[int]

    def __bool__(self) -> bool:
        return bool(self.rules or self.minutes or self.share or self.first)


def _open_tasks(ctx: Context) -> list[dict[str, Any]]:
    return [t for t in ctx.memory.tasks() if datetime.fromisoformat(t["due"]) > ctx.now()]


def _evening(part: dict[str, Any], text: str) -> dict[str, Any]:
    """"Jam 8 sampai 10 malam" berarti 20.00, walaupun otaknya menulis 08.00."""
    start, end = part["dari_jam"], part["sampai_jam"]
    if start and end and int(start[:2]) < int(end[:2]) - 12 and "pagi" not in text.lower() and re.search(rf"\b0?{int(start[:2])}\b.*\b{int(end[:2]) - 12}\b", text):
        return {**part, "dari_jam": f"{int(start[:2]) + 12:02d}{start[2:]}"}
    return part


def understand(ctx: Context, text: str) -> Wish:
    """Otak lokal memilah kalimatnya, aturan pasti menghitung tanggalnya. Tanpa otak, atau bila otaknya tidak menangkap apa pun, aturan membaca langsung kalimatnya."""
    now, rows = ctx.now(), _open_tasks(ctx)
    titles = {r["id"]: r["title"] for r in rows}
    minutes, share, first = corrections(ctx, text, rows)
    plain = planner.read(text, now)
    per_task = bool(minutes) and not re.search(r"\bhari(?:an)?\b|\bsehari", text, re.I)  # "tubes sisop paling 5 jam": lamanya tugas itu, bukan batas sehari
    if per_task:
        plain.cap = 0
    ahead = [f"{_day(start.date(), now)} {start:%H.%M} {titles[b['task']]}" for b in ctx.memory.blocks() if (start := datetime.fromisoformat(b["start"])) > now and b["task"] in titles][:6]
    raw = ctx.wish(text, list(titles.values()), now, ahead) if text.strip() else None
    if raw is None:
        return Wish(plain, minutes, share, first)
    try:
        rules = planner.build([_evening(p, text) for p in raw["syarat"]], raw["maks_jam_sehari"], now) or plain
        rules.cap = plain.cap or (0 if per_task else rules.cap)
        counted = bool(_NUMBER.search(text)) and not rules.cap  # lama pengerjaan harus benar-benar disebut
        for item in raw["tugas"]:
            if not 0 < item["nomor"] <= len(rows) or (row := rows[item["nomor"] - 1]["id"]) in minutes or row in share:
                continue
            if counted and 0 < item["jam"] <= 60:
                minutes[row] = max(planner.LEAST, int(item["jam"] * 60))
            elif 0 < item["sisa_persen"] < 100:
                share[row] = item["sisa_persen"] / 100
            if item["dahulukan"] and row not in first:
                first.append(row)
        return Wish(rules, minutes, share, first)
    except (KeyError, TypeError, ValueError, StopIteration):
        return Wish(plain, minutes, share, first)


def _tasks(ctx: Context, wishes: Iterable[Wish]) -> tuple[list[Task], dict[int, str], list[int], dict[int, int]]:
    """(tugas dan agenda, alasan berat tiap tugas, yang didahulukan, menit yang disebut user)."""
    rows = _open_tasks(ctx)
    learned, spent = ctx.settings["effort"], _spent(ctx)
    told: dict[int, int] = {}
    share: dict[int, float] = {}
    first: list[int] = []
    for wish in wishes:
        told, share, first = {**told, **wish.minutes}, {**share, **wish.share}, [*first, *wish.first]
    guessed = ctx.judge([r["title"] for r in rows if not planner.is_event(r["title"], r["lasts"]) and r["id"] not in told and not r["minutes"] and not any(re.search(rf"\b{re.escape(k)}\b", r["title"], re.I) for k in learned)])
    tasks, why = [], {}
    for row in rows:
        event, title = planner.is_event(row["title"], row["lasts"]), row["title"]
        usual = planner.effort(title, event, learned)
        need, reason = usual, ""
        if event and not usual:
            pass  # acara terjadi pada jamnya, jadi tidak pernah dibagi, berapa pun lama yang disebut
        elif row["id"] in told:
            need, reason = told[row["id"]], "sesuai katamu"
        elif row["minutes"]:
            need, reason = max(planner.LEAST, row["minutes"] - spent.get(row["id"], 0)), "sesuai katamu"
        elif title in guessed:
            hours, note = guessed[title]
            low, high = (usual * 0.75, usual * 1.6) if planner.kind(title) else (planner.LEAST, 600)  # tebakan otak hanya menggeser, tidak menentukan sendiri
            need, reason = int(min(high, max(low, hours * 60))), note
        if row["id"] in share and need:
            need = int(need * share[row["id"]])
        if row["id"] not in told and not row["minutes"] and need:
            need = max(planner.LEAST, need - spent.get(row["id"], 0))
        need = -(-need // planner.STEP) * planner.STEP
        tasks.append(Task(row["id"], title, datetime.fromisoformat(row["due"]), need, (row["lasts"] or _DEFAULT_LASTS) if event else 0))
        why[row["id"]] = reason if reason == "sesuai katamu" or reason not in why.values() else ""  # alasan yang sama untuk dua tugas berarti tidak menjelaskan apa pun
    return tasks, why, first, told


def _rules(ctx: Context, wishes: Iterable[Wish], fresh: bool = False) -> Rules:
    """Syarat yang tersimpan, lalu syarat baru. Yang lebih baru menang."""
    rules = Rules(hours=() if fresh else tuple(tuple(h) for h in ctx.settings["study_hours"]))  # type: ignore[arg-type]
    for row in () if fresh else ctx.memory.conditions():
        rules = rules.merged(planner.load(row["rules"]))
    for wish in wishes:
        rules = rules.merged(wish.rules)
    return rules


# Menjelaskan

def length(minutes: int) -> str:
    hours, rest = divmod(minutes, 60)
    return " ".join(p for p in (f"{hours} jam" if hours else "", f"{rest} menit" if rest or not hours else "") if p)


def _day(day: date, now: datetime) -> str:
    near = {0: "Hari ini", 1: "Besok"}.get((day - now.date()).days)
    name = f"{_DAYS[day.weekday()]}, {day.day} {_MONTHS[day.month - 1]}"
    return f"{near} ({name})" if near else name


def _clock(start: datetime, end: datetime) -> str:
    return f"{start:%H.%M}–{end:%H.%M}"


def _told_back(rules: Rules, now: datetime) -> list[str]:
    """Syarat yang ditangkap, diucapkan kembali supaya salah tangkap langsung ketahuan."""
    parts, whole = [], []
    for start, end in sorted(set(rules.off)):
        if end <= now:
            continue
        day = {0: "hari ini", 1: "besok"}.get((start.date() - now.date()).days, _DAYS[start.weekday()])
        if end - start >= timedelta(hours=24):
            whole.append(day)
        elif start.hour in (18, 19) and end.hour == 0:
            whole.append("malam ini" if day == "hari ini" else f"{day} malam")
        else:
            whole.append(f"{day} {_clock(start, end)}")
    if whole:
        parts.append(f"{names(whole)} kukosongkan")
    if free := [_DAYS[d] for d in sorted({d for d, a, b in rules.weekly if (a, b) == (0, 24 * 60)})]:
        parts.append(f"tiap {names(free)} libur")
    for d, a, b in sorted(set(rules.weekly)):
        if (a, b) != (0, 24 * 60) and (d, 0, 24 * 60) not in rules.weekly:
            parts.append(f"tiap {_DAYS[d]} {a // 60:02d}.{a % 60:02d}–{b // 60 % 24:02d}.{b % 60:02d} kukosongkan")
    for start, end in sorted(set(rules.only)):
        if end > now and (end - start) != timedelta(hours=4):
            parts.append(f"{ {0: 'hari ini', 1: 'besok'}.get((start.date() - now.date()).days, _DAYS[start.weekday()])} hanya {_clock(start, end)}")
    if rules.hours:
        parts.append(f"tiap hari kamu bisa {names([f'{a // 60:02d}.{a % 60:02d}–{b // 60:02d}.{b % 60:02d}' for a, b in rules.hours])}")
    if rules.cap:
        parts.append(f"paling lama {length(rules.cap)} sehari")
    return parts


def rows_of(ctx: Context, blocks: Iterable[Block], tasks: dict[int, Task], days: set[date] | None = None, until: date | None = None, reminders: Iterable[dict[str, Any]] = ()) -> tuple[dict[str, Any], ...]:
    """Jadwal per hari untuk ditampilkan. Sesi yang hanya dipisah jeda pendek digabung."""
    now, by_day = ctx.now(), {}
    merged: list[Block] = []
    for b in sorted(blocks, key=lambda b: b.start):
        if merged and merged[-1].task == b.task and b.start - merged[-1].end <= timedelta(minutes=planner.BREAK):
            merged[-1] = Block(merged[-1].start, b.end, b.task, merged[-1].odd or b.odd)
        else:
            merged.append(b)
    total = {t: sum(m.task == t for m in merged) for t in tasks}
    seen: dict[int, int] = {}
    for b in merged:
        if b.task not in tasks:
            continue
        seen[b.task] = seen.get(b.task, 0) + 1
        part = f"sesi {seen[b.task]} dari {total[b.task]}" if total[b.task] > 1 else ""
        by_day.setdefault(b.start.date(), []).append((b.start, {"time": _clock(b.start, b.end), "title": tasks[b.task].title, "note": ", ".join(p for p in (part, "di luar jam biasa" if b.odd else "") if p), "kind": "tugas"}))
    last = until or max(by_day, default=now.date()) + timedelta(days=1)
    for t in tasks.values():
        if t.lasts and t.due + timedelta(minutes=t.lasts) > now and t.due.date() <= last:
            by_day.setdefault(t.due.date(), []).append((t.due, {"time": f"{t.due:%H.%M}", "title": t.title, "note": "agenda", "kind": "agenda"}))
    for card in reminders:
        if (at := datetime.fromisoformat(card["at"])).date() <= last:
            by_day.setdefault(at.date(), []).append((at, {"time": f"{at:%H.%M}", "title": card["title"], "note": "pengingat", "kind": "agenda"}))
    return tuple({"day": _day(d, now), "items": [item for _, item in sorted(items, key=lambda i: i[0])]} for d, items in sorted(by_day.items()) if days is None or d in days)


def _said(cmd: Command) -> list[str]:
    try:
        return list(json.loads(cmd.text)["said"])
    except (ValueError, KeyError, TypeError):
        return [cmd.text] if cmd.text else []


def _fresh(cmd: Command) -> bool:
    """User minta mulai dari nol: syarat yang tersimpan tidak dipakai lagi."""
    return cmd.text.startswith("{") and bool(json.loads(cmd.text).get("fresh"))


def said_after(cmd: Command, text: str, fresh: bool = False) -> str:
    """Usul yang sama dengan satu syarat tambahan."""
    return json.dumps({"said": [*_said(cmd), text], "fresh": fresh or _fresh(cmd)}, ensure_ascii=False)


# Aksi

def preview(ctx: Context, cmd: Command) -> Preview:
    now, said = ctx.now(), _said(cmd)
    wishes = [understand(ctx, line) for line in said]
    tasks, why, first, told = _tasks(ctx, wishes)
    by_id = {t.id: t for t in tasks}
    if not any(t.minutes for t in tasks):
        raise ActionError("Daftar tugasmu masih kosong, jadi belum ada yang bisa kujadwalkan. Sebut dulu tugas dan tenggatnya, misalnya \"laporan dikumpul Jumat jam 23.59\"." if not tasks else
                          f"Yang tercatat hanya acara yang jamnya sudah pasti: {names([f'{t.title} ({when(t.due, now)})' for t in tasks[:3]])}. Kalau jamnya salah, sebut jam yang benar. Kalau ada tugas lain, sebut nama dan tenggatnya.")
    rules = _rules(ctx, wishes, _fresh(cmd))
    result = planner.schedule(tasks, rules, now, first)
    work = sorted((t for t in tasks if t.minutes), key=lambda t: t.due)
    opening = f"Ini usulku untuk {names([t.title for t in work]) if len(work) < 3 else f'{len(work)} tugas'}."
    back = _told_back(rules, now)
    if wishes:  # yang barusan dikoreksi disebut lagi, supaya terlihat dituruti
        last = wishes[-1]
        back += [f"{by_id[i].title} kudahulukan" for i in last.first if i in by_id]
        back += [f"{by_id[i].title} kuhitung {length(by_id[i].minutes)}" for i in (*last.minutes, *last.share) if i in by_id]
    if back:
        said_back = "; ".join(back)
        opening += f" {said_back[:1].upper()}{said_back[1:]}."
    parts = [opening]
    if len(work) > 1:
        heavy = max(work, key=lambda t: t.minutes)
        parts.append(f"Paling mendesak {work[0].title} ({when(work[0].due, now)})" + (f", paling berat {heavy.title}." if heavy.minutes > work[0].minutes else "."))
    for task, missing in sorted(result.short.items(), key=lambda s: by_id[s[0]].due):
        parts.append(f"{by_id[task].title} masih kurang {length(missing)} sebelum tenggatnya. Pilihannya: {'pakai sebagian waktu yang kamu kosongkan' if rules else 'minta tenggatnya mundur'}, atau kerjakan bagian intinya saja.")
    if not rules.hours and not rules.only:
        parts.append("Jam belajarmu belum kutahu, jadi kupakai 19.00–22.00 di hari biasa dan 09.00–21.00 di akhir pekan. Kalau beda, bilang saja.")
    if any(b.odd for b in result.blocks):
        parts.append("Yang di luar jam biasa kutandai; itu terpaksa supaya kekejar.")
    reasons = (*(f"{t.title}: ±{length(t.minutes)}{', ' + why[t.id] if why.get(t.id) else ''}. Tenggat {when(t.due, now)}." for t in work),
               f"Sesi panjang kuberi jeda {planner.BREAK} menit. Kalau perkiraannya meleset, bilang saja, misalnya \"{work[0].title} cuma butuh 2 jam\".")
    ready = {"why": {t.id: line for t, line in zip(work, reasons)}, "said": said, "fresh": _fresh(cmd), "blocks": [[b.start.isoformat(), b.end.isoformat(), b.task, b.odd] for b in result.blocks], "told": told, "rules": [planner.dump(w.rules) for w in wishes if w.rules]}
    return Preview("Pakai jadwal ini", reasons, "\n".join(parts), Command("susun_jadwal", text=json.dumps(ready, ensure_ascii=False), source=cmd.source), plan=rows_of(ctx, result.blocks, by_id))


def why_there(ctx: Context, draft: Command | None, text: str) -> str:
    """Alasan letak satu tugas, dibaca dari jadwalnya sendiri: apa yang mengisi hari sebelumnya dan kapan tenggatnya. Kosong bila tidak jelas tugas mana."""
    now, rows = ctx.now(), {t["id"]: t for t in ctx.memory.tasks()}
    ready = json.loads(draft.text) if draft else {}
    raw = ready["blocks"] if draft else [(b["start"], b["end"], b["task"], b["odd"]) for b in ctx.memory.blocks() if b["end"] > now.isoformat()]
    held: dict[int, dict[date, int]] = {}
    for a, b, task, _ in raw:
        start, end = datetime.fromisoformat(a), datetime.fromisoformat(b)
        if task in rows:
            by_day = held.setdefault(task, {})
            by_day[start.date()] = by_day.get(start.date(), 0) + int((end - start).total_seconds() // 60)
    asked = set(timeparse.days(text, now))
    there = [i for i in held if asked & set(held[i])] if asked else list(held)
    row = _mentioned(ctx, text, [rows[i] for i in there]) or _mentioned(ctx, text, [rows[i] for i in held])
    if not row and not (asked and len(there) == 1):
        return ""
    mine = row["id"] if row else there[0]
    title, due, days = rows[mine]["title"], datetime.fromisoformat(rows[mine]["due"]), sorted(held[mine])
    call = lambda d: {0: "hari ini", 1: "besok"}.get((d - now.date()).days, _DAYS[d.weekday()])  # noqa: E731
    spread = f"jadi kubagi ke {names([call(d) for d in days])}" if len(days) > 1 else f"jadi cukup {call(days[0])}"
    parts = [f"{title} tenggatnya {when(due, now)} dan kuhitung ±{length(sum(held[mine].values()))}, {spread}."]
    if asked and not asked & set(days):
        return f"{title} tidak kutaruh {names([call(d) for d in sorted(asked)])}. {parts[0]}"
    rules = _rules(ctx, (), bool(ready.get("fresh")))
    for saved in ready.get("rules", ()):
        rules = rules.merged(planner.load(saved))
    empty, full, loose = [], {}, []
    for n in range((min(asked & set(days) or days) - now.date()).days):
        day = now.date() + timedelta(days=n)
        if day in days:
            continue
        others = [i for i in held if day in held[i]]
        start = datetime.combine(day, datetime.min.time())
        if any(a < start + timedelta(days=1) and start < b and b - a >= timedelta(hours=3) for a, b in rules.off) or any(d == day.weekday() and b - a >= 180 for d, a, b in rules.weekly):
            empty.append("malam ini" if not n and all(a.hour >= 17 for a, b in rules.off if a.date() == day) else call(day))
        elif others:
            full.setdefault(tuple(others), []).append(call(day))
        else:
            loose.append(call(day))
    why = [f"{names(empty)} kamu minta kosong"] if empty else []
    for others, when_full in full.items():
        sooner = all(rows[i]["due"] < rows[mine]["due"] for i in others)
        why.append(f"{names(when_full)} terisi {names([rows[i]['title'] for i in others])}{' yang tenggatnya lebih dekat' if sooner else ''}")
    if why:
        parts.append(f"Tidak lebih awal karena {names(why)}.")
    if loose:
        parts.append(f"{names(loose)[:1].upper()}{names(loose)[1:]} sebenarnya masih longgar, jadi bisa dimajukan kalau kamu mau.")
    if rules.cap:
        parts.append(f"Sehari paling lama {length(rules.cap)}, sesuai permintaanmu.")
    return " ".join(parts)


def save(ctx: Context, cmd: Command) -> Outcome:
    """Menyimpan persis yang ditampilkan, beserta syarat dan koreksi beratnya."""
    ready = json.loads(cmd.text)
    blocks = [Block(datetime.fromisoformat(a), datetime.fromisoformat(b), t, odd) for a, b, t, odd in ready["blocks"]]
    titles = {t["id"]: t["title"] for t in ctx.memory.tasks()}
    blocks = [b for b in blocks if b.task in titles]
    now, learned = ctx.now(), dict(ctx.settings["effort"])
    for task, minutes in ready["told"].items():
        ctx.memory.set_effort(int(task), minutes)
        if kind := planner.kind(titles.get(int(task), "")):
            learned[kind] = minutes
    fresh = [planner.load(r) for r in ready["rules"]]
    hours = next((r.hours for r in reversed(fresh) if r.hours), None)
    ctx.settings.update(effort=learned, **({"study_hours": [list(h) for h in hours]} if hours else {}))
    if ready.get("fresh"):
        ctx.memory.clear_conditions()
        ctx.settings.update(study_hours=[list(h) for h in hours or ()])
    ctx.memory.add_conditions(now, [planner.dump(kept) for r in fresh if (kept := replace(r, hours=()))])
    ctx.memory.save_blocks(now, [(b.start, b.end, b.task, b.odd, titles[b.task]) for b in blocks])
    first = min((b.start for b in blocks), default=None)
    return Outcome(f"Jadwalnya kusimpan. Kuingatkan tiap sesi mulai, yang pertama {when(first, now)}." if first else "Tidak ada sesi yang bisa disimpan.", proof=[(b.start, b.task) for b in blocks])


def check(ctx: Context, cmd: Command, outcome: Outcome) -> Outcome | None:
    saved = {(datetime.fromisoformat(b["start"]), b["task"]) for b in ctx.memory.blocks()}
    return outcome if set(outcome.proof) <= saved else None


def show(ctx: Context, cmd: Command) -> Outcome:
    now, rows = ctx.now(), {t["id"]: t for t in ctx.memory.tasks()}
    tasks = {i: Task(i, t["title"], datetime.fromisoformat(t["due"]), 0, (t["lasts"] or _DEFAULT_LASTS) if planner.is_event(t["title"], t["lasts"]) else 0) for i, t in rows.items()}
    blocks = [Block(datetime.fromisoformat(b["start"]), datetime.fromisoformat(b["end"]), b["task"], bool(b["odd"])) for b in ctx.memory.blocks()]
    ahead = [b for b in blocks if b.end > now and b.task in tasks]
    waiting = [t for t in rows.values() if datetime.fromisoformat(t["due"]) > now and not planner.is_event(t["title"], t["lasts"])]
    make = (("Susun jadwalnya", Command("susun_jadwal", source="klik")),) if waiting and not ahead else ()
    invite = f" Ada {len(waiting)} tugas yang belum dibagi waktunya. Mau kususun?" if make else ""
    if cmd.text.isdigit():
        mine = [b for b in ahead if b.task == int(cmd.text)]
        return Outcome(f"{tasks[mine[0].task].title} kujadwalkan {len({b.start.date() for b in mine})} hari." if mine else "Tugas itu belum punya jadwal.", plan=rows_of(ctx, mine, {t: tasks[t] for t in [int(cmd.text)] if mine}))
    reminders = ctx.memory.reminders(now)
    if cmd.when:
        day = cmd.when.date()
        if plan := rows_of(ctx, ahead, tasks, {day}, day, reminders):
            return Outcome(f"Ini jadwalmu.{invite}", plan=plan, options=make)
        near = min(ahead, key=lambda b: b.start, default=None)
        coming = f" Sesi berikutnya {when(near.start, now)}: {tasks[near.task].title}." if near else ""
        return Outcome(f"{_day(day, now)} kosong.{coming}{invite}", options=make)
    plan = rows_of(ctx, ahead, tasks, until=now.date() + timedelta(days=planner.HORIZON), reminders=reminders)
    return Outcome(f"Ini jadwalmu ke depan.{invite}" if plan else f"Belum ada jadwal ke depan.{invite}" if invite else "Belum ada jadwal, dan tidak ada tugas yang menunggu.", plan=plan, options=make)


register("susun_jadwal", save, check, preview)
register("lihat_jadwal", show, always)
