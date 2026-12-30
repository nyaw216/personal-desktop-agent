from datetime import datetime

import pytest

from levian.router.timeparse import parse

KAMIS = datetime(2026, 12, 31, 19, 0)


@pytest.mark.parametrize("teks,mau", [
    ("jam 8", "2026-12-31T20:00"),            # jam polos: kemunculan berikutnya, bukan besok pagi
    ("jam 8 pagi", "2027-01-01T08:00"),
    ("jumat jam 23.59", "2027-01-01T23:59"),
    ("besok", "2027-01-01T09:00"),            # ganti tahun
    ("besok jam 2", "2027-01-01T14:00"),      # jam 2 di hari lain = siang, bukan dini hari
    ("lusa pagi", "2027-01-02T07:00"),
    ("2 hari lagi", "2027-01-02T09:00"),
    ("30 menit lagi", "2026-12-31T19:30"),
    ("2 jam lagi", "2026-12-31T21:00"),
    ("sejam lagi", "2026-12-31T20:00"),
    ("tgl 5", "2027-01-05T09:00"),
    ("5 januari", "2027-01-05T09:00"),
    ("minggu depan", "2027-01-07T09:00"),
    ("hari minggu", "2027-01-03T09:00"),
    ("nanti malem", "2026-12-31T20:00"),
    ("senin depan jam 10", "2027-01-04T10:00"),
    ("jam setengah 9", "2026-12-31T20:30"),
])
def test_waktu(teks, mau):
    assert parse(f"ingetin {teks} ya", KAMIS) == datetime.fromisoformat(mau)


@pytest.mark.parametrize("teks", ["minggu ini ada apa", "tugas minggu lalu", "buka chrome", "tgl 45", "30 februari", "jam 99", ""])
def test_bukan_waktu(teks):
    assert parse(teks, KAMIS) is None


def test_angka_raksasa_tidak_meledak():
    assert parse("999999999999999999 hari lagi", KAMIS) is None


def test_minutes_from_now_never_fire_early():
    now = datetime(2026, 12, 31, 1, 49, 34)
    assert parse("ingetin 1 menit lagi", now) == datetime(2026, 12, 31, 1, 51)
    assert parse("ingetin 10 menit lagi", now.replace(second=0)) == datetime(2026, 12, 31, 1, 59)
