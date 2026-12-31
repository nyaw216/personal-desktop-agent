"""Penjadwal: membagi pengerjaan tugas ke waktu yang kosong. Hitungan pasti tanpa AI, jadi jadwalnya tidak pernah bertabrakan atau melewati tenggat diam-diam."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from levian.router import timeparse

STEP = 15
SESSION, BREAK, LEAST = 90, 15, 30
HORIZON = 14
WEEKDAY: tuple[tuple[int, int], ...] = ((19 * 60, 22 * 60),)
WEEKEND: tuple[tuple[int, int], ...] = ((9 * 60, 12 * 60), (14 * 60, 17 * 60), (19 * 60, 21 * 60))
WIDE: tuple[tuple[int, int], ...] = ((7 * 60, 22 * 60 + 30),)
"""Dipakai hanya bila jam biasa tidak cukup, dan selalu disebutkan ke user."""
_DAY = 24 * 60
Span = tuple[datetime, datetime]

EFFORT: tuple[tuple[str, int], ...] = (
    (r"skripsi|tesis|tugas akhir|\bta\b", 600), (r"tubes|tugas besar|pro[yj]e[ck]t? akhir|final project|capstone|uas proyek", 480), (r"ujian|\buts\b|\buas\b", 300),
    (r"laporan akhir|makalah|paper|jurnal|proposal", 240), (r"prototype|prototipe|aplikasi|coding|ngoding|program|website|desain", 240), (r"laporan|praktikum|modul", 180),
    (r"presentasi|ppt|slide|video|poster", 150), (r"esai|essay|artikel|review|analisis", 150), (r"kuis|quiz", 120), (r"resume|rangkuman|ringkasan|latihan|soal|\bpr\b|forum|diskusi", 75),
)
_EVENT = re.compile(r"\b(?:rapat|meeting|acara|kelas|janji(?:an)?|ketemu(?:an)?|kumpul (?:bareng|keluarga|organisasi|himpunan)|nongkrong|konser|nikahan|kondangan|dokter|futsal|badminton|gym|arisan|interview|wawancara|seminar|webinar|sidang|"
                    r"latihan (?:band|tari|basket|futsal|paduan)|bukber|reuni|pengajian|ibadah|gereja|jadwal|shift|kuliah (?:pengganti|umum|tamu)|bimbingan|asistensi|ujian|uts|uas|kuis|quiz)\b", re.I)
_EXAM = re.compile(r"\b(?:ujian|uts|uas|kuis|quiz|sidang)\b", re.I)
_WORK = re.compile(r"\b(?:tugas|laporan|tubes|makalah|proposal|ppt|slide|resume|pr|latihan soal|soal|materi|persiapan|nyiapin|siapin|bikin|buat)\b", re.I)


@dataclass(frozen=True)
class Task:
    id: int
    title: str
    due: datetime
    minutes: int
    """Perkiraan sisa waktu pengerjaan. 0: acara, tidak perlu dikerjakan sebelumnya."""
    lasts: int = 0
    """Lama acaranya, bila ini agenda pada jam tertentu."""


@dataclass(frozen=True)
class Block:
    start: datetime
    end: datetime
    task: int
    odd: bool = False
    """Di luar jam biasa."""

    @property
    def minutes(self) -> int:
        return int((self.end - self.start).total_seconds() // 60)


@dataclass
class Rules:
    """Syarat dari user, sudah menjadi tanggal dan jam pasti."""
    off: list[Span] = field(default_factory=list)
    only: list[Span] = field(default_factory=list)
    """Untuk hari yang disebut, hanya jam ini yang boleh dipakai."""
    weekly: list[tuple[int, int, int]] = field(default_factory=list)
    """(hari, dari, sampai): libur berulang."""
    hours: tuple[tuple[int, int], ...] = ()
    """Jam yang biasa dipakai setiap hari, bila user menyebutnya."""
    cap: int = 0

    def __bool__(self) -> bool:
        return bool(self.off or self.only or self.weekly or self.hours or self.cap)

    def merged(self, later: Rules) -> Rules:
        """Syarat yang lebih baru menang untuk waktu yang sama."""
        off = [o for o in self.off if not any(_overlap(o, n) for n in later.only)]
        only = [o for o in self.only if not any(o[0].date() == n[0].date() for n in later.only)]
        return Rules([*off, *later.off], [*only, *later.only], [*self.weekly, *later.weekly], later.hours or self.hours, later.cap or self.cap)


@dataclass(frozen=True)
class Result:
    blocks: tuple[Block, ...]
    short: dict[int, int]
    """Tugas yang tidak muat: berapa menit yang kurang."""
    cap: int


def _overlap(a: Span, b: Span) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def is_event(title: str) -> bool:
    """Rapat dan kelas terjadi pada jamnya; laporan dikerjakan sebelum tenggatnya."""
    return bool(_EVENT.search(title)) and not _WORK.search(title)


def effort(title: str, event: bool, learned: dict[str, int] = {}) -> int:  # noqa: B006
    """Perkiraan awal dari jenis tugasnya. Yang pernah dikoreksi user didahulukan."""
    for kind, minutes in learned.items():
        if re.search(rf"\b{re.escape(kind)}\b", title, re.I):
            return minutes
    if event and not _EXAM.search(title):
        return 0
    return next((m for pattern, m in EFFORT if re.search(pattern, title, re.I)), 120)


def kind(title: str) -> str:
    """Kata yang menentukan jenis tugasnya, untuk mengingat koreksi user."""
    return next((m[0].lower() for pattern, _ in EFFORT if (m := re.search(pattern, title, re.I))), "")


# Waktu kosong

def _cut(spans: list[Span], hole: Span) -> list[Span]:
    result = []
    for start, end in spans:
        if not _overlap((start, end), hole):
            result.append((start, end))
            continue
        if start < hole[0]:
            result.append((start, hole[0]))
        if hole[1] < end:
            result.append((hole[1], end))
    return result


def _up(moment: datetime) -> datetime:
    extra = (moment.minute % STEP, moment.second, moment.microsecond)
    return moment if not any(extra) else (moment + timedelta(minutes=STEP - extra[0])).replace(second=0, microsecond=0)


def free(day: date, rules: Rules, busy: Iterable[Span], now: datetime, wide: bool = False) -> list[Span]:
    """Jam yang boleh dipakai pada satu hari. `wide`: di luar jam biasa pun boleh, kecuali yang diliburkan user."""
    start = datetime.combine(day, datetime.min.time())
    told = [s for s in rules.only if s[0].date() == day]
    if told:
        spans = sorted(told)
    else:
        hours = WIDE if wide else rules.hours or (WEEKEND if day.weekday() > 4 else WEEKDAY)
        spans = [(start + timedelta(minutes=a), start + timedelta(minutes=b)) for a, b in hours]
    holes = [*rules.off, *busy, (start, _up(now)), *((start + timedelta(minutes=a), start + timedelta(minutes=b)) for d, a, b in rules.weekly if d == day.weekday())]
    for hole in holes:
        spans = _cut(spans, hole)
    return [s for s in spans if (s[1] - s[0]).total_seconds() >= LEAST * 60]


# Membagi

def schedule(tasks: Iterable[Task], rules: Rules, now: datetime, first: Iterable[int] = ()) -> Result:
    """Tenggat terdekat dulu, yang berat dicicil. Dicoba dari beban harian paling ringan sampai semuanya muat."""
    tasks = [t for t in tasks if t.due > now]
    busy = [(t.due - timedelta(minutes=BREAK), t.due + timedelta(minutes=t.lasts + BREAK)) for t in tasks if t.lasts]
    work = [t for t in tasks if t.minutes > 0]
    if not work:
        return Result((), {}, 0)
    last = min(max(t.due for t in work).date(), now.date() + timedelta(days=HORIZON))
    days = [now.date() + timedelta(days=n) for n in range((last - now.date()).days + 1)]
    caps = (rules.cap,) if rules.cap else (120, 180, 240, 300, 360, 480, 720)
    front = set(first)
    best: Result | None = None
    wide_until = now.date() - timedelta(days=1)
    for stretched in (False, True):
        windows = {d: [(*s, False) for s in free(d, rules, busy, now)] for d in days}
        if stretched:
            for d in days:
                if d <= wide_until:
                    usual = windows[d]
                    windows[d] = [(a, b, not any(x <= a and b <= y for x, y, _ in usual)) for a, b in _pieces(free(d, rules, busy, now, True), usual)]
        for margin in (12 * 60, 3 * 60, 15):
            for cap in caps:
                found = _place(work, windows, cap, margin, front, now)
                if not found.short:
                    return found
                if best is None or sum(found.short.values()) < sum(best.short.values()):
                    best = found
        assert best is not None
        wide_until = max(t.due.date() for t in work if t.id in best.short)
    return best


def _pieces(wide: list[Span], usual: list[tuple[datetime, datetime, bool]]) -> list[Span]:
    """Jam lebar dipotong di batas jam biasa, supaya yang di luar kebiasaan bisa ditandai."""
    edges = sorted({e for a, b, _ in usual for e in (a, b)})
    result = []
    for start, end in wide:
        points = [start, *(e for e in edges if start < e < end), end]
        result += [(a, b) for a, b in zip(points, points[1:]) if b - a >= timedelta(minutes=LEAST)]
    return result


def _place(work: list[Task], windows: dict[date, list[tuple[datetime, datetime, bool]]], cap: int, margin: int, front: set[int], now: datetime) -> Result:
    left = {t.id: t.minutes for t in work}
    until = {t.id: t.due - timedelta(minutes=min(margin, 15) if t.due - now < timedelta(hours=24) else margin) for t in work}
    order = sorted(work, key=lambda t: (t.id not in front, t.due.date(), -t.minutes, t.due))
    blocks: list[Block] = []
    for spans in windows.values():
        load, today = 0, len(blocks)
        for start, end, odd in sorted(spans, key=lambda s: (s[2], s[0])):  # jam biasa dipakai lebih dulu
            for b in blocks[today:]:  # jeda dengan sesi yang sudah ada di sebelahnya
                start = max(start, b.end + timedelta(minutes=BREAK)) if b.end <= start else start
                end = min(end, b.start - timedelta(minutes=BREAK)) if b.start >= end else end
            at = start
            while load < cap and end - at >= timedelta(minutes=LEAST):
                task = next((t for t in order if left[t.id] > 0 and until[t.id] - at >= timedelta(minutes=LEAST if left[t.id] >= LEAST else left[t.id])), None)
                if task is None:
                    break
                room = int(min(end - at, until[task.id] - at).total_seconds() // 60)
                length = min(SESSION if left[task.id] > SESSION + LEAST else left[task.id], room, max(cap - load, LEAST)) // STEP * STEP
                if length < STEP:
                    break
                blocks.append(Block(at, at + timedelta(minutes=length), task.id, odd))
                left[task.id] -= length
                load += length
                at += timedelta(minutes=length + BREAK)
    return Result(tuple(sorted(blocks, key=lambda b: b.start)), {i: m for i, m in left.items() if m > 0}, cap)


# Syarat dalam kalimat sehari-hari

_OFF = re.compile(r"\b(?:libur\w*|off|istirahat|rehat|rebahan|kosong(?:in|kan)|jangan|jgn|skip|santai|healing|mudik|pergi|keluar kota|luar kota|jalan[- ]jalan|capek|cape|sibuk|penuh|padat|full|ada (?:acara|urusan|kelas|kuliah|kerja|rapat|shift)|kerja|kuliah|"
                  r"(?:gak?|gk|nggak|ngga|tidak|tdk|enggak|tak)\s*(?:bisa|mau|sempat|sempet|usah|ada waktu|kuat|sanggup|ngerjain)|gabisa|gamau|bebas(?:in|kan)?)\b", re.I)
_CAN = re.compile(r"\b(?:bisa(?:nya)?|kosong|free|luang|senggang|available|sempat(?:nya)?|sempet(?:nya)?|kerjain(?:nya)?|ngerjain(?:nya)?|dikerjain|mulai(?:nya)?|cuma|cuman|hanya|aja|saja|full(?:in)? buat|fokus|gas(?:in|pol)?|lembur)\b", re.I)
_CAP = re.compile(r"(?:(?:maks(?:imal)?|max|paling (?:lama|banyak)|jangan lebih dari|cukup|cuma|hanya)\s+)(\d{1,2}|" + "|".join(timeparse._ANGKA) + r")(?:[.,]5)?\s*jam(?:an)?(?:\s*(?:se|per|tiap |setiap )\s*hari)?|(\d{1,2})\s*jam\s*(?:se|per|tiap |setiap )\s*hari", re.I)
_PARTS = {"subuh": (4 * 60, 6 * 60), "pagi": (6 * 60, 11 * 60), "siang": (11 * 60, 15 * 60), "sore": (15 * 60, 18 * 60), "maghrib": (18 * 60, 19 * 60), "magrib": (18 * 60, 19 * 60), "isya": (19 * 60, 22 * 60 + 30),
          "malam": (18 * 60, _DAY), "malem": (18 * 60, _DAY), "mlm": (18 * 60, _DAY)}
_PART = "|".join(_PARTS)
_EVERY = re.compile(r"\b(?:tiap|setiap|selalu)\b", re.I)
_WEEKEND = re.compile(r"\b(?:weekend|akhir pekan|sabtu[- ](?:sama |dan |- ?)?(?:minggu|ahad))\b", re.I)
_WEEKDAYS = re.compile(r"\b(?:weekday|hari (?:kerja|biasa)|senin (?:sampai|sampe|-) jum'?at)\b", re.I)
_CLOCK = rf"(?:(?:jam|pukul|pkl)\s*)?(setengah\s+)?(\d{{1,2}})(?:[.:](\d\d))?(?:\s+({_PART}))?"
_RANGE = re.compile(rf"\b(?:dari\s+)?(?:jam|pukul|pkl)\s*(setengah\s+)?(\d{{1,2}})(?:[.:](\d\d))?(?:\s+({_PART}))?\s*(?:-|–|sampai|sampe|smp|s/d|sd|hingga)\s*{_CLOCK}", re.I)
_AFTER = re.compile(rf"\b(?:(?:mulai|dari|setelah|sesudah|abis|habis|diatas|di atas|lewat)\s+(?:dari\s+)?(?:jam|pukul|pkl)\s*{_CLOCK[len('(?:(?:jam|pukul|pkl)\\s*)?'):]})|\b(?:jam|pukul|pkl)\s*{_CLOCK[len('(?:(?:jam|pukul|pkl)\\s*)?'):]}\s+ke ?atas", re.I)
_BEFORE = re.compile(rf"\b(?:sebelum|sampai|sampe|di ?bawah|maksimal)\s+(?:jam|pukul|pkl)\s*{_CLOCK[len('(?:(?:jam|pukul|pkl)\\s*)?'):]}", re.I)
_UNTIL_DAY = re.compile(r"\b(?:sampai|sampe|smp|hingga|s/d)\b", re.I)
_SPLIT = re.compile(r"\s*(?:[,;\n]|\.(?=\s|$)|\b(?:tapi|tp|terus|trus|soalnya|karena|karna|sedangkan|sisanya)\b)\s*", re.I)


def _minutes(half: str | None, hour: str, minute: str | None, part: str | None, near: int | None = None) -> int:
    value = int(hour) % 24 * 60 + int(minute or 0) - (30 if half else 0)
    part = (part or "").lower()
    if part in ("siang", "sore", "maghrib", "magrib", "isya", "malam", "malem", "mlm") and value < 12 * 60 and not (part == "siang" and value >= 10 * 60):
        value += 12 * 60
    elif not part and near is not None and value <= near and value + 12 * 60 <= _DAY:
        value += 12 * 60
    return value


def _clocks(text: str) -> tuple[int, int] | None:
    """(dari, sampai) dalam menit, bila jam atau bagian harinya disebut."""
    named = re.search(rf"\b({_PART})\b", text, re.I)
    around = named[1] if named else None  # "malem jam 8 sampai 10"
    if m := _RANGE.search(text):
        spoken = m[4] or m[8]
        end = _minutes(m[5], m[6], m[7], m[8] or (None if spoken else around))
        start = _minutes(m[1], m[2], m[3], m[4] or (m[8] if m[8] and int(m[2]) % 12 < int(m[6]) % 12 else None if spoken else around))
        if end <= start:
            end = _minutes(m[5], m[6], m[7], m[8], start)
        return (start, end) if start < end else (start, _DAY)
    if m := _AFTER.search(text):
        got = [g for g in (m.groups()[:4], m.groups()[4:]) if g[1]][0]
        start = _minutes(*got[:3], got[3] or around)
        return (start + (12 * 60 if not (got[3] or around) and start < 6 * 60 else 0), _DAY)
    if m := _BEFORE.search(text):
        end = _minutes(m[1], m[2], m[3], m[4] or around)
        return (0, end + (12 * 60 if not (m[4] or around) and end < 7 * 60 else 0))
    found = [_PARTS[p.lower()] for p in re.findall(rf"\b({_PART})(?:nya|an)?\b", text, re.I)]
    return (min(a for a, _ in found), max(b for _, b in found)) if found else None


def _dates(text: str, now: datetime) -> list[date]:
    """Hari yang disebut, termasuk rentang "besok sampai minggu"."""
    today = now.date()
    if re.search(r"\b(?:minggu|pekan)\s+ini\b", text, re.I):
        return [today + timedelta(days=n) for n in range(7 - today.weekday())]
    found: list[tuple[int, date]] = []
    for m in re.finditer(r"\b(?:hari ini|(?:malam|malem|mlm|sore|siang|pagi) ini|nanti (?:malam|malem|sore|siang)|ntar (?:malam|malem)|entar (?:malam|malem)|sekarang)\b", text, re.I):
        found.append((m.start(), today))
    for start, _, label, m in timeparse.find(text):
        if label == "relatif" and "ini" not in m[0].lower():
            found.append((start, today + timedelta(days=2 if m[0].lower() == "lusa" else 1)))
        elif label == "hari":
            found.append((start, today + timedelta(days=(timeparse.HARI[m[1].lower()] - today.weekday()) % 7 + (7 if "depan" in m[0].lower() and (timeparse.HARI[m[1].lower()] - today.weekday()) % 7 == 0 else 0))))
        elif label in ("tgl", "bulan") and (moment := timeparse.parse(m[0], now)):
            found.append((start, moment.date()))
    found.sort()
    result = [d for _, d in found]
    if link := _UNTIL_DAY.search(text):
        before, after = [d for at, d in found if at < link.start()], [d for at, d in found if at > link.start()]
        if after:
            begin, end = before[-1] if before else today, after[0]
            if end < begin:
                end += timedelta(days=7)
            result = [begin + timedelta(days=n) for n in range(min((end - begin).days, HORIZON) + 1)]
    return list(dict.fromkeys(result))


def read(text: str, now: datetime) -> Rules:
    """"Malam ini libur dulu, sabtu cuma bisa pagi" menjadi tanggal dan jam pasti."""
    rules = Rules()
    if m := _CAP.search(text):
        number = m[1] or m[2]
        hours = timeparse._ANGKA.get(number.lower()) or int(number) if not number.isdigit() else int(number)
        rules.cap = max(LEAST, int(hours * 60) + (30 if re.search(r"[.,]5", m[0]) else 0))
        text = text[:m.start()] + " " + text[m.end():]
    carried: list[date] = []
    for clause in filter(None, _SPLIT.split(text)):
        off, can = _OFF.search(clause), _CAN.search(clause)
        if not off and not can:
            carried = _dates(clause, now) if not _clocks(clause) else []
            continue
        clocks = _clocks(clause)
        only_when = re.search(r"\b(?:cuma|cuman|hanya)\b", clause, re.I)
        if off and only_when and can and re.search(r"\bbisa", clause, re.I) and not re.search(r"(?:gak?|nggak|ngga|tidak|gk)\s*bisa|gabisa", clause, re.I):
            off = None
        if _WEEKEND.search(clause) or _WEEKDAYS.search(clause) or _EVERY.search(clause) and any(k == "hari" for _, _, k, _ in timeparse.find(clause)):
            picked = [5, 6] if _WEEKEND.search(clause) else [0, 1, 2, 3, 4] if _WEEKDAYS.search(clause) else [timeparse.HARI[m[1].lower()] for _, _, k, m in timeparse.find(clause) if k == "hari"]
            if off:
                rules.weekly += [(d, *(clocks or (0, _DAY))) for d in picked]
            elif clocks:
                rules.weekly += [(d, a, b) for d in picked for a, b in ((0, clocks[0]), (clocks[1], _DAY)) if a < b]
            continue
        dates = _dates(clause, now) or carried
        carried = []
        if not dates:
            if clocks and not off:
                rules.hours = (clocks if clocks[1] < _DAY else (clocks[0], max(clocks[0] + 60, 22 * 60 + 30)),)
            elif clocks and off:
                rules.weekly += [(d, *clocks) for d in range(7)]
            continue
        for day in dates:
            start = datetime.combine(day, datetime.min.time())
            span = (start + timedelta(minutes=clocks[0]), start + timedelta(minutes=clocks[1])) if clocks else (start, start + timedelta(days=1))
            if off:
                rules.off.append(span)
            elif clocks:
                rules.only.append((span[0], min(span[1], start + timedelta(hours=23))))
            else:
                rules.only += [(start + timedelta(minutes=a), start + timedelta(minutes=b)) for a, b in ((8 * 60, 12 * 60), (13 * 60, 17 * 60), (19 * 60, 22 * 60))]
    return rules


__all__ = ["Block", "Result", "Rules", "Task", "effort", "free", "is_event", "kind", "read", "schedule"]
