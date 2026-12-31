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

const BERNOMOR = /^\s*(\d+)[.)]\s+(.+)/;
const BERBUTIR = /^\s*[-•*]\s+(.+)/;

/** Ucapan Levian. Baris bernomor dan berbutir menjadi daftar sungguhan, sisanya paragraf. */
function ucapan(teks) {
  const blok = [];
  let akhir = null; // { jenis, el } yang masih bisa ditambah
  for (const baris of teks.split('\n')) {
    const nomor = BERNOMOR.exec(baris);
    const butir = nomor ? null : BERBUTIR.exec(baris);
    if (nomor || butir) {
      const jenis = nomor ? 'ol' : 'ul';
      if (akhir?.jenis !== jenis) blok.push((akhir = { jenis, el: h(jenis, { start: nomor?.[1] }) }).el);
      akhir.el.append(h('li', { text: nomor ? nomor[2] : butir[1] }));
    } else if (!baris.trim()) {
      if (akhir?.jenis === 'p') akhir = null;
    } else if (akhir?.jenis === 'p') akhir.el.append(`\n${baris}`);
    else blok.push((akhir = { jenis: 'p', el: h('p', { text: baris }) }).el);
  }
  return h('div', { class: 'ucap' }, blok);
}

/** Yang disalin dari sebuah jawaban: drafnya saja bila jawabannya mengutip draf, selain itu semuanya. */
function yangDisalin(teks) {
  const [pembuka, ...sisa] = teks.split(/\n\s*\n/);
  if (sisa.length && /:\s*$/.test(pembuka) && /salin|draf|kirim|teks|pesan/i.test(pembuka)) {
    const isi = sisa.join('\n\n').trim();
    return /^(["'“])([\s\S]+)["'”]/.exec(isi)?.[2].trim() ?? isi;
  }
  const kutipan = [...teks.matchAll(/["“]([^"“”]{40,})["”]/g)].map((k) => k[1].trim());
  return kutipan.length === 1 ? kutipan[0] : teks;
}

const kaki = (...isi) => (isi.some(Boolean) ? h('div', { class: 'kaki-jawaban' }, isi) : null);

/** Untuk ucapan yang layak dibawa ke app lain. `usai` mengembalikan fokus ke kotak ketik. */
function tombolSalin(teks, usai) {
  const isi = yangDisalin(teks);
  if (teks.length <= 90 && isi === teks) return null;
  const label = isi === teks ? 'Salin' : 'Salin drafnya';
  const el = h('button', {
    type: 'button', class: 'tombol polos salin', text: label,
    onclick: () => {
      el.textContent = salin(isi) ? 'Tersalin' : 'Tidak bisa menyalin';
      setTimeout(() => { el.textContent = label; }, 2000);
      usai?.();
    },
  });
  return el;
}

function salin(teks) {
  const bantu = h('textarea', { class: 'sr', 'aria-hidden': 'true', tabindex: '-1' });
  bantu.value = teks;
  document.body.append(bantu);
  bantu.select();
  const jadi = document.execCommand('copy');
  bantu.remove();
  return jadi;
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
      else if (k.type === 'rumit') kabar.textContent = 'Soalnya bertahap, jadi kuhitung pelan-pelan dulu biar tidak salah. Sekitar 20 detik.';
      else if (k.type === 'paham' && k.meaning) kabar.textContent = `Kutangkap: ${k.meaning}`;
      else if (k.type === 'langkah') isi.replaceChildren(langkah(k.steps));
      else if (k.type === 'jawab') {
        kabar.hidden = true;
        isi.replaceChildren(ucapan(k.text));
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
 * `usai()` dipanggil setelah tombol Salin, untuk mengembalikan fokus.
 * `lepas()` mengembalikan id yang centangnya dilepas user.
 */
export function jawaban(b, lakukan, usai) {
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
    ucapan(b.message),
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
    kaki(alasan(b, lakukan && (() => lakukan('/api/correct', { reply_id: b.id }))), !b.confirm && tombolSalin(b.message, usai)));
  return { el, lepas, berpilihan: banyak };
}

export const RUPA = { selesai: ['senang', 2600], gagal: ['maaf'], ditolak: ['maaf', 4000], konfirmasi: ['tanya'], pilih: ['tanya'], ngobrol: ['simak', 4000] };
