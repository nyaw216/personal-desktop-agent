// Isi satu jawaban Levian: pesan, langkah, pilihan, dan alasannya. Dipakai panel, bar, dan jendela obrolan.
import { h, ikon } from './core.js';

const LANGKAH = {
  menunggu: ['titik', 'Belum jalan'], jalan: ['putar', 'Sedang dikerjakan'], selesai: ['centang', 'Berhasil'], gagal: ['silang', 'Gagal'], lewat: ['lewati', 'Dilewati'], tanya: ['tanya', 'Menunggu jawabanmu'],
};
const PIKIRAN = {
  lokal: 'Kalimatnya kukenali langsung, tanpa AI. Tidak ada yang keluar dari laptop.',
  otak: 'Otak AI yang jalan di laptop ini. Tidak ada yang keluar dari laptop.',
  klik: 'Kamu yang memilihnya.',
  haiku: 'Claude Haiku. Yang terkirim hanya kalimatmu, sudah disamarkan.',
  gemini: 'Gemini. Yang terkirim hanya kalimatmu, sudah disamarkan.',
};

/** `pesan`: kalimat yang sudah tampil di atasnya, supaya sebab yang sama tidak ditulis dua kali. */
export function langkah(daftar, pesan = '') {
  return h('ol', { class: 'langkah' }, daftar.map((l) => {
    const [gambar, arti] = LANGKAH[l.state] ?? LANGKAH.menunggu;
    return h('li', { 'data-keadaan': l.state },
      ikon(gambar),
      h('div', {}, h('p', {}, h('span', { class: 'sr', text: `${arti}: ` }), l.label), l.note && !pesan.includes(l.note) && h('p', { class: 'langkah-catatan', text: l.note })));
  }));
}

/** Jadwal pengerjaan, dikelompokkan per hari. */
function jadwal(hari) {
  return h('div', { class: 'jadwal' }, hari.map((d) => h('section', {},
    h('h3', { text: d.day }),
    h('ul', {}, d.items.map((i) => h('li', { 'data-jenis': i.kind },
      h('span', { class: 'jadwal-jam', text: i.time }),
      h('p', {}, i.title, i.note && h('small', { text: i.note }))))))));
}

/** Yang tampak selama Levian bekerja. `kejadian()` dipanggil untuk tiap kabar dari server. */
export function proses() {
  const kabar = h('p', { class: 'proses-kabar', text: 'Sebentar, kubaca dulu.' });
  const isi = h('div', { class: 'proses-isi' });
  const lama = setTimeout(() => { kabar.textContent = 'Otakku baru bangun, bisa belasan detik. Setelah ini cepat lagi.'; }, 5000);
  return {
    el: h('div', { class: 'proses' }, kabar, isi),
    kejadian(k) {
      clearTimeout(lama);
      if (k.type === 'pikir') kabar.textContent = 'Lagi kupikirkan.';
      else if (k.type === 'paham' && k.meaning) kabar.textContent = `Kutangkap: ${k.meaning}`;
      else if (k.type === 'langkah') isi.replaceChildren(langkah(k.steps));
      else if (k.type === 'jawab') {
        kabar.hidden = true;
        isi.replaceChildren(h('p', { class: 'ucap', text: k.text }));
      }
    },
    selesai() { clearTimeout(lama); },
  };
}

/** Kenapa jawabannya begitu. Selalu ada, tetapi tertutup sampai diminta. */
function alasan(b, salahTangkap) {
  if (!b.how?.source && !b.can_correct) return null;
  const waktu = b.ms >= 100 ? `${(b.ms / 1000).toLocaleString('id-ID', { maximumFractionDigits: 1 })} detik` : 'kurang dari sepersepuluh detik';
  return h('details', { class: 'alasan' },
    h('summary', { text: 'Cara pikirku' }),
    h('dl', {},
      b.how?.meaning && [h('dt', { text: 'Yang kutangkap' }), h('dd', { text: b.how.meaning })],
      [h('dt', { text: 'Dipahami oleh' }), h('dd', { text: PIKIRAN[b.how?.source] ?? PIKIRAN.lokal })],
      b.ms > 0 && [h('dt', { text: 'Lamanya' }), h('dd', { text: waktu })]),
    salahTangkap && b.can_correct && h('button', { type: 'button', class: 'tombol', text: 'Bukan itu maksudku', onclick: salahTangkap }));
}

/**
 * `lakukan(path, body)` menjalankan tombolnya. Tanpa `lakukan` (obrolan lama), hanya isinya yang tampil.
 * `lepas()` mengembalikan id yang centangnya dilepas user.
 */
export function jawaban(b, lakukan) {
  const kotak = new Map();
  const lepas = () => [...kotak].filter(([, el]) => !el.checked).map(([id]) => id);
  const rencana = b.status === 'konfirmasi';
  const banyak = (b.choices?.length ?? 0) > 1;
  const setuju = rencana && b.confirm && lakukan
    ? h('button', { type: 'button', class: 'tombol utama', text: b.confirm.label, onclick: () => lakukan('/api/choose', { token: b.confirm.token, skip: lepas() }) }) : null;
  const pilihan = banyak ? h('ul', { class: 'centang' }, b.choices.map((c) => {
    const el = h('input', { type: 'checkbox', checked: c.checked, disabled: !lakukan, onchange: () => { if (setuju) setuju.disabled = !b.steps?.length && lepas().length === kotak.size; } });
    kotak.set(c.id, el);
    return h('li', {}, h('label', {}, el, h('span', { text: c.label }), h('small', { text: c.note })));
  })) : null;

  const rincian = (b.details ?? []).filter((d) => !b.message.includes(d));
  const el = h('div', { class: 'jawaban', 'data-status': b.status },
    h('p', { class: 'ucap', text: b.message }),
    b.notice ? h('p', { class: 'redup', text: b.notice }) : null,
    b.plan?.length ? jadwal(b.plan) : null,
    rincian.length ? (b.plan?.length
      ? h('details', { class: 'alasan' }, h('summary', { text: 'Perkiraan berat tiap tugas' }), h('ul', { class: 'rincian' }, rincian.map((d) => h('li', { text: d }))))
      : h('ul', { class: 'rincian' }, rincian.map((d) => h('li', { text: d, title: d })))) : null,
    pilihan,
    b.steps?.length > (b.plan?.length ? 1 : 0) ? langkah(b.steps, b.message) : null,
    lakukan && b.options?.length ? h('ol', { class: 'opsi' }, b.options.map((o, i) => h('li', {},
      h('button', { type: 'button', class: 'tombol opsi-tombol', onclick: () => lakukan('/api/choose', { token: o.token, skip: lepas() }) },
        h('kbd', { text: String(i + 1) }), h('span', { text: o.label }))))) : null,
    setuju && h('div', { class: 'aksi' }, setuju,
      h('button', { type: 'button', class: 'tombol', text: 'Batal', onclick: () => lakukan('/api/cancel', { token: b.confirm.token }) })),
    alasan(b, lakukan && (() => lakukan('/api/correct', { reply_id: b.id }))));
  return { el, lepas, berpilihan: banyak };
}

export const RUPA = { selesai: ['senang', 2600], gagal: ['maaf'], ditolak: ['maaf', 4000], konfirmasi: ['tanya'], pilih: ['tanya'], ngobrol: ['simak', 4000] };
