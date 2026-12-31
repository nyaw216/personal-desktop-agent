import json

import pytest

from levian.brain import local, models
from levian.brain.local import LocalBrain, LocalUnavailable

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
    brain._used -= local._IDLE_SECONDS + 1
    brain.rest()
    assert brain.state == "mati"
