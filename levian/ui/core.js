export const bridge = () => window.pywebview?.api;

export function panggil(nama, ...args) {
  return bridge()?.[nama]?.(...args);
}

export class Galat extends Error {
  constructor(alasan, saran) {
    super(alasan);
    this.alasan = alasan;
    this.saran = saran;
  }
}

let janjiToken;
let alamat = '';
/** Wallpaper: halamannya tidak dilayani Levian, jadi alamat dan tokennya diberikan lewat berkas sesi. */
export function sambungkan(port, token) {
  alamat = `http://127.0.0.1:${port}`;
  janjiToken = Promise.resolve(token);
}

function ambilToken() {
  const meta = document.querySelector('meta[name="levian-qa-token"]');
  if (meta) return Promise.resolve(meta.content);
  janjiToken ??= new Promise((selesai, gagal) => {
    const ambil = () => bridge().get_session_config().then((c) => selesai(c.token), gagal);
    if (bridge()?.get_session_config) return ambil();
    const batas = setTimeout(() => {
      janjiToken = undefined;
      gagal(new Galat('Levian belum tersambung.', 'Tutup jendela ini lalu buka lagi Levian.'));
    }, 10000);
    addEventListener('pywebviewready', () => { clearTimeout(batas); ambil(); }, { once: true });
  });
  return janjiToken;
}

export async function api(method, path, body) {
  const headers = { 'X-Levian-Token': await ambilToken() };
  if (method !== 'GET') headers['Content-Type'] = 'application/json';
  let res;
  try {
    res = await fetch(alamat + path, {
      method,
      headers,
      body: method === 'GET' ? undefined : JSON.stringify(body ?? {}),
      signal: AbortSignal.timeout(90000),
    });
  } catch {
    throw new Galat('Levian tidak menjawab.', 'Pastikan Levian masih jalan, lalu coba lagi.');
  }
  const data = await res.json().catch(() => null);
  if (!res.ok || data === null) {
    throw new Galat(data?.friendly_reason ?? 'Levian tidak bisa memproses itu.', data?.suggested_action ?? 'Coba lagi sebentar lagi.');
  }
  return data;
}

/** Perintah yang prosesnya mengalir: `saatIni` menerima tiap kejadian, hasil akhirnya dikembalikan. */
export async function alir(path, body, saatIni) {
  let res;
  try {
    res = await fetch(alamat + path, {
      method: 'POST',
      headers: { 'X-Levian-Token': await ambilToken(), 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Galat('Levian tidak menjawab.', 'Pastikan Levian masih jalan, lalu coba lagi.');
  }
  if (!res.ok) {
    const data = await res.json().catch(() => null);
    throw new Galat(data?.friendly_reason ?? 'Levian tidak bisa memproses itu.', data?.suggested_action ?? 'Coba lagi sebentar lagi.');
  }
  const baca = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let sisa = '';
  let hasil = null;
  try {
    for (;;) {
      const { value, done } = await baca.read();
      if (done) break;
      const baris = (sisa + value).split('\n');
      sisa = baris.pop();
      for (const b of baris) {
        const kejadian = JSON.parse(b);
        if (kejadian.type === 'akhir') hasil = kejadian.reply;
        else saatIni?.(kejadian);
      }
    }
  } catch { /* terputus di tengah: hasilnya tetap tersimpan di obrolan */ }
  if (!hasil) throw new Galat('Jawabannya terputus di tengah jalan.', 'Lihat obrolannya sebentar lagi; yang sudah dikerjakan tetap tercatat.');
  return hasil;
}

// Satu-satunya pembuat elemen: teks selalu lewat textContent.
export function h(tag, props = {}, ...anak) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'text') el.textContent = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? '' : v);
  }
  el.append(...anak.flat().filter((a) => a !== null && a !== undefined && a !== false));
  return el;
}

const JALUR = {
  centang: 'M5 12.5l4.5 4.5L19 7.5',
  silang: 'M6 6l12 12M18 6L6 18',
  awas: 'M12 4l9 16H3zM12 10v4.5M12 17.5v.01',
  tanya: 'M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6zM12 8v5M12 16v.01',
  daftar: 'M9 6h11M9 12h11M9 18h11M4.5 6v.01M4.5 12v.01M4.5 18v.01',
  lewati: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM8 12h8',
  gembok: 'M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3',
  atur: 'M4 7h9M17 7h3M15 5v4M4 17h3M11 17h9M9 15v4',
  kirim: 'M19 6v5a3 3 0 0 1-3 3H6M10 10l-4 4 4 4',
  info: 'M12 9.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z',
  titik: 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z',
  putar: 'M12 4a8 8 0 1 0 8 8',
  tambah: 'M12 5v14M5 12h14',
  menu: 'M4 7h16M4 12h16M4 17h16',
  sampah: 'M5 7h14M10 7V4.500h4V7M7 7l1 13h8l1-13',
  henti: 'M8 8h8v8H8z',
  obrolan: 'M5 5h14v11h-8l-4 4v-4H5z',
  naik: 'M12 19V6M6.500 11.500L12 6l5.500 5.500',
  turun: 'M12 5v13M6.500 12.500L12 18l5.500-5.500',
  keluar: 'M14 5h5v5M19 5l-8 8M10 6H5v13h13v-5',
};

export function ikon(nama, kelas = '') {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('class', `ikon ${kelas}`);
  svg.setAttribute('aria-hidden', 'true');
  const tambah = (d, k) => {
    const p = document.createElementNS(ns, 'path');
    p.setAttribute('d', d);
    if (k) p.setAttribute('class', k);
    svg.append(p);
  };
  tambah(JALUR[nama]);
  return svg;
}

export function galatKotak(err, cobaLagi) {
  return h('div', { class: 'galat', role: 'alert' },
    ikon('awas'),
    h('div', {},
      h('p', { class: 'kuat', text: err.alasan ?? 'Ada yang tidak beres.' }),
      h('p', { class: 'redup', text: err.saran ?? 'Coba lagi sebentar lagi.' }),
      cobaLagi && h('button', { type: 'button', class: 'tombol', text: 'Coba lagi', onclick: cobaLagi })));
}
