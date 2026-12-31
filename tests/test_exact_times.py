"""Akar kesalahan dari 12 orang terakhir: jam yang sudah ditentukan user, tanggal yang bertentangan, ralat, dan jawaban yang mengulang."""

from datetime import datetime, timedelta

import pytest

from levian import planner
from levian.contracts import Command, Guess, Question
from levian.engine import _honest
from levian.router import timeparse
from levian.router.steps import Scene, completed, settle
from levian.social import grateful, spelled
from levian.sources import study
from tests.test_strangers import office  # noqa: F401
from tests.test_understanding import levian

THURSDAY = datetime(2026, 12, 31, 19, 0)


@pytest.fixture
def desk(office):  # noqa: F811
    office.now = lambda: THURSDAY
    return office


def only_task(ctx):
    rows = ctx.memory.tasks()
    assert len(rows) == 1, [r["title"] for r in rows]
    return rows[0]


# Jam yang ditulis dengan huruf, dan yang lewat tengah malam

@pytest.mark.parametrize("typed, full", [
    ("besok pukul delapan pagi", "besok pukul 8 pagi"), ("jam setengah sembilan malam", "jam setengah 9 malam"), ("tanggal dua puluh lima", "tanggal 25"), ("jam dua belas siang", "jam 12 siang"),
    ("dr jm 8 mlm ampe jm 3 pagi", "dari jam 8 malam sampai jam 3 pagi"), ("selama dua jam tiga orang", "selama dua jam tiga orang"), ("janji dr gigi", "janji dr gigi"),
])
def test_spoken_clocks_become_numbers(typed, full):
    assert spelled(typed) == full


@pytest.mark.parametrize("text, minutes", [
    ("dari jam 8 malam sampai jam 3 pagi", 420), ("jam 20.00 sampai 03.00 pagi", 420), ("jam 22.00 - 01.00", 180), ("jam 8 sampai 10 malam", 120), ("jam 10 sampai jam 8", 600), ("jam 9 sampai 12", 180),
])
def test_a_session_may_cross_midnight(text, minutes):
    assert planner.lasting(text) == minutes


# Jadwal yang jamnya sudah pasti

def test_a_schedule_with_both_hours_is_recorded_as_said(desk):
    e = levian(desk, say="?")
    said = e.command("tolong buatin jadwal ngerjain tugas akhir dari jam 8 mlm sampe jam 3 pagi plis")
    row = only_task(desk)
    assert (row["title"], row["due"], row["lasts"]) == ("sesi ngerjain tugas akhir", "2026-12-31T20:00", 420)
    assert "20.00 sampai 03.00" in said["message"] and "tenggat" not in said["message"]


def test_repeating_the_hours_corrects_the_same_session(desk):
    e = levian(desk, say="?")
    e.command("tolong buatin jadwal ngerjain tugas akhir dari jam 8 mlm sampe jam 3 pagi plis")
    e.command("bukan gitu anjir, gw mau lu set jadwal dr jam 9 malem sampe jam 3 pagi fix bgt ngerjain revit, jgn ngawur lg")
    row = only_task(desk)
    assert (row["title"], row["due"], row["lasts"]) == ("sesi ngerjain revit", "2026-12-31T21:00", 360)
    e.command("SET MANUAL JAM 8 MALEM SAMPE JAM 3 PAGI GOBLOK, JGN KASIH USUL OTOMATIS")
    row = only_task(desk)
    assert (row["title"], row["due"], row["lasts"]) == ("sesi ngerjain revit", "2026-12-31T20:00", 420)


@pytest.mark.parametrize("again", ["bkn gt tolol jadwalny bkn cuma dicatat doang, susun jadwal dari jam 8 mlm sampe jm 3 pagi buat ngerjain revit", "lu budek y bknny dr jm 8 mlm sampe jm 3 pagi, tolol bgt jadwalny diatur ulang cepetn"])
def test_an_angry_correction_is_still_a_correction(desk, again):
    e = levian(desk, say="?")
    e.command("tolong buatin jadwal ngerjain tugas akhir dari jam 7.30 malam sampe jam 11 malam")
    e.command(again)
    row = only_task(desk)
    assert (row["due"], row["lasts"]) == ("2026-12-31T20:00", 420)


def test_hours_i_am_free_are_still_a_condition(desk):
    desk.memory.add_task("laporan kas", "", THURSDAY + timedelta(days=2))
    e = levian(desk, say="?")
    asked = e.command("jadwalin laporan kas, aku cuma bisa dari jam 8 malam sampai jam 10 malam")
    assert asked["status"] == "konfirmasi" and len(desk.memory.tasks()) == 1


def test_an_event_asked_for_with_a_clock_is_not_a_deadline(desk):
    e = levian(desk, ("tambah_tugas", "menyusun teks khotbah", {"waktu": "Minggu pukul 8 pagi"}))
    said = e.command("Mohon bantuan Levian untuk membuatkan jadwal menyusun teks khotbah hari Minggu besok pukul delapan pagi.")
    row = only_task(desk)
    assert row["title"].endswith("teks khotbah") and "antuan" not in row["title"] and row["due"] == "2027-01-03T08:00" and "tenggat" not in said["message"]


# Ralat dan pembatalan

def test_a_correction_moves_the_entry_just_made(desk):
    e = levian(desk, ("tambah_tugas", "susun teks khotbah", {"waktu": "tanggal 3"}))
    e.command("catat susun teks khotbah, tenggat tanggal 3")
    e.command("Mohon maaf Levian, maksud saya acara tersebut dijadwalkan pada tanggal 1 Januari 2027 pukul delapan pagi, bukan sebagai tugas dengan tenggat tanggal 3.")
    row = only_task(desk)
    assert row["due"] == "2027-01-01T08:00" and planner.is_event(row["title"], row["lasts"]) and "maaf" not in row["title"]


def test_the_wrong_one_is_dropped_before_the_new_one_is_made(desk):
    desk.memory.add_task("bantuan untuk teks", "", datetime(2027, 1, 3, 23, 59))
    e = levian(desk, ("tambah_tugas", "susun teks khotbah", {"waktu": "1 Januari 2027 pukul 8 pagi"}), ("tandai_selesai", "catatan yang salah tadi"))
    said = e.command("maksud saya hapus saja catatan yang salah tadi, dan tolong buatkan acara baru untuk menyusun teks khotbah pada tanggal 1 Januari 2027 pukul delapan pagi.")
    assert only_task(desk)["title"].endswith("susun teks khotbah") and "Mengumpulkan" not in said["message"]


def test_dropping_everything_asks_once_and_spares_what_came_later(desk):
    for n in range(3):
        desk.memory.add_task(f"catatan lama {n}", "", datetime(2027, 1, 3, 10 + n))
    e = levian(desk, ("tandai_selesai", "semua"))
    asked = e.command("hapus semua tugas yang ada")
    assert len(desk.memory.tasks()) == 3 and asked["options"][0]["label"] == "Coret semuanya"
    desk.memory.add_task("yang baru", "", datetime(2027, 1, 4, 9))
    e.choose(asked["options"][0]["token"])
    assert only_task(desk)["title"] == "yang baru"


# Hari dan tanggal yang tidak cocok

def test_a_weekday_that_does_not_match_the_date_is_asked(desk):
    found = settle(Guess("tambah_tugas", "laporan absensi", "Jumat 2 Januari 2027 pukul 10.00", source="otak"), "catat laporan absensi hari Jumat tanggal 2 Januari 2027 pukul 10.00", Scene(), desk.catalog, THURSDAY)
    assert isinstance(found, Question) and "Sabtu" in found.message and "Jumat" in found.message
    assert [c.when for c in found.options] == [datetime(2027, 1, 1, 10), datetime(2027, 1, 2, 10)]


def test_insisting_on_the_weekday_settles_it(desk):
    desk.memory.add_task("laporan absensi", "", datetime(2027, 1, 2, 10))
    e = levian(desk, ("tambah_tugas", "laporan absensi", {"waktu": "Jumat 2 Januari 2027"}))
    said = e.command("Mohon perbaiki, tenggat laporan absensi hari Jumat tanggal 2 Januari 2027 bukan Sabtu.")
    assert only_task(desk)["due"] == "2027-01-01T10:00" and "Sabtu" in said["message"]


def test_the_mismatch_may_sit_in_a_later_sentence():
    text = "Mohon maaf, yang saya maksudkan adalah hari Jumat, bukan Sabtu. Harap ubah tenggat menjadi Jumat tanggal 2 Januari 2027 pukul 10.00."
    named, dated, insists = timeparse.clash(text, THURSDAY)
    assert (named.day, dated.day, insists) == (1, 2, True)


@pytest.mark.parametrize("text", ["jumat 1 januari", "tanggal 2 januari", "jumat jam 10", "sabtu tanggal 2 januari 2027", "minggu besok"])
def test_dates_that_agree_are_left_alone(text):
    assert timeparse.clash(text, THURSDAY) is None


@pytest.mark.parametrize("answer, due", [("tenggatnya hari Jumat tanggal 2 Januari 2027 bukan Sabtu", "2027-01-01T10:00"), ("yang sabtu", "2027-01-02T10:00")])
def test_the_question_about_the_day_can_be_answered_by_typing(desk, answer, due):
    e = levian(desk, ("tambah_tugas", "laporan absensi", {"waktu": "Jumat 2 Januari 2027 pukul 10.00"}))
    assert e.command("catat laporan absensi dikirim hari Jumat tanggal 2 Januari 2027 pukul 10.00")["options"][0]["label"] == "Jumat, 1 Jan"
    e.command(answer)
    assert only_task(desk)["due"] == due


def test_correcting_the_date_of_the_last_entry_needs_no_name(desk):
    e = levian(desk, ("tambah_tugas", "laporan absensi", {"waktu": "tanggal 2 pukul 10.00"}))
    e.command("catat laporan absensi dikirim tanggal 2 pukul 10.00")
    e.command("Tolong ubah tanggalnya menjadi Jumat tanggal 2 Januari 2027 pukul 10.00 dan jangan diubah ke hari Sabtu.")
    assert only_task(desk)["due"] == "2027-01-01T10:00"


def test_an_event_is_never_spread_over_days(desk):
    desk.memory.add_task("sesi ngerjain revit", "", THURSDAY + timedelta(hours=1), 420)
    said = levian(desk, say="?").command("susun jadwal, revit butuh 5 jam")
    assert not desk.memory.blocks() and not said["confirm"] and "sesi ngerjain revit" in said["message"]


@pytest.mark.parametrize("text, target, title", [
    ("buatkan acara baru untuk menyusun teks khotbah besok pukul 8 pagi", "menyusun teks khotbah", "acara menyusun teks khotbah"), ("jadwalin potong rambut besok jam 3 sore", "potong rambut", "jadwal potong rambut"),
    ("jadwalin laporan kas dikumpul besok jam 3 sore", "laporan kas", "laporan kas"),
])
def test_what_is_asked_for_as_an_event_happens_at_its_hour(desk, text, target, title):
    found = settle(Guess("tambah_tugas", target, "besok", source="otak"), text, Scene(), desk.catalog, THURSDAY)
    assert found.text == title


# Nama folder, file, dan tempat menulis

def test_a_number_in_a_folder_name_may_stand_apart(tmp_path):
    known = [tmp_path / "NilaiSiswa" / n for n in ("Kelas10", "Kelas11")]
    for said in ("KELAS 11", "nilaisiswa kelas 11", "Kelas11 (NilaiSiswa)", "kelas11"):
        assert study.find_folders(said, "", known, {}) == [known[1]], said


def test_the_name_of_a_folder_opens_the_folder(desk, nothing_real, tmp_path):
    folder = tmp_path / "home/Documents/LabelBarcode"
    folder.mkdir()
    (folder / "Barcode_Paket.pdf").write_text("x")
    said = levian(desk, ("buka_file", "LabelBarcode")).command("BUKA LABELBARCODE")
    assert "folder LabelBarcode" in said["message"]


def test_opening_something_is_not_a_reminder(desk):
    found = settle(Guess("ingatkan", "bikin draf bab baru", "jam 8 malam", source="otak"), "buka draf bab baru dong", Scene(), desk.catalog, THURSDAY)
    assert isinstance(found, Command) and (found.action, found.text) == ("buka_file", "draf bab baru")


@pytest.mark.parametrize("text", ["Tulis di situ: Beras IR64 naik jadi 13500 per kilo.", "ketik di Word: Beras IR64 naik jadi 13500 per kilo"])
def test_text_meant_for_another_app_is_kept_and_said_so(desk, text):
    from levian.contracts import Plan

    step = completed(Plan(say="Berikut teksnya"), text, desk.catalog).steps[0]
    assert (step.action, step.where) == ("catat", "ketik") and step.target.startswith("Beras IR64")


def test_without_claude_the_named_app_is_opened_and_the_limit_is_said(desk, nothing_real, monkeypatch):
    from levian.actions import work

    monkeypatch.setattr(work, "has_claude", lambda: False)
    said = levian(desk, ("serahkan_ke_claude", "hitung harga jual pesanan"), say="Siap, aku bantu hitung sekarang.").command("tolong bantu hitung harga jual pesanan di excel ya")
    assert "Excel" in said["message"] and "belum bisa" in said["message"] and "Claude" not in said["message"]


def test_a_note_next_to_an_editor_says_who_has_to_type(desk, nothing_real):
    said = levian(desk, ("buka_app", "Excel"), ("catat", "stok beras masuk")).command("Buka Excel sekarang, catat stok beras masuk.")
    assert "tidak bisa mengetik di app lain" in said["message"]


# Kejujuran dan jawaban yang mengulang

def test_a_change_nobody_made_is_never_claimed():
    kept, cut = _honest("Siap, tenggat laporan sudah diubah jadi Jumat jam 10.00. Tidak ada Sabtu lagi!", False)
    assert cut and "diubah" not in kept


def test_the_same_answer_twice_says_so(desk):
    e = levian(desk, say="Laporan itu berkas berisi hasil kerja.")
    first = e.command("apa itu laporan kas")
    again = e.command("bukan itu maksudku, salah lagi kamu")
    assert first["message"] in again["message"] and "masih sama" in again["message"]


@pytest.mark.parametrize("year", [2020, 2040])
def test_a_conversation_keeps_one_clock(desk, year):
    desk.now = lambda: datetime(year, 5, 6, 9, 0)
    e = levian(desk, say="Laporan itu berkas berisi hasil kerja.")
    assert e.command("apa itu laporan kas")["chat"] == e.command("apa itu laporan kas")["chat"]


@pytest.mark.parametrize("text, only", [
    ("Terima kasih banyak atas bantuan Levian, semoga harinya menyenangkan.", True), ("makasih udah dibantu ya", True), ("thanks buat bantuannya", True),
    ("terima kasih banyak ya, sekarang tolong tutup excel", False), ("terima kasih, besok jam 8 rapat", False), ("makasih, laporan kas gimana?", False),
])
def test_thanks_alone_is_only_thanks(text, only):
    assert grateful(text) is only
