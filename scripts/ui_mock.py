"""Server tiruan untuk memeriksa tampilan sesuai docs/API.md.

Jalankan: python scripts/ui_mock.py [--port N], lalu buka /?view=panel&state=penuh.
Keadaan dibawa lewat meta token QA, jadi tiap halaman punya keadaannya sendiri.
Keadaan: penuh kosong first_run galat memuat panjang mengunduh belum_ada tanpa_kunci kiriman_kosong
kartu_info kartu_kosong selesai gagal konfirmasi pilih ditolak.
Tanpa keadaan jawaban, kata di perintah yang menentukan: tutup, gagal, lanjut, kirim, cek, lambat, error.
"""

import argparse
import asyncio
import itertools
import socket
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

UI = Path(__file__).resolve().parents[1] / "levian" / "ui"
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
PANJANG = "Laporan akhir praktikum pembelajaran mesin kelompok tujuh bagian analisis-hasil-eksperimen_revisi_final_v3 "

app = FastAPI()
nomor = itertools.count(1)
catatan: list[dict] = []
tersimpan: dict[str, dict] = {}


def setelan_awal(state):
    return {
        "brain_mode": "privat" if state == "penuh" else "otomatis",
        "haiku": {"has_key": state != "tanpa_kunci", "month_usd": 0.42, "limit_usd": 3},
        "model": {"id": "qwen", "label": "Qwen 3.5 4B", "size_mb": 2760,
                  "state": state if state in ("mengunduh", "belum_ada") else "siap", "percent": 37},
        "autostart": True, "panel": True, "hotkey": "Alt+Space", "hotkey_ok": state != "panjang",
        "name": "Raka", "retention_days": 90,
    }


def setelan(state):
    return tersimpan.setdefault(state, setelan_awal(state))


def galat(kode, alasan, saran):
    return JSONResponse({"code": "tiruan", "friendly_reason": alasan, "suggested_action": saran}, kode)


@app.middleware("http")
async def penjaga(request: Request, lanjut):
    path = request.url.path
    if path.startswith("/api/"):
        token = request.headers.get("x-levian-token", "")
        if not token.startswith("qa:"):
            return galat(401, "Sesi tidak dikenal.", "Buka ulang Levian.")
        if request.method != "GET" and request.headers.get("content-type") != "application/json":
            return galat(415, "Kiriman harus JSON.", "Perbaiki tampilan.")
        request.state.state = token[3:]
        catatan.append({"method": request.method, "path": path, "body": (await request.body()).decode()})
        if request.state.state == "galat":
            return galat(500, "Data Levian sedang tidak bisa dibaca.", "Tunggu sebentar, lalu coba lagi.")
        if request.state.state == "memuat":
            await asyncio.sleep(30)
    respons = await lanjut(request)
    respons.headers["Content-Security-Policy"] = CSP
    respons.headers["Cache-Control"] = "no-store"
    return respons


@app.get("/")
def halaman(state: str = "penuh"):
    bersih = "".join(c for c in state if c.isalnum() or c == "_")
    html = (UI / "index.html").read_text(encoding="utf-8")
    return HTMLResponse(html.replace("<head>", f'<head>\n<meta name="levian-qa-token" content="qa:{bersih}">'))


@app.get("/api/home")
def home(request: Request):
    s = request.state.state
    items = [
        {"id": "1", "level": "mendesak", "text": "Tubes NLP tinggal 2 hari, foldernya belum kamu sentuh 3 hari ini.",
         "command": {"label": "Lanjutkan", "text": "lanjut nlp"}},
        {"id": "2", "level": "info", "text": "Kelas online besok 08.30."},
        {"id": "3", "level": "info", "text": "2 commit di Auto_Translate_App belum di-push.",
         "command": {"label": "Cek", "text": "cek git"}},
    ]
    chips = [{"label": x, "text": x.lower()} for x in ("Lanjut NLP", "Main", "Ngoding", "Seperti kemarin")]
    sapaan = "Malam, Raka."
    if s == "panjang":
        sapaan = "Selamat malam, Raden Mas Bagaskara Wiryaatmadja."
        for i in items:
            i["text"] = PANJANG * 2
            i["command"] = {"label": "Lanjutkan sekarang juga", "text": "lanjut"}
        chips = [{"label": PANJANG, "text": "x"}] + chips
    brain = {"state": "siap", "label": "Otak di laptop siap"}
    if s == "mengunduh":
        brain = {"state": "mengunduh", "label": "Mengunduh otak 37%"}
    if s == "belum_ada":
        brain = {"state": "belum_ada", "label": "Otak belum dipasang"}
    return {"greeting": sapaan, "date_text": "Kamis, 31 Des", "items": [] if s in ("kosong", "first_run") else items,
            "empty_text": "Tidak ada yang mendesak. Mau ngapain?", "chips": chips,
            "private": setelan(s)["brain_mode"] == "privat", "brain": brain, "first_run": s == "first_run"}


def balasan(status, message, **lain):
    n = next(nomor)
    return {"id": f"r{n}", "status": status, "message": message, "details": [], "options": [],
            "confirm": None, "source": "lokal", "ms": 120, "can_correct": False} | lain


def jawab(state, teks):
    jenis = state if state in ("selesai", "gagal", "konfirmasi", "pilih", "ditolak", "panjang") else None
    if not jenis:
        kata = {"tutup": "konfirmasi", "gagal": "gagal", "lanjut": "pilih", "kirim": "ditolak", "cek": "rinci"}
        jenis = next((v for k, v in kata.items() if k in teks), "selesai")
    n = next(nomor)
    if jenis == "konfirmasi":
        return balasan("konfirmasi", "Aku akan menutup 2 app. Yang belum disimpan bisa hilang.",
                       details=["Google Chrome, 14 jendela, 2,1 GB RAM", "Discord, 420 MB RAM"],
                       confirm={"label": "Tutup 2 app", "token": f"t{n}"})
    if jenis == "gagal":
        return balasan("gagal", "Spotify tidak muncul setelah kucoba buka. Coba buka sekali dari menu Start.")
    if jenis == "pilih":
        return balasan("pilih", "Ada beberapa yang cocok. Maksudmu yang mana?", source="haiku",
                       options=[{"label": x, "token": f"t{n}{i}"} for i, x in enumerate(
                           ("Tubes NLP (folder proyek)", "Catatan kuliah NLP", "Kuis NLP hari Jumat"))])
    if jenis == "ditolak":
        return balasan("ditolak", "Aku belum bisa mengirim pesan. Tidak ada yang kujalankan.")
    if jenis == "panjang":
        return balasan("konfirmasi", PANJANG * 4, details=[PANJANG * 2] * 8,
                       confirm={"label": "Pindahkan 8 file ke folder mata kuliah", "token": f"t{n}"}, can_correct=True)
    if jenis == "rinci":
        return balasan("selesai", "Laptopmu panas karena dua hal ini.",
                       details=["CPU 91 °C", "RAM terpakai 14,2 dari 16 GB"], can_correct=True)
    return balasan("selesai", "Spotify sudah terbuka.", can_correct=True)


@app.post("/api/command")
async def command(request: Request):
    teks = (await request.json())["text"].lower()
    if "lambat" in teks:
        await asyncio.sleep(1.5)
    if "error" in teks:
        return galat(500, "Perintahnya tidak sampai ke mesin Levian.", "Coba lagi sebentar lagi.")
    return jawab(request.state.state, teks)


@app.post("/api/choose")
def choose():
    return balasan("selesai", "Sudah jalan.", source="klik")


@app.post("/api/cancel")
def cancel():
    return balasan("ditolak", "Dibatalkan. Tidak ada yang berubah.", source="klik")


@app.post("/api/correct")
def correct():
    return jawab("pilih", "")


@app.get("/api/card")
def card(request: Request):
    s = request.state.state
    if s == "kartu_kosong":
        return {"card": None}
    if s == "kartu_info":
        return {"card": {"id": "c2", "title": "Istirahat sebentar", "body": "Kamu sudah main 2 jam.", "urgent": False}}
    judul = PANJANG if s == "panjang" else "Kelas mulai 10 menit lagi"
    isi = PANJANG * 3 if s == "panjang" else "Pembelajaran Mesin, ruang daring. Mulai 08.30."
    return {"card": {"id": "c1", "title": judul, "body": isi, "urgent": True}}


@app.post("/api/card/{card_id}/dismiss")
def dismiss(card_id: str):
    return {"ok": True}


@app.get("/api/settings")
def settings(request: Request):
    return setelan(request.state.state)


@app.put("/api/settings")
async def ubah(request: Request):
    data = setelan(request.state.state)
    for k, v in (await request.json()).items():
        if k == "limit_usd":
            data["haiku"]["limit_usd"] = v
        else:
            data[k] = v
    return data


@app.put("/api/settings/haiku-key")
@app.delete("/api/settings/haiku-key")
def kunci(request: Request):
    setelan(request.state.state)["haiku"]["has_key"] = request.method == "PUT"
    return {"has_key": request.method == "PUT"}


@app.post("/api/settings/haiku-test")
def tes():
    return {"ok": True, "message": "Kuncinya jalan. Haiku menjawab."}


@app.post("/api/model/download")
@app.post("/api/model/cancel")
@app.delete("/api/model")
def model(request: Request):
    m = setelan(request.state.state)["model"]
    m["state"] = "mengunduh" if request.url.path.endswith("download") else "belum_ada"
    return {"state": m["state"]}


@app.get("/api/outbox")
def outbox(request: Request):
    s = request.state.state
    if s in ("kosong", "kiriman_kosong", "first_run"):
        return {"entries": []}
    badan = '{"kalimat": "lanjut tubes MATKUL_3 bareng ORANG_1", "aksi": ["buka_proyek", "buka_app"]}'
    return {"entries": [{"id": 1, "at": "2026-12-31T19:02:00", "purpose": "Memahami perintah",
                         "body": PANJANG * 6 if s == "panjang" else badan, "usd": 0.0011}]}


@app.delete("/api/outbox")
def hapus_kiriman():
    return {"deleted": 1}


@app.get("/_catatan")
def lihat_catatan():
    return catatan


@app.get("/{nama}")
def berkas(nama: str):
    path = UI / Path(nama).name
    if not path.is_file():
        return JSONResponse({"code": "tidak_ada"}, 404)
    jenis = {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml"}.get(path.suffix)
    return FileResponse(path, media_type=jenis)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=0)
    port = ap.parse_args().port
    if not port:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
    print(f"http://127.0.0.1:{port}/?view=panel", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
