"""Orang lain, gaya kalimat lain: ajaran yang dipahami otak, singkatan chat, beberapa permintaan sekaligus, dan bantahan."""

from datetime import datetime, timedelta

import pytest

from levian import planner, routines
from levian.actions import desktop, launch, work
from levian.brain import prompt
from levian.engine import _honest
from levian.contracts import LESSON, Command, Guess, Plan
from levian.router.steps import Scene, completed, settle, surviving
from levian.social import plainly, spelled
from levian.sources.win import Window
from tests.test_engine import UNSURE, Brain, engine
from tests.test_strangers import office  # noqa: F401


def brain(*steps, say=""):
    return Brain({"maksud": "x", "langkah": [{"aksi": s[0], "target": s[1], **(s[2] if len(s) > 2 else {})} for s in steps], "jawab": say})


def levian(ctx, *steps, say=""):
    e = engine(ctx, Guess("tanya", confidence=UNSURE))
    e.brain = brain(*steps, say=say)
    return e


# Singkatan

@pytest.mark.parametrize("typed, full", [
    ("skrg bka illustrator sm spotify", "sekarang buka illustrator sama spotify"),
    ("nti klo gw blg nugas lgsg bka word", "nanti kalau gw bilang nugas langsung buka word"),
    ("tlg jdwlin tgs gw bsk", "tolong jadwalin tugas gw besok"),
    ("buka tgs_bsk.pdf sama 'cb dlu'", "buka tgs_bsk.pdf sama 'cb dlu'"),
    ("cek blm.co.id", "cek blm.co.id"),
    ("Buka Word", "Buka Word"),
])
def test_chat_shorthand_is_spelled_out_but_names_stay(typed, full):
    assert spelled(typed) == full


# Mengajari dengan kalimat apa pun

def test_a_lesson_the_brain_understood_waits_for_one_yes(office):  # noqa: F811
    e = levian(office, ("ingat_kegiatan", "nugas", {"dengan": "Illustrator, Spotify"}))
    asked = e.command("simpen dlu ah mode nugasnya, isinya illustr sama spotify ya")
    assert asked["status"] == "konfirmasi" and asked["details"] == ["Adobe Illustrator 2025", "Spotify"] and not office.memory.routines()
    e.choose(asked["confirm"]["token"])
    assert [r["label"] for r in office.memory.routines()] == ["nugas"]


def test_a_lesson_does_not_swallow_the_other_request(office, nothing_real):  # noqa: F811
    e = levian(office, ("ingat_kegiatan", "nugas", {"dengan": "Illustrator, Spotify"}), ("buka_app", "Word"))
    asked = e.command("simpen mode nugas isinya illustrator sama spotify. sekarang tolong buka word dong")
    assert "Microsoft Word sudah" in asked["message"] and asked["confirm"] and "nugas" in asked["message"] and "Adobe Illustrator 2025 dan Spotify?" in asked["message"]
    assert any("Word" in s["label"] for s in asked["steps"])


def test_a_lesson_invented_by_the_brain_is_not_offered(office):  # noqa: F811
    """Nama app yang tidak disebut user tidak boleh ikut, dan tanpa isi yang disebut, user ditanya."""
    e = levian(office, ("ingat_kegiatan", "nugas", {"dengan": "Discord"}))
    asked = e.command("simpen mode nugas ya")
    assert not asked["confirm"] and not office.memory.routines() and "nugas" in asked["message"]


@pytest.mark.parametrize("text", ["simpen 'nugas' itu buat buka illustrator sama spotify", "'nugas' itu untuk membuka illustrator dan spotify"])
def test_what_a_quoted_name_is_for(office, text):  # noqa: F811
    lesson = routines.read(plainly(text), office.catalog)
    assert lesson and lesson.phrase == "nugas" and [i.id for i in lesson.steps] == ["ai", "spotify"]


@pytest.mark.parametrize("target", ["Laporan Bulanan", "ngoding"])
def test_a_taught_activity_is_run_however_politely_it_is_asked(office, nothing_real, target):  # noqa: F811
    office.memory.save_routine(routines.phrase_key("Laporan Bulanan"), "Laporan Bulanan", [("app", "excel", "Microsoft Excel"), ("app", "word", "Microsoft Word")])
    reply = levian(office, ("jalankan_mode", target)).command("Karena sekarang sudah waktunya, bisakah Anda menjalankan kegiatan Laporan Bulanan itu untuk saya?")
    assert reply["status"] == "selesai" and "Microsoft Excel" in reply["message"] and "Microsoft Word" in reply["message"]


def test_the_brain_is_told_what_was_taught(office):  # noqa: F811
    office.memory.save_routine(routines.phrase_key("ngaji"), "ngaji", [("app", "word", "Microsoft Word")])
    e = levian(office)
    assert "ngaji (Microsoft Word)" in e.talk.script(e._scene())


def test_lesson_is_a_choice_for_every_brain():
    assert LESSON in prompt.SCHEMA["properties"]["langkah"]["items"]["properties"]["aksi"]["enum"] and LESSON in prompt.system()
    assert prompt.read({"maksud": "", "langkah": [{"aksi": LESSON, "target": "x", "dengan": "word"}], "jawab": ""}, "otak").steps[0].using == "word"


# Kegiatan kosong di samping app yang sudah disebut

def test_naming_the_apps_answers_the_unknown_mode(office, nothing_real):  # noqa: F811
    e = levian(office, ("buka_app", "Illustrator, Spotify"), ("jalankan_mode", "nugas"))
    reply = e.command("buka illustrator sama spotify, mau nugas nih")
    assert "belum tahu" not in reply["message"] and (keep := next(o for o in reply["options"] if "nugas" in o["label"]))
    e.choose(keep["token"])
    assert office.memory.routines()


# Beberapa permintaan sekaligus

@pytest.mark.parametrize("text", [
    "kok malah ngasih jadwal, gw cuma minta simpan paket. sekarang buka illustrator sama spotify, terus cek tugas ada apa aja",
    "jangan lupa jadwalin juga. tolong cek tugas gw sekarang ada apa aja, sama buka spotify",
])
def test_the_schedule_does_not_swallow_the_other_requests(office, text):  # noqa: F811
    assert engine(office, Guess("tanya", confidence=UNSURE))._arrange(text) is None


def test_starting_to_work_at_an_hour_is_not_a_deadline():
    assert planner.is_event("lanjut ngerjain tugas tipografi") and planner.is_event("mulai nulis laporan") and not planner.is_event("laporan praktikum") and not planner.is_event("lanjutan modul 3")


@pytest.mark.parametrize("text, action", [
    ("jam 20.00 nanti gw mau lanjut ngerjain tugas tipografi. tolong juga ya ingetin gw pas waktunya", "ingatkan"),
    ("laporan tipografi dikumpul jumat jam 10, ingetin ya", "tambah_tugas"),
])
def test_asked_to_be_reminded_when_it_starts(office, text, action):  # noqa: F811
    plan = Plan(steps=(Guess("tambah_tugas", "lanjut ngerjain tugas tipografi", "jam 20.00", source="otak"),))
    assert completed(plan, text, office.catalog).steps[0].action == action


@pytest.mark.parametrize("text, wanted", [("buka illustrator sama spotify, sekalian play lofi ya", "lofi"), ("buka spotify terus puterin lagu dewa 19", "dewa 19"), ("puterin spotify dong", None), ("buka illustrator, playlistnya nanti aja", None)])
def test_a_song_that_was_asked_for_is_not_forgotten(office, text, wanted):  # noqa: F811
    plan = completed(Plan(steps=(Guess("buka_app", "Illustrator, Spotify", source="otak"),)), text, office.catalog)
    assert next((s.target for s in plan.steps if s.action == "putar_lagu"), None) == wanted


# File yang dibuka

@pytest.mark.parametrize("how", ["menggunakan", "gunakan", "memakai", "pakai"])
def test_the_named_app_is_used_and_said(office, nothing_real, how):  # noqa: F811
    found = settle(Guess("buka_file", "logo_utama.ai", source="otak"), f"buka logo_utama.ai {how} Adobe Illustrator sekarang juga", Scene(), office.catalog, office.now())
    assert work.open_file(office, found).message == "Logo_Utama.ai sudah kubuka di Adobe Illustrator 2025." and nothing_real[-1][0] == r"c:\ai.exe"


def test_a_file_already_open_is_said_to_be_open(office, nothing_real, monkeypatch):  # noqa: F811
    monkeypatch.setattr(launch.win, "windows", lambda: [Window(7, "Rekap_Januari.xlsx - Excel", 99)])
    said = work.open_file(office, Command("buka_file", text="rekap_januari.xlsx")).message
    assert "sudah terbuka" in said and "Rekap_Januari.xlsx - Excel" in said and nothing_real


@pytest.mark.parametrize("text", ["sepertinya berkasnya belum terbuka di layar saya. bisa tolong dicek kembali?", "ga muncul tuh", "kok belum kebuka ya", "saya tidak melihat filenya di layar"])
def test_saying_it_did_not_open_tries_again(office, nothing_real, text):  # noqa: F811
    e = levian(office, ("buka_file", "rekap_januari.xlsx"))
    e.command("buka rekap_januari.xlsx")
    nothing_real.clear()
    e.brain = brain(say="Maaf, aku tidak bisa melihat layar kamu.")
    assert "Rekap_Januari.xlsx" in e.command(text)["message"] and nothing_real


# Bantahan soal app yang jalan

def test_a_disputed_app_gets_a_direct_answer(office, monkeypatch):  # noqa: F811
    monkeypatch.setattr(launch, "running", lambda ctx: ([ctx.apps["excel"]], [ctx.apps["discord"]]))
    monkeypatch.setattr(launch, "_closable", lambda ctx, apps: [Window(7, "Stok Gudang.xlsx - Excel", 9)] if apps[0].id == "excel" else [])
    found = settle(Guess("cek_app", source="otak"), "Word yang aktif, Excel tidak. periksa lagi, discord juga", Scene(), office.catalog, office.now())
    said = desktop.list_apps(office, found).message
    assert "Microsoft Word tidak jalan" in said and "Microsoft Excel terbuka" in said and "Stok Gudang.xlsx" in said and "Discord jalan di latar" in said


def test_the_same_check_twice_admits_nothing_changed(office, monkeypatch):  # noqa: F811
    monkeypatch.setattr(launch, "running", lambda ctx: ([ctx.apps["excel"]], []))
    e = levian(office, ("cek_app", ""))
    first, second = e.command("app apa yang jalan"), e.command("masih salah, periksa lagi dengan teliti")
    assert "hasilnya tetap sama" not in first["message"] and "hasilnya tetap sama" in second["message"]


# Istilah dalam tidak pernah sampai ke user

@pytest.mark.parametrize("say, clean", [
    ("Karena data di [Keadaan] tidak berubah, aku tidak bisa mendeteksi Word. Coba buka Word dulu.", "Coba buka Word dulu."),
    ("Bisa. Kalau mau tenggatnya, pakai 'tambah_tugas' dengan waktu tertentu.", "Bisa."),
    ("Itu ada di file rekap_januari.xlsx.", "Itu ada di file rekap_januari.xlsx."),
])
def test_inner_words_never_reach_the_user(say, clean):
    assert prompt.read({"maksud": "", "langkah": [], "jawab": say}, "otak").say == clean


# Larangan yang bukan larangan, dan letak yang ditulis lengkap

@pytest.mark.parametrize("text, opens", [
    ("bukain spotify cepet gk usah lama2, temen gw udah nunggu", True), ("buka spotify dong, ga usah banyak tanya", True), ("buka spotify, jangan lama-lama ya", True), ("tolong buka spotify, gak pake lama", True),
    ("buka spotify, eh ga usah deh", False), ("ga usah buka spotify", False), ("jangan buka spotify dulu", False)])
def test_hurrying_is_not_calling_it_off(text, opens):
    assert ("spotify" in surviving(text)) is opens


@pytest.mark.parametrize("text", ["tolong buka folder Documents/Klien/Kopi Senja", "buka documents\\klien\\kopi senja dong", "buka folder Kopi Senja yang di Documents/Klien/Kopi Senja sekarang"])
def test_a_written_path_opens_exactly_that_folder(office, tmp_path, text):  # noqa: F811
    for name in ("Klien/Kopi Senja", "Arsip/Kopi Senja"):
        (tmp_path / "home/Documents" / name).mkdir(parents=True, exist_ok=True)
    found = desktop.locate(office, Command("buka_folder", text="Klien", where="Documents"), text)
    assert found.items[0].id.replace("\\", "/").endswith("Documents/Klien/Kopi Senja")


@pytest.mark.parametrize("text", ["buka folder Documents/Klien/../../..", "buka folder Documents/Tidak Ada/Sama Sekali"])
def test_a_written_path_never_leaves_the_known_places(office, text):  # noqa: F811
    found = desktop.locate(office, Command("buka_folder", text="zzz"), text)
    assert not isinstance(found, Command)

# Temuan dari dua belas orang keempat

def remembered(ctx, title="Ngerjain pr mtk", hour=20):
    work.remind(ctx, Command("ingatkan", text=title, when=ctx.now().replace(hour=hour, minute=0) + timedelta(days=1)))


@pytest.mark.parametrize("text", [
    "lo udah dibilangin tadi itu pr mtk hari ini jam 8 malam, jangan ngaco dong. coba cek lagi pengingat yang udah gw set tadi ada ga?",
    "jangan bohong, pengingat pr mtk mana", "ga usah basa basi, cek pengingat gw"])
def test_checking_a_reminder_never_cancels_it(office, text):  # noqa: F811
    remembered(office)
    reply = levian(office, ("cek_tugas", "")).command(text)
    assert len(office.memory.reminders(office.now())) == 1 and "batal" not in reply["message"]


@pytest.mark.parametrize("text", ["batalin pengingat pr mtk", "ga usah ingetin pr mtk lagi", "jangan ingetin pr mtk"])
def test_cancelling_a_reminder_still_works(office, text):  # noqa: F811
    remembered(office)
    levian(office).command(text)
    assert not office.memory.reminders(office.now())


def test_a_lone_reminder_is_told_not_called_empty(office):  # noqa: F811
    remembered(office)
    assert "Ngerjain pr mtk" in work.list_tasks(office, Command("cek_tugas")).message


def test_moving_the_day_keeps_the_hour(office):  # noqa: F811
    monday = office.now().replace(hour=8, minute=0) + timedelta(days=9)
    office.memory.add_task("rapat mingguan", "", monday)
    text = f"rapat mingguan itu tanggal {(monday - timedelta(days=5)).day}, bukan tanggal {monday.day}"
    found = settle(Guess("tambah_tugas", "rapat mingguan", f"tanggal {(monday - timedelta(days=5)).day}", source="otak"), text, Scene(), office.catalog, office.now())
    outcome = work.add_task(office, found)
    due = datetime.fromisoformat(office.memory.tasks()[0]["due"])
    assert due.hour == 8 and due.date() == (monday - timedelta(days=5)).date() and "08.00" in outcome.message and work.check_task(office, found, outcome)


def test_an_app_that_is_not_there_is_not_swapped_for_its_sibling(office):  # noqa: F811
    office.catalog.app = [e for e in office.catalog.app if e.id != "word"]
    found = settle(Guess("buka_app", "Microsoft Word", source="otak"), "tolong buka aplikasi Microsoft Word sekarang", Scene(), office.catalog, office.now())
    assert not found.options and "Microsoft Word" in found.message and "terpasang" in found.message


def test_rest_is_a_condition_of_the_schedule_not_a_reminder(office):  # noqa: F811
    office.memory.add_task("jahitan bu ani", "", office.now() + timedelta(days=4))
    e = levian(office, ("tambah_tugas", "jual kain", {"waktu": "besok jam 10"}), ("ingatkan", "istirahat", {"waktu": "besok malam"}), ("susun_jadwal", ""))
    reply = e.command("catetin jual kain besok jam 10 pagi, terus jadwalin semua tugas saya yang belum selesai. tapi besok malam saya mau istirahat ya, jangan disuruh kerja.")
    assert reply["plan"] and reply["confirm"] and not office.memory.reminders(office.now()) and "tidak kujalankan" not in reply["message"]


def test_a_forgotten_schedule_request_is_done_not_listed(office):  # noqa: F811
    office.memory.add_task("jahitan bu ani", "", office.now() + timedelta(days=4))
    reply = levian(office).command("kok belum dijadwalin ulang semua tugasku? tadi kan saya minta tolong jadwalkan semua tugas biar besok malam bisa istirahat")
    assert reply["plan"] and reply["confirm"]


def test_asking_what_the_schedule_holds(office):  # noqa: F811
    assert engine(office, Guess("tanya", confidence=UNSURE)).command("oalah ya udah, tolong cek jadwal ada apa aja besok?")["steps"][0]["label"].startswith("Lihat jadwal")


@pytest.mark.parametrize("say, broken", [("Teks 'rekap' sudah kubuat di Sticky Notes. Kamu tinggal ketik di sana.", True), ("Sudah kutulis di Word.", True), ("Pantunnya sudah kubuat di bawah ini: beli bakwan di depan kos.", False)])
def test_writing_into_an_app_is_never_claimed(say, broken):
    assert _honest(say, False)[1] is broken


@pytest.mark.parametrize("text", ["oke, makasih bgt lev. mau lanjut ngerjain laporan dlu ya.", "thanks lev! skrg mau fokus ngedesain dlu ya.", "sip makasih, aku mau main dulu ya"])
def test_saying_goodbye_is_not_an_order(office, text):  # noqa: F811
    reply = levian(office, ("buka_proyek", "laporan")).command(text)
    assert reply["status"] == "ngobrol" and "Semangat" in reply["message"]


@pytest.mark.parametrize("text", ["makasih ya, sekarang tolong buka word dulu", "makasih, bisa buka word dulu"])
def test_thanks_before_an_order_is_still_an_order(office, nothing_real, text):  # noqa: F811
    assert "Word" in levian(office, ("buka_app", "word")).command(text)["message"]


def test_goodbye_to_a_known_activity_still_prepares_it(ctx, nothing_real):
    ctx.settings.update(modes={"main": {"apps": ["Spotify"]}})
    levian(ctx, ("jalankan_mode", "main")).command("makasih lev, aku mau main dulu ya")
    assert nothing_real
