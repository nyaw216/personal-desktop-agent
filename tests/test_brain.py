import json
import threading
from dataclasses import replace
from pathlib import Path

import pytest

from levian.brain import local, models
from levian.brain.local import LocalBrain, LocalUnavailable, Model

ANSWER = json.dumps({"maksud": "Buka Spotify.", "langkah": [{"aksi": "buka_app", "target": "spotify"}], "jawab": "Siap."})


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """Mesin palsu: `works` menentukan percobaan mana yang berhasil hidup."""
    started, state = [], {"works": lambda arguments: True}

    class Process:
        def __init__(self, arguments, **_):
            started.append(arguments)
            self.dead = None if state["works"](arguments) else 1

        def poll(self):
            return self.dead

        def terminate(self):
            self.dead = 0

        def wait(self, timeout):
            return self.dead

    (tmp_path / "server.exe").touch()
    (tmp_path / models.CHOSEN.file).touch()
    monkeypatch.setattr(local.subprocess, "Popen", Process)
    monkeypatch.setattr(local, "_tie_to_us", lambda process: None)
    monkeypatch.setattr(local.egress, "loopback", lambda port, path, *rest: (200, None))
    monkeypatch.setattr(local.egress, "loopback_stream", lambda *rest: iter((ANSWER[:40], ANSWER[40:])))
    return LocalBrain(tmp_path, models.CHOSEN, engine=tmp_path / "server.exe"), started, state


def test_uses_the_gpu_first_and_starts_only_once(machine):
    brain, started, _ = machine
    assert brain.plan("buka spotify").steps[0].action == "buka_app" and brain.plan("buka spotify")
    assert len(started) == 1 and "--device" not in started[0]


def test_falls_back_to_the_processor_when_the_gpu_cannot_hold_it(machine):
    brain, started, state = machine
    state["works"] = lambda arguments: "--device" in arguments
    assert brain.plan("buka spotify").steps[0].target == "spotify" and started[-1][-2:] == ["--device", "none"]


def test_the_helper_that_guesses_ahead_is_optional(machine):
    """Pendamping yang tidak didukung mesinnya hanya membuat Levian lebih lambat, bukan mati."""
    brain, started, state = machine
    brain.model = replace(models.CHOSEN, helper="penebak.gguf")
    state["works"] = lambda arguments: "--model-draft" not in arguments
    assert brain.plan("buka spotify").steps
    assert started[0][started[0].index("--model-draft") + 1].endswith("penebak.gguf") and "--device" not in started[1] and len(started) == 2


def test_gives_up_with_a_plain_reason(machine):
    brain, started, state = machine
    state["works"] = lambda arguments: False
    with pytest.raises(LocalUnavailable, match="gagal dimuat"):
        brain.plan("buka spotify")
    assert len(started) == 3 and brain.state == "mati"


def test_stays_asleep_during_a_game(machine):
    brain, started, _ = machine
    brain._busy = lambda: True
    with pytest.raises(LocalUnavailable, match="game"):
        brain.plan("buka spotify")
    assert started == []


def test_is_released_when_idle(machine, monkeypatch):
    brain, _, _ = machine
    brain.warm()
    brain.rest()
    assert brain.state == "siap"
    brain._used -= 3600
    brain.rest()
    assert brain.state == "mati"


@pytest.mark.parametrize("free, plugged, state", [(6, True, "siap"), (2, True, "mati"), (6, False, "mati")])
def test_stays_ready_longer_only_when_that_costs_the_user_nothing(machine, monkeypatch, free, plugged, state):
    brain, _, _ = machine
    monkeypatch.setattr(local, "_plugged", lambda: plugged)
    brain.warm()
    brain._free = lambda: free
    brain._used -= local._IDLE_SECONDS + 60
    brain.rest()
    assert brain.state == state
    brain._used -= 3600
    brain.rest()
    assert brain.state == "mati"


@pytest.fixture
def two(machine, tmp_path):
    """Laptop yang sanggup memakai model besar, dengan model kecil sebagai cadangan."""
    _, started, state = machine
    big = Model("besar", "Besar", "besar.gguf", "", "", 14000, sharp=True, ram_gb=12)
    (tmp_path / big.file).touch()
    state["free"] = 20.0
    return LocalBrain(tmp_path, big, engine=tmp_path / "server.exe", spare=models.QWEN_4B, free=lambda: state["free"]), started, state


def used(started):
    return [Path(a[a.index("-m") + 1]).name for a in started]


def test_the_best_model_answers_when_the_laptop_has_room(two):
    brain, started, _ = two
    assert brain.sharp and brain.plan("buka spotify") and used(started) == ["besar.gguf"]


def test_the_small_model_steps_in_while_memory_is_short_and_steps_back_after(two):
    brain, started, state = two
    state["free"] = 6.0
    assert not brain.sharp and brain.plan("buka spotify") and used(started) == [models.QWEN_4B.file]
    state["free"] = 20.0
    assert not brain.sharp, "yang sedang jalan menentukan cara bicaranya"
    brain.unload()
    assert brain.sharp and brain.plan("buka spotify") and used(started)[-1] == "besar.gguf"


def test_a_running_model_is_not_judged_by_the_memory_it_uses_itself(two):
    brain, started, state = two
    brain.warm()
    state["free"] = 3.0
    assert brain.sharp and brain.plan("buka spotify") and used(started) == ["besar.gguf"]


def test_the_small_model_works_until_the_big_one_is_downloaded(two, tmp_path):
    brain, started, _ = two
    (tmp_path / "besar.gguf").unlink()
    assert (brain.state, brain.installed) == ("mati", False)
    assert brain.plan("buka spotify") and used(started) == [models.QWEN_4B.file]


def test_without_any_model_nothing_counts_as_sharp(two, tmp_path):
    brain, _, _ = two
    for name in ("besar.gguf", models.QWEN_4B.file):
        (tmp_path / name).unlink()
    assert (brain.state, brain.sharp) == ("belum_ada", False)


def test_a_big_model_that_refuses_to_start_hands_over_to_the_small_one(two):
    brain, started, state = two
    state["works"] = lambda arguments: "besar.gguf" not in str(arguments)
    assert brain.plan("buka spotify") and used(started) == ["besar.gguf", "besar.gguf", models.QWEN_4B.file]
    assert not any("--device" in a for a in started), "model besar tanpa GPU terlalu lambat untuk diajak bicara"


def test_without_a_spare_the_only_model_is_used_even_when_memory_is_short(two):
    brain, started, state = two
    brain.spare, state["free"] = None, 3.0
    assert brain.plan("buka spotify") and used(started) == ["besar.gguf"]


@pytest.mark.parametrize(("ram", "vram", "expected"), [(32, 8, models.BEST), (16, 8, models.QWEN_4B), (32, 0, models.QWEN_4B), (8, 0, models.QWEN_4B), (31.2, 7.99, models.BEST)])
def test_each_laptop_gets_the_model_it_can_carry(ram, vram, expected):
    assert models.for_laptop(ram, vram)[0] == expected


# Mengunduh

@pytest.fixture
def in_two_parts(tmp_path, monkeypatch):
    model = Model("belah", "Belah", "belah-1.gguf", "https://huggingface.co/a/1", "s1", 30, more=(("belah-2.gguf", "https://huggingface.co/a/2", "s2"),))
    fetched, state = [], {"free": 10**12, "stop_at": ""}

    def download(url, target, sha256, progress, cancelled):
        fetched.append((url[-1], sha256))
        progress(10_000_000, 10_000_000)
        if state["stop_at"] == url[-1]:
            raise OSError("putus")
        target.write_bytes(b"x" * 10)
    monkeypatch.setattr(local.egress, "download", download)
    monkeypatch.setattr(local.shutil, "disk_usage", lambda path: type("", (), {"free": state["free"]})())
    (tmp_path / "server.exe").touch()
    return LocalBrain(tmp_path, model, engine=tmp_path / "server.exe"), fetched, state


def fetch(brain):
    brain.download()
    for thread in threading.enumerate():
        if thread.name == "levian-unduh":
            thread.join(5)


def test_every_part_is_needed_before_the_model_counts_as_installed(in_two_parts, tmp_path):
    brain, fetched, state = in_two_parts
    state["stop_at"] = "2"
    fetch(brain)
    assert not brain.installed and brain.state == "belum_ada" and "lagi" in brain.error
    state["stop_at"] = ""
    fetch(brain)
    assert fetched == [("1", "s1"), ("2", "s2"), ("2", "s2")], "bagian yang sudah utuh tidak diunduh ulang"
    assert brain.installed and brain.state == "mati" and not brain.error
    brain.delete()
    assert not brain.installed and not list(tmp_path.glob("*.gguf"))


def test_the_percentage_covers_all_parts(in_two_parts, monkeypatch):
    brain, _, state = in_two_parts
    seen = []
    keep = local.egress.download
    monkeypatch.setattr(local.egress, "download", lambda *a: (keep(*a), seen.append(brain.percent)))
    fetch(brain)
    assert seen[0] < 50 and seen == sorted(seen)


def test_a_full_disk_is_reported_before_downloading(in_two_parts):
    brain, fetched, state = in_two_parts
    state["free"] = 20_000_000
    fetch(brain)
    assert fetched == [] and "ruang" in brain.error and brain.state == "belum_ada"


@pytest.fixture
def sharp(machine, monkeypatch):
    """Otak tajam yang mencatat permintaannya; `says` jawaban untuk tiap permintaan setelah pemanasan."""
    brain, started, _ = machine
    brain.model = replace(models.CHOSEN, sharp=True)
    brain.warm()
    asked, says = [], []

    def stream(port, path, payload, *_):
        asked.append(payload)
        return iter(says.pop(0))
    monkeypatch.setattr(local.egress, "loopback_stream", stream)
    return brain, started, asked, says


HARD = ('{"maksud": "Hitung peluangnya.", "rumit": true, ', '"langkah": [], "jawab": "Ngawur, 1/2."}')
SURE = ("", "", '{"maksud": "Hitung peluangnya.", "rumit": true, "langkah": [], "jawab": "Peluangnya 5/14."}')


def test_a_many_step_question_is_thought_through_before_it_is_answered(sharp):
    brain, _, asked, says = sharp
    says += [HARD, SURE]
    heard = []
    assert brain.plan("5 bola merah 3 biru, peluang ambil 2 merah?", heard=heard.append).say == "Peluangnya 5/14."
    assert asked[0]["thinking_budget_tokens"] == 0 < asked[1]["thinking_budget_tokens"]
    assert asked[0]["chat_template_kwargs"] == asked[1]["chat_template_kwargs"] and asked[0]["messages"][0] == asked[1]["messages"][0]  # awalnya sama, jadi tidak dibaca ulang
    assert asked[1]["max_tokens"] > asked[0]["max_tokens"] and not any("Ngawur" in h for h in heard)


def test_an_ordinary_request_is_answered_without_thinking(sharp):
    brain, _, asked, says = sharp
    says += [('{"maksud": "Buka Spotify.", "rumit": false, "langkah": [{"aksi": "buka_app", "target": "spotify"}], ', '"jawab": "Siap."}')]
    assert brain.plan("buka spotify").steps[0].target == "spotify" and len(asked) == 1
    assert asked[0]["thinking_budget_tokens"] == 0


def test_the_same_turn_never_thinks_twice(sharp):
    brain, _, asked, says = sharp
    says += [SURE]
    assert brain.plan("5 bola merah 3 biru, peluang ambil 2 merah?", quick=True).say == "Peluangnya 5/14." and len(asked) == 1


def test_only_a_sharp_brain_is_given_room_to_think(machine):
    brain, started, _ = machine
    brain.warm()
    assert started[-1][started[-1].index("--reasoning-budget") + 1] == "0"
    brain.unload()
    brain.model = replace(models.CHOSEN, sharp=True)
    brain.warm()
    assert int(started[-1][started[-1].index("--reasoning-budget") + 1]) > 0


@pytest.mark.parametrize("vram, there, expected", [(8, True, "engine-cuda"), (8, False, "engine"), (0, True, "engine")])
def test_the_faster_engine_is_used_only_where_it_can_run(monkeypatch, tmp_path, vram, there, expected):
    from levian.brain import local

    monkeypatch.setattr(local.config, "ROOT", tmp_path / "app")
    monkeypatch.setattr(local.config, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(local.laptop, "vram_gb", lambda: vram)
    for name in ("engine", *(["engine-cuda"] if there else [])):
        (tmp_path / name).mkdir()
        (tmp_path / name / "llama-server.exe").touch()
    assert local.engine_path().parent.name == expected


def test_a_wrong_sum_is_stopped_and_written_again(sharp):
    brain, _, asked, says = sharp
    says += [('{"maksud": "Hitung.", "rumit": false, "langkah": [], "jawab": "256 - 192 = 32, ', 'jadi subnet ketiga mulai 64."}'), ('{"maksud": "Hitung.", "rumit": false, "langkah": [], "jawab": "256 - 192 = 64."}',)]
    assert brain.plan("loncatan /26 berapa").say == "256 - 192 = 64." and len(asked) == 2 and "64" in asked[1]["messages"][1]["content"]


def test_a_wrong_sum_at_the_start_of_a_line_is_stopped_too(sharp):
    brain, _, asked, says = sharp
    says += [(r'{"maksud": "Hitung.", "rumit": false, "langkah": [], "jawab": "Loncatannya:\n256 - 192 = 32\n', 'Jadi 32."}'), ('{"maksud": "Hitung.", "rumit": false, "langkah": [], "jawab": "256 - 192 = 64."}',)]
    assert brain.plan("loncatan /26 berapa").say == "256 - 192 = 64." and len(asked) == 2


def test_a_sum_the_user_wrote_himself_may_be_quoted(sharp):
    brain, _, asked, says = sharp
    says += [('{"maksud": "Menilai.", "rumit": false, "langkah": [], "jawab": "7 x 8 = 54 itu keliru."}',)]
    assert "keliru" in brain.plan("7 x 8 = 54 bener ga").say and len(asked) == 1
