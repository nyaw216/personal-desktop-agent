import { api, h, ikon, panggil } from './core.js';
import { maskot, LENTERA } from './maskot.js';
import { buatPerintah, komposer } from './reply.js';

const JEDA_TUTUP = 1600;
const JEDA_BACA = 6000;

export function bar(akar) {
  const sosok = maskot();
  const privat = h('span', { class: 'lencana', hidden: true, title: 'Mode Privat: tidak ada yang keluar dari laptop' }, ikon('gembok'), 'Privat');
  const { input, tombol } = komposer();
  const keluaran = h('div', { class: 'keluaran', 'aria-live': 'polite' });
  const wadah = h('main', { class: 'bar' },
    h('div', { class: 'komposer' }, sosok.el, input, privat, h('kbd', { class: 'petunjuk', text: 'Esc' }), tombol,
      h('button', { type: 'button', class: 'tombol-ikon', 'aria-label': 'Buka obrolan', title: 'Buka obrolan', onclick: () => { panggil('open_view', 'chat'); sembunyi(); } }, ikon('obrolan'))),
    keluaran);
  akar.replaceChildren(wadah);

  let timerTutup;
  const perintah = buatPerintah({ input, keluaran, wadah, sosok, onUbah: aturTutup });

  function sembunyi() {
    clearTimeout(timerTutup);
    panggil('hide');
  }

  // Menutup sendiri hanya untuk keberhasilan singkat yang tidak sedang dibaca.
  function aturTutup() {
    clearTimeout(timerTutup);
    const b = perintah?.balasan;
    // App yang baru dibuka mengambil fokus. Bar tidak boleh diam di layar seolah masih menerima ketikan.
    const lepas = !document.hasFocus();
    if (document.hidden || b?.status !== 'selesai' || b.options?.length || (b.details?.length && !lepas) || input.value) return;
    if (keluaran.matches(':hover') || keluaran.contains(document.activeElement)) return;
    timerTutup = setTimeout(() => { sembunyi(); perintah.bersih(); }, b.details?.length ? JEDA_BACA : JEDA_TUTUP);
  }
  keluaran.addEventListener('pointerenter', () => clearTimeout(timerTutup));
  keluaran.addEventListener('pointerleave', aturTutup);
  keluaran.addEventListener('focusin', () => clearTimeout(timerTutup));
  keluaran.addEventListener('focusout', () => setTimeout(aturTutup));
  input.addEventListener('input', () => clearTimeout(timerTutup));

  const ajakan = input.placeholder;
  window.addEventListener('blur', () => { input.dataset.lepas = ''; input.placeholder = 'Alt+Spasi untuk mengetik lagi'; wadah.classList.add('lepas'); aturTutup(); });
  window.addEventListener('focus', () => { delete input.dataset.lepas; input.placeholder = input.dataset.ajakan ?? ajakan; wadah.classList.remove('lepas'); aturTutup(); });

  tombol.addEventListener('click', () => { perintah.kirim(input.value); input.focus(); });
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return;
    e.preventDefault();
    sembunyi();
    perintah.tutup();
  });

  let tinggiTerakhir = 0;
  new ResizeObserver(() => {
    const tinggi = Math.ceil(wadah.getBoundingClientRect().height);
    if (tinggi === tinggiTerakhir || !window.pywebview?.api?.resize) return;
    tinggiTerakhir = tinggi;
    panggil('resize', tinggi);
  }).observe(wadah);

  async function refresh() {
    try {
      const data = await api('GET', '/api/home');
      sosok.lentera(LENTERA[data.brain.state] ?? 'padam');
      privat.hidden = !data.private;
      perintah.sapa(data.name);
    } catch {
      sosok.lentera('padam');
    }
  }

  return {
    refresh,
    focus() {
      clearTimeout(timerTutup);
      // Jawaban lama yang sudah beres dibuang; yang masih menunggu keputusan atau gagal tetap terlihat.
      if (['selesai', 'ditolak', 'ngobrol'].includes(perintah.balasan?.status)) { input.value = ''; perintah.bersih(); }
      input.focus();
      input.select();
    },
    jeda() { clearTimeout(timerTutup); },
  };
}
