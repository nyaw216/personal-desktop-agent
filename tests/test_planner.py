"""Jadwal tidak boleh bertabrakan, melewati tenggat diam-diam, atau memakai waktu yang diliburkan user."""
import random
from datetime import datetime, timedelta

import pytest

from levian import planner
from levian.planner import Rules, Task, read, schedule

NOW = datetime(2026, 12, 31, 19, 0)  # Kamis
at = lambda d, h, m=0: datetime(2026 if d > 20 else 2027, 12 if d > 20 else 1, d, h, m)  # noqa: E731


def hours(rules, day):
    return [(s.hour + s.minute / 60, e.hour + e.minute / 60 or 24) for s, e in planner.free(day.date(), rules, (), NOW)]


def test_nearest_deadline_goes_first_and_heavy_work_is_spread():
    got = schedule([Task(1, "Tubes", at(8, 23, 59), 480), Task(2, "Laporan", at(2, 23, 59), 180)], Rules(), NOW)
    assert not got.short and got.blocks[0].task == 2
    assert len({b.start.date() for b in got.blocks if b.task == 1}) >= 3 and sum(b.minutes for b in got.blocks if b.task == 1) == 480


def test_a_night_off_is_never_used_and_the_early_morning_is_marked_as_unusual():
    got = schedule([Task(1, "Laporan", at(1, 10), 150)], read("malam ini aku mau libur dulu", NOW), NOW)
    assert all(b.start >= at(1, 7) and b.end <= at(1, 10) for b in got.blocks) and all(b.odd for b in got.blocks) and not got.short


def test_what_does_not_fit_is_reported_not_hidden():
    got = schedule([Task(1, "Laporan", at(1, 10), 600)], read("malam ini libur", NOW), NOW)
    assert got.short[1] >= 400


def test_events_are_kept_free():
    got = schedule([Task(1, "Laporan", at(3, 23, 59), 300), Task(2, "Rapat", at(2, 9), 0, lasts=120)], Rules(), NOW)
    assert not got.short and all(b.end <= at(2, 9) or b.start >= at(2, 11) for b in got.blocks)


@pytest.mark.parametrize("seed", range(40))
def test_no_overlap_no_late_block_no_block_in_forbidden_time(seed):
    dice = random.Random(seed)
    tasks = [Task(n, "x", NOW + timedelta(hours=dice.randint(6, 300)), dice.choice([0, 60, 90, 180, 240, 480]), dice.choice([0, 0, 0, 60])) for n in range(dice.randint(1, 8))]
    rules = Rules(off=[(o := NOW + timedelta(hours=dice.randint(0, 100)), o + timedelta(hours=dice.randint(1, 20)))], cap=dice.choice([0, 0, 120, 240]))
    got = schedule(tasks, rules, NOW)
    due = {t.id: t for t in tasks}
    for a, b in zip(got.blocks, got.blocks[1:]):
        assert a.end <= b.start
    for b in got.blocks:
        assert b.start >= NOW and b.end <= due[b.task].due and b.minutes >= 15
        assert not (b.start < rules.off[0][1] and rules.off[0][0] < b.end)
        assert not any(t.lasts and b.start < t.due + timedelta(minutes=t.lasts) and t.due < b.end for t in tasks)
    for t in tasks:
        done = sum(b.minutes for b in got.blocks if b.task == t.id)
        assert done + got.short.get(t.id, 0) == t.minutes
    if rules.cap:
        for day in {b.start.date() for b in got.blocks}:
            assert sum(b.minutes for b in got.blocks if b.start.date() == day) <= rules.cap + 30


@pytest.mark.parametrize("text, off", [
    ("kalau malam ini aku mau libur dulu", [(at(31, 18), at(1, 0))]),
    ("tapi besok aku gak bisa ya", [(at(1, 0), at(2, 0))]),
    ("sabtu ada acara keluarga", [(at(2, 0), at(3, 0))]),
    ("besok sampai minggu aku mudik", [(at(d, 0), at(d + 1, 0)) for d in (1, 2, 3)]),
    ("minggu pagi jangan", [(at(3, 6), at(3, 11))]),
    ("besok jam 1 siang sampe jam 5 aku kuliah", [(at(1, 13), at(1, 17))]),
    ("senin sibuk, selasa juga penuh", [(at(4, 0), at(5, 0)), (at(5, 0), at(6, 0))]),
    ("kosongin tanggal 5 dong", [(at(5, 0), at(6, 0))]),
    ("ntar malem mau rebahan", [(at(31, 18), at(1, 0))]),
])
def test_time_off_is_read_from_everyday_sentences(text, off):
    assert read(text, NOW).off == off and not read(text, NOW).hours


@pytest.mark.parametrize("text, day, expected", [
    ("aku bisanya cuma malem jam 8 sampai 10", at(4, 0), [(20, 22)]),
    ("besok bisa dari jam 9 pagi sampai jam 12", at(1, 0), [(9, 12)]),
    ("sabtu cuma bisa pagi", at(2, 0), [(6, 11)]),
    ("aku baru bisa ngerjain setelah jam 9 malam", at(4, 0), [(21, 22.5)]),
    ("weekend aku off", at(2, 0), []),
    ("tiap sabtu aku kerja", at(2, 0), []),
    ("hari kerja aku gabisa sebelum jam 8 malam", at(4, 0), [(20, 22)]),
])
def test_available_hours_are_read_from_everyday_sentences(text, day, expected):
    assert hours(read(text, NOW), day) == expected


@pytest.mark.parametrize("text, cap", [("maksimal 3 jam sehari ya", 180), ("jangan lebih dari dua jam per hari", 120), ("2 jam sehari aja", 120), ("jadwalkan semua tugasku", 0)])
def test_daily_limit(text, cap):
    assert read(text, NOW).cap == cap


@pytest.mark.parametrize("text", ["tolong jadwalkan semua agenda/tugas itu", "jadwalin dong", "susun jadwal belajarku", "bikinin jadwal buat minggu depan"])
def test_a_plain_request_has_no_conditions(text):
    assert not read(text, NOW)


def test_newer_condition_wins_for_the_same_day():
    rules = read("sabtu libur", NOW).merged(read("eh sabtu bisa pagi deng", NOW))
    assert hours(rules, at(2, 0)) == [(6, 11)]


@pytest.mark.parametrize("title, event", [("Rapat himpunan", True), ("Laporan rapat", False), ("Kelas pengganti sisop", True), ("Tubes basdat", False), ("Kuis jarkom", True), ("Nyiapin rapat", False), ("ke dokter gigi", True)])
def test_events_and_work_are_told_apart(title, event):
    assert planner.is_event(title) is event


def test_heavier_kinds_take_longer_and_corrections_win():
    assert planner.effort("Tubes Basis Data", False) > planner.effort("Laporan praktikum", False) > planner.effort("Resume bab 3", False)
    assert planner.effort("Rapat himpunan", True) == 0 and planner.effort("Kuis jarkom", True) > 0
    assert planner.effort("Laporan praktikum", False, {"laporan": 45}) == 45
