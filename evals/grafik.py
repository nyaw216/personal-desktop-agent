"""Menggambar docs/hasil.svg dari keluaran evals.gabungan.

python -m evals.grafik <folder jawaban otak>/gabungan.json
"""

from __future__ import annotations

import json
import sys
from html import escape
from pathlib import Path

NAMES = {"gemma-4-e4b": "Gemma 4 E4B", "gemma-4-e2b": "Gemma 4 E2B", "qwen3.5-4b": "Qwen 3.5 4B", "qwen3.5-2b": "Qwen 3.5 2B", "haiku": "Haiku 5.5", "functiongemma": "FunctionGemma"}
LEFT, WIDTH, ROW, TOP = 150, 470, 52, 92


def main() -> None:
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    keys = sorted({k.removesuffix(" saja") for k in data if k.endswith(" saja") and k != "pengenal saja"}, key=lambda k: -data[f"{k} + pengenal"]["aksi_isi_benar"])
    rows = [("Pengenal cepat saja", None, data["pengenal saja"])] + [(NAMES.get(k, k), data[f"{k} saja"], data[f"{k} + pengenal"]) for k in keys]
    height = TOP + ROW * len(rows) + 34

    def x(v: float) -> float:
        return LEFT + WIDTH * v

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 {height}" font-family="Segoe UI, system-ui, sans-serif" font-size="13" role="img" aria-label="Perintah yang benar per model pada 150 kalimat uji">',
           '<style>.s{fill:#fff}.t{fill:#191919}.r{fill:#666}.g{stroke:#e4e4e4}.a{fill:#257de0}.b{fill:#f47230}.l{stroke:#191919}'
           '@media(prefers-color-scheme:dark){.s{fill:#191919}.t{fill:#efefef}.r{fill:#9c9c9c}.g{stroke:#383838}.a{fill:#338ced}.b{fill:#e76624}.l{stroke:#efefef}}</style>',
           f'<rect class="s" width="720" height="{height}"/>',
           '<text class="t" x="20" y="28" font-size="16" font-weight="600">Perintah yang aksi dan isinya benar, 150 kalimat uji</text>',
           '<rect class="a" x="20" y="44" width="12" height="12" rx="3"/><text class="r" x="38" y="55">Model sendirian</text>',
           '<rect class="b" x="150" y="44" width="12" height="12" rx="3"/><text class="r" x="168" y="55">Pengenal cepat dulu, model saat ragu</text>']
    for v in (0, .25, .5, .75, 1):
        out.append(f'<line class="g" x1="{x(v)}" y1="{TOP - 8}" x2="{x(v)}" y2="{height - 34}"/><text class="r" x="{x(v)}" y="{height - 14}" text-anchor="middle">{v:.0%}</text>')
    for i, (name, alone, both) in enumerate(rows):
        y = TOP + i * ROW
        out.append(f'<text class="t" x="{LEFT - 12}" y="{y + 22}" text-anchor="end">{escape(name)}</text>')
        bars = [("a", alone), ("b", both)] if alone else [("b", both)]
        for j, (color, r) in enumerate(bars):
            v, top = r["aksi_isi_benar"], y + (j * 18 if alone else 9)
            w = WIDTH * v
            out.append(f'<path class="{color}" d="M{LEFT} {top}h{w - 4:.1f}a4 4 0 0 1 4 4v8a4 4 0 0 1-4 4h-{w - 4:.1f}z"><title>{escape(name)}: {v:.1%}</title></path>'
                       f'<text class="t" x="{x(v) + 6:.1f}" y="{top + 12}">{100 * v:.1f}%</text>')
    out.append(f'<line class="l" x1="{x(.9)}" y1="{TOP - 8}" x2="{x(.9)}" y2="{height - 34}" stroke-dasharray="4 4"/><text class="t" x="{x(.9)}" y="{TOP - 13}" text-anchor="middle">batas lulus 90%</text></svg>')
    target = Path(__file__).resolve().parents[1] / "docs/hasil.svg"
    target.write_text("\n".join(out), encoding="utf-8", newline="\n")
    print(target)


if __name__ == "__main__":
    main()
