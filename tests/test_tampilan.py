"""Warna antarmuka harus tetap terbaca di tema gelap dan terang."""

import re
from pathlib import Path

import pytest

CSS = (Path(__file__).parent.parent / "levian" / "ui" / "app.css").read_text(encoding="utf-8")
PAIRS = {name: (light, dark) for name, light, dark in re.findall(r"--([\w-]+): light-dark\((#\w{6}), (#\w{6})\)", CSS)}
WRITTEN = [(ink, paper) for ink in ("teks", "redup") for paper in ("dasar", "samping", "muka", "muka-2", "aksen-samar")] + [
    ("di-aksen", "aksen"), ("aksen", "dasar"), ("aksen", "muka"), ("aksen", "aksen-samar"), ("bara", "muka"), ("bara", "bara-samar"), ("buruk", "buruk-samar"), ("beres", "dasar")]


def _light(colour: str) -> float:
    parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (p / 12.92 if p <= 0.03928 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a: str, b: str) -> float:
    high, low = sorted((_light(a), _light(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("theme", [0, 1], ids=["terang", "gelap"])
def test_text_is_readable_on_every_surface(theme: int) -> None:
    weak = {f"{ink} di {paper}": round(_contrast(PAIRS[ink][theme], PAIRS[paper][theme]), 2) for ink, paper in WRITTEN}
    assert {k: v for k, v in weak.items() if v < 4.5} == {}


@pytest.mark.parametrize("theme", [0, 1], ids=["terang", "gelap"])
def test_a_focused_field_stands_out_from_the_window(theme: int) -> None:
    assert _contrast(PAIRS["garis-kuat"][theme], PAIRS["dasar"][theme]) >= 3


def test_controls_never_wear_the_lantern_colour() -> None:
    """Bara hanya milik lentera dan yang mendesak. Kotak ketik berbingkai bara terasa seperti peringatan."""
    folder = Path(__file__).parent.parent / "levian" / "ui"
    rules = [line for name in ("app.css", "obrolan.css", "wallpaper.css") for line in (folder / name).read_text(encoding="utf-8").splitlines() if "var(--bara" in line]
    assert [r for r in rules if "mendesak" not in r] == []
