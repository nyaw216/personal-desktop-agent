// Jendela obrolan: tempat ngobrol, melihat prosesnya, dan membuka obrolan lama.
import { alir, api, bridge, galatKotak, h, ikon, panggil } from './core.js';
import { maskot, LENTERA } from './maskot.js';
import { jawaban, proses, RUPA } from './pesan.js';

const JAM = new Intl.DateTimeFormat('id-ID', { hour: '2-digit', minute: '2-digit' });
const TANGGAL = new Intl.DateTimeFormat('id-ID', { weekday: 'long', day: 'numeric', month: 'long' });

function kelompok(iso) {
  const hari = Math.floor((new Date().setHours(0, 0, 0, 0) - new Date(iso).setHours(0, 0, 0, 0)) / 86400000);
  return hari <= 0 ? 'Hari ini' : hari === 1 ? 'Kemarin' : hari < 7 ? 'Minggu ini' : 'Lebih lama';
}

export function obrolan(akar) {
  const sosok = maskot();
  let kini = null; // id obrolan yang tampil
  let sibuk = false;
  let tampilan = null; // jawaban terakhir yang tombolnya masih hidup
  let terakhir = 0; // id pesan terakhir, untuk tahu ada pesan baru dari panel atau bar
  let beranda = null;
  let sambutan = ''; // isi sambutan yang sedang tampil, supaya tidak digambar ulang tanpa perubahan
  const antre = []; // pesan yang diketik selagi Levian bekerja: { teks, baris }
  const repot = () => sibuk || antre.length > 0;

  // Daftar obrolan
  const daftar = h('div', { class: 'riwayat-daftar' });
  const otak = h('button', { type: 'button', class: 'status', onclick: bukaSetelan });
  const riwayat = h('aside', { class: 'riwayat', id: 'riwayat', 'aria-label': 'Obrolan' },
    h('button', { type: 'button', class: 'tombol baru', onclick: () => { baru(); tutupRiwayat(); } }, ikon('tambah'), 'Obrolan baru'),
    daftar,
    h('div', { class: 'riwayat-kaki' }, otak,
      h('button', { type: 'button', class: 'tombol-ikon', 'aria-label': 'Setelan', title: 'Setelan', onclick: bukaSetelan }, ikon('atur'))));

  // Percakapan
  const judul = h('h1', { text: 'Obrolan baru' });
  const privat = h('span', { class: 'lencana', hidden: true, title: 'Mode Privat: tidak ada yang keluar dari laptop' }, ikon('gembok'), 'Privat');
  const tombolRiwayat = h('button', { type: 'button', class: 'tombol-ikon buka-riwayat', 'aria-label': 'Daftar obrolan', 'aria-expanded': 'false', 'aria-controls': 'riwayat', title: 'Daftar obrolan', onclick: () => geserRiwayat() }, ikon('menu'));
  const isi = h('ol', { class: 'pesan-daftar' });
  const gulir = h('div', { class: 'gulir', tabindex: '-1' }, isi);
  const kabar = h('p', { class: 'sr', 'aria-live': 'polite' });
  const input = h('textarea', {
    class: 'ketik', rows: '1', name: 'pesan', maxlength: '2000', 'aria-label': 'Pesan untuk Levian', placeholder: 'Mau ngapain?',
    autocomplete: 'off', spellcheck: 'false', enterkeyhint: 'send',
  });
  const tombol = h('button', { type: 'button', class: 'kirim', 'aria-label': 'Kirim', title: 'Kirim (Enter)', onclick: () => (sibuk ? berhenti() : kirim(input.value)) }, ikon('naik'));
  const kotak = h('div', { class: 'komposer' }, input, tombol);
  const sambut = h('div', { class: 'sambut' }); // di atas dan di bawah kotak ketik, hanya selama obrolan masih kosong
  const bawah = h('div', { class: 'bawah' });
  const wadah = h('div', { class: 'obrolan' }, riwayat,
    h('div', { class: 'tirai', onclick: () => tutupRiwayat() }),
    h('main', { class: 'percakapan' },
      h('header', { class: 'percakapan-atas' }, tombolRiwayat, judul, privat),
      gulir, kabar,
      h('div', { class: 'tulis' }, h('div', { class: 'tulis-isi' }, sambut, kotak, bawah))));
  akar.replaceChildren(wadah);

  function geserRiwayat(buka = !wadah.hasAttribute('data-riwayat')) {
    wadah.toggleAttribute('data-riwayat', buka);
    tombolRiwayat.setAttribute('aria-expanded', String(buka));
  }
  function tutupRiwayat() { if (wadah.hasAttribute('data-riwayat')) { geserRiwayat(false); input.focus(); } }

  function bukaSetelan() {
    if (bridge()?.open_view) panggil('open_view', 'settings');
    else location.search = '?view=settings';
  }

  // Menggambar

  function keBawah(paksa) {
    if (paksa || gulir.scrollHeight - gulir.scrollTop - gulir.clientHeight < 160) gulir.scrollTop = gulir.scrollHeight;
  }

  /** Isi kotak ketik yang kosong mengikuti apa yang sedang ditunggu Levian. */
  function ajak(b) {
    const nama = beranda?.name;
    input.placeholder = sibuk ? 'Lagi kukerjakan. Ketik saja lanjutannya…'
      : b?.confirm ? 'Ketik “ya”, “batal”, atau yang mau diubah…'
        : b?.options?.length || b?.status === 'pilih' ? 'Jawab di sini…'
          : wadah.hasAttribute('data-kosong') ? (nama ? `Mau ngapain, ${nama}?` : 'Mau ngapain?') : 'Balas Levian…';
  }

  const tenang = matchMedia('(prefers-reduced-motion: reduce)');
  /** Dari tempatnya semula, tiap elemen meluncur ke tempatnya yang baru. */
  function luncurkan(semula) {
    if (tenang.matches || document.hidden) return;
    for (const [el, a] of semula) {
      const b = el.getBoundingClientRect();
      if (!a.width || !b.width) continue;
      el.animate([{ transformOrigin: '0 0', transform: `translate(${a.left - b.left}px, ${a.top - b.top}px) scale(${a.width / b.width})` }, { transformOrigin: '0 0', transform: 'none' }],
        { duration: 260, easing: 'cubic-bezier(.16, 1, .3, 1)' });
    }
  }
  const letak = (...el) => el.map((e) => [e, e.getBoundingClientRect()]);

  function isiObrolan(...baris) {
    wadah.removeAttribute('data-kosong');
    sambutan = '';
    sambut.replaceChildren();
    bawah.replaceChildren();
    isi.replaceChildren(...baris);
  }

  /** Levian duduk di samping ucapannya yang terbaru. */
  function duduk(baris) {
    baris.querySelector('.sisi').replaceChildren(sosok.el);
    return baris;
  }

  const barisUser = (teks, waktu) => h('li', { class: 'pesan milikmu' }, h('p', { class: 'ucap', text: teks, title: waktu ? JAM.format(new Date(waktu)) : undefined }));
  const barisLevian = (el) => h('li', { class: 'pesan' }, h('div', { class: 'sisi' }), h('div', { class: 'badan' }, el));

  function kosong() {
    const tampak = JSON.stringify([beranda?.greeting, beranda?.items, beranda?.chips, beranda?.examples]);
    if (tampak === sambutan) return;
    const penting = (beranda?.items ?? []).slice(0, 3);
    const contoh = [...(beranda?.chips ?? []), ...(beranda?.examples ?? ['kamu bisa apa aja?']).map((t) => ({ label: t, text: t }))].slice(0, 5);
    isiObrolan();
    sambutan = tampak;
    wadah.setAttribute('data-kosong', '');
    sambut.replaceChildren(sosok.el, h('div', { class: 'sambut-kata' },
      h('h2', { text: beranda?.greeting ?? 'Halo.' }),
      h('p', { class: 'redup', text: penting.length ? `${beranda.date_text}. Ini yang perlu kamu tahu dulu.` : 'Ceritakan saja maumu, nanti kubantu kerjakan.' })));
    bawah.replaceChildren(
      ...(penting.length ? [h('ul', { class: 'penting', 'aria-label': 'Hal penting' }, penting.map((b) => h('li', { class: b.level === 'mendesak' ? 'mendesak' : '' },
        ikon(b.level === 'mendesak' ? 'awas' : 'info'), h('p', { text: b.text }),
        b.command && h('button', { type: 'button', class: 'tombol', text: b.command.label, onclick: () => kirim(b.command.text) }))))] : []),
      h('div', { class: 'contoh', role: 'group', 'aria-label': 'Yang bisa langsung dicoba' }, contoh.map((c) => h('button', { type: 'button', class: 'chip', text: c.label, title: c.text, onclick: () => kirim(c.text) }))));
    judul.textContent = 'Obrolan baru';
    judul.removeAttribute('title');
    sosok.rupa(input.value ? 'simak' : 'diam');
    ajak();
  }

  function gambarSemua(pesan, menunggu) {
    if (!pesan.length) { kosong(); return; }
    judul.textContent = pesan[0].text;
    judul.title = pesan[0].text;
    let hari = '';
    const baris = [];
    pesan.forEach((p, i) => {
      const iniHari = TANGGAL.format(new Date(p.at));
      if (iniHari !== hari) { hari = iniHari; baris.push(h('li', { class: 'hari' }, h('time', { datetime: p.at, text: `${iniHari}, ${JAM.format(new Date(p.at))}` }))); }
      if (p.role === 'user') { baris.push(barisUser(p.text, p.at)); return; }
      const hidup = menunggu && i === pesan.length - 1;
      const j = jawaban(hidup ? menunggu : { ...p.data, message: p.text }, hidup ? minta : null, () => input.focus());
      if (hidup) tampilan = j;
      baris.push(barisLevian(j.el));
    });
    isiObrolan(...baris);
    ajak(menunggu);
    const punya = isi.querySelectorAll('.pesan:not(.milikmu)');
    if (punya.length) duduk(punya[punya.length - 1]);
    keBawah(true);
  }

  async function gambarDaftar() {
    const { chats, current } = await api('GET', '/api/chats');
    let judulKelompok = '';
    const baris = [];
    for (const c of chats) {
      const k = kelompok(c.at);
      if (k !== judulKelompok) { judulKelompok = k; baris.push(h('h2', { text: k })); }
      baris.push(h('div', { class: 'riwayat-baris', 'data-kini': c.id === kini },
        h('button', { type: 'button', class: 'riwayat-buka', 'aria-current': c.id === kini ? 'true' : undefined, title: c.title, text: c.title, onclick: () => { buka(c.id); tutupRiwayat(); } }),
        h('button', { type: 'button', class: 'tombol-ikon', 'aria-label': `Hapus obrolan: ${c.title}`, title: 'Hapus obrolan', onclick: (e) => tanyaHapus(e.currentTarget.parentElement, c) }, ikon('sampah'))));
    }
    daftar.replaceChildren(...(baris.length ? baris : [h('p', { class: 'redup riwayat-kosong', text: 'Obrolanmu akan tersimpan di sini selama 90 hari, hanya di laptop ini.' })]));
    return current;
  }

  function tanyaHapus(baris, c) {
    const ya = h('button', { type: 'button', class: 'tombol bahaya', text: 'Hapus', onclick: () => hapus(c.id) });
    const batal = h('button', { type: 'button', class: 'tombol polos', text: 'Batal', onclick: gambarDaftar });
    baris.replaceChildren(h('span', { class: 'riwayat-tanya', text: 'Hapus selamanya?' }), ya, batal);
    batal.focus(); // yang menghapus tidak pernah jadi pilihan bawaan
  }

  async function hapus(id) {
    if (repot()) return;
    try {
      await api('DELETE', `/api/chats/${id}`);
      if (id === kini) { kini = null; terakhir = 0; tampilan = null; kosong(); }
      await gambarDaftar();
      input.focus();
    } catch (err) { daftar.prepend(galatKotak(err, gambarDaftar)); }
  }

  // Pindah obrolan

  async function muat(id) {
    kini = id;
    tampilan = null;
    if (id === null) { terakhir = 0; kosong(); return; }
    const { messages, waiting } = await api('GET', `/api/chats/${id}`);
    terakhir = messages.at(-1)?.id ?? 0;
    gambarSemua(messages, waiting);
  }

  async function buka(id) {
    if (repot() || id === kini) return;
    try {
      const { current } = await api('POST', `/api/chats/${id}/open`);
      await muat(current);
      await gambarDaftar();
      input.focus();
    } catch (err) { isiObrolan(h('li', {}, galatKotak(err, () => buka(id)))); }
  }

  async function baru() {
    if (repot()) return;
    try {
      await api('POST', '/api/chats');
      await muat(null);
      await gambarDaftar();
    } catch (err) { isiObrolan(h('li', {}, galatKotak(err, baru))); }
    input.focus();
  }

  // Berbicara

  function setSibuk(nilai) {
    sibuk = nilai;
    wadah.toggleAttribute('data-sibuk', nilai);
    tombol.replaceChildren(ikon(nilai ? 'henti' : 'naik'));
    tombol.setAttribute('aria-label', nilai ? 'Berhenti' : 'Kirim');
    tombol.title = nilai ? 'Berhenti (Esc)' : 'Kirim (Enter)';
    if (nilai) ajak();
  }

  function berhenti() { urungkanAntrean(); api('POST', '/api/stop').catch(() => {}); }

  /** Yang belum sempat dikirim kembali ke kotak ketik, jadi tidak ada ketikan yang hilang. */
  function urungkanAntrean() {
    if (!antre.length) return;
    input.value = [...antre.map((a) => a.teks), input.value].filter(Boolean).join(' ');
    for (const a of antre.splice(0)) a.baris.remove();
    tinggi();
  }

  /** Pesan berikutnya jalan sendiri, kecuali jawaban tadi menunggu keputusan: jangan sampai ia dikira jawabannya. */
  function lanjutkan(hasil) {
    if (!antre.length || sibuk) return;
    if (!hasil || hasil.confirm || hasil.options?.length || hasil.status === 'pilih') { urungkanAntrean(); return; }
    const { teks, baris } = antre.shift();
    baris.classList.remove('antre');
    baris.querySelector('small').remove();
    minta('/api/command', { text: teks, skip: null }, baris);
  }

  function kirim(teks) {
    teks = teks.trim().replace(/\s+/g, ' ');
    if (!teks) return;
    input.value = '';
    tinggi();
    const baris = barisUser(teks);
    if (repot()) {
      baris.classList.add('antre');
      baris.append(h('small', { text: 'Menunggu giliran' }));
      antre.push({ teks, baris });
      isi.append(baris);
      keBawah(true);
      return;
    }
    const semula = letak(kotak, sosok.el);
    if (wadah.hasAttribute('data-kosong')) isiObrolan();
    isi.append(baris);
    minta('/api/command', { text: teks, skip: tampilan?.berpilihan ? tampilan.lepas() : null });
    luncurkan(semula);
  }

  /** `sesudah`: baris pesan yang dijawab, bila ada pesan lain yang masih antre di bawahnya. */
  async function minta(path, body, sesudah) {
    if (sibuk) return;
    setSibuk(true);
    for (const b of isi.querySelectorAll('.jawaban :is(button:not(.salin), input)')) b.disabled = true;
    const jalan = proses();
    const baris = duduk(barisLevian(jalan.el));
    if (sesudah) sesudah.after(baris); else isi.append(baris);
    keBawah(true);
    sosok.rupa(path === '/api/choose' ? 'kerja' : 'pikir');
    input.focus();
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
      baris.querySelector('.badan').replaceChildren(galatKotak(err, () => { baris.remove(); minta(path, body); }));
      urungkanAntrean();
      return;
    } finally {
      jalan.selesai();
      setSibuk(false);
      ajak();
      for (const mati of isi.querySelectorAll('.jawaban :is(.opsi, .aksi)')) mati.remove(); // tombol lama sudah tidak berlaku
    }
    tampilan = jawaban(hasil, minta, () => input.focus());
    baris.querySelector('.badan').replaceChildren(tampilan.el);
    ajak(hasil);
    kabar.textContent = hasil.message;
    sosok.rupa(...(RUPA[hasil.status] ?? ['diam']));
    kini = hasil.chat;
    keBawah(true);
    try {
      terakhir = (await api('GET', `/api/chats/${kini}`)).messages.at(-1)?.id ?? 0;
      await gambarDaftar();
      if (judul.textContent === 'Obrolan baru') judul.textContent = isi.querySelector('.milikmu')?.textContent ?? 'Obrolan baru';
    } catch { /* daftar diperbarui di kesempatan berikutnya */ }
    lanjutkan(hasil);
  }

  function tinggi() {
    input.style.height = 'auto';
    input.style.height = `${Math.min(input.scrollHeight, 160)}px`;
  }
  input.addEventListener('input', () => { tinggi(); if (!sibuk) sosok.rupa(input.value ? 'simak' : 'diam'); });
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      if (!e.repeat) kirim(input.value);
    } else if (e.key === 'ArrowUp' && !input.value) {
      const semua = isi.querySelectorAll('.milikmu .ucap');
      if (semua.length) { e.preventDefault(); input.value = semua[semua.length - 1].textContent; tinggi(); }
    }
  });
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return;
    if (wadah.hasAttribute('data-riwayat')) tutupRiwayat();
    else if (sibuk) berhenti();
  });

  // Data awal dan pembaruan dari jendela lain
  let pertama = true;
  async function refresh() {
    try {
      beranda = await api('GET', '/api/home');
      sosok.lentera(LENTERA[beranda.brain.state] ?? 'padam');
      otak.textContent = beranda.brain.label;
      otak.title = `${beranda.brain.label}. Buka setelan`;
      privat.hidden = !beranda.private;
      if (repot()) return;
      const saatIni = await gambarDaftar();
      if (repot()) return;
      if (pertama || saatIni !== kini) { pertama = false; await muat(saatIni); await gambarDaftar(); }
      else if (kini === null) kosong();
      else {
        const { messages, waiting } = await api('GET', `/api/chats/${kini}`);
        if (!repot() && (messages.at(-1)?.id ?? 0) !== terakhir) { terakhir = messages.at(-1)?.id ?? 0; gambarSemua(messages, waiting); }
      }
    } catch (err) {
      sosok.lentera('padam');
      if (pertama) isiObrolan(h('li', {}, galatKotak(err, refresh)));
    }
  }

  requestAnimationFrame(() => input.focus()); // jendela baru langsung bisa diketik
  return { refresh, focus() { input.focus(); } };
}
