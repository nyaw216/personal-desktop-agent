// Levian yang tinggal di desktop, ditampilkan oleh Lively Wallpaper. Halaman ini hidup sendiri: ia menunggu Levian menyala, lalu tersambung.
import { alir, api, galatKotak, h, ikon, sambungkan } from './core.js';
import { maskot, LENTERA } from './maskot.js';
import { jawaban, proses, RUPA } from './pesan.js';
import { laut } from './laut.js';
import { papanTombol } from './tombol.js';

const PERIKSA = 3000;
const SEGARKAN = 60000;
const SEPI = 10 * 60000; // obrolan tidak dibiarkan terpampang di desktop selamanya
const PALING_BANYAK = 24;

const sosok = maskot();
const papan = papanTombol();
let sesi = null; // {port, token} yang sedang dipakai
let sibuk = false;
let tampilan = null; // jawaban terakhir yang tombolnya masih hidup
let gagal = 0;
let diam;

const isi = h('ol', { class: 'alir' });
const gulir = h('div', { class: 'gulir' }, isi);
const muka = h('div', { class: 'muka' });
const kabar = h('p', { class: 'sr', 'aria-live': 'polite' });
const input = h('input', { type: 'text', class: 'ketik', name: 'pesan', maxlength: '500', 'aria-label': 'Pesan untuk Levian', autocomplete: 'off', spellcheck: 'false' });
const tombol = h('button', { type: 'button', class: 'kirim', 'aria-label': 'Kirim', onclick: () => (sibuk ? berhenti() : kirim(input.value)) }, ikon('naik'));
const geser = (arah) => gulir.scrollBy({ top: arah * 0.8 * gulir.clientHeight, behavior: 'smooth' });
const panah = h('div', { class: 'panah', hidden: true }, h('button', { type: 'button', 'aria-label': 'Gulir ke atas', onclick: () => geser(-1) }, ikon('naik')), h('button', { type: 'button', 'aria-label': 'Gulir ke bawah', onclick: () => geser(1) }, ikon('turun')));
const kaki = h('p', { class: 'kaki' });
const ruang = h('main', { class: 'ruang', 'data-keadaan': 'mati' }, gulir, muka, panah, h('div', { class: 'tulis' }, input, tombol), kaki, kabar);
document.getElementById('app').replaceChildren(ruang);

const air = laut(document.getElementById('laut'), () => {
  const k = sosok.el.getBoundingClientRect();
  return k.width ? { x: k.left + k.width * 0.68, y: k.top + k.height * 0.14 } : null;
});

/** Levian berenang ke tempat barunya, tidak melompat. */
function pindah(ke) {
  const dari = sosok.el.getBoundingClientRect();
  ke.replaceChildren(sosok.el);
  const kini = sosok.el.getBoundingClientRect();
  if (!dari.width || !kini.width || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  sosok.el.animate([{ transformOrigin: '0 0', transform: `translate(${dari.left - kini.left}px, ${dari.top - kini.top}px) scale(${dari.width / kini.width})` }, { transformOrigin: '0 0', transform: 'none' }],
    { duration: 700, easing: 'cubic-bezier(.16, 1, .3, 1)' });
}

function keadaan(nama) { ruang.dataset.keadaan = nama; panah.hidden = true; }

// Beranda: sapaan, yang penting, dan contoh

function mati() {
  sesi = null;
  tampilan = null;
  keadaan('mati');
  isi.replaceChildren();
  const tempat = h('div', { class: 'tempat' });
  muka.replaceChildren(tempat, h('h1', { text: 'Levian belum menyala' }), h('p', { class: 'redup', text: 'Buka Levian dari Start Menu. Aku bangun sendiri begitu ia jalan.' }));
  pindah(tempat);
  sosok.dasar('tidur');
  sosok.rupa('tidur');
  sosok.lentera('padam');
  air.terang(0);
  air.pikir(false);
  input.disabled = tombol.disabled = true;
  input.placeholder = '';
  kaki.textContent = '';
}

function beranda(b) {
  keadaan('sepi');
  isi.replaceChildren();
  tampilan = null;
  const penting = b.items ?? [];
  const tempat = h('div', { class: 'tempat' });
  muka.replaceChildren(tempat,
    h('h1', { text: b.greeting }),
    h('p', { class: 'redup', text: penting.length ? `${b.date_text}. Ini yang perlu kamu tahu dulu.` : `${b.date_text}. ${b.empty_text} Mau ngapain?` }),
    penting.length ? h('ul', { class: 'penting' }, penting.map((p) => h('li', { class: p.level === 'mendesak' ? 'mendesak' : '' }, ikon(p.level === 'mendesak' ? 'awas' : 'info'), h('p', { text: p.text }),
      p.command && h('button', { type: 'button', class: 'tombol', text: p.command.label, onclick: () => kirim(p.command.text) })))) : '',
    h('div', { class: 'contoh', role: 'group', 'aria-label': 'Contoh yang bisa dicoba' }, [...(b.chips ?? []), ...(b.examples ?? []).map((t) => ({ label: t, text: t }))].slice(0, 5)
      .map((c) => h('button', { type: 'button', class: 'chip', text: c.label, onclick: () => kirim(c.text) }))));
  pindah(tempat);
  sosok.dasar('diam');
  sosok.rupa('diam');
}

function keterangan(b) {
  sosok.lentera(LENTERA[b.brain.state] ?? 'padam');
  air.terang(b.brain.state === 'belum_ada' ? 0.45 : 1);
  kaki.textContent = b.private ? `${b.brain.label}. Tidak ada yang keluar dari laptop.` : b.brain.label;
}

// Sambungan

async function versi() {
  try { return (await (await fetch('./versi.json', { cache: 'no-store' })).json()).versi; } catch { return null; }
}
const versiku = versi();

async function periksa() {
  let baru = null;
  try {
    const jawab = await fetch('./sesi.json', { cache: 'no-store' });
    if (jawab.ok) baru = await jawab.json();
  } catch { /* berkasnya memang tidak ada selama Levian mati */ }
  if (!baru) { if (sesi) mati(); return; }
  if (sesi && sesi.token === baru.token) return;
  const kini = await versi();
  if (kini && kini !== await versiku) { location.reload(); return; } // Levian baru diperbarui
  try {
    sambungkan(baru.port, baru.token);
    const b = await api('GET', '/api/home');
    sesi = baru;
    input.disabled = tombol.disabled = false;
    input.placeholder = b.name ? `Mau ngapain, ${b.name}? Klik di sini, lalu ketik` : 'Klik di sini, lalu ketik';
    beranda(b);
    keterangan(b);
    air.denyut();
    sosok.rupa('senang', 2600);
    input.focus();
  } catch { if (sesi) mati(); }
}

async function segarkan() {
  if (!sesi || sibuk || document.hidden) return;
  try {
    const b = await api('GET', '/api/home');
    if (sibuk) return;
    keterangan(b);
    if (ruang.dataset.keadaan === 'sepi' && muka.querySelector('h1')?.textContent !== b.greeting) beranda(b);
    gagal = 0;
  } catch { if (++gagal > 1) { mati(); periksa(); } else setTimeout(segarkan, PERIKSA); } // satu kali gagal belum berarti Levian mati
}

function jagaSepi() {
  clearTimeout(diam);
  diam = setTimeout(async () => {
    if (!sesi || sibuk || input.value) { jagaSepi(); return; }
    if (tampilan?.token) api('POST', '/api/cancel', { token: tampilan.token }).catch(() => {});
    try { beranda(await api('GET', '/api/home')); } catch { mati(); }
  }, SEPI);
}

// Obrolan

function gulirBisa() { panah.hidden = ruang.dataset.keadaan !== 'ngobrol' || gulir.scrollHeight <= gulir.clientHeight + 4; }

function keBawah() { gulir.scrollTop = gulir.scrollHeight; gulirBisa(); }

/** Jawaban yang lebih tinggi dari layar dibaca dari awalnya, bukan dari ekornya. */
function keAwal(baris) {
  keBawah();
  const lebih = gulir.getBoundingClientRect().top + 0.12 * innerHeight - baris.getBoundingClientRect().top;
  if (lebih > 0) gulir.scrollTop -= lebih;
}

function setSibuk(nilai) {
  sibuk = nilai;
  air.pikir(nilai);
  tombol.replaceChildren(ikon(nilai ? 'henti' : 'naik'));
  tombol.setAttribute('aria-label', nilai ? 'Berhenti' : 'Kirim');
}

function berhenti() { api('POST', '/api/stop').catch(() => {}); }

function kirim(teks) {
  teks = teks.trim().replace(/\s+/g, ' ');
  if (!teks || sibuk || !sesi) return;
  input.value = '';
  tulisan();
  if (ruang.dataset.keadaan !== 'ngobrol') { keadaan('ngobrol'); isi.replaceChildren(); }
  isi.append(h('li', { class: 'milikmu' }, h('p', { text: teks })));
  minta('/api/command', { text: teks, skip: tampilan?.berpilihan ? tampilan.lepas() : null });
}

async function minta(path, body) {
  if (sibuk) return;
  setSibuk(true);
  jagaSepi();
  for (const b of isi.querySelectorAll('.jawaban :is(button:not(.salin), input)')) b.disabled = true;
  const jalan = proses();
  const sisi = h('div', { class: 'sisi' });
  const badan = h('div', { class: 'badan' }, jalan.el);
  const baris = h('li', { class: 'milikku' }, sisi, badan);
  isi.append(baris);
  while (isi.children.length > PALING_BANYAK) isi.firstChild.remove();
  pindah(sisi);
  muka.replaceChildren();
  keBawah();
  sosok.rupa(path === '/api/choose' ? 'kerja' : 'pikir');
  let hasil;
  try {
    const mengalir = path === '/api/command' || path === '/api/choose';
    hasil = mengalir ? await alir(path, body, (k) => {
      if (k.type === 'langkah') sosok.rupa('kerja');
      jalan.kejadian(k);
      keBawah();
    }) : await api('POST', path, body);
  } catch (err) {
    sosok.rupa('maaf');
    badan.replaceChildren(galatKotak(err, () => { baris.remove(); minta(path, body); }));
    keBawah();
    return;
  } finally {
    jalan.selesai();
    setSibuk(false);
    for (const lama of isi.querySelectorAll('.jawaban :is(.opsi, .aksi)')) lama.remove(); // tombol lama sudah tidak berlaku
  }
  tampilan = { ...jawaban(hasil, minta, () => input.focus()), token: hasil.confirm?.token };
  badan.replaceChildren(tampilan.el);
  kabar.textContent = hasil.message;
  sosok.rupa(...(RUPA[hasil.status] ?? ['diam']));
  if (hasil.status === 'selesai') air.denyut();
  segarkan(); // otaknya baru bangun, jadi keterangan di bawah kolom ketik ikut berubah
  keAwal(baris);
  input.focus();
}

// Mengetik

function tulisan() { ruang.toggleAttribute('data-terisi', !!input.value); }

function sisipkan(teks) {
  if (input.value.length + teks.length > input.maxLength) teks = teks.slice(0, input.maxLength - input.value.length);
  input.setRangeText(teks, input.selectionStart, input.selectionEnd, 'end');
  input.dispatchEvent(new Event('input'));
}

const TOMBOL = {
  diam() {},
  semua() { input.select(); },
  salin() { document.execCommand('copy'); },
  potong() { if (document.execCommand('copy')) sisipkan(''); },
  async tempel() { try { sisipkan((await api('POST', '/api/paste')).text.replace(/\s+/g, ' ')); } catch { /* papan klip sedang dipakai app lain */ } },
};

input.addEventListener('input', () => { if (sesi && !ruang.hasAttribute('data-terisi')) api('POST', '/api/warm').catch(() => {}); tulisan(); jagaSepi(); if (!sibuk) sosok.rupa(input.value ? 'simak' : 'diam'); });
document.addEventListener('keydown', (e) => {
  if (papan.kembar(e)) { e.preventDefault(); return; }
  const perintah = papan.turun(e);
  if (!sesi) return;
  if (document.activeElement !== input && !(e.key === 'Enter' && document.activeElement?.closest('button'))) input.focus();
  if (perintah) {
    e.preventDefault();
    if (perintah.teks) sisipkan(perintah.teks);
    else TOMBOL[perintah.aksi]();
  } else if (e.key === 'Enter') {
    if (document.activeElement !== input) return;
    e.preventDefault();
    if (!e.repeat) kirim(input.value);
  } else if (e.key === 'Escape') {
    if (sibuk) berhenti();
    else { input.value = ''; tulisan(); }
  } else if (e.key === 'PageUp' || e.key === 'PageDown') { // roda mouse tidak diteruskan Lively
    e.preventDefault();
    geser(e.key === 'PageUp' ? -1 : 1);
  } else if (e.key === 'ArrowUp' && !input.value) {
    const semua = isi.querySelectorAll('.milikmu p');
    if (semua.length) { e.preventDefault(); input.value = semua[semua.length - 1].textContent; tulisan(); }
  }
});
document.addEventListener('keyup', (e) => papan.naik(e));
addEventListener('blur', () => papan.pergi());
let ditekan = false;
document.addEventListener('pointerdown', () => { ditekan = true; papan.lupa(); }, true);
document.addEventListener('pointerup', () => { // dilepas tanpa pernah ditekan: klik pertama sesudah memakai app lain, yang baru mengaktifkan desktop
  if (!ditekan && sesi) api('POST', '/api/touch').catch(() => {});
  ditekan = false;
}, true);
document.addEventListener('pointerup', (e) => { if (!e.target.closest('button, input, label, summary') && !String(getSelection())) input.focus(); });
document.addEventListener('visibilitychange', () => { papan.lupa(); if (!document.hidden) { periksa(); segarkan(); } });

mati();
periksa();
setInterval(periksa, PERIKSA);
setInterval(segarkan, SEGARKAN);
