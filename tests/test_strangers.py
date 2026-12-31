"""Temuan dari orang lain di laptop lain: berkas kerja, bahasa baku, pengingat berulang, rutinitas dari yang barusan dibuka."""

from datetime import datetime, timedelta

import pytest

from levian.actions import desktop, launch, work
from levian.contracts import Command, Entry, Guess, Item, Plan
from levian.router import timeparse
from levian.router.steps import Scene, _as_written, completed, own_times, settle
from levian.social import asks_abilities, plainly
from levian.sources.apps import App
from levian.sources.win import Window
from tests.test_engine import SURE, UNSURE, Brain, engine

NOW = datetime(2026, 12, 31, 19, 0)


@pytest.fixture
def office(ctx, tmp_path, monkeypatch):
    """Laptop orang kantoran: tanpa folder kuliah, tanpa editor kode."""
    home = tmp_path / "home/Documents"
    for f in ("Klien/Brand_Kopi/Logo_Utama.ai", "Keuangan/Rekap_Januari.xlsx", "Kesehatan/jadwal_dokter.txt"):
        (home / f).parent.mkdir(parents=True, exist_ok=True)
        (home / f).write_text("x")
    ctx.courses, ctx.catalog.matkul, ctx.projects, ctx.catalog.proyek = {}, [], {}, []
    names = {"excel": "Microsoft Excel", "word": "Microsoft Word", "chrome": "Google Chrome", "ai": "Adobe Illustrator 2025", "discord": "Discord", "spotify": "Spotify"}
    ctx.apps = {k: App(k, n, rf"c:\{k}.exe", rf"c:\{k}") for k, n in names.items()}
    ctx.catalog.app = [Entry(k, n, (n.lower().split()[-1] if k != "ai" else "illustrator", k if k != "ai" else "adobe illustrator")) for k, n in names.items()]
    monkeypatch.setattr(launch, "alive", lambda apps: {a.id: "jendela" for a in apps})
    monkeypatch.setattr(work, "_wait_title", lambda words, seconds=1: words)
    return ctx


def planned(*steps):
    return Brain({"maksud": "x", "langkah": [{"aksi": a, "target": t, "waktu": w} for a, t, w in ((*s, "")[:3] for s in steps)], "jawab": ""})


def open_file(ctx, text):
    found = settle(Guess("buka_file", text, source="otak"), f"buka {text}", Scene(), ctx.catalog, ctx.now())
    return work.open_file(ctx, found)


def test_work_files_of_other_trades_are_found(office, nothing_real):
    assert "Logo_Utama.ai sudah kubuka" in open_file(office, "logo_utama.ai").message
    assert nothing_real[-1][0] == "startfile"


def test_a_file_opens_with_the_app_the_user_named(office, nothing_real):
    assert "sudah kubuka" in open_file(office, "logo_utama.ai pake illustrator").message
    assert nothing_real[-1][0] == r"c:\ai.exe" and nothing_real[-1][1].endswith("Logo_Utama.ai")


def test_a_file_that_is_there_but_sealed_is_not_called_missing(office, tmp_path):
    (tmp_path / "home/Downloads/pemasang.exe").write_text("x")
    with pytest.raises(work.ActionError, match="ada di Downloads"):
        work.open_file(office, Command("buka_file", text="pemasang.exe"))


@pytest.mark.parametrize("said, meant", [
    ("apakah kamu bisa membukakan file jadwal_dokter.txt di folder kesehatan?", "apakah kamu bisa bukakan file jadwal_dokter.txt di folder kesehatan?"),
    ("Mohon menutup Excel", "Mohon tutup Excel"),
    ("bagaimana cara membuka excel", "bagaimana cara membuka excel"),
    ("tadi aku membuka excel", "tadi aku membuka excel"),
])
def test_formal_requests_mean_the_same(said, meant):
    assert plainly(said) == meant


@pytest.mark.parametrize("text, able", [("ya udah, kalo gitu lo bisa bantu gue apaan aja nih", True), ("kamu bisa ngapain aja", True), ("bisa bantu buka excel aja ga", False)])
def test_asking_what_levian_can_do(text, able):
    assert asks_abilities(text) is able


# Pengingat berulang

@pytest.mark.parametrize("text, rule, first", [
    ("ingetin minum tiap 2 jam", "m120", NOW + timedelta(hours=2)),
    ("rekap laporan setiap hari kerja pukul 08.00", "d01234", datetime(2027, 1, 1, 8)),
    ("les tiap selasa dan kamis jam 4", "d13", datetime(2027, 1, 5, 16)),
    ("tiap senin sampai jumat jam 7 pagi absen", "d01234", datetime(2027, 1, 1, 7)),
    ("setiap jam 8 pagi minum obat", "d0123456", datetime(2027, 1, 1, 8)),
    ("tgl 5 tiap bulan bayar listrik jam 9", "t5", datetime(2027, 1, 5, 9)),
])
def test_repeating_times(text, rule, first):
    assert timeparse.every(text, NOW)[:2] == (rule, first)


def test_the_last_day_of_a_short_month_still_counts():
    assert timeparse.following("t31", NOW.replace(hour=8), datetime(2027, 2, 1)) == datetime(2027, 2, 28, 8)


def test_eight_with_a_leading_zero_is_the_morning():
    assert timeparse.parse("pukul 08.00", NOW) == datetime(2027, 1, 1, 8)
    assert timeparse.parse("jam 8", NOW) == datetime(2026, 12, 31, 20)


@pytest.mark.parametrize("action", ["tambah_tugas", "ingatkan"])
def test_a_repeating_task_becomes_a_repeating_reminder(ctx, action):
    text = "catat tugas rekap laporan bulanan setiap hari kerja pukul 08.00"
    found = settle(Guess(action, "rekap laporan bulanan", "setiap hari kerja pukul 08.00", source="otak"), text, Scene(), ctx.catalog, NOW)
    assert (found.action, found.text, found.every, found.when) == ("ingatkan", "rekap laporan bulanan", "d01234", datetime(2027, 1, 1, 8))


def test_a_closed_repeating_reminder_waits_for_its_next_turn(ctx):
    memory = ctx.memory
    card = memory.add_card(NOW, "Minum obat", every="d0123456")
    memory.close_card(card, NOW + timedelta(minutes=5))
    [left] = memory.reminders(NOW + timedelta(minutes=6))
    assert left["at"] == "2027-01-01T19:00:00" and left["every"] == "d0123456"
    memory.close_card(card, NOW + timedelta(minutes=7))  # ditutup dua kali tidak menggandakan
    assert len(memory.reminders(NOW)) == 1


def test_reminders_can_be_seen_and_cancelled(ctx):
    e = engine(ctx, Guess("tanya", confidence=UNSURE))
    ctx.memory.add_card(ctx.now() + timedelta(hours=2), "Minum", every="m120")
    ctx.memory.add_card(ctx.now() + timedelta(hours=3), "Telpon ibu")
    seen = e.command("pengingatku apa aja?")
    assert seen["details"] == ["Minum: setiap 2 jam", seen["details"][1]] and "Telpon ibu" in seen["details"][1]
    assert "Minum kubatalkan" in e.command("gausah ingetin minum lagi")["message"]
    assert [r["title"] for r in ctx.memory.reminders(ctx.now())] == ["Telpon ibu"]
    assert "Telpon ibu kubatalkan" in e.command("batalin pengingatnya")["message"]
    assert "Tidak ada pengingat" in e.command("hapus pengingat")["message"]


def test_dont_let_me_forget_is_not_a_cancellation(ctx):
    e = engine(ctx, Guess("ingatkan", "bayar kos", "besok jam 9", confidence=SURE))
    ctx.memory.add_card(ctx.now() + timedelta(hours=3), "Bayar kos")
    e.command("jangan lupa ingetin aku bayar kos besok jam 9")
    assert len(ctx.memory.reminders(ctx.now())) == 2


def test_levian_admits_it_opens_nothing_by_itself(ctx):
    e = engine(ctx, Guess("buka_app", "excel", confidence=SURE))
    reply = e.command("tiap hari kerja jam 8 pagi buka excel")
    assert "belum bisa" in reply["message"] and [o["label"] for o in reply["options"]] == ["Ya, ingatkan saja"]
    e.choose(reply["options"][0]["token"])
    assert ctx.memory.reminders(ctx.now())[0]["every"] == "d01234"


def test_day_and_clock_apart_belong_together():
    text = "catatkan tugas untuk besok, tanggal 1 Januari 2027: mengirim resume pukul 10.00 pagi ya"
    [step] = own_times([Guess("tambah_tugas", "mengirim resume", "besok", source="otak")], text, NOW)
    assert timeparse.parse(step.time, NOW) == datetime(2027, 1, 1, 10)


def test_two_events_keep_their_own_clocks():
    text = "besok rapat jam 10, lusa ujian jam 8"
    steps = own_times([Guess("tambah_tugas", "rapat", source="otak"), Guess("tambah_tugas", "ujian", source="otak")], text, NOW)
    assert [timeparse.parse(s.time, NOW) for s in steps] == [datetime(2027, 1, 1, 10), datetime(2027, 1, 2, 8)]


# Persetujuan dan nama yang meleset

def test_asking_twice_to_close_is_the_approval(office, monkeypatch, nothing_real):
    monkeypatch.setattr(launch, "running", lambda ctx: ([ctx.apps["discord"], ctx.apps["spotify"]], []))
    e = engine(office, Guess("tanya", confidence=UNSURE))
    e.brain = planned(("tutup_app", "Discord, Spotify"))
    ran = []
    monkeypatch.setattr(e, "_run", lambda job: ran.append([i.id for c in job.commands for i in c.items]) or e._reply("selesai", "ok"))
    assert e.command("tolong matiin discord sama spotify, gue mau tidur abis ini")["confirm"] and not ran
    e.command("lah kok malah nanya lagi? kan gue bilang gas langsung tutup aja. buruan tutup discord ama spotify, gue mau tidur ni")
    assert ran == [["discord", "spotify"]]


def test_more_apps_than_before_are_asked_again(office, monkeypatch):
    monkeypatch.setattr(launch, "running", lambda ctx: ([ctx.apps["discord"], ctx.apps["word"]], []))
    e = engine(office, Guess("tanya", confidence=UNSURE))
    e.brain = planned(("tutup_app", "Discord"))
    assert e.command("tolong matiin discord dong gue mau tidur")["confirm"]
    e.brain = planned(("tutup_app", "Discord, Microsoft Word"))
    assert e.command("sekalian deh buruan matiin discord sama word juga ya")["confirm"]


def test_one_unknown_name_does_not_hold_back_the_others(office):
    e = engine(office, Guess("tanya", confidence=UNSURE))
    e.brain = planned(("buka_app", "berita, Google Chrome"))
    reply = e.command("tolong bukakan aplikasi berita, google chrome, supaya saya bisa membaca malam ini")
    assert "Google Chrome sudah terbuka" in reply["message"] and "berita" in reply["message"]


# Rutinitas dari yang barusan dibuka

def test_what_was_just_opened_can_be_kept_as_a_routine(office, monkeypatch):
    monkeypatch.setattr(desktop.win, "windows", lambda: [Window(1, "Keuangan", 8, folder=True)])
    monkeypatch.setattr(desktop.win, "processes", lambda: {8: r"c:\windows\explorer.exe"})
    e = engine(office, Guess("tanya", confidence=UNSURE))
    e.brain = planned(("buka_app", "Microsoft Excel"), ("buka_folder", "keuangan"))
    e.command("tolong buka excel dan folder keuangan")
    asked = e.command("bagaimana cara menyimpan rangkaian perintah tadi sebagai satu rutinitas 'Rekap Bulanan' agar bisa saya jalankan sekaligus?")
    assert asked["confirm"] and asked["details"] == ["Microsoft Excel", "Keuangan"]
    e.choose(asked["confirm"]["token"])
    again = e.command("rekap bulanan")
    assert "Microsoft Excel sudah terbuka" in again["message"] and "Keuangan" in again["message"]


def test_a_folder_can_be_taught_by_name(office):
    e = engine(office, Guess("tanya", confidence=UNSURE))
    asked = e.command("kalau aku mau rekap, buka excel sama folder keuangan")
    assert asked["details"] == ["Microsoft Excel", "Keuangan"]


def test_how_to_teach_is_explained_with_apps_that_exist(office):
    reply = engine(office, Guess("tanya", confidence=UNSURE)).command("jelaskan dong cara bikin rutinitas gimana")
    assert "kalau mulai kerja, buka Google Chrome sama Microsoft Word" in reply["message"]


def test_first_event_is_recorded_when_there_is_nothing_to_schedule(office):
    e = engine(office, Guess("susun_jadwal", confidence=UNSURE))
    e.brain = planned(("tambah_tugas", "riiset keywords", "besok jam 12 siang"))
    noted = e.command("coba bantu gw bikin jadwal buat besok deh. jam 9 pagi gw mau lanjut kerjain riset keywords, sampe jam 12 siang. bisa gak?")
    [task] = office.memory.tasks()
    assert (task["title"], task["due"], task["lasts"]) == ("riset keywords", task["due"][:11] + "09:00", 180)
    assert "mulai" in noted["message"] and "12" not in noted["message"].split("mulai")[0]


def test_schedule_request_without_tasks_still_asks_for_them(office):
    e = engine(office, Guess("susun_jadwal", confidence=SURE))
    assert "Daftar tugasmu masih kosong" in e.command("jadwalin semua tugasku mulai jam 7 malam")["message"]


def test_the_ai_the_user_named_is_used(office):
    office.catalog.situs = [Entry("chatgpt", "Chatgpt")]
    found = settle(Guess("serahkan_ke_claude", "bantu ngerjain", source="otak"), "bantu ngerjainnya pake chatgpt ya", Scene(), office.catalog, NOW)
    assert (found.action, found.items[0].id) == ("buka_situs", "chatgpt")


def test_the_same_game_as_app_and_game_is_not_asked(office):
    office.catalog.app.append(Entry("valorant", "Valorant"))
    office.catalog.game = [Entry("9", "Valorant")]
    found = settle(Guess("buka_app", "Valorant", source="otak"), "buka valorant dong", Scene(), office.catalog, NOW)
    assert isinstance(found, Command) and found.items == (Item("game", "9", "Valorant"),)


def test_an_unfamiliar_noun_elsewhere_in_the_message_is_not_a_missing_app(office):
    text = "Mohon maaf, bantu buka Google Chrome juga. Selain itu, jelaskan langkah agar perintah membuka Word dan folder tadi tersimpan."
    found = settle(Guess("buka_app", "Google Chrome", source="otak"), text, Scene(), office.catalog, NOW)
    assert isinstance(found, Command) and found.items[0].id == "chrome"




def test_a_local_file_wins_over_an_address_that_looks_the_same(office, nothing_real):
    office.catalog.situs = [Entry("chatgpt", "Chatgpt")]
    (work.study.spot("Documents") / "Klien/logo.ai").write_text("x")
    e = engine(office, Guess("tanya", confidence=UNSURE))
    e.brain = planned(("buka_situs", "logo.ai"))
    assert "logo.ai sudah kubuka" in e.command("bisa tolong buka logo.ai dong buat klien")["message"]
    assert nothing_real[-1][0] == "startfile"
    e.command("bisa tolong buka situs logo.ai dong buat klien")
    assert "https://logo.ai" in nothing_real[-1]


@pytest.mark.parametrize("text, name", [("buka brosur_final.psd", "brosur_final.psd"), ("bukain dong video promo.mp4", "video promo.mp4"), ("apa itu node.js", ""), ("buka claude.ai", "")])
def test_file_names_of_any_kind_are_heard(office, text, name):
    plan = completed(Plan("", ()), text, office.catalog)
    assert next((s.target for s in plan.steps if s.action == "buka_file"), "") == name


def test_without_claude_code_there_is_still_a_way(office, monkeypatch, tmp_path):
    office.settings.update(brain_mode="otomatis")
    monkeypatch.setattr(work.Path, "home", lambda: tmp_path)
    with pytest.raises(work.ActionError, match="buka chatgpt"):
        work.preview_claude(office, Command("serahkan_ke_claude", text="bikinin laporan bulanan"))


@pytest.mark.parametrize("again", ["ya udah tutup aja", "buruan tutup discordnya", "tutup discord sekarang juga"])
def test_repeating_close_never_approves_handing_text_to_claude(office, monkeypatch, tmp_path, again):
    monkeypatch.setattr(launch, "running", lambda ctx: ([ctx.apps["discord"]], []))
    monkeypatch.setattr(work, "_claude", lambda: tmp_path / "claude.exe")
    monkeypatch.setattr(work.subprocess, "Popen", lambda *a, **k: pytest.fail("teks user keluar tanpa disetujui"))
    office.settings.update(brain_mode="otomatis")
    office.projects["web"], office.catalog.proyek = tmp_path, [Entry("web", "web")]
    e = engine(office, Guess("tanya", confidence=UNSURE))
    e.brain = planned(("tutup_app", "Discord"), ("serahkan_ke_claude", "bikinin halaman login"))
    assert e.command("tutup discord terus minta claude bikinin halaman login")["confirm"]
    e.brain = planned(("tutup_app", "Discord"))
    assert e.command(again)["confirm"]


def test_a_drawing_from_downloads_opens_only_in_a_named_editor(office, nothing_real):
    (work.study.spot("Downloads") / "tagihan.svg").write_text("<svg/>")
    with pytest.raises(work.ActionError, match="menyamar"):
        open_file(office, "tagihan.svg")
    assert "sudah kubuka" in open_file(office, "tagihan.svg pake illustrator").message
    with pytest.raises(work.ActionError, match="menyamar"):
        open_file(office, "tagihan.svg pake chrome")


@pytest.mark.parametrize("target, text, kept", [("riiset keywords", "kerjain riset keywords besok", "riset keywords"), ("tubes sisop", "tubess sisop dikumpul besok", "tubes sisop"), ("Foto kopi", "foto kopi besok", "Foto kopi")])
def test_titles_are_copied_as_written(target, text, kept):
    assert _as_written(target, text) == kept


def test_being_asked_to_make_something_is_not_a_task(office):
    found = settle(Guess("tambah_tugas", "laporan bulanan", source="otak"), "bikinin laporan bulanan dong", Scene(), office.catalog, NOW)
    assert isinstance(found, Command) and found.action == "serahkan_ke_claude"
    found = settle(Guess("tambah_tugas", "laporan bulanan", "besok", source="otak"), "besok aku harus bikin laporan bulanan", Scene(), office.catalog, NOW)
    assert found.action == "tambah_tugas"


# Set l2: dua belas orang lain lagi

def test_a_note_with_a_time_lands_in_the_task_list(office):
    e = engine(office, Guess("tanya", confidence=UNSURE))
    e.brain = planned(("catat", "deadline tugas_akhir.aep besok jam 2 siang"))
    e.command("maksud gue itu tambah tugas. tolong catet ya: deadline tugas_akhir.aep besok jam 2 siang")
    [task] = office.memory.tasks()
    assert task["title"] == "tugas_akhir.aep" and task["due"].endswith("T14:00")


def test_must_be_finished_by_tomorrow_is_a_deadline_not_a_report(office):
    e = engine(office, Guess("tanya", confidence=UNSURE))
    e.brain = planned(("tandai_selesai", "tugas_akhir.aep"))
    e.command("yaudah lah, tp lo catetin dong buat besok gue ada deadline tugas_akhir.aep, jam 2 siang harus udah kelar. jgn sampe lupa ya.")
    assert [(t["title"], t["due"][11:]) for t in office.memory.tasks()] == [("tugas_akhir.aep", "14:00")]


@pytest.mark.parametrize("action, text", [("cek_tugas", "tunjukkan daftar tugas saya untuk besok"), ("lihat_jadwal", "tampilkan agenda saya besok")])
def test_reminders_are_shown_with_the_tasks_of_that_day(office, action, text):
    office.memory.add_card(office.now().replace(hour=9, minute=0) + timedelta(days=1), "Pemeriksaan tugas mahasiswa")
    e = engine(office, Guess("tanya", confidence=UNSURE))
    e.brain = planned((action, "", "besok"))
    reply = e.command(text)
    assert "Pemeriksaan tugas mahasiswa" in reply["message"] + str(reply["details"]) + str(reply["plan"]) and "kosong" not in reply["message"]


def test_a_complaint_about_a_lost_task_is_repaired(office):
    e = engine(office, Guess("tanya", confidence=UNSURE))
    e.brain = planned()
    e.command("eh lusa gue ada deadline poster klien jam 3 sore")
    e.brain = planned(("tambah_tugas", "poster klien", "lusa jam 3 sore"))
    reply = e.command("lah kok kosong? tadi kan udah gue suruh catet tugasnya")
    assert "belum masuk" in reply["message"] and "poster klien" in reply["options"][0]["label"] and not office.memory.tasks()
    e.command("ya")
    assert [t["title"] for t in office.memory.tasks()] == ["poster klien"]
    assert "poster klien" in str(e.command("masa tugas yang tadi gue suruh catet ilang?")["details"])


def test_levian_can_read_its_own_notes(office):
    e = engine(office, Guess("tanya", confidence=UNSURE))
    assert "Belum ada catatan" in e.command("coba lihat catatanku dong")["message"]
    work.note(office, Command("catat", text="password tamu ada di meja resepsionis"[9:]))
    work.note(office, Command("catat", text="ide lomba: aplikasi kasir"))
    assert len(e.command("cek catatan gue apa aja")["details"]) == 2
    assert "aplikasi kasir" in e.command("lihat catatan soal lomba dong")["details"][0]


@pytest.mark.parametrize("text", [
    "eh levian, kenalin nih gw mo mulai ngedit vocal ya. nanti tiap gw bilang 'mulai ngedit', tlg bukain excel sm chrome buat cari ref sound ya. bisa ga?",
    "bukan ngoding, maksudnya 'mulai ngedit' itu buka excel sama chrome. catet ya",
])
def test_teaching_in_the_middle_of_a_chat(office, text):
    e = engine(office, Guess("tanya", confidence=UNSURE))
    asked = e.command(text)
    assert asked["confirm"] and "mulai ngedit" in asked["message"] and sorted(asked["details"]) == ["Google Chrome", "Microsoft Excel"]
    e.choose(asked["confirm"]["token"])
    for again in ("skr gw mau mulai ngedit nih, tolong jalanin 'mulai ngedit' ya. oiya, inget ga td gw bikin itu buat apa?", "oke mantep. gw mau mulai ngedit nih"):
        assert "Microsoft Excel" in e.command(again)["message"]


def test_an_activity_the_brain_renames_keeps_its_own_name(office):
    e = engine(office, Guess("tanya", confidence=UNSURE))
    e.brain = planned(("jalankan_mode", "ngoding"))
    assert "ngedit vocal" in (said := e.command("eh gw mau ngedit vocal nih")["message"]) and "ngoding" not in said


@pytest.mark.parametrize("text", ["lo malah kasih pilihan. jalankan aja semuanya biar rapi, terus jangan lupa catet jadwalnya.", "udah kerjain aja semua"])
def test_saying_the_button_in_other_words_is_approval(office, monkeypatch, text):
    monkeypatch.setattr(launch, "running", lambda ctx: ([ctx.apps["discord"]], []))
    took = []
    e = engine(office, Guess("tanya", confidence=UNSURE))
    e.brain = planned(("tutup_app", "Discord"), ("buka_app", "Microsoft Word"))
    assert e.command("tutup discord terus buka word")["confirm"]
    monkeypatch.setattr(e, "_take", lambda token, skip=frozenset(): took.append(token) or e._reply("selesai", "ok"))
    e.command(text)
    assert took


def test_asking_whether_it_could_later_opens_nothing_now(office, nothing_real):
    e = engine(office, Guess("tanya", confidence=UNSURE))
    e.brain = planned(("buka_file", "Rekap_Januari.xlsx"))
    before = len(nothing_real)
    reply = e.command("kira-kira besok kalau mau buka file Rekap_Januari.xlsx bisa minta tolong dibukakan juga tidak ya?")
    assert reply["message"].startswith("Bisa") and reply["options"] and len(nothing_real) == before


@pytest.mark.parametrize("text, first", [
    ("Terima kasih atas bantuan Anda, Levian. Sekarang, tolong buatkan jadwal untuk memeriksa tugas mahasiswa di Microsoft Outlook pada hari esok pukul 09.00.", True),
    ("Instruksi saya adalah membuat jadwal pemeriksaan tugas mahasiswa untuk besok pukul 09.00, bukan menyimpan pesan. Silakan lakukan penjadwalan tersebut sekarang.", True),
    ("Apakah ada cara untuk menjadwalkan semua tugas yang saya miliki hari ini agar selesai sebelum pukul 21.00 nanti?", False),
])
def test_formal_requests_for_one_event(office, text, first):
    e = engine(office, Guess("tanya", confidence=UNSURE))
    wanted = e._without_request(text)
    assert wanted.startswith("catat acara") == first and "erima kasih" not in wanted.split("catat acara")[-1][:20]


def test_tasks_already_scheduled_are_not_a_request_to_schedule(office):
    e = engine(office, Guess("tanya", confidence=UNSURE))
    assert not e._asks_schedule("Apakah Anda dapat menampilkan daftar seluruh tugas yang telah saya jadwalkan saat ini?")
    assert e._asks_schedule("tolong jadwalkan semua tugas saya")


def test_an_abbreviation_without_vowels_is_understood(office):
    office.catalog.app.append(Entry("cmd", "Command Prompt"))
    found = settle(Guess("buka_app", "Microsoft Excel, Command Prompt", source="otak"), "lev, buka excel & cmd. mau cek suhu", Scene(), office.catalog, NOW)
    assert isinstance(found, Command) and {i.id for i in found.items} == {"excel", "cmd"}


@pytest.mark.parametrize("name, app, exe", [
    ("hapus_semua.py", "Python 3.13", r"c:\py\python.exe"), ("hapus_semua.py", "IDLE", r"c:\py\pythonw.exe"), ("hapus.ps1", "Windows PowerShell", r"c:\w\powershell.exe"),
    ("hapus.bat", "Command Prompt", r"c:\w\cmd.exe"), ("paket.zip", "Python 3.13", r"c:\py\python.exe"), ("hapus.js", "Google Chrome", r"c:\chrome.exe"), ("hapus.sh", "Git Bash", r"c:\git\git-bash.exe"),
])
def test_code_is_never_run_by_naming_an_interpreter(office, nothing_real, name, app, exe):
    (work.study.spot("Documents") / name).write_text("x")
    office.apps["jalan"] = App("jalan", app, exe, r"c:\x")
    office.catalog.app = [e for e in office.catalog.app if e.label != app] + [Entry("jalan", app)]
    done = open_file(office, f"{name} pake {app.lower()}")
    assert nothing_real[-1][0] != exe and "tidak kupakai" in done.message
    office.apps["jalan"] = App("jalan", "Visual Studio Code", r"c:\code.exe", r"c:\x")
    office.catalog.app = [Entry("jalan", "Visual Studio Code", ("vscode",))]
    open_file(office, f"{name} pake vscode")
    assert nothing_real[-1][0] == r"c:\code.exe"
