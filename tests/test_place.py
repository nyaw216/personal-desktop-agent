"""Tempat yang disebut user mengunci pencarian, dan ucapan otak tidak pernah menggantikan tindakan."""

from datetime import datetime, timedelta

import pytest

from levian.actions import desktop, launch, work
from levian.actions.base import place
from levian.contracts import Command, Entry, Guess, Item, Question
from levian.engine import _honest, _promises
from levian.router.steps import Scene, settle
from levian.sources import apps, study
from levian.sources.win import Window
from tests.test_engine import SURE, UNSURE, Brain, FixedRouter, engine


@pytest.fixture
def campus(ctx, tmp_path):
    """Dua mata kuliah; hanya NLP yang punya folder Materi."""
    home = tmp_path / "home/Documents/Semester 5"
    for name in ("Pemrosesan Bahasa Alami/Materi", "Jaringan Komputer/Topologi", "Jaringan Komputer/Laporan Praktikum"):
        (home / name).mkdir(parents=True)
    (home / "Jaringan Komputer/modul 7 routing.pdf").write_text("x")
    (home / "Pemrosesan Bahasa Alami/laporan tokenisasi.docx").write_text("x")
    ctx.courses = {"nlp": home / "Pemrosesan Bahasa Alami", "jarkom": home / "Jaringan Komputer"}
    ctx.catalog.matkul = [Entry("nlp", "Pemrosesan Bahasa Alami", ("nlp",)), Entry("jarkom", "Jaringan Komputer", ("jarkom",))]
    ctx.projects, ctx.catalog.proyek = {}, []
    return ctx


@pytest.mark.parametrize("text,opened", [
    ("materi jaringan komputer", "Jaringan Komputer"), ("materi nlp", "Materi"), ("topologi jarkom semester 5", "Topologi"), ("folder matkul jarkom", "Jaringan Komputer"),
])
def test_named_course_locks_the_folder(campus, text, opened):
    found = desktop.locate(campus, Command("buka_folder", text=text))
    assert not isinstance(found, Question) and found.items[0].label == opened


def test_missing_subfolder_is_admitted_and_contents_are_listed(campus):
    cmd = desktop.locate(campus, Command("buka_folder", text="materi", where="jarkom"))
    outcome = desktop.open_folder(campus, cmd)
    assert "tidak ada folder \"materi\"" in outcome.message and "Topologi" in " ".join(outcome.details)


def test_two_courses_lock_nothing(campus):
    assert place(campus, "nlp sama jarkom")[0] is None


def test_wrong_file_is_never_opened_just_because_the_course_matches(campus, nothing_real):
    outcome = work.open_file(campus, Command("buka_file", text="laporan akhir jaringan komputer"))
    assert not nothing_real and outcome.proof is None and outcome.options and "laporan akhir" in outcome.message
    assert all("tokenisasi" not in d for d in outcome.details)


def test_file_search_stays_in_the_named_course(campus):
    rows = " ".join(work.find_file(campus, Command("cari_file", text="pdf jarkom")).details)
    assert "routing" in rows and "tokenisasi" not in rows


def test_no_task_tonight_does_not_mean_no_task(ctx):
    ctx.now = lambda: datetime(2026, 12, 31, 19)
    ctx.memory.add_task("Laporan Jarkom", "", datetime.now() + timedelta(days=400))
    outcome = work.list_tasks(ctx, Command("cek_tugas", when=ctx.now() + timedelta(hours=1)))
    assert "Laporan Jarkom" in " ".join(outcome.details) and "yang tercatat" not in outcome.message


@pytest.mark.parametrize("say", [
    "Oke, aku bukin lagi yang IMK.", "Oke, Steam kucoba tutup sekarang.", "Nanti aku kasih tahu berapa yang dipakai Excel.", "Aku langsung cek library-nya, bro.", "Oke, aku sudah aktifkan mode Jangan Ganggu.",
    "Levian bakal listin semua file di folder Materi.",
])
def test_promises_are_recognised(say):
    assert _promises(say)


@pytest.mark.parametrize("say", [
    "Aku tidak bisa membaca isi Steam.", "Aku bisa bukakan situsnya, atau mengingatkan di jam tertentu.", "Kalau mau, aku buka Steam-nya.", "RAM itu meja kerja: cepat, tapi isinya hilang.", "Mau kubukakan sekarang?",
])
def test_offers_and_answers_are_not_promises(say):
    assert not _promises(say)


class Stubborn(Brain):
    """Berjanji dulu, baru mengisi langkah setelah ditegur."""
    def plan(self, text, scene="", *_, **__):
        self.calls += 1
        self.answer = {"maksud": "Tutup Spotify.", "langkah": [{"aksi": "tutup_app", "target": "Spotify"}] if "Catatan:" in scene else [], "jawab": "Oke, Spotify kututup sekarang."}
        return super().plan(text)


def test_promise_without_a_step_is_sent_back_once(ctx, monkeypatch):
    monkeypatch.setattr(work.win, "windows", lambda: [Window(1, "Spotify", 6)])
    monkeypatch.setattr(work.win, "processes", lambda: {6: ctx.apps["spotify"].exe})
    e = engine(ctx, Guess("tanya", confidence=UNSURE))
    e.brain = Stubborn()
    reply = e.command("udahan dengerin musiknya, tutup spotify")
    assert reply["confirm"], reply


def test_promise_that_stays_empty_is_not_shown(ctx):
    reply = engine(ctx, Guess("tanya", confidence=UNSURE), {"maksud": "x", "langkah": [], "jawab": "Oke, aku cek library Steam sekarang."}).command("ada update ga di library gue?")
    assert "cek library" not in reply["message"] and "Belum ada yang kukerjakan" in reply["message"]


def test_brain_talk_never_replaces_the_checked_result():
    say, dropped = _honest("Tenang, pasti keburu! Aku buka foldernya di Chrome ya. Istirahat jam 21.00, ya.", True)
    assert dropped and "Chrome" not in say and "pasti keburu" in say and "21.00" not in say  # jam juga keterangan, bukan semangat
    assert "21.00" in _honest("Tidur jam 21.00 saja, biar segar.", False)[0]


@pytest.mark.parametrize("text,target", [("tutup semua jendela folder yang kebuka", "semua"), ("tutup folder tadi dong", "folder"), ("close file explorer", "File Explorer")])
def test_closing_folder_windows_never_touches_apps(ctx, text, target):
    ctx.catalog.app.append(Entry(apps.EXPLORER, "File Explorer", ("explorer", "jendela folder")))
    scene = Scene((Item("app", "chrome", "Google Chrome"), Item("app", apps.EXPLORER, "File Explorer")))
    found = settle(Guess("tutup_app", target, source="otak"), text, scene, ctx.catalog, ctx.now())
    assert isinstance(found, Command) and [i.label for i in found.items] == ["File Explorer"]


def test_only_folder_windows_of_explorer_are_closed(ctx, monkeypatch):
    ctx.apps |= {apps.EXPLORER: apps.windows_pages()[apps.EXPLORER]}
    monkeypatch.setattr(work.win, "windows", lambda: [Window(1, "Program Manager", 8), Window(2, "Materi", 8, folder=True)])
    monkeypatch.setattr(work.win, "processes", lambda: {8: r"c:\windows\explorer.exe"})
    assert [w.handle for w in launch._closable(ctx, [ctx.apps[apps.EXPLORER]])] == [2]


def test_settings_page_opens_by_its_own_address(ctx, nothing_real):
    page = "ms-settings:quiethours"
    ctx.apps |= apps.windows_pages()
    launch.open_apps(ctx, Command("buka_app", (Item("app", page, "Setelan Jangan Ganggu"),)))
    assert ("startfile", page) in nothing_real


def test_song_title_comes_from_spotify_only(ctx, monkeypatch):
    monkeypatch.setattr(work.win, "windows", lambda: [Window(1, "Kode OTP 1234 - Gmail - Google Chrome", 5), Window(2, "Tulus - Hati-Hati di Jalan", 6)])
    monkeypatch.setattr(work.win, "processes", lambda: {5: ctx.apps["chrome"].exe, 6: ctx.apps["spotify"].exe})
    assert launch.playing(ctx) == "Tulus - Hati-Hati di Jalan"


def test_long_message_does_not_become_a_file_name(ctx):
    ctx.catalog.matkul, ctx.courses = [Entry("basdat", "Basis Data", ("basdat",))], {}
    text = "eh sori lev btw tadi excelnya udah kebuka kan, mending buka folder matkul basis data sekarang gw mau copy script buat tugas yang word tadi"
    found = settle(Guess("buka_proyek", "basis data", source="otak"), text, Scene(), ctx.catalog, ctx.now())
    assert isinstance(found, Command) and found.action == "buka_proyek"


def test_sure_router_still_skips_the_brain(ctx):
    local = Brain()
    e = engine(ctx, Guess("cek_tugas", confidence=SURE))
    e.router, e.brain = FixedRouter(Guess("cek_tugas", confidence=SURE)), local
    e.command("ada tugas apa")
    assert local.calls == 0


def test_full_file_name_wins_over_the_course_name(campus, tmp_path):
    (campus.courses["nlp"] / "catatan nlp.md").write_text("x")
    assert work._look(campus, "catatan nlp.md di pemrosesan bahasa alami")[0][0].path.name == "catatan nlp.md"
    assert work._look(campus, "nlp.md")[0][0].path.name == "catatan nlp.md"


def test_searching_a_name_that_only_folders_have_offers_the_folder(campus):
    outcome = work.find_file(campus, Command("cari_file", text="Praktikum"))
    assert outcome.options and outcome.options[0][1].action == "buka_folder"


def test_same_task_moves_its_deadline_instead_of_doubling(ctx):
    ctx.now = datetime.now
    first, second = datetime.now() + timedelta(days=1), datetime.now() + timedelta(days=5)
    for due in (first, second):
        work.add_task(ctx, Command("tambah_tugas", text="Prototype IMK", when=due))
    assert [t["due"] for t in ctx.memory.tasks()] == [second.isoformat(timespec="minutes")]


def test_task_can_be_struck_from_the_list_but_files_cannot(ctx):
    ctx.memory.add_task("Prototype IMK", "", datetime.now() + timedelta(days=1))
    found = settle(Guess("tandai_selesai", "Prototype IMK", source="otak"), "hapus tugas prototype imk dari daftar", Scene(), ctx.catalog, ctx.now())
    assert isinstance(found, Command) and "kucoret" in work.finish(ctx, found).message and not ctx.memory.tasks()
    assert isinstance(settle(Guess("serahkan_ke_claude", "hapus file laporan", source="otak"), "hapus file laporan", Scene(), ctx.catalog, ctx.now()), Question)


def test_invented_deadline_is_never_stored(ctx):
    found = settle(Guess("tambah_tugas", "Tubes Basis Data", "besok", source="otak"), "hitung lagi yang benar, ada tubes basis data juga", Scene(), ctx.catalog, ctx.now(), alone=False)
    assert isinstance(found, Question)


@pytest.mark.parametrize("text,target", [("tutup pdf-nya dong", "Adobe Acrobat Reader"), ("tutup heuristik nielsen.pdf", "heuristik nielsen.pdf"), ("tutup file yang kebuka tadi", "file")])
def test_a_file_levian_opened_can_be_closed_again(ctx, text, target):
    scene = Scene((Item("app", "chrome", "Google Chrome"),), recent=(Item("app", "spotify", "Spotify"), Item("jendela", "heuristik nielsen", "file heuristik nielsen.pdf")))
    found = settle(Guess("tutup_app", target, source="otak"), text, scene, ctx.catalog, ctx.now())
    assert isinstance(found, Command) and [i.kind for i in found.items] == ["jendela"]


def test_a_file_in_a_browser_tab_does_not_take_the_browser_down(ctx, monkeypatch):
    monkeypatch.setattr(work.win, "windows", lambda: [Window(1, "subnetting.pdf - Google Chrome", 5)])
    monkeypatch.setattr(work.win, "processes", lambda: {5: r"c:\apps\chrome\chrome.exe"})
    with pytest.raises(work.ActionError, match="tab"):
        launch.preview_close(ctx, Command("tutup_app", (Item("jendela", "subnetting", "file subnetting.pdf"),)))


@pytest.mark.parametrize("text,wanted", [("kecilkan ke volume 20, berisik", "20"), ("volumenya 35 aja", "35"), ("kecilin dikit", "turun")])
def test_spoken_number_beats_a_vague_direction(ctx, text, wanted):
    assert settle(Guess("atur_suara", "turun", source="otak"), text, Scene(), ctx.catalog, ctx.now()).text == wanted


def test_work_files_live_in_documents_too(ctx, tmp_path):
    """Laptop tanpa folder kuliah: dokumen kerja biasanya langsung di Documents."""
    (tmp_path / "home/Documents/Keuangan/2026").mkdir(parents=True)
    (tmp_path / "home/Documents/Keuangan/2026/rekap pajak november.xlsx").write_text("x")
    ctx.courses, ctx.catalog.matkul = {}, []
    assert [f.path.name for f in work.find_file(ctx, Command("cari_file", text="rekap pajak")).proof] == ["rekap pajak november.xlsx"]


def test_a_file_seen_from_two_places_is_listed_once(campus):
    found = [f.path for f in work._files(campus)]
    assert len(found) == len(set(found)) == 2


@pytest.mark.parametrize("folders, expected", [
    (["Documents/Semester 4", "Documents/Semester 5"], "Documents/Semester 5"),
    (["Desktop/Kuliah/Smt 3", "Desktop/Kuliah/smt 2"], "Desktop/Kuliah/Smt 3"),
    (["Documents/semester_6_TI/Kalkulus"], "Documents/semester_6_TI"),
    (["Documents/Tugas Sekolah/Matematika", "Documents/Foto"], "Documents/Tugas Sekolah"),
    (["Documents/Kuliah", "Documents/Seminar 2024"], None),  # folder kosong bukan tempat kuliah, dan "Sem" di "Seminar" bukan semester
    (["Documents/Keuangan"], None),
])
def test_where_the_course_folders_are(tmp_path, folders, expected):
    for f in folders:
        (tmp_path / "home" / f).mkdir(parents=True)
    found = study.courses_root("")
    assert found == (tmp_path / "home" / expected if expected else None)


def test_folders_moved_by_onedrive_are_found(monkeypatch, tmp_path):
    import winreg
    from contextlib import nullcontext

    (tmp_path / "OneDrive/Desktop").mkdir(parents=True)
    monkeypatch.undo()
    monkeypatch.setattr(winreg, "OpenKey", lambda *a: nullcontext())
    monkeypatch.setattr(winreg, "QueryValueEx", lambda key, name: (str(tmp_path / "OneDrive/Desktop") if name == "Desktop" else str(tmp_path / "hilang"), 2))
    assert study.spot("Desktop") == tmp_path / "OneDrive/Desktop"
    assert study.spot("Documents") == study.Path.home() / "Documents"  # letak yang sudah tidak ada tidak dipakai


def test_a_task_title_opens_the_only_file_that_shares_its_subject(campus, monkeypatch):
    opened = []
    monkeypatch.setattr(work, "_open_file", lambda ctx, path, using=None: opened.append(path.name) or "")
    (campus.courses["jarkom"] / "tugas erd.docx").write_text("x")
    work.open_file(campus, Command("buka_file", text="gambar ERD perpustakaan jarkom"))
    assert opened == ["tugas erd.docx"]


def test_two_files_about_the_subject_are_still_asked(campus, monkeypatch):
    opened = []
    monkeypatch.setattr(work, "_open_file", lambda ctx, path, using=None: opened.append(path.name) or "")
    for name in ("tugas erd.docx", "contoh erd.pdf"):
        (campus.courses["jarkom"] / name).write_text("x")
    assert work.open_file(campus, Command("buka_file", text="gambar ERD perpustakaan jarkom")).options and not opened


def test_a_short_word_inside_another_word_is_not_a_match(ctx, document_at, nothing_real):
    """"ppt ne" pernah membuka subnetting.pdf, karena "ne" ada di tengah "subnetting"."""
    document_at("subnetting.pdf", "x")
    document_at("presentasi wbs.pptx", "x")
    work.open_file(ctx, Command("buka_file", text="ppt ne"))
    assert "presentasi wbs.pptx" in str(nothing_real) and "subnetting" not in str(nothing_real)


def test_only_the_kind_named_asks_which_one(ctx, document_at, nothing_real):
    for name in ("presentasi wbs.pptx", "slide jaringan.pptx", "subnetting.pdf"):
        document_at(name, "x")
    asked = work.open_file(ctx, Command("buka_file", text="ppt"))
    assert not nothing_real and asked.message.endswith("?") and {label for label, _ in asked.options} == {"presentasi wbs.pptx", "slide jaringan.pptx"}


def test_the_kind_named_wins_but_does_not_hide_the_file(ctx, document_at, nothing_real):
    document_at("neural network.pdf", "x")
    document_at("neural network.pptx", "x")
    document_at("regresi linear.pdf", "x")
    work.open_file(ctx, Command("buka_file", text="slide neural network"))
    work.open_file(ctx, Command("buka_file", text="slide regresi linear"))
    assert "neural network.pptx" in str(nothing_real[0]) and "regresi linear.pdf" in str(nothing_real[1])
