import { api, h, ikon, panggil, galatKotak } from './core.js';
import { maskot } from './maskot.js';

const OTAK = [
  ['privat', 'Privat', 'Semua dikerjakan di laptop. Tidak ada yang keluar.'],
  ['otomatis', 'Otomatis', 'Dicoba di laptop dulu; kalau tidak paham, kalimat yang sudah disamarkan dikirim ke AI luar.'],
  ['luar', 'AI luar', 'Kalimat yang tidak langsung dikenali dikirim ke AI luar setelah disamarkan. Untuk laptop yang tidak kuat menjalankan model.'],
];
const LUAR = {
  haiku: ['Haiku', 'Berbayar. Anthropic tidak memakai kirimanmu untuk melatih model.', 'claude_console'],
  gemini: ['Gemini', 'Ada paket gratis, tetapi Google boleh membaca dan memakai kirimanmu di paket itu untuk mengembangkan produknya.', 'google_ai_studio'],
};
const usd = (n) => `US$${Number(n ?? 0).toLocaleString('id-ID', { minimumFractionDigits: 2, maximumFractionDigits: 4 })}`;
const ukuran = (mb) => (mb >= 1024 ? `${(mb / 1024).toLocaleString('id-ID', { maximumFractionDigits: 1 })} GB` : `${Math.round(mb)} MB`);
const jamKirim = (at) => {
  const d = new Date(at);
  return Number.isNaN(d.getTime()) ? String(at) : d.toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit' });
};

export function settings(akar) {
  let data;
  let timerUnduh;

  const kabar = h('p', { class: 'kabar', role: 'status' });
  const galat = h('div', {});

  // Semua aksi setelan lewat sini: cegah klik ganda, laporkan hasil, muat ulang keadaan asli.
  async function jalankan(pemicu, tugas, pesanBeres) {
    if (pemicu) pemicu.disabled = true;
    kabar.textContent = '';
    galat.replaceChildren();
    try {
      await tugas();
      if (pesanBeres) kabar.textContent = pesanBeres;
    } catch (err) {
      galat.replaceChildren(galatKotak(err));
      galat.scrollIntoView({ block: 'center' });  // tombolnya bisa jauh di bawah, dan kegagalan yang tidak terlihat dikira berhasil
    } finally {
      if (pemicu) pemicu.disabled = false;
      await muat();
    }
  }
  const simpan = (pemicu, ubah) => jalankan(pemicu, () => api('PUT', '/api/settings', ubah), 'Tersimpan.');

  // Hapus dua langkah di tempat, tanpa dialog.
  function tombolHapus(label, tanya, ya, aksi) {
    const wadah = h('span', { class: 'hapus' });
    const awal = () => wadah.replaceChildren(h('button', { type: 'button', class: 'tombol', text: label, onclick: () => {
      const batal = h('button', { type: 'button', class: 'tombol', text: 'Batal', onclick: () => { awal(); wadah.querySelector('button').focus(); } });
      wadah.replaceChildren(h('span', { text: tanya }), h('button', { type: 'button', class: 'tombol bahaya', text: ya, onclick: async (e) => { await aksi(e.currentTarget); awal(); } }), batal);
      batal.focus();
    } }));
    awal();
    return wadah;
  }

  const radio = OTAK.map(([nilai, judul, akibat]) => {
    const r = h('input', { type: 'radio', name: 'otak', value: nilai, onchange: () => simpan(null, { brain_mode: nilai }) });
    return [r, h('label', { class: 'pilihan' }, r, h('span', {}, h('strong', { text: judul }), h('small', { text: akibat })))];
  });

  const butuhKunci = h('p', { class: 'redup', text: 'Otomatis dan AI luar bisa dipilih setelah kuncinya diisi di bawah.' });

  const model = h('div', { class: 'blok' });
  let kunciModel = '';
  function gambarModel(m) {
    const kunci = `${m.state}|${m.id}|${m.error}|${m.spare}`;
    if (kunci === kunciModel) {
      if (m.state === 'mengunduh') {
        model.querySelector('progress').value = m.percent ?? 0;
        model.querySelector('.persen').textContent = `${Math.round(m.percent ?? 0)}%`;
      }
      return;
    }
    kunciModel = kunci;
    const nama = h('p', {}, h('strong', { text: m.label }), h('span', { class: 'redup', text: ` · ${ukuran(m.size_mb)}` }));
    let isi;
    if (m.state === 'mengunduh') {
      isi = [
        h('div', { class: 'kemajuan' }, h('progress', { max: '100', value: m.percent ?? 0, 'aria-label': 'Unduhan model' }), h('span', { class: 'persen angka', text: `${Math.round(m.percent ?? 0)}%` })),
        h('button', { type: 'button', class: 'tombol', text: 'Batalkan unduhan', onclick: (e) => jalankan(e.currentTarget, () => api('POST', '/api/model/cancel'), 'Unduhan dibatalkan.') }),
      ];
    } else if (m.state === 'belum_ada') {
      isi = [
        m.error ? h('p', { class: 'hasil-tes buruk', role: 'alert', text: m.error }) : h('p', { class: 'redup', text: m.spare ? `Laptopmu sanggup menjalankan model ini, dan ia jauh lebih paham maksudmu. Sampai terunduh, yang dipakai ${m.spare}.` : 'Belum ada di laptop ini. Tanpa ini Levian tetap jalan, tapi lebih sering bertanya balik.' }),
        h('div', { class: 'aksi' },
          h('button', { type: 'button', class: 'tombol utama', text: `Unduh ${ukuran(m.size_mb)}`, onclick: (e) => jalankan(e.currentTarget, () => api('POST', '/api/model/download')) }),
          h('button', { type: 'button', class: 'tombol polos', onclick: () => panggil('open_link', 'model_license') }, 'Lisensi model', ikon('keluar'))),
      ];
    } else {
      isi = [
        h('p', { class: 'redup', text: m.state === 'memuat' ? 'Terpasang, sedang dinyalakan.' : m.state === 'mati' ? 'Terpasang. Menyala sendiri saat dibutuhkan.' : 'Terpasang dan siap dipakai.' }),
        h('div', { class: 'aksi' },
          tombolHapus('Hapus model', `Hapus ${ukuran(m.size_mb)} dari laptop?`, 'Ya, hapus', (b) => jalankan(b, () => api('DELETE', '/api/model'), 'Model dihapus.')),
          h('button', { type: 'button', class: 'tombol polos', onclick: () => panggil('open_link', 'model_license') }, 'Lisensi model', ikon('keluar'))),
      ];
    }
    model.replaceChildren(nama, ...isi);
  }

  const penyedia = Object.entries(LUAR).map(([nilai, [judul, akibat]]) => {
    const r = h('input', { type: 'radio', name: 'penyedia', value: nilai, onchange: () => { hasilTes.replaceChildren(); simpan(null, { cloud: nilai }); } });
    return [r, h('label', { class: 'pilihan' }, r, h('span', {}, h('strong', { text: judul }), h('small', { text: akibat })))];
  });
  const labelKunci = h('label', { for: 'kunci' });
  const kunci = h('input', { type: 'password', id: 'kunci', name: 'kunci', autocomplete: 'off', spellcheck: 'false' });
  const hasilTes = h('p', { class: 'hasil-tes', role: 'status' });
  const simpanKunci = h('button', { type: 'submit', class: 'tombol', text: 'Simpan' });
  const tes = h('button', { type: 'button', class: 'tombol', text: 'Tes' });
  tes.addEventListener('click', () => {
    hasilTes.replaceChildren('Mengetes…');
    jalankan(tes, async () => {
      const r = await api('POST', '/api/settings/cloud-test').catch((err) => { hasilTes.replaceChildren(); throw err; });
      hasilTes.className = `hasil-tes ${r.ok ? 'ok' : 'buruk'}`;
      hasilTes.replaceChildren(ikon(r.ok ? 'centang' : 'silang'), h('span', { text: r.message }));
    });
  });
  const hapusKunci = tombolHapus('Hapus', 'Hapus kunci dari laptop?', 'Ya, hapus', (b) => jalankan(b, async () => {
    await api('DELETE', `/api/settings/keys/${data.cloud.chosen}`);
    hasilTes.replaceChildren();
  }, 'Kunci dihapus.'));
  const formKunci = h('form', { class: 'baris', onsubmit: (e) => {
    e.preventDefault();
    const nilai = kunci.value.trim();
    if (!nilai) { kunci.focus(); return; }
    jalankan(simpanKunci, async () => {
      await api('PUT', `/api/settings/keys/${data.cloud.chosen}`, { key: nilai });
      kunci.value = '';
      hasilTes.replaceChildren();
    }, 'Kunci tersimpan.');
  } }, kunci, simpanKunci, tes, hapusKunci);

  const batas = h('input', { type: 'number', id: 'batas', name: 'batas', min: '0', step: '0.5', inputmode: 'decimal', class: 'angka',
    onchange: () => { if (batas.value !== '' && Number(batas.value) >= 0) simpan(batas, { limit_usd: Number(batas.value) }); else muat(); } });
  batas.addEventListener('wheel', () => batas.blur(), { passive: true });  // menggulir halaman tidak boleh mengubah batas biaya
  const pakai = h('progress', { max: '1', value: '0', 'aria-label': 'Pemakaian bulan ini' });
  const pakaiTeks = h('p', { class: 'redup angka' });

  const nama = h('input', { type: 'text', id: 'nama', name: 'nama', maxlength: '40', autocomplete: 'off', onchange: () => simpan(null, { name: nama.value.trim() }) });
  const lms = h('input', { type: 'url', id: 'lms', name: 'lms', maxlength: '300', autocomplete: 'off', spellcheck: 'false', placeholder: 'https://…', onchange: () => simpan(null, { lms_url: lms.value.trim() }) });
  const otomatis = h('input', { type: 'checkbox', role: 'switch', onchange: () => simpan(otomatis, { autostart: otomatis.checked }) });
  const belajar = h('input', { type: 'checkbox', role: 'switch', onchange: () => simpan(belajar, { learn: belajar.checked }) });
  const desktop = h('input', { type: 'checkbox', role: 'switch', onchange: () => simpan(desktop, { panel: desktop.checked }) });
  const dinding = h('input', { type: 'checkbox', role: 'switch', onchange: () => simpan(dinding, { wallpaper: dinding.checked }) });
  const dindingKet = h('small', {});
  const sakelar = (el, judul, ket) => h('label', { class: 'pilihan' }, el, h('span', {}, h('strong', { text: judul }), h('small', { text: ket })));
  const pintasan = h('div', {});
  const simpanan = h('p', { class: 'redup' });

  const kiriman = h('div', { class: 'blok' });
  async function muatKiriman() {
    try {
      const { entries } = await api('GET', '/api/outbox');
      if (!entries.length) {
        kiriman.replaceChildren(h('p', { class: 'tenang' }, ikon('gembok'), 'Tidak ada yang keluar dari laptop hari ini.'));
        return;
      }
      kiriman.replaceChildren(
        h('ul', { class: 'kiriman' }, entries.map((x) => h('li', {},
          h('div', { class: 'kiriman-kepala' }, h('time', { class: 'angka', text: jamKirim(x.at) }), h('strong', { text: x.purpose }), h('span', { class: 'redup angka', text: usd(x.usd) })),
          h('pre', { tabindex: '0', text: x.body })))),
        h('p', { class: 'redup', text: 'Menghapus catatan ini tidak menarik kembali yang sudah terkirim.' }),
        tombolHapus('Hapus catatan kiriman', `Hapus ${entries.length} catatan?`, 'Ya, hapus', async (b) => { await jalankan(b, () => api('DELETE', '/api/outbox'), 'Catatan dihapus.'); await muatKiriman(); }));
    } catch (err) {
      kiriman.replaceChildren(galatKotak(err, muatKiriman));
    }
  }

  const rutinitas = h('div', { class: 'blok' });
  async function muatRutinitas() {
    try {
      const { routines } = await api('GET', '/api/routines');
      rutinitas.replaceChildren(
        h('p', { class: 'redup', text: 'Ajari sambil ngobrol: "kalau aku mau kerja, buka Word sama Spotify". Selalu ditanya dulu sebelum diingat. Untuk melihat semuanya, tanya "apa yang kamu tahu tentang aku?".' }),
        routines.length ? h('ul', { class: 'kiriman' }, routines.map((r) => h('li', {},
          h('div', { class: 'kiriman-kepala' }, h('strong', { text: r.label }), h('span', { class: 'redup', text: r.opens })),
          tombolHapus('Lupakan', `Lupakan "${r.label}"?`, 'Ya, lupakan', async (b) => { await jalankan(b, () => api('DELETE', `/api/routines/${r.id}`), 'Dilupakan.'); await muatRutinitas(); })))) : '');
    } catch (err) {
      rutinitas.replaceChildren(galatKotak(err, muatRutinitas));
    }
  }

  const bagian = (id, judul, ...isi) => h('section', { id, 'aria-labelledby': `${id}-judul` }, h('h2', { id: `${id}-judul`, text: judul }), ...isi);
  const tautan = [['otak', 'Otak'], ['model', 'Model di laptop'], ['luar', 'AI luar'], ['umum', 'Umum'], ['rutinitas', 'Rutinitas'], ['kiriman', 'Yang dikirim']];

  const isi = h('div', { class: 'setelan-isi' },
    bagian('otak', 'Otak', h('fieldset', {}, h('legend', { class: 'sr', text: 'Pilih otak' }), radio.map(([, l]) => l)), butuhKunci),
    bagian('model', 'Model di laptop', model),
    bagian('luar', 'AI luar',
      h('p', { class: 'redup', text: 'Tidak wajib. Sebelum membuka atau mencatat sesuatu dari jawaban AI luar, Levian bertanya dulu.' }),
      h('fieldset', {}, h('legend', { class: 'sr', text: 'Pilih penyedia' }), penyedia.map(([, l]) => l)),
      labelKunci,
      formKunci,
      hasilTes,
      h('p', { class: 'redup' }, 'Disimpan di Windows Credential Manager. ',
        h('button', { type: 'button', class: 'tombol polos sebaris', onclick: () => panggil('open_link', LUAR[data.cloud.chosen][2]) }, 'Ambil kunci', ikon('keluar'))),
      h('label', { for: 'batas', text: 'Batas biaya per bulan (US$)' }),
      h('div', { class: 'baris' }, batas),
      pakai, pakaiTeks),
    bagian('umum', 'Umum',
      h('label', { for: 'nama', text: 'Nama panggilan' }),
      h('div', { class: 'baris' }, nama),
      h('label', { for: 'lms', text: 'Alamat LMS' }),
      h('div', { class: 'baris' }, lms),
      h('p', { class: 'redup', text: 'Kosongkan bila tidak punya. Dibuka di browser saat kamu memintanya. Levian tidak membaca isinya.' }),
      sakelar(otomatis, 'Nyala otomatis', 'Levian ikut jalan saat kamu masuk Windows.'),
      sakelar(belajar, 'Belajar dari kebiasaan', 'Mencatat app apa yang kamu buka dan jamnya, hanya di laptop ini, untuk menawarkan yang sering kamu buka bareng. Dimatikan berarti catatannya dihapus.'),
      sakelar(desktop, 'Panel di desktop', 'Panel kecil menempel di atas wallpaper.'),
      h('label', { class: 'pilihan' }, dinding, h('span', {}, h('strong', { text: 'Tinggal di wallpaper' }), dindingKet)),
      pintasan, simpanan,
      h('div', { class: 'aksi' }, tombolHapus('Matikan Levian', 'Pengingat tidak akan muncul sampai Levian dibuka lagi.', 'Ya, matikan', () => panggil('quit')))),
    bagian('rutinitas', 'Rutinitas', rutinitas),
    bagian('kiriman', 'Yang dikirim hari ini', kiriman));

  const sosok = maskot();
  akar.replaceChildren(h('div', { class: 'setelan' },
    h('header', { class: 'setelan-kepala' }, sosok.el, h('h1', { text: 'Setelan Levian' }), kabar),
    h('nav', { 'aria-label': 'Bagian setelan' }, tautan.map(([id, t]) => h('a', { href: `#${id}`, text: t }))),
    h('main', {}, galat, isi)));
  isi.hidden = true;
  const kerangka = h('div', { class: 'kerangka', 'aria-label': 'Memuat' }, h('i'), h('i'), h('i'));
  isi.before(kerangka);

  // Nilai yang sedang diketik tidak ditimpa oleh pemuatan ulang.
  const isiNilai = (el, v) => { if (document.activeElement !== el) el.value = v; };

  async function muat() {
    clearTimeout(timerUnduh);
    try {
      data = await api('GET', '/api/settings');
    } catch (err) {
      kerangka.hidden = true;
      galat.replaceChildren(galatKotak(err, () => { galat.replaceChildren(); refresh(); }));
      return;
    }
    kerangka.hidden = true;
    isi.hidden = false;
    for (const [r] of radio) {
      r.checked = r.value === data.brain_mode;
      r.disabled = r.value !== 'privat' && !data.cloud.has_key && !r.checked;  // keluar dari Privat butuh langkah sadar: memasang kunci
    }
    butuhKunci.hidden = data.cloud.has_key;
    for (const [r] of penyedia) r.checked = r.value === data.cloud.chosen;
    labelKunci.textContent = `Kunci API ${LUAR[data.cloud.chosen][0]}`;
    gambarModel(data.model);
    const { has_key: ada, month_usd: bulan, limit_usd: maks } = data.cloud;
    kunci.placeholder = ada ? 'Tersimpan. Isi untuk ganti.' : 'Tempel kunci di sini…';
    tes.hidden = hapusKunci.hidden = !ada;
    isiNilai(batas, maks);
    pakai.value = maks > 0 ? Math.min(1, bulan / maks) : 0;
    pakaiTeks.textContent = `Terpakai bulan ini ${usd(bulan)} dari ${usd(maks)}.${data.cloud.chosen === 'gemini' ? ' Dihitung dengan harga berbayar; di paket gratis kamu tidak ditagih.' : ''}${maks > 0 && bulan >= maks ? ' Batas tercapai, AI luar berhenti dulu.' : ''}`;
    isiNilai(nama, data.name);
    isiNilai(lms, data.lms_url);
    otomatis.checked = data.autostart;
    belajar.checked = data.learn;
    desktop.checked = data.panel;
    dinding.checked = data.wallpaper.on;
    dinding.disabled = !data.wallpaper.found && !data.wallpaper.on;
    dindingKet.textContent = !data.wallpaper.found ? 'Butuh app Lively Wallpaper. Pasang dan buka sekali, lalu kembali ke sini.'
      : !data.wallpaper.typing ? 'Di Lively, buka Settings, Wallpaper, lalu pilih Keyboard + Mouse supaya ketikanmu sampai.' : 'Levian tinggal di desktop lewat Lively. Klik lalu ketik. Ikon desktop disembunyikan selama ini menyala.';
    pintasan.replaceChildren(
      h('p', {}, 'Pintasan bar cepat: ', h('kbd', { text: data.hotkey })),
      data.hotkey_ok ? '' : h('p', { class: 'hasil-tes buruk' }, ikon('awas'), h('span', { text: 'Pintasan ini tidak bisa dipasang, mungkin dipakai app lain. Tutup app itu lalu buka ulang Levian.' })));
    simpanan.textContent = `Riwayat perintah dihapus otomatis setelah ${data.retention_days} hari.`;
    // Hanya memantau selama unduhan berjalan dan jendela terlihat.
    if (data.model.state === 'mengunduh' && !document.hidden) timerUnduh = setTimeout(muat, 1000);
  }

  function refresh() {
    muatRutinitas();
    muatKiriman();
    return muat();
  }

  return {
    refresh,
    focus() { radio.find(([r]) => r.checked)?.[0].focus(); },
    jeda() { clearTimeout(timerUnduh); },
  };
}
