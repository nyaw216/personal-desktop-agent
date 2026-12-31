"""Akar kesalahan dari dua belas orang baru yang terakhir: singkatan yang belum pernah didaftar, folder di dalam folder, folder milik file terakhir, dan jawaban yang berulang."""

from datetime import datetime

import pytest

from levian.contracts import Command, Entry, Guess
from levian.router.resolve import _disebut
from levian.router.steps import Scene, settle
from levian.social import called, grateful, spelled
from levian.sources import study
from tests.test_strangers import office  # noqa: F401
from tests.test_understanding import levian

THURSDAY = datetime(2026, 12, 31, 19, 0)


@pytest.fixture
def desk(office):  # noqa: F811
    office.now = lambda: THURSDAY
    return office


def folder(tmp_path, *files):
    for f in files:
        path = tmp_path / "home/Documents" / f
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x")


# Singkatan dikenali dari bentuknya, bukan dari daftar

@pytest.mark.parametrize("typed, full", [
    ("bsk tlng ingetin stgh 5", "besok tolong ingetin jam setengah 5"), ("stengah 6 sore", "jam setengah 6 sore"), ("setgh 7", "jam setengah 7"), ("hri snin mlai jam 8", "hari senin mulai jam 8"), ("bntu cariin", "bantu cariin"),
    ("buka bab dua", "buka bab 2"), ("modul tiga sama semester satu", "modul 3 sama semester 1"), ("semua task besok", "semua tugas besok"), ("buka task manager", "buka task manager"),
])
def test_shorthand_is_read_from_its_consonants(typed, full):
    assert spelled(typed) == full


@pytest.mark.parametrize("text", [
    "buka klik stop print skrip draft plan brand", "krim wajah buat klien", "file bat sama but", "buka brosur grup blok A", "Buka PDF SBT", "cari tgs_snin.docx", "catat 'hri snin'", "putar track club drum", "buka vscode sama excel",
    "spek proyek klinik", "slide presentasi klien", "transkrip nilai", "buka chrm sama wrd", "standar kontrak kerja",
])
def test_real_words_and_names_are_never_respelled(text):
    assert spelled(text) == text


def test_the_name_may_stick_to_the_order():
    assert spelled("Levianbukakan jadwal") == "Levian bukakan jadwal" and spelled("leviannya mana") == "leviannya mana"
    assert called(spelled("Leviantolong buka word"))[0].startswith("tolong")


# Berterima kasih, sepanjang dan seformal apa pun

@pytest.mark.parametrize("text, only", [
    ("Baik, terima kasih atas bantuan Saudara hari ini.", True), ("Terima kasih kembali, Bapak asisten.", True), ("terima kasih atas laporan yang jelas tadi", True), ("makasih ya bu", True),
    ("terima kasih, tolong buka word", False), ("terima kasih atas bantuannya, sekarang catat rapat besok jam 9", False), ("makasih atas infonya, laporan kas di mana?", False),
])
def test_formal_thanks(text, only):
    assert grateful(text) is only


# Folder dan file

def test_a_folder_inside_another_folder(desk, nothing_real, tmp_path):
    folder(tmp_path, "DesainUndangan/Hardcover/Undangan_Rian.pdf", "DesainUndangan/Softcover/Undangan_Budi.pdf", "Arsip/Hardcover/lama.pdf")
    for said in ("buka folder hardcover yang di dalam folder desainundangan", "buka folder hardcover di desain undangan dong", "tolong buka folder hardcover yang ada di DesainUndangan"):
        opened = levian(desk, ("buka_folder", "DesainUndangan")).command(said)
        assert "folder Hardcover" in opened["message"] and nothing_real[-1][1].replace("\\", "/").endswith("DesainUndangan/Hardcover"), said


def test_what_comes_after_maksud_is_what_is_meant(desk, nothing_real, tmp_path):
    folder(tmp_path, "FotoKlien/a.pdf")
    e = levian(desk, ("buka_folder", "FotoKlien"))
    said = e.command("lemot amat sih, maksud gw folder FotoKlien")
    assert "folder FotoKlien" in said["message"]


def test_the_folder_of_the_last_file(desk, nothing_real, tmp_path):
    folder(tmp_path, "Skripsi/Bab2/Analisis_Gerakan_Pemuda.docx")
    e = levian(desk, ("buka_file", "analisis gerakan pemuda"))
    e.command("buka analisis gerakan pemuda")
    e.brain = None
    said = e.command("tunjukin foldernya aja deh")
    assert "folder Bab2" in said["message"] and nothing_real[-1][1].endswith("Bab2")


def test_a_file_without_a_reader_offers_its_folder(desk, nothing_real, tmp_path, monkeypatch):
    from levian.actions import work
    folder(tmp_path, "Desain/Undangan_Rian.cdr")

    def broken(path):
        error = OSError("tidak ada app")
        error.winerror = 1155
        raise error
    monkeypatch.setattr(work.os, "startfile", broken)
    said = levian(desk, ("buka_file", "undangan rian")).command("buka undangan rian")
    assert "belum punya app untuk membuka .cdr" in said["message"] and [o["label"] for o in said["options"]] == ["Buka folder Desain"]


def test_a_document_is_the_paper_not_the_notes(tmp_path):
    import os
    paper, notes = tmp_path / "Bab2/Analisis_Gerakan.docx", tmp_path / "Bab2/Catatan_Revisi.txt"
    paper.parent.mkdir()
    for n, f in enumerate((paper, notes)):
        f.write_text("x")
        os.utime(f, (1_700_000_000 + n * 1000,) * 2)
    files = [study.File(f, f.stat().st_mtime) for f in (paper, notes)]
    assert study.search("dokumen bab 2", files)[0].path == paper


def test_a_name_typed_without_spaces(tmp_path):
    path = tmp_path / "KertasKerja/Cash_Opname.xlsx"
    path.parent.mkdir()
    path.write_text("x")
    files = [study.File(path, 1.0)]
    assert study.search("kertaskerjacashopname", files) == files and study.named("kertaskerjacashopname", files[0])
    assert study.search("kertaskerjagudang", files) == []


def test_any_file_can_be_located_even_if_it_is_never_opened(desk, nothing_real, tmp_path):
    folder(tmp_path, "Foto/IMG_8821.cr3", "Foto/pasang.exe")
    from levian.actions import work
    assert "IMG_8821.cr3" in " ".join(work.find_file(desk, Command("cari_file", text="IMG_8821.cr3")).details)
    found = work.find_file(desk, Command("cari_file", text="pasang.exe"))
    assert "Foto" in found.message and [o[1].action for o in found.options] == ["buka_folder"]


def test_two_letters_name_an_app():
    lr, ps = Entry("lr", "Adobe Lightroom Classic", ("lightroom",)), Entry("ps", "Adobe Photoshop 2025", ("photoshop",))
    assert _disebut("buka lr dan ps", lr) and _disebut("buka lr dan ps", ps)
    assert not _disebut("janji dr gigi", Entry("dr", "Dropbox", ("dropbox",)))


# Jadwal

def test_a_formal_question_about_the_schedule(desk):
    e = levian(desk, say="?")
    said = e.command("Apakah Levian dapat membantu saya melihat jadwal kegiatan Ibu besok?")
    assert said["message"].startswith("Besok (Jumat, 1 Jan)")


def test_all_tasks_written_out_is_the_list(desk):
    found = settle(Guess("catat", "semua tugas besok", source="otak"), "tulis semua tugas besok", Scene(), desk.catalog, THURSDAY)
    assert isinstance(found, Command) and found.action == "cek_tugas"


def test_a_wish_for_rest_is_not_an_event(desk):
    e = levian(desk, say="?")
    e.command("bikinin jadwalku tapi malam ini mau istirahat")
    assert desk.memory.tasks() == []


def test_a_schedule_inside_a_document_is_a_file(desk):
    e = levian(desk, say="?")
    assert e._arrange("bukain jadwal platcab di dokumen jadwal") is None


# Tanpa Claude, dan jawaban yang berulang

def test_drafting_in_word_next_to_another_order(desk, nothing_real, monkeypatch):
    from levian.actions import work
    monkeypatch.setattr(work, "has_claude", lambda: False)
    said = levian(desk, ("buka_app", "Spotify"), ("serahkan_ke_claude", "susun draf laporan di Microsoft Word")).command("buka spotify lalu susun draf laporan di Microsoft Word")
    assert "Microsoft Word sudah terbuka" in said["message"] and "belum bisa kulakukan sendiri" in said["message"]


def test_repeating_an_answer_does_not_claim_a_mistake(desk):
    e = levian(desk, say="Laporan itu berkas berisi hasil kerja.")
    first = e.command("apa itu laporan kas")
    again = e.command("masih itu juga ya jawabannya")
    assert first["message"] in again["message"] and "masih sama" in again["message"] and "salah tangkap" not in again["message"]


# Yang tersisa sesudah obrolannya diputar ulang dengan otak asli

def test_a_note_never_beats_the_paper_it_sits_beside(tmp_path):
    import os
    paper, notes = tmp_path / "Skripsi/Bab2/Analisis_Gerakan.docx", tmp_path / "Skripsi/Bab2/Catatan_Revisi.txt"
    paper.parent.mkdir(parents=True)
    for n, f in enumerate((paper, notes)):
        f.write_text("x")
        os.utime(f, (1_700_000_000 + n * 1000,) * 2)
    files = [study.File(f, f.stat().st_mtime) for f in (paper, notes)]
    assert study.search("bab 2 skripsi", files)[0].path == paper
    assert study.search("catatan revisi bab 2", files)[0].path == notes


def test_an_unknown_app_name_may_be_a_file(desk, nothing_real, tmp_path):
    folder(tmp_path, "Keuangan Kafe/Laporan_Bulanan_Oktober.xlsx")
    said = levian(desk, ("buka_app", "Microsoft Excel, laporan bulanan oktober")).command("tolong bukain excel laporan bulanan oktober ya")
    assert "Laporan_Bulanan_Oktober.xlsx" in said["message"] and "tidak menemukan" not in said["message"]


@pytest.mark.parametrize("text", ["kertaskerjacashopname", "Levianbukakankertaskerjacashopname"])
def test_a_joined_file_name_is_not_searched_on_the_web(desk, nothing_real, tmp_path, text):
    folder(tmp_path, "Kertas_Kerja/Cash_Opname.xlsx")
    said = levian(desk, ("cari_web", "kertaskerjacashopname")).command(text)
    assert "Cash_Opname.xlsx" in said["message"], said["message"]


def test_listing_every_task_needs_no_brain(desk):
    e = levian(desk, say="Belum jelas.")
    said = e.command("tulis semua task besok")
    assert "Belum jelas" not in said["message"] and "tugas" in said["message"].lower()


def test_an_empty_list_is_said_plainly_even_twice(desk):
    e = levian(desk, say="?")
    first = e.command("tolong jadwalkan semua tugasku, malam ini mau istirahat")
    again = e.command("maksudku tolong jadwalkan tugasku tapi malam ini istirahat")
    assert "Daftar tugasmu masih kosong" in first["message"]
    assert "Daftar tugasmu masih kosong" in again["message"] and "harus berubah" not in again["message"]


@pytest.mark.parametrize("typed, full", [
    ("besok ingetin setengah 5 ya mau latihan", "besok ingetin jam setengah 5 ya mau latihan"), ("setengah 8 malam rapat", "jam setengah 8 malam rapat"), ("bsk stgh 9 sarapan", "besok jam setengah 9 sarapan"), ("rapat setengah 10", "rapat jam setengah 10"),
    ("jam setengah 5 sore", "jam setengah 5 sore"), ("pukul setengah 5", "pukul setengah 5"), ("besok kerjain setengah 5 soal", "besok kerjain setengah 5 soal"), ("setengah jam lagi", "setengah jam lagi"), ("cetak setengah 10 halaman", "cetak setengah 10 halaman"),
    ("jam 4 sampai setengah 6 sore", "jam 4 sampai jam setengah 6 sore"), ("besok setengah 20 orang datang", "besok setengah 20 orang datang"),
])
def test_half_past_without_the_word_jam(typed, full):
    assert spelled(typed) == full
