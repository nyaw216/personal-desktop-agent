"""Alur jadwal dari obrolan sampai tersimpan: daftar tugas, tambah, "jadwalkan semua, malam ini libur", tawar-menawar, lalu dipakai."""

import json
import sqlite3
from datetime import datetime, timedelta

import pytest

from levian.contracts import Guess
from levian.memory.db import Memory

from test_engine import engine

THURSDAY = datetime(2026, 12, 31, 16, 0)


@pytest.fixture
def week(ctx):
    ctx.now = lambda: THURSDAY
    for title, course, due in (("Laporan praktikum jarkom", "", datetime(2027, 1, 4, 23, 59)), ("Resume jurnal NLP", "NLP", datetime(2027, 1, 2, 12, 0)), ("Rapat himpunan", "", datetime(2027, 1, 1, 19, 0))):
        ctx.memory.add_task(title, course, due)
    return ctx


def talk(ctx, *messages, plan=None):
    e = engine(ctx, Guess("tanya"), plan)
    return e, [e.command(m) for m in messages]


def deed(e, reply):
    past = e._past.get(reply["id"])
    return past.action if past else ""


def sessions(reply):
    return [(d["day"], i["time"], i["title"]) for d in reply["plan"] for i in d["items"] if i["kind"] == "tugas"]


def test_the_whole_request_the_owner_described(week):
    e = engine(week, Guess("tanya"), {"aksi": "tambah_tugas", "target": "tubes basdat", "waktu": "8 januari jam 23.59"})
    added = e.command("tambahin tubes basdat dikumpul 8 januari jam 23.59")
    assert added["status"] == "selesai" and len(week.memory.tasks()) == 4
    asked = e.command("tolong jadwalkan semua agenda/tugas itu kalau malam ini aku mau libur dulu")
    assert asked["status"] == "konfirmasi" and asked["confirm"]["label"] == "Pakai jadwal ini" and not week.memory.blocks()
    assert "Malam ini kukosongkan" in asked["message"] and "Resume jurnal NLP" in asked["message"] and "paling berat tubes basdat" in asked["message"]
    assert not any(day.startswith("Hari ini") for day, *_ in sessions(asked))
    assert {title for *_, title in sessions(asked)} == {"tubes basdat", "Laporan praktikum jarkom", "Resume jurnal NLP"}
    assert any(i["kind"] == "agenda" and i["title"] == "Rapat himpunan" for d in asked["plan"] for i in d["items"])
    saved = e.command("oke pakai jadwal itu")
    assert saved["status"] == "selesai" and "Kuingatkan" in saved["message"]
    blocks = week.memory.blocks()
    assert blocks and all(datetime.fromisoformat(b["start"]) >= datetime(2027, 1, 1) for b in blocks)
    due = {t["id"]: t["due"] for t in week.memory.tasks()}
    assert all(b["end"] <= due[b["task"]] for b in blocks)
    rapat = (datetime(2027, 1, 1, 19), datetime(2027, 1, 1, 20))
    assert not any(datetime.fromisoformat(b["start"]) < rapat[1] and rapat[0] < datetime.fromisoformat(b["end"]) for b in blocks)


def test_conditions_can_be_negotiated_before_it_is_saved(week):
    e, (first, second, third) = talk(week, "jadwalin semua tugasku", "sabtu aku ga bisa", "laporan jarkom cuma butuh 1 jam")
    assert any("Sabtu" in day for day, *_ in sessions(first))
    assert not any("Sabtu" in day for day, *_ in sessions(second)) and "Sabtu kukosongkan" in second["message"]
    assert "Sabtu kukosongkan" in third["message"] and any("±1 jam, sesuai katamu" in d for d in third["details"])
    assert e.choose(first["confirm"]["token"])["status"] == "ditolak" and not week.memory.blocks()


def test_what_was_shown_is_exactly_what_is_saved(week):
    e, (asked,) = talk(week, "susun jadwalku, malam ini libur")
    e.choose(asked["confirm"]["token"])
    shown = sum((datetime.strptime(t[-5:], "%H.%M") - datetime.strptime(t[:5], "%H.%M")).seconds // 60 for _, t, _ in sessions(asked))
    kept = sum((datetime.fromisoformat(b["end"]) - datetime.fromisoformat(b["start"])).seconds // 60 for b in week.memory.blocks())
    assert 0 <= shown - kept <= 15 * len(week.memory.blocks())


def test_a_correction_is_remembered_for_the_next_task_of_that_kind(week):
    e, (_, asked) = talk(week, "jadwalin semua", "laporan jarkom cukup 1 jam")
    e.choose(asked["confirm"]["token"])
    assert week.settings["effort"] == {"laporan": 60}


def test_conditions_stay_until_asked_to_start_over(week):
    e, (asked,) = talk(week, "jadwalin tugasku, sabtu libur, aku biasanya bisa jam 8 sampai 10 malam")
    e.choose(asked["confirm"]["token"])
    again = e.command("jadwalin ulang")
    assert "Sabtu kukosongkan" in again["message"] and "20.00–22.00" in again["message"]
    fresh = e.command("jadwalin ulang dari nol")
    assert "Sabtu kukosongkan" not in fresh["message"] and week.memory.conditions()
    e.choose(fresh["confirm"]["token"])
    assert not week.memory.conditions() and week.settings["study_hours"] == []


def test_saying_tonight_is_off_moves_tonights_session(week):
    e, (asked,) = talk(week, "jadwalin semua tugasku")
    e.choose(asked["confirm"]["token"])
    assert any(b["start"].startswith("2026-12-31") for b in week.memory.blocks())
    moved = e.command("malam ini aku libur deh")
    assert moved["status"] == "konfirmasi" and not any(day.startswith("Hari ini") for day, *_ in sessions(moved))


def test_a_missed_session_is_planned_again(week):
    e, (asked,) = talk(week, "jadwalin semua tugasku")
    e.choose(asked["confirm"]["token"])
    before = sum((datetime.fromisoformat(b["end"]) - datetime.fromisoformat(b["start"])).seconds // 60 for b in week.memory.blocks())
    week.now = lambda: THURSDAY + timedelta(days=1)
    again = e.command("kemarin belum sempat kukerjain")
    e.choose(again["confirm"]["token"])
    assert sum((datetime.fromisoformat(b["end"]) - datetime.fromisoformat(b["start"])).seconds // 60 for b in week.memory.blocks()) == before


def test_each_session_gets_a_reminder_and_finishing_clears_them(week):
    e, (asked,) = talk(week, "jadwalin semua tugasku")
    e.choose(asked["confirm"]["token"])
    first = datetime.fromisoformat(week.memory.blocks()[0]["start"])
    assert [c for c in week.memory.due_cards(first) if c["title"].startswith("Waktunya ")]
    for task in week.memory.tasks():
        week.memory.finish_task(task["id"])
    assert not [c for c in week.memory.due_cards(first + timedelta(days=9)) if c["title"].startswith("Waktunya ")]


@pytest.mark.parametrize("text", ["jadwalku hari ini apa aja", "hari ini aku ngerjain apa ya", "liat jadwalku dong", "malam ini garap apa", "jadwal besok gimana"])
def test_asking_for_the_schedule_shows_it(week, text):
    e, (asked,) = talk(week, "jadwalin semua tugasku")
    e.choose(asked["confirm"]["token"])
    reply = e.command(text)
    assert deed(e, reply) == "lihat_jadwal" and reply["status"] == "selesai" and reply["plan"]


def test_without_a_schedule_it_offers_to_make_one(week):
    e, (reply,) = talk(week, "jadwalku hari ini apa aja")
    assert not sessions(reply) and [o["label"] for o in reply["options"]] == ["Susun jadwalnya"]
    assert e.command("boleh")["status"] == "konfirmasi"


@pytest.mark.parametrize("text", ["cari jadwal kereta ke jogja", "jadwal bola malam ini", "bukain file jadwal kuliah", "susun jadwal proyek jadi tabel gantt", "buka spotify"])
def test_other_schedules_are_not_taken_over(week, text):
    e, (reply,) = talk(week, text)
    assert deed(e, reply) not in ("susun_jadwal", "lihat_jadwal") and not reply["plan"]


def test_one_event_is_noted_not_spread(week):
    e = engine(week, Guess("tanya"), {"aksi": "tambah_tugas", "target": "meeting sama Budi", "waktu": "besok jam 3 sore"})
    reply = e.command("jadwalin meeting sama Budi besok jam 3 sampai 5 sore")
    row = next(t for t in week.memory.tasks() if "Budi" in t["title"])
    assert reply["status"] == "selesai" and "mulai" in reply["message"] and row["due"] == "2027-01-01T15:00" and row["lasts"] == 120


def test_new_task_and_schedule_in_one_breath(week):
    plan = {"maksud": "", "jawab": "", "langkah": [{"aksi": "tambah_tugas", "target": "kuis kalkulus", "waktu": "senin jam 9"}, {"aksi": "susun_jadwal", "target": ""}]}
    e, (reply,) = talk(week, "catat kuis kalkulus senin jam 9 terus jadwalin semuanya, malam ini aku libur", plan=plan)
    assert reply["status"] == "konfirmasi" and "Dicatat: kuis kalkulus" in reply["message"] and "Malam ini kukosongkan" in reply["message"]
    assert any(title == "kuis kalkulus" for *_, title in sessions(reply))


def test_the_brain_only_nudges_the_estimate(week):
    week.judge = lambda titles: {t: (500.0, f"sangat panjang {n}") for n, t in enumerate(titles)}
    _, (asked,) = talk(week, "jadwalin semua tugasku")
    assert any("Laporan praktikum jarkom: ±5 jam" in d and "sangat panjang" in d for d in asked["details"])


def test_nothing_to_plan_is_said_plainly(ctx):
    _, (reply,) = talk(ctx, "jadwalin semua tugasku")
    assert reply["status"] == "ditolak" and "Daftar tugasmu masih kosong" in reply["message"]


def test_too_much_work_is_admitted(ctx):
    ctx.now = lambda: THURSDAY
    ctx.memory.add_task("Skripsi bab 4", "", THURSDAY + timedelta(hours=20))
    _, (asked,) = talk(ctx, "jadwalin tugasku tapi malam ini libur")
    assert "kurang" in asked["message"] and "Skripsi" in asked["message"]


def test_data_from_an_older_version_still_opens(tmp_path):
    db = sqlite3.connect(tmp_path / "lama.db")
    db.execute("CREATE TABLE tasks(id INTEGER PRIMARY KEY, title TEXT NOT NULL, course TEXT NOT NULL DEFAULT '', due TEXT NOT NULL, done_at TEXT, created TEXT NOT NULL)")
    db.execute("INSERT INTO tasks(title,due,created) VALUES('Makalah','2027-01-05T10:00','2026-12-30')")
    db.commit()
    db.close()
    memory = Memory(tmp_path / "lama.db")
    row = memory.tasks()[0]
    assert (row["title"], row["minutes"], row["lasts"]) == ("Makalah", 0, 0) and memory.blocks() == []
    memory.close()


def test_the_stored_command_never_leaks_into_what_is_shown(week):
    e, (asked,) = talk(week, "jadwalin semua tugasku")
    assert "{" not in json.dumps([asked["message"], asked["steps"], asked["details"], asked["confirm"]["label"]])[1:].replace('{"label"', "")


def test_the_brain_sorts_out_messy_conditions_and_the_words_are_not_stored(week):
    heard = []

    def wish(text, titles, now, ahead):
        heard.append((text, titles))
        return {"maksud": "", "maks_jam_sehari": 0, "tugas": [{"nomor": 9, "jam": 3, "sisa_persen": 100, "dahulukan": False}],
                "syarat": [{"hari": "hari ini", "hingga_hari": "", "dari_jam": "18.00", "sampai_jam": "24.00", "bisa": False}]}
    week.wish = wish
    e, (asked,) = talk(week, "jadwalin smua dong, mlm ni gw tepar")
    assert not any(day.startswith("Hari ini") for day, *_ in sessions(asked)) and heard[0][1][0]
    e.choose(asked["confirm"]["token"])
    assert "tepar" not in json.dumps(week.memory.conditions())


def test_a_broken_answer_from_the_brain_falls_back_to_the_rules(week):
    week.wish = lambda *_: {"syarat": [{"hari": "kapan-kapan"}]}
    _, (asked,) = talk(week, "jadwalin semua, malam ini libur")
    assert "Malam ini kukosongkan" in asked["message"]


def test_a_day_the_owner_never_said_is_not_believed(week):
    """Otak menyontek "Senin" dari tugas lain di obrolan, padahal pesannya menyebut 9 Januari."""
    e = engine(week, Guess("tanya"), {"aksi": "tambah_tugas", "target": "tubes sisop", "waktu": "Senin 23.59"})
    e.command("tambahin tubes sisop dikumpul tanggal 9 januari jam 23.59 dong")
    assert next(t["due"] for t in week.memory.tasks() if t["title"] == "tubes sisop") == "2027-01-09T23:59"


def add(*rows):
    return {"maksud": "", "jawab": "", "langkah": [{"aksi": "tambah_tugas", "target": t, "waktu": w} for t, w in rows]}


@pytest.mark.parametrize("text, plan, due", [
    ("besok pagi jam 8 ada ujian kalkulus sama deadline essay jumat jam 5 sore", add(("ujian kalkulus", "jumat jam 5 sore"), ("essay", "jumat jam 5 sore")), {"ujian kalkulus": "2027-01-01T08:00", "essay": "2027-01-01T17:00"}),
    ("skripsi bab 4 tgl 15 januari, laporan magang tgl 10, sama ppt seminar tgl 8", add(("skripsi bab 4", "15 januari"), ("laporan magang", "10"), ("ppt seminar", "8")),
     {"skripsi bab 4": "2027-01-15T23:59", "laporan magang": "2027-01-10T23:59", "ppt seminar": "2027-01-08T23:59"}),
    ("tubes sisop dikumpul tanggal 9 januari jam 23.59", add(("tubes sisop", "selasa 9 januari jam 23.59"), ("ppt hantu", "besok")), {"tubes sisop": "2027-01-09T23:59"}),
    ("makalah agama sama essay pkn dikumpul rabu jam 10", add(("makalah agama", "rabu"), ("essay pkn", "")), {"makalah agama": "2027-01-06T10:00", "essay pkn": "2027-01-06T10:00"}),
    ("tadi pagi dosen bilang resume dikumpul sabtu 2 januari jam 9 pagi", add(("resume", "pagi")), {"resume": "2027-01-02T09:00"}),
])
def test_each_new_task_gets_the_time_written_next_to_it(ctx, text, plan, due):
    ctx.now = lambda: THURSDAY
    engine(ctx, Guess("tanya"), plan).command(text)
    assert {t["title"]: t["due"] for t in ctx.memory.tasks()} == due


def test_new_tasks_and_a_request_for_a_schedule_need_no_magic_word(ctx):
    ctx.now = lambda: THURSDAY
    _, (asked,) = talk(ctx, "laporan magang tgl 10, sama ppt seminar tgl 8. enaknya dikerjain kapan aja tuh", plan=add(("laporan magang", "tgl 10"), ("ppt seminar", "tgl 8")))
    assert asked["status"] == "konfirmasi" and {t for *_, t in sessions(asked)} == {"laporan magang", "ppt seminar"}


@pytest.mark.parametrize("text, new", [
    ("jadwalin tubesku dong, sabtu libur", ""), ("susun jadwal, laporan jarkom yang dikumpul senin 4 januari duluan", ""),
    ("besok ada ujian kalkulus, jam 8 pagi, tolong jadwalin belajarnya", "besok ada ujian kalkulus, jam 8 pagi"),
    ("makalah agama dan essay pkn dikumpul rabu, jadwalin ya, malam ini aku libur", "makalah agama dan essay pkn dikumpul rabu"),
])
def test_new_work_is_told_apart_from_conditions(week, text, new):
    assert engine(week, Guess("tanya"))._new_work(text) == new


def test_when_do_i_work_on_one_task(week):
    e, (asked,) = talk(week, "jadwalin semua tugasku")
    e.choose(asked["confirm"]["token"])
    reply = e.command("laporan jarkom kukerjain kapan aja?")
    assert deed(e, reply) == "lihat_jadwal" and {t for *_, t in sessions(reply)} == {"Laporan praktikum jarkom"}


def test_a_nickname_with_nya_finishes_the_task(week):
    reply = engine(week, Guess("tanya"), {"aksi": "tandai_selesai", "target": "jarkom nya"}).command("jarkom nya udah kelar nih")
    assert reply["status"] == "selesai" and len(week.memory.tasks()) == 2


def test_the_draft_survives_a_question_in_between(week):
    e, (asked, why, saved) = talk(week, "jadwalin semua tugasku", "kok laporan jarkom lama banget?", "ya udah simpen aja")
    assert "Laporan praktikum jarkom: ±3 jam" in why["message"] and "Resume" not in why["message"]
    assert saved["status"] == "selesai" and week.memory.blocks()


def test_what_the_owner_wants_first_goes_first(ctx):
    ctx.now = lambda: THURSDAY
    ctx.memory.add_task("ujian kalkulus", "", datetime(2027, 1, 1, 8, 0))
    ctx.memory.add_task("essay inggris", "", datetime(2027, 1, 1, 17, 0))
    _, (_, asked) = talk(ctx, "jadwalin semua tugasku", "essaynya duluan aja")
    assert sessions(asked)[0][2] == "essay inggris" and "essay inggris kudahulukan" in asked["message"].lower()


def test_the_length_of_one_task_is_not_a_daily_limit(week):
    week.wish = lambda *a: {"syarat": [], "maks_jam_sehari": 5, "tugas": []}
    _, (_, limited, longer) = talk(week, "jadwalin semua tugasku", "maksimal 2 jam sehari", "laporan jarkom paling 5 jam")
    assert "aling lama 2 jam sehari" in limited["message"]
    assert "aling lama 2 jam sehari" in longer["message"] and "Laporan praktikum jarkom kuhitung 5 jam" in longer["message"]


def test_a_daily_limit_and_a_task_length_in_one_message(week):
    _, (_, both) = talk(week, "jadwalin semua tugasku", "laporan jarkom cukup 1 jam, maksimal 3 jam sehari")
    assert "aling lama 3 jam sehari" in both["message"] and "kuhitung 1 jam" in both["message"]


@pytest.mark.parametrize("saved", [False, True])
def test_why_a_task_is_on_that_day_comes_from_the_schedule(week, saved):
    messages = ["jadwalin semua tugasku, malam ini libur, sabtu aku pergi"] + ["oke"] * saved
    e, replies = talk(week, *messages)
    day = next(d for d, _, title in sessions(replies[0]) if "Laporan" in title).split(",")[0]
    told = e.command(f"kenapa laporan ditaruh hari {day.split('(')[-1].lower()}?")
    assert "Laporan praktikum jarkom tenggatnya" in told["message"] and "malam ini dan Sabtu kamu minta kosong" in told["message"]
    assert "terisi Resume jurnal NLP yang tenggatnya lebih dekat" in told["message"] and ("bilang \"oke\"" in told["message"]) != saved


def test_why_on_a_day_without_that_task_is_corrected(week):
    e, _ = talk(week, "jadwalin semua tugasku, malam ini libur, sabtu aku pergi")
    assert "tidak kutaruh Sabtu" in e.command("kok laporan jarkom ditaruh sabtu sih?")["message"]


def test_what_am_i_doing_tomorrow_shows_the_schedule_only_when_there_is_one(week):
    e, _ = talk(week, "jadwalin semua tugasku, malam ini libur", "oke")
    assert e.command("besok aku ngapain aja?")["plan"]
    assert not e.command("tanggal 20 januari ngapain ya enaknya")["plan"]
