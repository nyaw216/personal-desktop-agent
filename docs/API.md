# API lokal

Semua `/api/*` wajib header `X-Levian-Token`. Mutasi wajib `Content-Type: application/json`. Galat: `{code, friendly_reason, suggested_action}`.

Jembatan: `window.pywebview.api.get_session_config()` → `{token, version}`; `.hide()` menutup bar, kartu, atau setelan; `.resize(tinggi)` menyesuaikan tinggi bar (64–560); `.open_view(name)` membuka `settings` atau `chat`; `.quit()` mematikan Levian; `.open_link(name)` untuk `claude_console` atau `model_license`.
Halaman: `/?view=panel|bar|card|settings|chat`. Shell memanggil `window.levian.refresh()` (data berubah) dan `window.levian.focus()` (bar dibuka).

| Route | Isi |
|---|---|
| `GET /api/home` | `{name, greeting, date_text, items:[{id, level:"mendesak"\|"info", text, command?:{label,text}}], empty_text, chips:[{label,text}], examples:[str], private, brain:{state:"siap"\|"memuat"\|"mati"\|"belum_ada"\|"mengunduh", label}, first_run}` |
| `POST /api/command` `{text, skip?:[id]}` | Aliran NDJSON, lihat bawah |
| `POST /api/choose` `{token, skip?:[id]}` | Aliran NDJSON. `skip`: benda yang centangnya dilepas. Token dari `options` atau `confirm`, sekali pakai |
| `POST /api/cancel` `{token}` | `Reply` |
| `POST /api/stop` | `{ok}`. Berhenti berpikir, atau berhenti sebelum langkah berikutnya |
| `POST /api/warm` | `{ok}`. Otak dibangunkan lebih dulu, dipanggil begitu user mulai mengetik |
| `POST /api/paste` | `{text}` dari papan klip Windows. Hanya untuk wallpaper, yang tidak bisa membacanya sendiri |
| `POST /api/touch` | `{ok}`. Mengulang klik terakhir ke halaman wallpaper, karena klik pertama sesudah memakai app lain hanya mengaktifkan desktop |
| `GET /api/chats` | `{chats:[{id, at, title}], current}` |
| `GET /api/chats/{id}` | `{messages:[{id, at, role:"user"\|"levian", text, data}], waiting: null \| Reply}` |
| `POST /api/chats` · `POST /api/chats/{id}/open` | `{current}`. Obrolan baru, atau lanjutkan yang lama |
| `DELETE /api/chats/{id}` · `DELETE /api/chats` | `{deleted, current}` |
| `POST /api/correct` `{reply_id}` | "Bukan itu": `Reply` berstatus `pilih` |
| `GET /api/tasks` | `{tasks:[{id,title,course,due_text,due_iso,urgent,overdue}]}` |
| `POST /api/tasks/{id}/done` | `{ok}` |
| `GET /api/card` | `{card: null \| {id,title,body,urgent}}` |
| `POST /api/card/{id}/dismiss` | `{ok}` |
| `GET /api/settings` | `{brain_mode:"privat"\|"otomatis"\|"luar", cloud:{chosen:"haiku"\|"gemini", has_key, month_usd, limit_usd}, model:{id,label,size_mb,state,percent,error}, autostart, panel, wallpaper:{on, found, typing}, hotkey, hotkey_ok, name, retention_days, lms_url, learn}` |
| `PUT /api/settings` | sebagian dari: `brain_mode, cloud, limit_usd, autostart, panel, wallpaper, name, lms_url, learn`. `learn: false` menghapus catatan kebiasaan |
| `PUT /api/settings/keys/{haiku\|gemini}` `{key}` · `DELETE` | `{has_key}` |
| `POST /api/settings/cloud-test` | `{ok, message}` |
| `POST /api/model/download` · `POST /api/model/cancel` · `DELETE /api/model` | `{state}` |
| `GET /api/routines` | `{routines:[{id, label, opens}]}` yang diajarkan lewat bar |
| `DELETE /api/routines/{id}` | `{ok}` |
| `GET /api/outbox` | `{entries:[{id, at, purpose, body, usd}]}` isi persis setiap kiriman hari ini |
| `DELETE /api/outbox` | `{deleted}` |

**Wallpaper.** Halaman wallpaper di Lively memakai token sendiri dan hanya bisa memanggil `home`, `command`, `choose`, `cancel`, `correct`, `stop`, `paste`, `warm`, dan `touch`, selama setelannya menyala.

Aliran NDJSON, satu kejadian per baris: `{type:"pikir"}` · `{type:"paham", meaning}` · `{type:"jawab", text}` · `{type:"langkah", steps}` · `{type:"akhir", reply: Reply}`. Baris terakhir selalu `akhir`, kecuali Levian ditutup di tengah jalan.

`Reply`: `{id, status:"selesai"|"gagal"|"konfirmasi"|"pilih"|"ditolak"|"ngobrol", message, details:[str], options:[{label,token}], confirm:null|{label,token}, choices:[{id,label,note,checked}], steps:[{label, state:"menunggu"|"jalan"|"selesai"|"gagal"|"lewat"|"tanya", note}], plan:[{day, items:[{time, title, note, kind}]}], how:{meaning, source, ms}, source:"lokal"|"otak"|"haiku"|"gemini"|"klik", ms, can_correct, chat}`
