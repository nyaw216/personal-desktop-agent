import { api, h, ikon, setBara, panggil, bridge, galatKotak } from './core.js';
import { buatPerintah, komposer } from './reply.js';

const CONTOH = ['ada tugas mepet?', 'kok laptopku ngelag?', 'kamu bisa apa aja?'];
const JAM = new Intl.DateTimeFormat('id-ID', { hour: '2-digit', minute: '2-digit' });

export function panel(akar) {
  const bara = ikon('nyala', 'bara');
  setBara(bara, 'memuat');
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
    h('header', { class: 'kepala' },
      bara,
      h('div', { class: 'kepala-teks' }, sapaan, h('p', { class: 'redup' }, tanggal, jam)),
      h('button', { type: 'button', class: 'tombol-ikon', 'aria-label': 'Setelan', title: 'Setelan', onclick: bukaSetelan }, ikon('atur'))),
    h('div', { class: 'status-baris' }, otak, privat),
    h('div', { class: 'isi' }, hal, keluaran),
    chip,
    h('div', { class: 'komposer' }, input, tombol));
  akar.replaceChildren(wadah);

  const perintah = buatPerintah({
    input, keluaran, wadah,
    onUbah(b, ada) {
      wadah.toggleAttribute('data-ada-balasan', ada);
      const luas = !!b && (['konfirmasi', 'pilih'].includes(b.status) || b.details?.length > 0 || b.message.length > 90);
      wadah.toggleAttribute('data-balasan-luas', luas);
    },
  });
  tombol.addEventListener('click', () => { perintah.kirim(input.value); input.focus(); });
  wadah.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') { perintah.tutup(); input.focus(); }
  });

  function bukaSetelan() {
    if (bridge()?.open_view) panggil('open_view', 'settings');
    else location.search = '?view=settings';
  }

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
      const petunjuk = h('p', { text: 'Aku Levian. Ketik satu kalimat seperti ngobrol, lalu tekan Enter. Coba salah satu:' });
      hal.replaceChildren(h('div', { class: 'awal' }, petunjuk,
        h('div', { class: 'contoh' }, CONTOH.map((c) => h('button', { type: 'button', class: 'tombol', text: c, onclick: () => { input.focus(); perintah.kirim(c); } })))));
      api('GET', '/api/settings').then((s) => {
        if (s.hotkey && s.hotkey_ok) petunjuk.textContent = `Aku Levian. Ketik satu kalimat, lalu tekan Enter. Dari app mana pun, tekan ${s.hotkey}. Coba:`;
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
      sapaan.textContent = data.greeting;
      sapaan.title = data.greeting;
      tanggal.textContent = `${data.date_text} · `;
      setBara(bara, data.brain.state);
      otak.textContent = data.brain.label;
      otak.title = `${data.brain.label}. Buka setelan`;
      privat.hidden = !data.private;
      gambarHal(data);
      chip.replaceChildren(...data.chips.map((c) => h('button', { type: 'button', class: 'chip', text: c.label, title: c.text, onclick: () => { input.focus(); perintah.kirim(c.text); } })));
    } catch (err) {
      if (ini !== urutan) return;
      setBara(bara, 'mati');
      hal.replaceChildren(galatKotak(err, () => { hal.replaceChildren(); refresh(); }));
    }
  }

  return {
    refresh,
    focus() { input.focus(); input.select(); },
    jeda() { clearTimeout(timerJam); },
  };
}
