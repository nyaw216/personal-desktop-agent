import { api, h, ikon, panggil, bridge, galatKotak } from './core.js';
import { maskot, LENTERA } from './maskot.js';
import { buatPerintah, komposer } from './reply.js';

const SAHUTAN = ['Hei, geli!', 'Aku di sini kok.', 'Butuh apa? Ketik saja.', 'Lenteraku masih nyala.', 'Yuk, mau ngapain?'];
const JAM = new Intl.DateTimeFormat('id-ID', { hour: '2-digit', minute: '2-digit' });

export function panel(akar) {
  const sosok = maskot();
  const sapaan = h('h1', { text: 'Halo.' });
  const tanggal = h('span', {});
  const jam = h('time', {});
  const otak = h('button', { type: 'button', class: 'status', onclick: bukaSetelan });
  const privat = h('span', { class: 'lencana', hidden: true, title: 'Mode Privat: tidak ada yang keluar dari laptop' }, ikon('gembok'), 'Privat');
  const hal = h('div', { class: 'hal' });
  const keluaran = h('div', { class: 'keluaran', 'aria-live': 'polite' });
  const chip = h('div', { class: 'chip-baris', role: 'group', 'aria-label': 'Mode cepat' });
  const { input, tombol } = komposer();

  const wadah = h('main', { class: 'panel' },
    h('header', { class: 'panel-atas' },
      h('p', { class: 'redup' }, tanggal, jam), privat,
      h('button', { type: 'button', class: 'tombol-ikon', 'aria-label': 'Buka obrolan', title: 'Buka obrolan', onclick: () => buka('chat') }, ikon('obrolan')),
      h('button', { type: 'button', class: 'tombol-ikon', 'aria-label': 'Setelan', title: 'Setelan', onclick: bukaSetelan }, ikon('atur'))),
    h('div', { class: 'adegan' },
      h('button', { type: 'button', class: 'sapa', 'aria-label': 'Sapa Levian', onclick: disapa }, sosok.el),
      h('div', { class: 'balon' }, keluaran, h('div', { class: 'ucapan' }, sapaan, otak))),
    h('div', { class: 'isi' }, hal),
    chip,
    h('div', { class: 'komposer' }, input, tombol));
  akar.replaceChildren(wadah);

  const perintah = buatPerintah({
    input, keluaran, wadah, sosok,
    onUbah(b, ada) {
      wadah.toggleAttribute('data-ada-balasan', ada);
      const luas = ada && (!b || b.confirm || b.options?.length > 0 || b.details?.length > 0 || b.plan?.length > 0 || b.steps?.length > 1 || b.message.length > 90);
      wadah.toggleAttribute('data-balasan-luas', !!luas);
    },
  });
  tombol.addEventListener('click', () => { perintah.kirim(input.value); input.focus(); });
  wadah.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') { perintah.tutup(); input.focus(); }
  });

  // Disentuh: menyahut sebentar, lalu kembali ke sapaan semula.
  let salam = 'Halo.';
  let kembali;
  function disapa() {
    sosok.rupa('senang', 1800);
    if (perintah.balasan) return;
    clearTimeout(kembali);
    sapaan.textContent = SAHUTAN[Math.floor(Math.random() * SAHUTAN.length)];
    kembali = setTimeout(() => { sapaan.textContent = salam; }, 3000);
    input.focus();
  }

  // Sepuluh menit tidak disentuh, ia tidur; kursor atau ketikan membangunkannya.
  let kantuk;
  function bangun() {
    clearTimeout(kantuk);
    sosok.dasar('diam');
    kantuk = setTimeout(() => sosok.dasar('tidur'), 600000);
  }
  for (const e of ['pointermove', 'keydown', 'focusin']) wadah.addEventListener(e, bangun, { passive: true });
  bangun();

  function buka(jendela) {
    if (bridge()?.open_view) panggil('open_view', jendela);
    else location.search = `?view=${jendela}`;
  }
  function bukaSetelan() { buka('settings'); }

  let timerJam;
  let hari = new Date().toDateString();
  function detak() {
    clearTimeout(timerJam);
    if (document.hidden) return;
    const kini = new Date();
    jam.textContent = JAM.format(kini);
    jam.dateTime = kini.toISOString();
    if (kini.toDateString() !== hari) { hari = kini.toDateString(); refresh(); return; }
    timerJam = setTimeout(detak, 60000 - (kini.getSeconds() * 1000 + kini.getMilliseconds()) + 50);
  }

  function gambarHal(data) {
    if (data.first_run) {
      const petunjuk = h('p', { text: 'Aku Levian, dan aku belum tahu kebiasaanmu. Ketik saja seperti ngobrol; yang kamu ajarkan kuingat. Coba salah satu:' });
      hal.replaceChildren(h('div', { class: 'awal' }, petunjuk,
        h('div', { class: 'contoh' }, data.examples.map((c) => h('button', { type: 'button', class: 'tombol', text: c, onclick: () => { input.focus(); perintah.kirim(c); } })))));
      api('GET', '/api/settings').then((s) => {
        if (s.hotkey && s.hotkey_ok) petunjuk.textContent = `Aku Levian, dan aku belum tahu kebiasaanmu. Ketik saja seperti ngobrol; yang kamu ajarkan kuingat. Dari app mana pun, tekan ${s.hotkey}. Coba:`;
      }).catch(() => {});
      return;
    }
    if (!data.items.length) {
      hal.replaceChildren(h('p', { class: 'kosong', text: data.empty_text }));
      return;
    }
    hal.replaceChildren(h('ul', { 'aria-label': 'Hal penting' }, data.items.slice(0, 3).map((item) => {
      const mendesak = item.level === 'mendesak';
      return h('li', { class: mendesak ? 'butir mendesak' : 'butir' },
        ikon(mendesak ? 'awas' : 'info'),
        h('p', { title: item.text }, mendesak && h('strong', { text: 'Mendesak: ' }), item.text),
        item.command && h('button', { type: 'button', class: 'tombol', text: item.command.label, onclick: () => { input.focus(); perintah.kirim(item.command.text); } }));
    })));
  }

  let urutan = 0;
  async function refresh() {
    const ini = ++urutan;
    detak();
    if (!hal.childElementCount) hal.replaceChildren(h('div', { class: 'kerangka', 'aria-label': 'Memuat' }, h('i'), h('i'), h('i')));
    try {
      const data = await api('GET', '/api/home');
      if (ini !== urutan) return;
      salam = data.greeting;
      perintah.sapa(data.name);
      sapaan.textContent = salam;
      tanggal.textContent = `${data.date_text} · `;
      sosok.lentera(LENTERA[data.brain.state] ?? 'padam');
      otak.textContent = data.brain.label;
      otak.title = `${data.brain.label}. Buka setelan`;
      privat.hidden = !data.private;
      gambarHal(data);
      chip.replaceChildren(...data.chips.map((c) => h('button', { type: 'button', class: 'chip', text: c.label, title: c.text, onclick: () => { input.focus(); perintah.kirim(c.text); } })));
    } catch (err) {
      if (ini !== urutan) return;
      sosok.lentera('padam');
      sosok.rupa('maaf');
      hal.replaceChildren(galatKotak(err, () => { hal.replaceChildren(); refresh(); }));
    }
  }

  return {
    refresh,
    focus() { input.focus(); input.select(); },
    jeda() { clearTimeout(timerJam); },
  };
}
