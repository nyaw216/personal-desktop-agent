# API lokal

Semua `/api/*` wajib header `X-Levian-Token`. Mutasi wajib `Content-Type: application/json`. Galat: `{code, friendly_reason, suggested_action}`.

Jembatan: `window.pywebview.api.get_session_config()` → `{token, version}`; `.hide()` menutup bar, kartu, atau setelan; `.resize(tinggi)` menyesuaikan tinggi bar (64–560); `.open_view(name)` membuka `settings`; `.quit()` mematikan Levian; `.open_link(name)` untuk `claude_console` atau `model_license`.
Halaman: `/?view=panel|bar|card|settings`. Shell memanggil `window.levian.refresh()` (data berubah) dan `window.levian.focus()` (bar dibuka).

| Route | Isi |
|---|---|
| `GET /api/home` | `{greeting, date_text, items:[{id, level:"mendesak"\|"info", text, command?:{label,text}}], empty_text, chips:[{label,text}], private, brain:{state:"siap"\|"memuat"\|"mati"\|"belum_ada"\|"mengunduh", label}, first_run}` |
| `POST /api/command` `{text}` | `Reply` |
| `POST /api/choose` `{token}` | `Reply`. Token dari `options` atau `confirm`, sekali pakai |
| `POST /api/cancel` `{token}` | `Reply` |
| `POST /api/correct` `{reply_id}` | "Bukan itu": `Reply` berstatus `pilih` |
| `GET /api/tasks` | `{tasks:[{id,title,course,due_text,due_iso,urgent,overdue}]}` |
| `POST /api/tasks/{id}/done` | `{ok}` |
| `GET /api/card` | `{card: null \| {id,title,body,urgent}}` |
| `POST /api/card/{id}/dismiss` | `{ok}` |
| `GET /api/settings` | `{brain_mode:"privat"\|"otomatis"\|"luar", cloud:{chosen:"haiku"\|"gemini", has_key, month_usd, limit_usd}, model:{id,label,size_mb,state,percent,error}, autostart, panel, hotkey, hotkey_ok, name, retention_days, lms_url}` |
| `PUT /api/settings` | sebagian dari: `brain_mode, cloud, limit_usd, autostart, panel, name, lms_url` |
| `PUT /api/settings/keys/{haiku\|gemini}` `{key}` · `DELETE` | `{has_key}` |
| `POST /api/settings/cloud-test` | `{ok, message}` |
| `POST /api/model/download` · `POST /api/model/cancel` · `DELETE /api/model` | `{state}` |
| `GET /api/routines` | `{routines:[{id, label, opens}]}` yang diajarkan lewat bar |
| `DELETE /api/routines/{id}` | `{ok}` |
| `GET /api/outbox` | `{entries:[{id, at, purpose, body, usd}]}` isi persis setiap kiriman hari ini |
| `DELETE /api/outbox` | `{deleted}` |

`Reply`: `{id, status:"selesai"|"gagal"|"konfirmasi"|"pilih"|"ditolak", message, details:[str], options:[{label,token}], confirm:null|{label,token}, source:"lokal"|"otak"|"haiku"|"gemini"|"klik", ms, can_correct}`
