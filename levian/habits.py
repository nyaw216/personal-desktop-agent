"""Belajar dari kebiasaan: app apa yang sering dibuka bareng, dan apa yang dibuka setelah user menyebut satu kegiatan.

Hitungan pasti atas nama app dan jamnya, tanpa AI, dan tidak pernah keluar dari laptop. Hasilnya hanya untuk ditawarkan; yang menyimpan atau menjalankan tetap user."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import median

Open = tuple[datetime, str]
"""(kapan, id app)."""

_WINDOW = timedelta(minutes=20)
"""App yang dibuka dalam rentang ini dianggap satu kegiatan."""
_DAYS = 3
_TOGETHER = 0.6
"""Bagian hari pemakaian yang harus bareng, untuk sedikitnya dua app. Notepad yang kebetulan dibuka saat Chrome menyala bukan kebiasaan."""
_MOST = 5
_LATELY = timedelta(days=21)
_RECENT_DAYS = 5
_SAME_TIME = 180
"""Menit. Malam dan pagi biasanya punya app yang berbeda."""

_USUAL: tuple[tuple[str, str], ...] = (
    (r"main|mabar|game|gaming|ngegame|push rank", r"^steam$|epic games|battle\.net|riot client|ubisoft|^ea\b|roblox|minecraft|^discord$"),
    (r"ngoding|coding|koding|kode|vibe ?cod\w*|program\w*|develop\w*", r"antigravity ide|visual studio|cursor|windsurf|jetbrains|pycharm|intellij|webstorm|android studio|sublime text|docker desktop|github desktop"),
    (r"(?:edit(?:in)?|bikin|buat) (?:video|konten|reels)|ngedit video|ngonten", r"capcut|premiere|davinci|filmora|after effects|obs studio"),
    (r"desain|design|gambar|ngedesain|edit foto|ilustrasi", r"figma|photoshop|illustrator|canva|coreldraw|affinity|inkscape|krita|blender"),
    (r"meeting|rapat|zoom|kelas online|kuliah online|mengajar|ngajar", r"zoom|microsoft teams|webex|google meet"),
    (r"rekaman|podcast|streaming|siaran", r"obs studio|audacity|streamlabs|adobe audition"),
    (r"nugas|tugas|belajar|kuliah|skripsi|nulis|menulis|ngetik|laporan|baca|riset|kerja|kantor", r"microsoft word|^word$|^excel$|microsoft excel|powerpoint|onenote|notion|obsidian|outlook|slack|microsoft teams|zotero|mendeley"),
    (r"nonton|santai|musik|lagu|rebahan|chill", r"spotify|netflix|vlc|youtube|disney|prime video"),
)
"""Pengetahuan umum: app yang lazim untuk satu kegiatan. Hanya yang terpasang yang disebut, dan hanya sebagai usul."""


@dataclass(frozen=True)
class Group:
    apps: tuple[str, ...]
    days: int
    around: int
    """Jam biasanya, dalam menit sejak tengah malam."""


def _sittings(opens: Iterable[Open]) -> list[tuple[datetime, frozenset[str]]]:
    """App yang dibuka berdekatan, per kegiatan."""
    result: list[tuple[datetime, set[str]]] = []
    for at, app in sorted(opens):
        if result and at - result[-1][0] <= _WINDOW:
            result[-1][1].add(app)
        else:
            result.append((at, {app}))
    return [(at, frozenset(apps)) for at, apps in result]


def together(opens: Iterable[Open], known: Iterable[frozenset[str]] = (), least: int = _DAYS) -> list[Group]:
    """Kelompok app yang dibuka bareng di sedikitnya `least` hari berbeda, yang paling meyakinkan lebih dulu.

    `known`: kelompok yang sudah diajarkan atau sudah ditolak, jadi tidak ditawarkan lagi."""
    opens = list(opens)
    sittings = [s for s in _sittings(opens) if len(s[1]) > 1]
    used: dict[str, set] = defaultdict(set)
    for at, app in opens:
        used[app].add(at.date())
    shared = {a & b for _, a in sittings for _, b in sittings}  # irisan dua kegiatan adalah bagian yang tetap sama
    known = [set(k) for k in known]
    groups = []
    for apps in shared:
        if not 2 <= len(apps) <= _MOST or any(apps <= k for k in known):
            continue
        times = [at for at, have in sittings if apps <= have]
        days = {at.date() for at in times}
        if len(days) >= least and sum(len(days) >= _TOGETHER * len(used[a]) for a in apps) > 1:
            groups.append(Group(tuple(sorted(apps)), len(days), int(median(at.hour * 60 + at.minute for at in times))))
    groups.sort(key=lambda g: (-len(g.apps) * g.days, g.apps))
    return [g for n, g in enumerate(groups) if not any(set(g.apps) <= set(better.apps) for better in groups[:n])]


def following(opens: Iterable[Open], moments: Iterable[datetime]) -> list[str]:
    """App yang dibuka sendiri oleh user sesaat setelah ia menyebut kegiatan itu, setidaknya di separuh kejadian."""
    opens, moments = list(opens), list(moments)
    after = [{app for at, app in opens if timedelta(0) <= at - said <= _WINDOW} for said in moments]
    after = [apps for apps in after if apps]
    count = Counter(app for apps in after for app in apps)
    return [app for app, n in count.most_common(_MOST) if n * 2 >= len(after)]


def lately(opens: Iterable[Open], now: datetime) -> list[str]:
    """App yang biasanya dibuka sekitar jam ini, dilihat dari beberapa hari pemakaian terakhir saja, supaya kebiasaan baru menggantikan yang lama."""
    days: dict[object, set[str]] = defaultdict(set)
    near: dict[object, set[str]] = defaultdict(set)
    for at, app in opens:
        if at.date() < now.date() and now - at < _LATELY:
            days[at.date()].add(app)
            if abs((at.hour * 60 + at.minute) - (now.hour * 60 + now.minute)) <= _SAME_TIME:
                near[at.date()].add(app)
    used = near if len(near) > 1 else days
    recent = [used[d] for d in sorted(used)[-_RECENT_DAYS:]]
    count = Counter(app for apps in recent for app in apps)
    return [app for app, n in count.most_common(_MOST + 1) if n > 1 and n * 2 > len(recent)]


def diary(opens: Iterable[Open], now: datetime, lines: int = 6) -> list[tuple[datetime, list[str]]]:
    """Apa saja yang dibuka di tiap kegiatan terakhir: (mulai, app)."""
    return [(at, sorted(apps)) for at, apps in _sittings(o for o in opens if now - o[0] < _LATELY)][-lines:]


def favourites(opens: Iterable[Open]) -> list[str]:
    """App yang dipakai di paling banyak hari."""
    days: dict[str, set] = defaultdict(set)
    for at, app in opens:
        days[app].add(at.date())
    return sorted(days, key=lambda a: (-len(days[a]), a))


def usual_for(activity: str, installed: dict[str, str], liked: Iterable[str] = ()) -> list[str]:
    """Usul untuk kegiatan yang belum pernah diajarkan. `installed`: id → nama app; `liked`: urutan app yang sering dipakai."""
    order = {app: n for n, app in enumerate(liked)}
    for words, apps in _USUAL:
        if re.search(rf"\b(?:{words})\b", activity, re.I):
            fit = [i for i, name in installed.items() if re.search(apps, name, re.I)]
            return sorted(fit, key=lambda i: (order.get(i, len(order)), installed[i].lower()))[:3]
    return []


def clock(minutes: int) -> str:
    rounded = round(minutes / 30) * 30 % 1440
    return f"{rounded // 60:02d}.{rounded % 60:02d}"
