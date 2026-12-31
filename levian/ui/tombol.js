// Lively meneruskan tombol sebagai pesan jendela, tanpa status Shift, Ctrl, dan Caps Lock. Papan ini mengingatnya sendiri dan
// hanya turun tangan bila browsernya memang tidak tahu; di jendela biasa semua tombol dibiarkan lewat.
const GESER = { '`': '~', 1: '!', 2: '@', 3: '#', 4: '$', 5: '%', 6: '^', 7: '&', 8: '*', 9: '(', 0: ')', '-': '_', '=': '+', '[': '{', ']': '}', '\\': '|', ';': ':', "'": '"', ',': '<', '.': '>', '/': '?' };
const CTRL = { v: 'tempel', c: 'salin', x: 'potong', a: 'semua' };

const BASI = 1500;

export function papanTombol() {
  let geser = false;
  let ctrl = false;
  let alt = false;
  let kapital = null; // belum diketahui sampai tombol pertama
  let terakhir = 0;
  const lupa = () => { geser = ctrl = alt = false; };
  /** Alt+Tab: lepasnya Alt dikirim ke app lain. Tombol yang sungguh masih ditahan terus berulang, jadi jeda panjang berarti sudah lepas. */
  const segar = (e) => { if (e.timeStamp - terakhir > BASI) lupa(); terakhir = e.timeStamp; };

  return {
    /** Yang harus dilakukan halaman: {teks}, {aksi}, atau null bila tombolnya dibiarkan bekerja seperti biasa. */
    turun(e) {
      segar(e);
      kapital ??= e.getModifierState('CapsLock');
      if (e.key === 'Shift') { geser = true; return null; }
      if (e.key === 'Control') { ctrl = true; return null; }
      if (e.key === 'Alt') { alt = true; return null; }
      if (e.key === 'CapsLock') { kapital = !kapital; return null; }
      if (e.key.length !== 1) return null;
      if (alt && !e.altKey) return { aksi: 'diam' };
      if (ctrl || e.ctrlKey) return CTRL[e.key.toLowerCase()] ? { aksi: CTRL[e.key.toLowerCase()] } : ctrl && !e.ctrlKey ? { aksi: 'diam' } : null;
      if (e.shiftKey) return null; // browsernya tahu, jadi hurufnya sudah benar
      const kecil = e.key.toLowerCase();
      const huruf = kecil !== kecil.toUpperCase();
      const teks = huruf ? (geser !== kapital ? kecil.toUpperCase() : kecil) : geser ? GESER[e.key] ?? e.key : e.key;
      return teks === e.key ? null : { teks };
    },
    naik(e) {
      segar(e);
      if (e.key === 'Shift') geser = false;
      if (e.key === 'Control') ctrl = false;
      if (e.key === 'Alt') alt = false;
    },
    /** Tombol yang ditahan saat pindah ke app lain tidak pernah dikabarkan lepasnya. */
    lupa,
  };
}
