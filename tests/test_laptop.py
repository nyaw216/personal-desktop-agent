from dataclasses import replace

import pytest

from levian.sources.laptop import State, diagnose

CALM = State(cpu=12, ram=55, ram_free_gb=7, disk_free_gb=200, disk_pct=60, plugged=True, hogs=[("Chrome", 2.1)], busy=[("Chrome", 9.0)])
CARD = {"gpu": 10.0, "gpu_c": 55, "vram": 20.0}


@pytest.mark.parametrize("change, says, closes", [
    ({}, "terlihat wajar", None), (CARD, "terlihat wajar", None), ({"zone_c": 90.0}, "sedang panas", None), ({**CARD, "gpu_c": 82}, "sedang panas", None),
    ({**CARD, "gpu_c": 90}, "menahan kecepatannya", None), ({"zone_c": 97.0}, "badan laptop panas", None), ({"ram": 93, "ram_free_gb": 1.1}, "RAM hampir penuh", "Chrome"),
    ({"ram": 93, "hogs": []}, "RAM hampir penuh", None), ({"cpu": 96}, "Chrome", None), ({"cpu": 96, "busy": []}, "prosesor bekerja", None),
    ({**CARD, "vram": 97.0}, "memori GPU", None), ({"disk_free_gb": 8}, "disk C sisa 8", None), ({"plugged": False}, "baterai", None),
])
def test_every_condition_gets_a_plain_answer(change, says, closes):
    message, details, close = diagnose(replace(CALM, **change))
    assert says in message and details and close == closes
