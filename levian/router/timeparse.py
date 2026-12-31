"""Waktu bahasa Indonesia santai -> datetime."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any

HARI = {"senin": 0, "selasa": 1, "rabu": 2, "kamis": 3, "jumat": 4, "jum'at": 4, "sabtu": 5, "ahad": 6, "minggu": 6}
HARI |= {"snn": 0, "sls": 1, "slasa": 1, "rbu": 2, "kms": 3, "kmis": 3, "jmt": 4, "jmat": 4, "sbt": 5, "sbtu": 5, "saptu": 5, "mgg": 6, "mggu": 6, "mnggu": 6,
         "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6}
BULAN = {b: i for i, b in enumerate(
    "januari februari maret april mei juni juli agustus september oktober november desember".split(), 1)}
BULAN |= {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "ags": 8, "agt": 8, "agu": 8, "sep": 9, "sept": 9, "okt": 10, "nov": 11, "des": 12}
PERIODE = {"subuh": 5, "pagi": 7, "siang": 12, "sore": 16, "malam": 20, "malem": 20, "mlm": 20,
           "dzuhur": 12, "zuhur": 12, "ashar": 15, "asar": 15, "maghrib": 18, "magrib": 18, "isya": 19}
_P = "(?:%s)" % "|".join(PERIODE)
_B = "(?:%s)" % "|".join(BULAN)
_ANGKA = {"se": 1, "setengah": 0.5} | {k: i for i, k in enumerate("satu dua tiga empat lima enam tujuh delapan sembilan sepuluh".split(), 1)}
_BUKAN_JAM = re.compile(r"\b(?:ipk|ip|bab|versi|v|modul|bagian|nilai|skor|harga|rp|rasio|poin|soal|nomor|no)\W*$", re.I)

# Urutan penting: pola yang lebih panjang lebih dulu, potongan yang sudah terpakai tidak dicocokkan lagi.
POLA = [(k, re.compile(r"(?<!\w)(?:%s)(?!\w)" % p, re.I)) for k, p in [
    ("lagi", rf"(\d{{1,4}}|{'|'.join(_ANGKA)})\s*(menit|mnt|jam|hari|minggu|bulan)\s+(?:lagi|lg|ke\s?depan|mendatang)"),
    ("jam", rf"(?:jam|pukul|pkl)\s*(setengah\s+)?(\d{{1,2}})(?:[.:](\d\d))?(?:\s*an)?(?:\s+({_P}))?"),
    ("jam", rf"()([01]?\d|2[0-3])[.:]([0-5]\d)(?:\s+({_P}))?(?!\s*(?:%|(?:gb|mb|tb|jt|juta|rb|ribu|persen|ghz|k|derajat|menit|km|kg)\b)|[.:]?\d)"),
    ("tgl", rf"(?:tgl|tanggal)\s*(\d{{1,2}})(?:\s+({_B}))?"),
    ("bulan", rf"(\d{{1,2}})\s+({_B})"),
    ("bulan", r"(0?[1-9]|[12]\d|3[01])/(0?[1-9]|1[0-2])(?:/(?:20)?\d\d)?"),
    ("depan", r"(?:minggu|pekan)\s+depan"),
    ("bukan", r"(?:minggu|pekan)\s+(?:ini|lalu|kemarin)"),
    ("hari", rf"(?:hari\s+)?({'|'.join(HARI)})\s+(?:besok|bsk|esok)(?=\s*(?:$|[,.;!?)]|(?:jam|pukul|pkl|{_P})\b))"),  # "Minggu besok" itu satu hari
    ("relatif", r"besok|(?:hari\s+)?esok(?:\s+hari)?|bsk|besuk|tomorrow|tmrw|lusa|hari\s+ini|today"),
    ("hari", rf"(?:hari\s+)?({'|'.join(HARI)})(?:\s+depan)?"),
    ("periode", rf"(?:(?:nanti|ntar|entar|tar|abis|habis)\s+)?({_P})(?:\s+ini)?"),
]]


def find(text: str) -> list[tuple[int, int, str, re.Match]]:
    """Potongan waktu di dalam kalimat, urut posisi: (awal, akhir, jenis, match)."""
    hasil: list[tuple[int, int, str, re.Match]] = []
    for jenis, pola in POLA:
        for m in pola.finditer(text):
            if jenis == "jam" and m[1] == "" and _BUKAN_JAM.search(text[:m.start()]):  # "bab 12.30"
                continue
            if not any(m.start() < e and s < m.end() for s, e, *_ in hasil):
                hasil.append((m.start(), m.end(), jenis, m))
    return sorted(hasil, key=lambda h: h[0])


def days(text: str, now: datetime) -> dict[date, str]:
    """Tanggal yang disebut, beserta kata yang menyebutnya."""
    return {t.date(): text[a:b] for a, b, jenis, _ in find(text) if jenis in ("relatif", "hari", "tgl", "bulan") and (t := parse(text[a:b], now))}


NAMED_NOT = re.compile(r"\b(?:bukan(?:nya)?|jangan|jgn)\b[^,.;\n]*", re.I)


def clash(text: str, now: datetime) -> tuple[date, date, bool] | None:
    """(tanggal menurut nama harinya, tanggal menurut angkanya, user bersikeras soal nama harinya) bila "Jumat tanggal 2" padahal tanggal 2 itu Sabtu."""
    said = NAMED_NOT.sub(lambda m: " " * len(m[0]), text)
    for start, end in groups(said):
        pieces = [p for p in find(said) if start <= p[0] < end]
        day = next((m for _, _, k, m in pieces if k == "hari"), None)
        number = next((said[a:b] for a, b, k, _ in pieces if k in ("tgl", "bulan")), "")
        if day and number and (exact := parse(number, now)) and exact.weekday() != HARI[day[1].lower()]:
            dated, week = exact.date(), HARI[day[1].lower()]
            break
    else:
        return None
    named = min((dated + timedelta(days=n) for n in range(-3, 4)), key=lambda d: (d.weekday() != week))
    refused = {HARI[h[0].lower()] for no in NAMED_NOT.findall(text) for h in re.finditer(rf"\b(?:{'|'.join(HARI)})\b", no, re.I)}
    return named, dated, dated.weekday() in refused


_SAMBUNGAN = re.compile(r"[\s,(]*(?:(?:di|pada|pas|sekitar|sebelum|paling lambat|maksimal|mulai|dari|sampai|sampe|smp|hingga|s/d|-|–|itu|nanti|hari)[\s,]*)*", re.I)
_RENTANG = re.compile(r"sampai|sampe|smp|hingga|s/d|-|–", re.I)


def groups(text: str) -> list[tuple[int, int]]:
    """Potongan waktu yang membicarakan satu saat: "jumat jam 5 sore" satu, "besok ..., jumat ..." dua."""
    hasil: list[list[Any]] = []
    for awal, akhir, jenis, _ in find(text):
        macam = {"tgl": "tanggal", "bulan": "tanggal", "hari": "hari", "relatif": "hari", "jam": "jam", "periode": "periode"}.get(jenis, jenis)
        sela = text[hasil[-1][1]:awal] if hasil else ""
        if hasil and _SAMBUNGAN.fullmatch(sela) and not ("," in sela and "jam" in hasil[-1][2]) and (macam not in hasil[-1][2] or macam == "jam" and _RENTANG.search(sela)):
            hasil[-1][1] = akhir
            hasil[-1][2].add(macam)
        else:
            hasil.append([awal, akhir, {macam}])
    return [(a, b) for a, b, _ in hasil]


def moments(text: str) -> list[list[tuple[int, int]]]:
    """Seperti `groups`, tetapi hari dan jam yang terpisah judul tetap satu saat: "besok rapat jam 10"."""
    hasil: list[list[tuple[int, int]]] = []
    berjam: list[bool] = []
    for awal, akhir in groups(text):
        jenis = {j for a, b, j, _ in find(text) if awal <= a and b <= akhir}
        jam, hari = bool(jenis & {"jam", "periode"}), bool(jenis - {"jam", "periode"})
        if hasil and len(hasil[-1]) == 1 and jam != hari and jam != berjam[-1]:
            hasil[-1].append((awal, akhir))
            continue
        hasil.append([(awal, akhir)])
        berjam.append(jam)
    return hasil


def has_clock(text: str) -> bool:
    """True bila user menyebut jam atau bagian hari, bukan hanya tanggalnya."""
    return any(j in ("jam", "periode") or (j == "lagi" and m[2].lower() in ("menit", "mnt", "jam"))
               for _, _, j, m in find(text))


_TIAP = r"(?:setiap|tiap(?:\s*[- ]?\s*tiap)?|tiap2|saban|every)"
_H = "(?:%s)" % "|".join(HARI)
_ULANG = [(k, re.compile(p, re.I)) for k, p in [
    ("jeda", rf"\b{_TIAP}\s+(?:(\d{{1,3}})\s*|({'|'.join(_ANGKA)})\s*)?(menit|mnt|jam)\b(?!\s*(?:setengah\s+)?\d)"),
    ("tanggal", rf"\b{_TIAP}\s+(?:bulan\s+)?(?:di\s+)?(?:tanggal|tgl)\s*(\d{{1,2}})\b(?:\s+{_TIAP}\s+bulan\b)?|\b(?:tanggal|tgl)\s*(\d{{1,2}})\s+{_TIAP}\s+bulan\b"),
    ("kerja", rf"\b(?:{_TIAP}\s+)?(?:hari\s+kerja|weekdays?)\b"),
    ("libur", rf"\b{_TIAP}\s+(?:akhir\s+pekan|weekend)\b"),
    ("hari", rf"\b{_TIAP}\s+(?:hari\s+)?{_H}(?:(?:\s*(?:,|&|/|-|–)\s*|\s+)(?:(?:dan|sama|and|sampai|sampe|smp|hingga)\s+)?(?:hari\s+)?{_H})*\b"),
    ("semua", rf"\b{_TIAP}\s+(?:hari|day)\b|\b{_TIAP}\s+(?=(?:jam|pukul|pkl)\s*(?:setengah\s+)?\d|{_P}\b)"),
]]


def repeats(text: str) -> tuple[int, int, str] | None:
    """(awal, akhir, aturan) dari "tiap senin", "setiap hari kerja", "tiap 2 jam". Aturan: "d" dan nomor harinya, "t" dan tanggalnya, atau "m" dan jumlah menitnya."""
    for jenis, pola in _ULANG:
        if not (m := pola.search(text)):
            continue
        if jenis == "jeda":
            banyak = int(m[1]) if m[1] else _ANGKA.get((m[2] or "").lower(), 1)
            menit = int(banyak * (60 if m[3].lower() == "jam" else 1))
            return (*m.span(), f"m{menit}") if menit >= 5 else None
        if jenis == "tanggal":
            tanggal = int(m[1] or m[2])
            return (*m.span(), f"t{tanggal}") if 1 <= tanggal <= 31 else None
        if jenis == "hari":
            nama = [(h.start(), h.end(), HARI[h[0].lower()]) for h in re.finditer(rf"\b{_H}\b", m[0], re.I)]
            hari = {nama[0][2]}
            for (_, habis, a), (mulai, _, b) in zip(nama, nama[1:]):
                hari |= {(a + i) % 7 for i in range((b - a) % 7 + 1)} if _RENTANG.search(m[0][habis:mulai]) else {b}
            return (*m.span(), "d" + "".join(map(str, sorted(hari))))
        return (*m.span(), {"kerja": "d01234", "libur": "d56", "semua": "d0123456"}[jenis])
    return None


def following(rule: str, clock: datetime, now: datetime) -> datetime:
    """Giliran berikutnya sesudah `now`. Jamnya dari `clock`."""
    if rule[0] == "m":
        return now.replace(microsecond=0) + timedelta(minutes=int(rule[1:]))
    for maju in range(63):
        t = datetime.combine(now.date() + timedelta(days=maju), clock.time())
        akhir_bulan = (t.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        cocok = str(t.weekday()) in rule[1:] if rule[0] == "d" else t.day == min(int(rule[1:]), akhir_bulan.day)
        if cocok and t > now:
            return t
    raise ValueError(rule)


def every(text: str, now: datetime) -> tuple[str, datetime, str] | None:
    """(aturan, giliran pertama, kalimat tanpa pengulangannya). Tanpa jam: jam 8 pagi."""
    if not (kena := repeats(text)):
        return None
    awal, akhir, aturan = kena
    jam = [text[a:b] for a, b, jenis, _ in find(text) if jenis in ("jam", "periode")]
    pagi = now.replace(hour=0, minute=0, second=0, microsecond=0)
    pukul = parse(" ".join(jam), pagi) if jam else None
    if pukul and 1 <= pukul.hour <= 4 and not re.search(rf"\b0\d|{_P}", " ".join(jam), re.I):
        pukul += timedelta(hours=12)  # "tiap senin jam 1" berarti siang
    return aturan, following(aturan, pukul or pagi.replace(hour=8), now), f"{text[:awal]} {text[akhir:]}"


_NAMA_HARI = "Senin Selasa Rabu Kamis Jumat Sabtu Minggu".split()


def spoken(rule: str) -> str:
    isi = rule[1:]
    if rule[0] == "m":
        jam, menit = divmod(int(isi), 60)
        return "setiap " + (f"{jam if jam > 1 else ''} jam".strip() if jam and not menit else f"{int(isi)} menit")
    if rule[0] == "t":
        return f"setiap tanggal {isi}"
    if isi in (tetap := {"0123456": "setiap hari", "01234": "setiap hari kerja", "56": "setiap akhir pekan"}):
        return tetap[isi]
    nama = [_NAMA_HARI[int(c)] for c in isi]
    return "setiap " + (f"{', '.join(nama[:-1])} dan {nama[-1]}" if len(nama) > 1 else nama[0])


def parse(text: str, now: datetime) -> datetime | None:
    try:
        return _parse(text, now.replace(second=0, microsecond=0), bool(now.second or now.microsecond))
    except (ValueError, OverflowError):  # tanggal mustahil atau angka raksasa
        return None


def _parse(text: str, now: datetime, lewat: bool) -> datetime | None:
    hari = jam = None
    menit = 0
    periode = None
    tepat = False  # "08.00" ditulis dengan nol di depan: jam 8 pagi, bukan malam
    potongan = find(text)
    pasti = any(j in ("tgl", "bulan") for _, _, j, _ in potongan)  # "jumat 15 januari": tanggalnya yang dipakai
    for _, _, jenis, m in potongan:
        if pasti and jenis in ("hari", "relatif"):
            continue
        if jenis == "lagi":
            n = _ANGKA.get(m[1].lower()) or int(m[1])
            satuan = m[2].lower()
            if satuan in ("menit", "mnt"):
                return now + timedelta(minutes=n + lewat)  # menit yang sedang berjalan tidak dihitung, supaya tidak muncul terlalu cepat
            if satuan == "jam":
                return now + timedelta(hours=n)
            hari = now.date() + timedelta(days=int(n * {"minggu": 7, "bulan": 30}.get(satuan, 1)))
        elif jenis == "jam" and jam is None:
            jam, menit, tepat = int(m[2]), int(m[3] or 0), len(m[2]) == 2 and m[2][0] == "0"
            if m[1]:  # "setengah 9" = 8.30
                jam, menit = (jam - 1) or 12, 30
            periode = (m[4] or "").lower() or periode
            if jam > 23 or menit > 59:
                return None
        elif jenis in ("tgl", "bulan") and hari is None:
            tanggal = int(m[1])
            if m[2]:
                hari = now.date().replace(month=int(m[2]) if m[2].isdigit() else BULAN[m[2].lower()], day=tanggal)
                if hari < now.date():
                    hari = hari.replace(year=hari.year + 1)
            else:
                hari = now.date().replace(day=tanggal)
                if hari < now.date():
                    bulan = now.month % 12 + 1
                    hari = hari.replace(year=now.year + (bulan == 1), month=bulan)
        elif jenis == "depan" and hari is None:
            hari = now.date() + timedelta(days=7)
        elif jenis == "relatif" and hari is None:
            kata = m[0].lower()
            hari = now.date() + timedelta(days=2 if kata == "lusa" else 0 if "ini" in kata or kata == "today" else 1)
        elif jenis == "hari" and hari is None:
            selisih = (HARI[m[1].lower()] - now.weekday()) % 7
            hari = now.date() + timedelta(days=selisih or 7)
        elif jenis == "periode":
            periode = periode or m[1].lower()

    if jam is None and periode is None:
        if hari is None:
            return None
        dt = datetime.combine(hari, datetime.min.time()).replace(hour=9)
        return dt if dt > now else dt.replace(hour=23, minute=59)

    dasar = datetime.combine(hari or now.date(), datetime.min.time())
    if jam is None:
        dt = dasar.replace(hour=PERIODE[periode])
    elif periode or jam == 0 or jam > 12:
        if periode in ("pagi", "subuh"):
            jam %= 12
        elif periode == "siang" and jam < 6:
            jam += 12
        elif periode in ("sore", "malam", "malem", "mlm", "ashar", "asar", "maghrib", "magrib", "isya") and jam < 12:
            jam += 12
        dt = dasar.replace(hour=jam, minute=menit)
    elif tepat:
        dt = dasar.replace(hour=jam, minute=menit)
    else:
        if hari is None or hari == now.date():
            for h in (jam, jam + 12):
                if h < 24 and (calon := dasar.replace(hour=h, minute=menit)) > now:
                    return calon
            dasar += timedelta(days=1)
        # di hari lain "jam 1" s.d. "jam 4" berarti siang
        dt = dasar.replace(hour=jam + 12 if jam <= 4 else jam, minute=menit)
    if hari is None and dt <= now:
        dt += timedelta(days=1)
    return dt
