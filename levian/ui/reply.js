import { api, h, ikon, galatKotak } from './core.js';

const AJAKAN = 'Mau ngapain?';
const STATUS = {
  selesai: ['Selesai', 'centang'],
  gagal: ['Gagal', 'silang'],
  konfirmasi: ['Cek dulu sebelum jalan', 'tanya'],
  pilih: ['Pilih salah satu', 'daftar'],
  ditolak: ['Tidak dijalankan', 'lewati'],
};
const RUPA = { selesai: ['senang', 2600], gagal: ['maaf'], ditolak: ['maaf', 4000], konfirmasi: ['tanya'], pilih: ['tanya'] };
const YA = /^(?:ya+|iya+|y|yes|yoi|yup|oke?|okay|sip|gas+|boleh|lanjut|setuju|betul|bener)(?:\s+(?:dong|deh|aja|ingat|lanjut|gas))*[\s.!]*$/i;
const TIDAK = /^(?:g|ga+|gak|ngga+k?|engga+k?|tidak|jangan|batal(?:in)?|no|nope)(?:\s+(?:jadi|usah|dulu|deh|dong))*[\s.!]*$/i;
const SUMBER = { lokal: 'di laptop', otak: 'di laptop', klik: 'di laptop', haiku: 'lewat Haiku', gemini: 'lewat Gemini' };

// Alur satu perintah, dipakai panel dan bar. `keluaran` adalah wilayah aria-live yang tetap ada.
export function buatPerintah({ input, keluaran, wadah, onUbah, sosok }) {
  let balasan = null;
  let sibuk = false;
  let teksTerakhir = '';
  let tunda;
  let lama;
  const riwayat = [];
  let posisi = 0;

  // Bar yang kehilangan fokus memasang petunjuknya sendiri (`lepas`); ajakan ini menunggu sampai fokus kembali.
  function ajak(teks) {
    input.dataset.ajakan = teks;
    if (!('lepas' in input.dataset)) input.placeholder = teks;
  }

  function setSibuk(nilai) {
    sibuk = nilai;
    wadah.toggleAttribute('data-sibuk', nilai);
    input.readOnly = nilai;
    for (const b of keluaran.querySelectorAll('button')) b.disabled = nilai;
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
    tunda = setTimeout(() => {
      balasan = null;
      tampil(h('p', { class: 'menunggu', text: 'Sedang dikerjakan…' }));
    }, 300);
    lama = setTimeout(() => tampil(h('p', { class: 'menunggu', text: 'Masih dikerjakan. Otak lokal yang baru bangun bisa butuh setengah menit…' })), 4000);
    try {
      const hasil = await api('POST', path, body);
      clearTimeout(tunda);
      clearTimeout(lama);
      setSibuk(false);
      balasan = hasil;
      sosok?.rupa(...(RUPA[hasil.status] ?? ['diam']));
      if (hasil.status === 'gagal' || hasil.status === 'ditolak') {
        if (!input.value) input.value = teksTerakhir;
        input.select();
      } else input.value = '';
      ajak(hasil.status === 'konfirmasi' || hasil.options?.length === 1 && hasil.status === 'pilih' ? 'Ketik "ya" atau "batal"' : hasil.options?.length ? 'Ketik nomornya, atau perintah lain' : AJAKAN);
      tampil(gambar(hasil));
    } catch (err) {
      clearTimeout(tunda);
      clearTimeout(lama);
      setSibuk(false);
      balasan = null;
      if (!input.value) input.value = teksTerakhir;
      sosok?.rupa('maaf');
      tampil(galatKotak(err, () => minta(path, body)));
    }
  }

  function kirim(teks) {
    teks = teks.trim();
    if (!teks || sibuk) return;
    if (jawab(teks)) return;
    batalDiam();
    teksTerakhir = teks;
    if (riwayat.at(-1) !== teks) riwayat.push(teks);
    posisi = riwayat.length;
    input.value = teks;
    minta('/api/command', { text: teks });
  }

  // Pertanyaan boleh dijawab dengan mengetik, seperti mengobrol.
  function jawab(teks) {
    const nomor = /^[1-9]$/.test(teks) && balasan?.options?.[Number(teks) - 1];
    if (nomor) {
      input.value = '';
      minta('/api/choose', { token: nomor.token });
      return true;
    }
    const satu = balasan?.status === 'pilih' && balasan.options?.length === 1 ? balasan.options[0] : null;
    const tanya = balasan?.status === 'konfirmasi' ? balasan.confirm : satu;
    if (!tanya || !(YA.test(teks) || TIDAK.test(teks))) return false;
    input.value = '';
    minta(YA.test(teks) ? '/api/choose' : '/api/cancel', { token: tanya.token });
    return true;
  }

  // Token konfirmasi yang ditinggalkan dibatalkan supaya tidak menggantung di server.
  function batalDiam() {
    const token = balasan?.status === 'konfirmasi' && balasan.confirm?.token;
    if (token) api('POST', '/api/cancel', { token }).catch(() => {});
  }

  function bersih() {
    balasan = null;
    sosok?.rupa('diam');
    ajak(AJAKAN);
    tampil(null);
  }

  function tutup() {
    batalDiam();
    input.value = '';
    bersih();
  }

  function gambar(b) {
    const opsi = b.options ?? [];
    const [label, gambarIkon] = b.status === 'pilih' && !opsi.length ? ['Aku perlu tahu dulu', 'tanya'] : STATUS[b.status] ?? STATUS.gagal;
    const aksi = [];
    if (b.status === 'konfirmasi' && b.confirm) {
      aksi.push(
        h('button', { type: 'button', class: 'tombol utama', text: b.confirm.label, onclick: () => minta('/api/choose', { token: b.confirm.token }) }),
        h('button', { type: 'button', class: 'tombol', text: 'Batal', onclick: () => { input.focus(); minta('/api/cancel', { token: b.confirm.token }); } }));
    }
    if (b.status === 'gagal' && teksTerakhir) {
      aksi.push(h('button', { type: 'button', class: 'tombol', text: 'Coba lagi', onclick: () => kirim(teksTerakhir) }));
    }
    if (b.can_correct) aksi.push(h('button', { type: 'button', class: 'tombol polos', text: 'Bukan itu', onclick: () => minta('/api/correct', { reply_id: b.id }) }));

    return h('section', { class: 'balasan', 'data-status': b.status },
      h('div', { class: 'balasan-kepala' },
        ikon(gambarIkon),
        h('span', { class: 'balasan-status', text: label }),
        h('span', { class: 'balasan-sumber', text: SUMBER[b.source] ?? '' }),
        b.status !== 'konfirmasi' && h('button', { type: 'button', class: 'tombol-ikon tutup', 'aria-label': 'Tutup jawaban', title: 'Tutup jawaban (Esc)', onclick: () => { input.focus(); tutup(); } }, ikon('silang'))),
      h('div', { class: 'balasan-badan' },
      h('p', { class: 'balasan-pesan', text: b.message }),
      b.details?.length ? h('ul', { class: 'rincian' }, b.details.map((d) => h('li', { text: d, title: d }))) : null,
      opsi.length ? h('ol', { class: 'opsi' }, opsi.map((o, i) => h('li', {},
        h('button', { type: 'button', class: 'tombol opsi-tombol', onclick: () => minta('/api/choose', { token: o.token }) },
          h('kbd', { text: String(i + 1) }), h('span', { text: o.label }))))) : null),
      aksi.length ? h('div', { class: 'aksi' }, aksi) : null);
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

  return {
    kirim,
    bersih,
    tutup,
    get balasan() { return balasan; },
    get sibuk() { return sibuk; },
  };
}

export function komposer(labelKirim = 'Jalankan') {
  const input = h('input', {
    type: 'text', name: 'perintah', class: 'ketik', placeholder: AJAKAN, 'aria-label': 'Mau ngapain?',
    autocomplete: 'off', spellcheck: 'false', maxlength: '500', enterkeyhint: 'send',
  });
  const tombol = h('button', { type: 'button', class: 'tombol-ikon', tabindex: '-1', 'aria-label': labelKirim, title: `${labelKirim} (Enter)` }, ikon('kirim'));
  return { input, tombol };
}
