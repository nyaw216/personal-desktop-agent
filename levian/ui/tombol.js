// Lively meneruskan tombol sebagai pesan jendela, tanpa status Shift, Ctrl, dan Caps Lock. Papan ini mengingatnya sendiri dan
// hanya turun tangan bila browsernya memang tidak tahu; di jendela biasa semua tombol dibiarkan lewat.
const GESER = { '`': '~', 1: '!', 2: '@', 3: '#', 4: '$', 5: '%', 6: '^', 7: '&', 8: '*', 9: '(', 0: ')', '-': '_', '=': '+', '[': '{', ']': '}', '\\': '|', ';': ':', "'": '"', ',': '<', '.': '>', '/': '?' };
const CTRL = { v: 'tempel', c: 'salin', x: 'potong', a: 'semua' };

const BASI = 1500;
const ASLI = /^(?:Key|Digit|Numpad|Shift|Minus|Equal|Bracket|Backslash|Semicolon|Quote|Backquote|Comma|Period|Slash|Space|Intl|CapsLock|Backspace|Tab|Escape|Enter)/;
const SAMAR = 'NumpadEnter'; // bisa Enter kanan sungguhan, bisa titipan
const BAGI = 111; // nomor tombol "/" di kanan. "/" biasa titipan Lively juga berkode NumpadDivide
const SERENTAK = 25; // milidetik. Tombol yang ditahan berulang paling cepat tiap 31
const TERTINGGAL = 250; // kembaran yang kodenya lain boleh datang selambat ini

export function papanTombol() {
  let geser = false;
  let ctrl = false;
  let alt = false;
  let kapital = null; // belum diketahui sampai tombol pertama
  let terakhir = 0;
  let adaAsli = false;
  const diterima = new Map(); // tombol -> {waktu, kode} yang terakhir dipakai
  const lupa = () => { geser = ctrl = alt = false; };
  /** Alt+Tab: lepasnya Alt dikirim ke app lain. Tombol yang sungguh masih ditahan terus berulang, jadi jeda panjang berarti sudah lepas. */
  const segar = (e) => { if (e.timeStamp - terakhir > BASI) lupa(); terakhir = e.timeStamp; };

  return {
    /** Setelah wallpaper diklik, Windows mengirim tombolnya langsung dan Lively menitipkannya sekali lagi, entah mana yang duluan. Titipan dikenali dari kode yang tidak cocok. */
    kembar(e) {
      const nama = e.keyCode; // bukan e.key: "/" dan "?" tombol yang sama
      const lalu = diterima.get(nama);
      const asli = ASLI.test(e.code) && e.code !== SAMAR && (e.code !== 'NumpadDivide' || nama === BAGI);
      const bernama = e.key.length > 1 && !!e.code && !asli; // panah, Delete, dan sejenisnya: kodenya sama di kedua jalur
      if (asli) adaAsli = true;
      if (adaAsli && !asli && !bernama && e.code !== SAMAR) return true;
      if (lalu && e.timeStamp - lalu.waktu < (lalu.kode === e.code ? SERENTAK : TERTINGGAL)) {
        if (asli) diterima.set(nama, { waktu: e.timeStamp, kode: e.code }); // sesudah ini yang aslilah yang dihitung
        return true;
      }
      diterima.set(nama, { waktu: e.timeStamp, kode: e.code });
      return false;
    },
    /** Fokusnya hilang: mungkin sesudah ini hanya titipan yang datang. */
    pergi() { adaAsli = false; diterima.clear(); lupa(); },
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
