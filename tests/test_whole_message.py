"""Pesan yang memuat beberapa urusan: semuanya tertangani, tanggalnya benar, dan yang ditulis cocok dengan yang terjadi."""

from datetime import datetime

import pytest

from levian import doubts
from levian.actions import work
from levian.brain import sums
from levian.contracts import LESSON, Command, Guess, Plan
from tests.test_looking import NOW
from tests.test_remembering import _opened, _scene, opened, sharp  # noqa: F401

LONG = "2NF berarti tiap kolom bergantung pada seluruh kunci, sedangkan 3NF berarti tidak ada kolom yang bergantung pada kolom bukan kunci, contohnya nama dosen."


def _due(ctx):
    return {t["title"]: t["due"] for t in ctx.memory.tasks()}


# Hari yang disebut user mengalahkan hitungan otak

@pytest.mark.parametrize("said, wrote, due", [
    ("catet latihan presentasi hari senin jam 7 malem", "2027-01-05 19.00", "2027-01-04T19:00"),
    ("eh ternyata senin jam 7 pagi, benerin latihan presentasinya", "2027-01-05 07.00", "2027-01-04T07:00"),
    ("catet latihan presentasi hari selasa jam 7 malem, abis kuis senin", "2027-01-05 19.00", "2027-01-05T19:00"),
    ("catet latihan presentasi sehari sebelum senin jam 7 malem", "2027-01-03 19.00", "2027-01-03T19:00")])
def test_the_day_the_user_named_wins(sharp, ctx, said, wrote, due):  # noqa: F811
    sharp(([("tambah_tugas", "latihan presentasi", {"waktu": wrote})], "")).command(said)
    assert _due(ctx) == {"latihan presentasi": due}


def test_a_date_that_does_not_fit_its_day_is_sent_back(sharp, ctx):  # noqa: F811
    e = sharp(([], "Resume sisop dikumpul Senin, 5 Jan jam 07.00, jadi masih ada beberapa hari."), ([], "Resume sisop dikumpul Senin, 4 Jan jam 07.00."))
    reply = e.command("lev resume sisop ku deadline e kapan to")
    assert "4 Jan" in reply["message"] and "Senin" in _scene(e) and len(e.brain.heard) == 2


def test_a_date_that_fits_is_left_alone(sharp, ctx):  # noqa: F811
    e = sharp(([], "Resume sisop dikumpul Senin, 4 Januari jam 07.00, kuisnya Selasa 5 Jan."))
    e.command("lev resume sisop ku deadline e kapan to")
    assert len(e.brain.heard) == 1


def test_an_hour_nobody_said_is_not_midnight(sharp, ctx):  # noqa: F811
    reply = sharp(([("tambah_tugas", "kuis nlp", {"waktu": "2027-01-05 00.00"})], "")).command("masukin kuis nlp hari selasa ke tugas, jam e aku gatau")
    assert "00.00" not in reply["message"] and _due(ctx)["kuis nlp"].startswith("2027-01-05")


# Yang dicatat di pesan ini ikut di daftar yang diminta di pesan yang sama

def test_a_new_task_is_in_the_list_asked_for_in_the_same_message(sharp, ctx):  # noqa: F811
    ctx.memory.add_task("Tugas ERD", "", datetime(2027, 1, 4, 8, 0))
    e = sharp(([("tambah_tugas", "resume sisop", {"waktu": "2027-01-03 21.00"}), ("cek_tugas", "")], ""), ([], "Yang paling mepet resume sisop, lalu Tugas ERD."))
    reply = e.command("catet resume sisop dikumpul minggu jam 9 malem, trs tugasku apa aja")
    found = e.brain.heard[-1][0]
    assert found.index("resume sisop, tenggat") < found.index("Tugas ERD") and "Dicatat: resume sisop" in reply["message"] and "paling mepet" in reply["message"]
    assert len(ctx.memory.tasks()) == 2 and "Catat tugas" in _opened(reply)


def test_writing_it_again_after_looking_changes_nothing(sharp, ctx):  # noqa: F811
    step = ("tambah_tugas", "resume sisop", {"waktu": "2027-01-03 21.00"})
    reply = sharp(([step, ("cek_tugas", "")], ""), ([step], "Tinggal itu.")).command("catet resume sisop dikumpul minggu jam 9 malem, trs tugasku apa aja")
    assert reply["message"].count("resume sisop") == 1, reply["message"]


# Jawaban atas pertanyaannya tidak hilang karena urusan lainnya

def test_an_explanation_survives_a_close_that_was_not_needed(sharp, ctx, nothing_real):  # noqa: F811
    reply = sharp(([("tutup_app", "Steam")], LONG)).command("iya tutup steam aja. btw jelasin beda 2NF sama 3NF")
    assert "3NF" in reply["message"] and "tidak sedang jalan" in reply["message"]


def test_a_question_next_to_a_lesson_is_answered(sharp, ctx, nothing_real):  # noqa: F811
    reply = sharp(([("ingat_kegiatan", "mode kuliah", {"dengan": "tutup Discord; buka Spotify"})], "Oke, kuingat. Kuis basdat Rabu, 6 Jan jam 10.00.")).command(
        "inget ya kalo aku blg mode kuliah artine buka spotify trs discord ditutup. oh iya kuis basdat ku kapan sih")
    assert "Rabu, 6 Jan" in reply["message"] and reply["message"].lower().count("kuingat") == 1, reply["message"]


def test_the_closing_half_of_a_lesson_is_not_lost():
    plan = Plan(steps=(Guess(LESSON, "mode kuliah", using="Word, Spotify"),))
    said = "inget ya kalo aku blg 'mode kuliah' artine bukain word, spotify trs discord ditutup"
    assert "ditutup" in " ".join(doubts.notes(plan, said, {}, None))
    assert not doubts.notes(Plan(steps=(Guess(LESSON, "mode kuliah", using="buka Word, Spotify; tutup Discord"),)), said, {}, None)


def test_what_to_work_on_first_is_decided_by_the_brain(sharp, ctx):  # noqa: F811
    ctx.memory.add_task("Revisi WBS", "", datetime(2027, 1, 2, 10, 0))
    e = sharp(([], "Garap Revisi WBS dulu, tenggatnya paling dekat."))
    assert "WBS" in e.command("duh capek bgt bru balik, tgs numpuk. mnurutmu mending garap yg mana dlu")["message"] and e.brain.heard


def test_the_question_comes_after_what_was_done(sharp, ctx, document_at, nothing_real):  # noqa: F811
    for name in ("Alfa.pptx", "Beta.pptx", "wbs proyek.xlsx"):
        document_at(name, "x")
    reply = sharp(([("buka_file", "ppt"), ("buka_file", "wbs proyek.xlsx")], "")).command("bukain ppt sama wbs proyek dong lev")
    assert reply["message"].rstrip().endswith("?") and "wbs proyek.xlsx" in reply["message"], reply["message"]


# Menutup

def test_every_named_app_is_closed_even_after_checking_the_laptop(sharp, ctx, nothing_real, monkeypatch):  # noqa: F811
    from levian import engine as module
    monkeypatch.setattr(module.launch, "alive", lambda apps: {a.id for a in apps})
    e = sharp(([("tutup_app", "Steam, Discord"), ("cek_laptop", "")], ""), ([("tutup_app", "Steam, Discord")], "Disk C sisa 84 GB."))
    look = e._look
    monkeypatch.setattr(e, "_look", lambda step, text: module.replace(look(step, text), message="Discord memakai 2 GB. Disk C sisa 84 GB."))
    reply = e.command("tutupin steam sama discord biar fokus, oh iya disk c ku sisa brp")
    assert {c["label"] for c in reply["choices"]} == {"Steam", "Discord"}, reply


@pytest.mark.parametrize("said, target, closes", [
    ("mau fokus nugas erd ni, atur aja deh laptopku", "Discord, Google Chrome, Spotify, Steam", {"Discord", "Steam"}),
    ("eh discord jgn ditutup, ntar ada kerkom", "Google Chrome, Microsoft Word, Spotify, Steam", {"Steam"}),
    ("tutup chrome sama steam dong, mau fokus", "Google Chrome, Steam", {"Google Chrome", "Steam"}),
    ("mau fokus nugas nih", "Google Chrome, Microsoft Word", set())])
def test_only_distractions_are_closed_for_focus(said, target, closes):
    plan = doubts.calm(Plan(steps=(Guess("tutup_app", target), Guess("buka_file", "erd"))), said)
    assert {n.strip() for s in plan.steps if s.action == "tutup_app" for n in s.target.split(",")} == closes and plan.steps[-1].action == "buka_file"


# Berkas

@pytest.mark.parametrize("asked, wanted", [("modul subnetting", "subnetting.pdf"), ("ppt kelompok", "presentasi manpro kelompok 4.pptx"), ("modul 7", "modul 7 routing.pdf")])
def test_the_telling_word_decides_which_file(ctx, document_at, nothing_real, asked, wanted):
    for name in ("subnetting.pdf", "modul 7 routing.pdf", "slide neural network.pptx", "presentasi manpro kelompok 4.pptx"):
        document_at(name, "x")
    assert wanted in work.open_file(ctx, Command("buka_file", text=asked)).message


def test_a_file_just_read_can_be_read_again_for_a_follow_up(sharp, ctx, document_at, nothing_real):  # noqa: F811
    document_at("catatan nlp.md", "Contoh di kelas: kata kucing muncul 3 kali, N = 4.")
    e = sharp(([("baca_file", "catatan nlp.md")], ""), ([], "Isinya TF-IDF."), ([], "Oke."))
    e.command("ringkesin catatan nlp ku dong lev")
    e.command("contoh kucing e itungen sisan sing rinci")
    assert "baca_file: catatan nlp.md" in _scene(e) and "muncul 3 kali" not in _scene(e)


# Yang diklaim

def test_results_of_a_web_search_are_never_made_up():
    plan = Plan(steps=(Guess("cari_web", "latihan soal backprop"),), say="Hasil pencarian teratas: 'Backpropagation step by step'.")
    assert "tidak bisa melihat" in " ".join(doubts.notes(plan, "cariin di gugel trs ksh tau hasil paling atas", {}, None))
    honest = Plan(steps=plan.steps, say="Hasil teratasnya tidak bisa kulihat dari sini, cek sendiri ya.")
    assert not doubts.notes(honest, "cariin di gugel trs ksh tau hasil paling atas", {}, None)


def test_opening_a_player_is_not_playing_music(ctx):
    plan = Plan(steps=(Guess("buka_app", "Spotify"),), say="Istirahat dulu, Raka. Aku puterin Spotify ya.")
    assert doubts.settled(plan, "setelin musik dong", [], ctx.catalog).say == "Istirahat dulu, Raka."


DRAFT = "Selamat sore, Bu Rina. Mohon maaf mengganggu waktunya. Saya Raka, ingin memohon izin terkait pengumpulan revisi WBS proyek Manajemen Proyek. Karena kondisi kesehatan saya kurang baik, apakah boleh saya kumpulkan paling lambat Sabtu ini? Terima kasih banyak, Bu."


@pytest.mark.parametrize("said, new, same", [
    ("kaku bgt kyk surat kelurahan, santaiin dikit", DRAFT.replace("Mohon maaf mengganggu waktunya.", "Mohon maaf mengganggu waktunya, Bu."), True),
    ("kaku bgt kyk surat kelurahan, santaiin dikit", "Sore, Bu Rina. Ini Raka. Saya lagi kurang enak badan, jadi revisi WBS-nya boleh saya kumpulkan Sabtu, Bu? Makasih banyak, Bu.", False),
    ("ganti sabtu jadi minggu", DRAFT.replace("Sabtu", "Minggu"), False), ("sip, kirimin ya", DRAFT, False)])
def test_a_restyled_draft_must_really_change(said, new, same):
    assert doubts.same_again(new, DRAFT, said) is same


# Hitungan yang ditulis

@pytest.mark.parametrize("said, wrong", [
    ("Subnet increment: 256 - 192 = 32. ", True), ("Host: 2^6 - 2 = 62. ", False), ("TF = 3 / 60 = 0,05\\n", False), ("w = 0.5 + 0.2 = 0.7. ", False), ("20/3 = 6,67ms. ", False),
    ("7 x 8 = 54. ", True), ("Total 1.500 + 250 = 1.750 rupiah", False), ("Rp1.500 + 250 = 1.850 rupiah.", True), ("2x + 3 = 7 ", False), ("biner 11 + 01 = 100 ", False),
    ("(0.5 * 2 - 2) * 2 = -2 ", False), ("jam 8 - 10 = 2 jam ", False), ("256 - 192 = 6", False), ("17 / 5 = 3 sisa 2", False), ("11.00 - 08.30 = 2,5 jam", False),
    ("192.168.10.0 - 192.168.10.63 = satu subnet", False), ("log10(1000 / 10) = 2 ", False), ("50 / 200 = 25% ", False), ("3 + 4 = 7 x 2 = 14 ", False)])
def test_written_sums_are_checked(said, wrong):
    assert bool(sums.wrong(said)) is wrong, sums.wrong(said)


def test_a_wrong_sum_names_the_right_answer():
    assert "64" in sums.wrong("256 - 192 = 32. ")


# Menyambung giliran sebelumnya

def test_a_follow_up_about_a_file_reads_it_again_by_itself(sharp, ctx, document_at, nothing_real):  # noqa: F811
    document_at("catatan nlp.md", "Contoh di kelas: kata kucing muncul 3 kali, N = 4.")
    e = sharp(([("baca_file", "catatan nlp.md")], ""), ([], "Isinya TF-IDF."), ([], "Bobot kucing 1,8."))
    e.command("ringkesin catatan nlp ku dong lev")
    reply = e.command("contoh kucing e itungen sisan, sing rinci")
    assert len(e.brain.heard) == 3 and "muncul 3 kali" in e.brain.heard[-1][0] and "1,8" in reply["message"]


@pytest.mark.parametrize("said", ["makasih, bukain spotify dong sekarang", "eh besok hari apa ya"])
def test_another_subject_does_not_read_the_file_again(sharp, ctx, document_at, nothing_real, said):  # noqa: F811
    document_at("catatan nlp.md", "Contoh di kelas.")
    e = sharp(([("baca_file", "catatan nlp.md")], ""), ([], "Isinya TF-IDF."), ([], "Oke, itu saja."))
    e.command("ringkesin catatan nlp ku dong lev")
    e.command(said)
    assert "Contoh di kelas" not in e.brain.heard[-1][0]


def test_cheering_after_everything_is_done_starts_nothing(sharp, ctx, nothing_real):  # noqa: F811
    e = sharp(([], "Discord kubiarkan jalan, ya."), ([("jalankan_mode", "main")], "Gas!"))
    e.command("eh discord jangan diapa apain dulu ntar ada kerkom")
    reply = e.command("iyo gas")
    assert not reply["steps"] and "Gas!" in reply["message"], reply


def test_accepting_an_offer_still_works(sharp, ctx, nothing_real):  # noqa: F811
    e = sharp(([], "Mau kubukakan Spotify sekalian?"), ([("buka_app", "Spotify")], "Gas!"))
    e.command("duh sepi banget ya malam ini lev rasanya")
    assert e.command("iyo gas")["steps"]


def test_what_was_worked_out_is_shown_again_when_a_plan_is_sent_back(sharp, ctx):  # noqa: F811
    e = sharp(([("cari_web", "latihan soal backprop")], "Hasil teratas: 'Backprop step by step'. Bobot barunya 0,7."), ([("cari_web", "latihan soal backprop")], "Bobot barunya 0,7."))
    e.command("cariin di gugel latihan soal backprop trs ksh tau hasil paling atas, sama w barunya brp")
    assert "Bobot barunya 0,7" in _scene(e)


def test_closing_is_never_claimed_before_it_happens():
    from levian.engine import _undone
    assert _undone("Siap, Raka. Aku juga sudah tutup Discord dan Steam supaya kamu bisa fokus.") == "Siap, Raka."
    assert _undone("Aku belum tutup apa pun supaya kamu bisa pilih.") != ""


def test_naming_the_task_opens_its_own_file(sharp, ctx, tmp_path, nothing_real, opened):  # noqa: F811
    folder = next(iter(ctx.courses.values()))
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("tugas erd.docx", "normalisasi.pdf"):
        (folder / name).write_text("x", encoding="utf-8")
    label = next(e.label for e in ctx.catalog.matkul if ctx.courses.get(e.id) == folder)
    reply = sharp(([("buka_proyek", f"tugas erd {label}")], "")).command("bukain tugas erd yang itu dong lev")
    assert "tugas erd.docx" in str(reply) and "normalisasi" not in str(reply), reply


def test_an_event_without_a_clock_does_not_invent_one(sharp, ctx):  # noqa: F811
    reply = sharp(([("tambah_tugas", "kuis nlp", {"waktu": "2027-01-05"})], "")).command("masukin kuis nlp hari selasa ke tugas, jam e aku gatau")
    assert "23.59" not in reply["message"] and "jamnya" in reply["message"].lower(), reply["message"]


# Nama berkas yang tidak ada: lihat dulu apa yang ada, baru pilih

@pytest.mark.parametrize("guessed, real", [("PPT WBS kelompok 4", "presentasi manpro kelompok 4.pptx"), ("sing gawe presentasi besok iku", "presentasi manpro kelompok 4.pptx"), ("excel pasangane", "WBS proyek.xlsx")])
def test_a_file_name_that_does_not_exist_is_chosen_from_what_is_there(sharp, ctx, document_at, nothing_real, guessed, real):  # noqa: F811
    for name in ("presentasi manpro kelompok 4.pptx", "WBS proyek.xlsx", "subnetting.pdf"):
        document_at(name, "x")
    e = sharp(([("buka_file", guessed)], "Siap."), ([("buka_file", real)], "Siap."))
    reply = e.command(f"bukain {guessed} dong lev sekarang")
    assert real in e.brain.heard[-1][0] and len(e.brain.heard) == 2 and f"Buka file: {real}" in _opened(reply), reply


def test_a_file_that_exists_opens_at_once(sharp, ctx, document_at, nothing_real):  # noqa: F811
    document_at("subnetting.pdf", "x")
    e = sharp(([("buka_file", "modul subnetting")], "Siap."))
    assert "subnetting.pdf" in e.command("bukain modul subnetting dong lev sekarang")["message"] and len(e.brain.heard) == 1


def test_a_missing_file_is_only_looked_for_once(sharp, ctx, document_at, nothing_real):  # noqa: F811
    document_at("subnetting.pdf", "x")
    e = sharp(([("buka_file", "skripsi mbak rani")], "Siap."), ([], "Tidak ada berkas skripsi mbak Rani di laptop ini."))
    assert "Tidak ada" in e.command("bukain skripsi mbak rani dong lev sekarang")["message"] and len(e.brain.heard) == 2


# Yang diminta dilewati

@pytest.mark.parametrize("said, opens", [
    ("gas.. tp spotify ne skip, adikku wes turu", "Visual Studio Code"), ("gas, spotify gausah dulu ya", "Visual Studio Code"), ("gas tanpa spotify", "Visual Studio Code"),
    ("gas, spotify ojo sek", "Visual Studio Code"), ("gas, spotify jangan lupa", "Visual Studio Code, Spotify"), ("gas, spotify ga usah ditutup", "Visual Studio Code, Spotify"), ("gas", "Visual Studio Code, Spotify")])
def test_what_is_skipped_is_not_opened(ctx, said, opens):
    plan = doubts.settled(Plan(steps=(Guess("buka_app", "Visual Studio Code, Spotify"),)), said, [], ctx.catalog)
    assert [s.target for s in plan.steps] == [opens]


def test_a_taught_command_with_its_words_swapped_goes_to_the_brain(sharp, ctx, nothing_real):  # noqa: F811
    ctx.memory.add_fact("'mode kuli' = buka Discord, YouTube Music", NOW)
    e = sharp(([("buka_app", "Discord")], "Gas!"))
    assert "Discord" in _opened(e.command("kuli mode lgi nih, gasss")) and e.brain.heard


# Ingatan yang berubah

def _notes(said, *planned, facts=()):
    return " ".join(doubts.notes(Plan(steps=planned), said, dict(enumerate(facts, 1)), None))


def test_a_moved_class_replaces_the_old_hour():
    old, new = "Kuliah Sistem Operasi setiap Senin jam 10 di R.302", Guess("ingat", "Kuliah Sistem Operasi setiap Rabu jam 13.00 di R.302")
    for said in ("sisop dipindah jd rebo jam 1 siang", "kelas sisop digeser ke rebo jam 1", "jam sisop diubah jadi rebo jam 1"):
        assert "#1" in _notes(said, new, facts=[old]), said


def test_a_member_who_only_changed_his_part_is_not_lost():
    old = "Kelompok manpro Raka: Dimas (WBS), Sekar (slide), Bayu"
    said = "Bayu pindah kelompok wkwk, gantine Intan. trs WBS skrg aku yg pegang, si Dimas jd bikin slide bareng Sekar"
    told = _notes(said, Guess("ingat", "Kelompok manpro Raka: Intan, Sekar (slide), Raka (WBS)", using="#1"), facts=[old])
    assert "Dimas" in told and "Bayu" not in told.split("Tidak ada")[-1], told
    assert not _notes(said, Guess("ingat", "Kelompok manpro Raka: Intan, Sekar (slide), Dimas (slide), Raka (WBS)", using="#1"), facts=[old])


@pytest.mark.parametrize("said, facts, names", [
    ("catatan nlp ku tu tak sebut 'primbon' ya", (), "primbon"), ("eh ganti deh, primbon skrg buat pdf subnetting aja", ("'primbon' = catatan nlp.md",), "primbon"),
    ("primbon isinya apa aja", ("'primbon' = catatan nlp.md",), "")])
def test_a_quoted_nickname_is_kept_as_one(said, facts, names):
    told = _notes(said, Guess("cari_file", "subnetting"), facts=facts)
    assert (names in told and bool(told)) if names else not told, told


def test_closing_said_from_the_other_side_is_not_claimed_early():
    from levian.engine import _undone
    assert "kututup" not in _undone("Siap, Chrome, Excel, sama Steam sudah kututup biar laptopmu lebih enteng buat gladi nanti.")


def test_the_file_list_for_the_brain_is_never_shown(sharp, ctx, document_at, nothing_real):  # noqa: F811
    document_at("subnetting.pdf", "x")
    e = sharp(([("buka_file", "skripsi mbak rani")], ""), ([], ""))
    reply = e.command("bukain skripsi mbak rani dong lev sekarang")
    assert "Berkas yang ada" in e.brain.heard[1][0] and "Berkas yang ada" not in str(reply), reply


@pytest.mark.parametrize("said, opens", [("trs bukain tugas erd yg basdat dong lev", "tugas erd.docx"), ("yaudah bukain aja yg itu dong lev", "")])
def test_the_file_named_in_the_message_wins_over_the_newest_in_the_course(sharp, ctx, nothing_real, said, opens):  # noqa: F811
    entry = next(e for e in ctx.catalog.matkul if e.id in ctx.courses)
    ctx.courses[entry.id].mkdir(parents=True, exist_ok=True)
    for name in ("tugas erd.docx", "normalisasi.pdf"):
        (ctx.courses[entry.id] / name).write_text("x", encoding="utf-8")
    reply = sharp(([("buka_proyek", entry.label)], "")).command(said)
    assert ("Buka file" in _opened(reply) and "normalisasi" not in str(reply)) if opens else "Lanjut kuliah" in _opened(reply), reply


@pytest.mark.parametrize("said, asked", [("klo ada tugas sblm senin bukain word, klo gaada stelin spotify ae", True), ("tugasku apa aja, trs bukain spotify", False)])
def test_the_condition_is_settled_before_the_planned_step_is_repeated(sharp, ctx, nothing_real, said, asked):  # noqa: F811
    ctx.memory.add_task("ERD perpustakaan", "", NOW)
    e = sharp(([("cek_tugas", ""), ("buka_app", "Spotify")], ""), ([], "Ada ERD perpustakaan."))
    e.command(said)
    assert ("apakah syaratnya terpenuhi" in str(e.brain.heard[1])) is asked
    assert ("hanya bila syaratnya terpenuhi" in str(e.brain.heard[-1])) is asked  # tidak membuka juga jawaban yang sah
