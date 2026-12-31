"""Akar kesalahan yang ditemukan dari 12 orang baru: browser yang disebut, nomor bab, nama tugas, dan isi kegiatan."""

import json
from datetime import datetime, timedelta

import pytest

from levian import planner, routines
from levian.actions import desktop, work
from levian.contracts import Command, Entry, Guess, Plan
from levian.router.resolve import through
from levian.router.steps import Scene, completed, settle
from levian.social import parting, spelled
from levian.sources import study
from tests.test_strangers import office  # noqa: F401
from tests.test_understanding import levian


@pytest.fixture
def edged(office):  # noqa: F811
    office.catalog.app.append(Entry("edge", "Microsoft Edge", ("edge",)))
    return office


# Browser yang disebut

@pytest.mark.parametrize("text", [
    "cari farmakologi di edge", "gunakan browser edge untuk mencari farmakologi", "kenapa di chrome? cari farmakologi di edge", "cari di edge bukan di chrome",
    "gw minta di edge bukan di chrome", "jangan di chrome, di edge aja", "tutup chrome terus pake edge buat cari farmakologi",
])
def test_the_browser_the_user_named_wins(edged, text):
    assert through(text, edged.catalog)[1].id == "edge"


def test_a_site_without_an_address_is_searched_in_the_named_browser(edged):
    found = settle(Guess("buka_situs", "farmakologi veteriner", source="otak"), "buka farmakologi veteriner di edge sekarang", Scene(), edged.catalog, datetime(2026, 12, 31, 19))
    assert (found.action, found.text, found.using.id) == ("cari_web", "farmakologi veteriner", "edge")


def test_the_browser_opened_for_a_search_is_the_one_that_searches(edged):
    plan = completed(Plan(steps=(Guess("buka_app", "Microsoft Edge", source="otak"), Guess("cari_web", "farmakologi", source="otak"))), "buka microsoft edge dan cari farmakologi", edged.catalog)
    assert [s.action for s in plan.steps] == ["cari_web"]
    found = settle(plan.steps[0], "buka microsoft edge dan cari farmakologi", Scene(), edged.catalog, datetime(2026, 12, 31, 19))
    assert found.using.id == "edge"


def test_other_apps_opened_next_to_a_search_stay(edged):
    plan = completed(Plan(steps=(Guess("buka_app", "Spotify", source="otak"), Guess("cari_web", "farmakologi", source="otak"))), "buka spotify dan cari farmakologi", edged.catalog)
    assert [s.action for s in plan.steps] == ["buka_app", "cari_web"]


# File bernomor dan berakhiran

@pytest.fixture
def thesis(tmp_path):
    for name in ("Skripsi/Revisi/Bab_1.docx", "Skripsi/Revisi/Bab_4.docx", "Skripsi/data.xlsx", "Tanah/Bab_4.docx"):
        path = tmp_path / "Documents" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x")
    return [study.File(p, p.stat().st_mtime) for p in (tmp_path / "Documents").rglob("*.*")]


@pytest.mark.parametrize("query, first", [("bab 4 skripsi", "Skripsi/Revisi/Bab_4.docx"), ("bab 1 skripsi", "Skripsi/Revisi/Bab_1.docx"), ("bab 4 tanah", "Tanah/Bab_4.docx"), ("data skripsi", "Skripsi/data.xlsx")])
def test_numbers_and_outer_folders_count(thesis, query, first):
    assert study.search(query, thesis)[0].path.as_posix().endswith(first)


@pytest.mark.parametrize("asked, there, right", [("bab 4 skripsi", "Bab_1.docx", False), ("bab 4 skripsi", "Bab_4.docx", True), ("data_peminjam.xlsx", "Data_Peminjam.docx", False), ("data_peminjam.doc", "Data_Peminjam.docx", True), ("proposal lomba", "Proposal Lomba 2.docx", True)])
def test_a_near_miss_is_not_the_file(tmp_path, asked, there, right):
    path = tmp_path / "Documents/Skripsi" / there
    path.parent.mkdir(parents=True)
    path.write_text("x")
    assert study.exactly(asked, study.File(path, 0)) is right


def test_another_type_is_offered_instead_of_opened(office, nothing_real):  # noqa: F811
    folder = study.spot("Documents") / "Laporan"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "Data_Peminjam.docx").write_text("x")
    shown = work.open_file(office, Command("buka_file", text="Data_Peminjam.xlsx"))
    assert "Data_Peminjam.xlsx" in shown.message and "tidak ada" in shown.message.lower() and shown.options[0][0] == "Data_Peminjam.docx" and shown.proof is None


# Lagu

@pytest.mark.parametrize("text, song", [("setelin lagu dewa 19 di spotify", "dewa 19"), ("eh tolong puterin lagu galau dongs", "galau")])
def test_playing_a_song_is_not_a_volume(office, text, song):  # noqa: F811
    plan = completed(Plan(steps=(Guess("atur_suara", "turun", source="otak"),)), text, office.catalog)
    assert [(s.action, s.target) for s in plan.steps] == [("putar_lagu", song)]


def test_music_without_a_title_opens_the_player(office):  # noqa: F811
    plan = completed(Plan(steps=(Guess("atur_suara", "turun", source="otak"),)), "tolong setelin lagu dongs di spotify", office.catalog)
    assert [(s.action, s.target) for s in plan.steps] == [("buka_app", "Spotify")]


def test_turning_the_music_down_stays_a_volume(office):  # noqa: F811
    plan = completed(Plan(steps=(Guess("atur_suara", "turun", source="otak"),)), "setel lagunya lebih pelan dong", office.catalog)
    assert [s.action for s in plan.steps] == ["atur_suara"]


# Nama tugas di sekitar permintaan jadwal

@pytest.mark.parametrize("text", [
    "Makasih Levian. Nah, sekarang tolong buatin jadwal buat ngerjain draf orasi ya, targetnya besok pagi selesai.",
    "oke sip. tolong susun jadwal buat draf orasi dong, deadlinenya besok pagi",
])
def test_the_task_is_named_after_the_work_not_the_chatter(office, text):  # noqa: F811
    e = levian(office)
    asked = e._without_request(text)
    assert "draf orasi" in asked and not any(w in asked.lower() for w in ("makasih", "levian", "nah", "sip", "jadwal"))


def test_a_complaint_about_the_title_is_not_a_question_about_hours(office):  # noqa: F811
    from levian.scheduling import _WHY_SO, _WHY_THERE
    said = "Lho, kok judul tugasnya jadi kalimat saya? Hapus jadwal tadi, terus buat ulang buat besok jam 07.00 pagi."
    assert not _WHY_SO.search(said) and not _WHY_THERE.search(said)
    assert _WHY_SO.search("kok skripsi lama banget?") and _WHY_THERE.search("kenapa ditaruh besok pagi?")


# Pengingat

def test_a_reminder_for_something_on_the_agenda_uses_its_hour(office):  # noqa: F811
    day = office.now().replace(hour=10, minute=0, second=0, microsecond=0) + timedelta(days=1)
    office.memory.add_task("telepon klien", "", day, 0)
    shown = work.remind(office, Command("ingatkan", text="telepon klien", when=day.replace(hour=9), where="hari"))
    assert "10.00" in shown.message and office.memory.card(shown.proof)["at"].endswith("10:00:00")


def test_an_hour_invented_by_the_brain_is_not_used(office):  # noqa: F811
    now = datetime(2026, 12, 31, 19)
    found = settle(Guess("ingatkan", "telepon klien", time="besok 19.00", source="otak"), "besok pas telepon klien ingetin ya", Scene(), office.catalog, now)
    assert found.when == datetime(2027, 1, 1, 9) and found.where == "hari"
    kept = settle(Guess("ingatkan", "telepon klien", time="besok jam 7 malam", source="otak"), "besok jam 7 malam ingetin telepon klien", Scene(), office.catalog, now)
    assert kept.when == datetime(2027, 1, 1, 19) and not kept.where


@pytest.mark.parametrize("title", ["telepon klien", "jemput adik", "nelpon bank"])
def test_calls_and_pickups_happen_at_their_hour(title):
    assert planner.is_event(title)


# Mengajari dan bertanya isinya

def test_a_package_described_as_a_question_is_a_lesson(office):  # noqa: F811
    e = levian(office, ("buka_app", "Adobe Illustrator 2025, Spotify"))
    asked = e.command("bisa bantu gak buat bikin paket kerjaan pas mau gambar? isinya buka illustrator sama spotify, tapi gue gatau caranya ajarin dong")
    assert asked["status"] == "konfirmasi" and "gambar" in asked["message"] and asked["details"] == ["Adobe Illustrator 2025", "Spotify"]


def test_a_nickname_the_rules_do_not_know_is_left_to_the_brain(office):  # noqa: F811
    e = levian(office, ("ingat_kegiatan", "mau nggambar", {"dengan": "Adobe Illustrator 2025, Spotify"}))
    asked = e.command("gue mau lo inget kalau tiap gue bilang 'mau nggambar', lo langsung bukain ilstr sama spotify")
    assert asked["status"] == "konfirmasi" and set(asked["details"]) == {"Adobe Illustrator 2025", "Spotify"}


def test_an_app_nobody_named_never_joins_a_lesson(office):  # noqa: F811
    e = levian(office, ("ingat_kegiatan", "mau nggambar", {"dengan": "Discord, Spotify"}))
    asked = e.command("gue mau lo inget kalau tiap gue bilang 'mau nggambar', lo langsung bukain ilstr sama spotify")
    assert "Discord" not in json.dumps(asked["details"])


@pytest.mark.parametrize("text", ["coba ingetin gue isinya apa aja paket 'mau menggambar'?", "gue nanya isinya apa, bukan disuruh buka. isinya apa aja paket 'mau menggambar' itu?", "mode mau menggambar itu buka apa aja sih?"])
def test_asking_what_an_activity_holds_opens_nothing(office, nothing_real, text):  # noqa: F811
    office.memory.save_routine(routines.phrase_key("mau menggambar"), "mau menggambar", [("app", "ai", "Adobe Illustrator 2025"), ("app", "spotify", "Spotify")])
    shown = levian(office, ("buka_app", "Adobe Illustrator 2025, Spotify")).command(text)
    assert "Adobe Illustrator 2025" in shown["message"] and "Spotify" in shown["message"] and not shown["steps"]


# Folder bawaan Windows

@pytest.mark.parametrize("said, name", [("downloads", "Downloads"), ("Documents", "Documents"), ("desktop", "Desktop"), ("folder unduhan", "Downloads"), ("dokumen", "Documents")])
def test_the_folders_every_laptop_has_are_known(office, said, name):  # noqa: F811
    study.spot("Desktop").mkdir(parents=True, exist_ok=True)
    found = desktop.locate(office, Command("buka_folder", text=said), f"buka folder {said}")
    assert isinstance(found, Command) and found.items[0].label == name


def test_a_folder_inside_downloads_is_not_downloads_itself(office):  # noqa: F811
    (study.spot("Downloads") / "Foto").mkdir(parents=True, exist_ok=True)
    assert desktop.locate(office, Command("buka_folder", text="foto", where="downloads")).items[0].label == "Foto"


def test_explorer_is_where_a_file_lives_not_what_opens_it(office):  # noqa: F811
    office.catalog.app.append(Entry("explorer", "File Explorer", ("explorer",)))
    assert settle(Guess("buka_file", "rekap_januari.xlsx", source="otak"), "buka rekap_januari.xlsx di file explorer", Scene(), office.catalog, office.now()).using is None


# Permintaan di balik gerutuan dan basa-basi

@pytest.mark.parametrize("text", ["woy levian buka discord sekarang, lemot amat ni laptop", "hei lev tolong buka discord dong, laptopnya lemot"])
def test_grumbling_after_an_order_does_not_hide_it(office, text):  # noqa: F811
    plan = completed(Plan(steps=(Guess("cek_laptop", source="otak"),)), text, office.catalog)
    assert [(s.action, s.target) for s in plan.steps] == [("cek_laptop", ""), ("buka_app", "Discord")]


@pytest.mark.parametrize("title, clean", [("Tolong untuk stok obat", "stok obat"), ("mohon kirim laporan", "kirim laporan"), ("untuk rapat BEM", "rapat BEM"), ("buat laporan", "buat laporan")])
def test_politeness_is_not_part_of_a_title(office, title, clean):  # noqa: F811
    found = settle(Guess("tambah_tugas", title, time="besok jam 8", source="otak"), f"{title} besok jam 8", Scene(), office.catalog, office.now())
    assert found.text == clean


def test_a_note_with_a_time_offers_a_reminder(office):  # noqa: F811
    shown = work.note(office, Command("catat", text="beli sabun besok pagi"))
    assert shown.options and shown.options[0][1].action == "ingatkan" and not work.note(office, Command("catat", text="ide lomba: aplikasi kasir")).options


def test_a_note_meant_for_another_app_says_where_it_went(office):  # noqa: F811
    office.catalog.app.append(Entry("sticky", "Sticky Notes", ("sticky notes",)))
    found = settle(Guess("catat", "beli sabun", source="otak"), "buatkan catatan di sticky notes: beli sabun", Scene(), office.catalog, office.now())
    assert "Sticky Notes" in work.note(office, found).message


def test_the_quoted_name_in_a_schedule_request_is_the_task(office):  # noqa: F811
    asked = levian(office)._without_request("Hapus jadwal tadi, terus buat ulang jadwal ngerjain 'Draf Orasi' buat besok jam 07.00 pagi. Bisa?")
    assert asked.startswith("catat Draf Orasi besok") and "07.00" in asked


def test_a_package_is_a_lesson_even_when_the_brain_only_chats(office):  # noqa: F811
    asked = levian(office, say="Aku tidak bisa mengajari.").command("bisa bantu bikin paket kerjaan pas mau gambar? isinya buka ilstr sama spotify, tapi gue gatau caranya")
    assert asked["status"] == "konfirmasi" and set(asked["details"]) == {"Adobe Illustrator 2025", "Spotify"}


def test_dictated_text_is_kept_even_when_only_the_app_was_opened(office):  # noqa: F811
    plan = completed(Plan(steps=(Guess("buka_app", "Spotify", source="otak"),)), "buatkan catatan di spotify, tuliskan: Beli sabun besok pagi.", office.catalog)
    assert [(s.action, s.target) for s in plan.steps][0] == ("catat", "Beli sabun besok pagi")


def test_a_deadline_said_twice_is_not_a_condition(office):  # noqa: F811
    at = office.now().replace(hour=7, minute=0, second=0, microsecond=0) + timedelta(days=1)
    office.memory.add_task("Draf Orasi", "", at, 0)
    e = levian(office)
    assert e._due_aside("buat ulang jadwal ngerjain 'Draf Orasi' buat besok jam 07.00 pagi") == "buat ulang jadwal ngerjain 'Draf Orasi'"
    assert e._due_aside("jadwalin draf orasi, besok jam 9 aku kuliah") == "jadwalin draf orasi, besok jam 9 aku kuliah"


@pytest.mark.parametrize("typed, full", [("kok g kebuka", "kok gak kebuka"), ("buka drive g dong", "buka drive g dong"), ("gula 500 g sama telur", "gula 500 g sama telur")])
def test_a_lonely_g_is_a_no(typed, full):
    assert spelled(typed) == full


@pytest.mark.parametrize("text", ["lah kok g ada file-nya? coba cek lgi deh, g muncul nih di layar", "lah kok g kebuka? lo beneran udh buka blm?? cek lg dong"])
def test_not_seeing_the_file_reopens_it_instead_of_reading_the_temperature(office, nothing_real, text):  # noqa: F811
    e = levian(office, ("buka_file", "rekap_januari.xlsx"))
    assert "Rekap_Januari.xlsx" in e.command("buka file rekap_januari.xlsx")["message"]
    e.brain = levian(office, ("cek_laptop", "")).brain
    assert "Rekap_Januari.xlsx" in e.command(text)["message"]


def test_typing_into_another_app_is_refused_with_the_text_kept(office):  # noqa: F811
    said = levian(office, say="busi vario - 2 pcs").command("KETIK: 'busi vario - 2 pcs' di situ.")
    assert "tidak bisa mengetik" in said["message"] and "busi vario - 2 pcs" in work.notes(office)[-1]


def test_please_do_not_disturb_is_a_goodbye():
    assert parting("Makasih ya Levian! 🌸 Sekarang aku mau fokus kerja dulu ya, jangan diganggu dulu kecuali aku panggil. 🌿")


def test_work_done_in_excel_can_be_scheduled(office):  # noqa: F811
    from levian.scheduling import _on_paper
    text = "tolong buatkan jadwal untuk saya mengerjakan laporan di Microsoft Excel besok pagi pukul 08.00"
    assert not _on_paper(text) and _on_paper("bikin jadwal piket di excel") and _on_paper("buka file jadwal kuliah")
    assert levian(office)._without_request(text).startswith("catat acara sesi")


def test_a_habit_that_opens_nothing_is_not_a_lesson(office):  # noqa: F811
    said = levian(office, ("ingat_kegiatan", "tolak ngetik")).command("besok lagi kalau gw suruh nulis, langsung bilang ga bisa ya")
    assert "belum bisa" in said["message"] and not said["confirm"]


def test_a_misspelled_folder_written_as_one_word(tmp_path):
    (tmp_path / "DataPasien").mkdir()
    assert study.find_folders("dapasien", "", [tmp_path / "DataPasien"], {}) == [tmp_path / "DataPasien"]
