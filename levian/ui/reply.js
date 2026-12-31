import { alir, api, h, ikon, galatKotak } from './core.js';
import { jawaban, proses, RUPA } from './pesan.js';

const AJAKAN = 'Mau ngapain?';
const KEPALA = { gagal: ['Belum semuanya berhasil', 'silang'], konfirmasi: ['Cek dulu sebelum jalan', 'tanya'] };

// Alur satu perintah, dipakai panel dan bar. `keluaran` adalah wilayah aria-live yang tetap ada.
export function buatPerintah({ input, keluaran, wadah, onUbah, sosok }) {
  let balasan = null;
  let tampilan = null;
  let sibuk = false;
  let teksTerakhir = '';
  let tunda;
  const riwayat = [];
  let posisi = 0;
  let ajakan = AJAKAN;

  // Bar yang kehilangan fokus memasang petunjuknya sendiri (`lepas`); ajakan ini menunggu sampai fokus kembali.
  function ajak(teks) {
    input.dataset.ajakan = teks;
    if (!('lepas' in input.dataset)) input.placeholder = teks;
  }

  function setSibuk(nilai) {
    sibuk = nilai;
    wadah.toggleAttribute('data-sibuk', nilai);
    input.readOnly = nilai;
    for (const b of keluaran.querySelectorAll('button, input')) b.disabled = nilai;
  }

  function tampil(isi) {
    keluaran.replaceChildren(...(isi ? [isi] : []));
    onUbah?.(balasan, !!isi);
  }

  async function minta(path, body) {
    if (sibuk) return;
    const fokusDiKeluaran = keluaran.contains(document.activeElement);
    setSibuk(true);
    if (fokusDiKeluaran) input.focus();
    sosok?.rupa(path === '/api/choose' ? 'kerja' : 'pikir');
    const jalan = proses();
    const mulai = () => { balasan = null; tampil(h('div', { class: 'balasan' }, jalan.el)); };
    tunda = setTimeout(mulai, 300); // jawaban yang langsung jadi tidak perlu berkedip dulu
    try {
      const mengalir = path === '/api/command' || path === '/api/choose';
      const hasil = mengalir ? await alir(path, body, (k) => {
        if (k.type === 'langkah') sosok?.rupa('kerja');
        jalan.kejadian(k);
      }) : await api('POST', path, body);
      balasan = hasil;
      sosok?.rupa(...(RUPA[hasil.status] ?? ['diam']));
      if (hasil.status === 'ditolak' && !input.value) { input.value = teksTerakhir; input.select(); } else input.value = '';
      ajak(hasil.confirm ? 'Ketik "ya" atau "batal"' : hasil.options?.length ? 'Ketik nomornya, atau balas saja' : hasil.status === 'pilih' ? 'Balas di sini' : ajakan);
      clearTimeout(tunda);
      setSibuk(false);
      tampil(gambar(hasil));
    } catch (err) {
      clearTimeout(tunda);
      setSibuk(false);
      balasan = null;
      if (!input.value) input.value = teksTerakhir;
      sosok?.rupa('maaf');
      tampil(galatKotak(err, () => minta(path, body)));
    } finally {
      jalan.selesai();
    }
  }

  function kirim(teks) {
    teks = teks.trim();
    if (!teks || sibuk) return;
    teksTerakhir = teks;
    if (riwayat.at(-1) !== teks) riwayat.push(teks);
    posisi = riwayat.length;
    input.value = teks;
    minta('/api/command', { text: teks, skip: balasan?.confirm && tampilan?.berpilihan ? tampilan.lepas() : null });
  }

  function bersih() {
    balasan = tampilan = null;
    sosok?.rupa('diam');
    ajak(ajakan);
    tampil(null);
  }

  // Persetujuan yang ditinggalkan dibatalkan, supaya tidak menggantung di server.
  function tutup() {
    if (balasan?.confirm) api('POST', '/api/cancel', { token: balasan.confirm.token }).catch(() => {});
    input.value = '';
    bersih();
  }

  function gambar(b) {
    tampilan = jawaban(b, (path, body) => { input.focus(); minta(path, body); }, () => input.focus());
    const [label, gambarIkon] = KEPALA[b.status] ?? [];
    return h('section', { class: 'balasan', 'data-status': b.status },
      h('div', { class: label ? 'balasan-kepala' : 'balasan-kepala sunyi' },
        label && ikon(gambarIkon), label && h('span', { class: 'balasan-status', text: label }),
        !b.confirm && h('button', { type: 'button', class: 'tombol-ikon tutup', 'aria-label': 'Tutup jawaban', title: 'Tutup jawaban (Esc)', onclick: () => { input.focus(); tutup(); } }, ikon('silang'))),
      h('div', { class: 'balasan-badan' }, tampilan.el));
  }

  input.addEventListener('input', () => { if (!sibuk) sosok?.rupa(input.value ? 'simak' : 'diam'); });

  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.isComposing) {
      e.preventDefault();
      if (!e.repeat) kirim(input.value);
    } else if ((e.key === 'ArrowUp' || e.key === 'ArrowDown') && riwayat.length && !sibuk) {
      e.preventDefault();
      posisi = Math.max(0, Math.min(riwayat.length, posisi + (e.key === 'ArrowUp' ? -1 : 1)));
      input.value = riwayat[posisi] ?? '';
    }
  });

  /** Menyapa dengan nama user, begitu diketahui. */
  function sapa(nama) {
    ajakan = nama ? `Mau ngapain, ${nama}?` : AJAKAN;
    if (!balasan) ajak(ajakan);
  }

  return {
    kirim,
    sapa,
    bersih,
    tutup,
    get balasan() { return balasan; },
    get sibuk() { return sibuk; },
  };
}

export function komposer(labelKirim = 'Kirim') {
  const input = h('input', {
    type: 'text', name: 'perintah', class: 'ketik', placeholder: AJAKAN, 'aria-label': 'Perintah untuk Levian',
    autocomplete: 'off', spellcheck: 'false', maxlength: '500', enterkeyhint: 'send',
  });
  const tombol = h('button', { type: 'button', class: 'tombol-ikon', tabindex: '-1', 'aria-label': labelKirim, title: `${labelKirim} (Enter)` }, ikon('kirim'));
  return { input, tombol };
}
