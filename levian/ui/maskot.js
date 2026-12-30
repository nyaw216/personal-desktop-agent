// Levian: anak leviathan yang melayang, dengan lentera bara di dahi. Lenteranya menunjukkan keadaan otak.
const GAMBAR = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" class="levian" aria-hidden="true">
<g class="lv-benda"><rect x="4" y="52" width="13" height="13" rx="4"/><rect x="100" y="28" width="11" height="11" rx="3.5"/><rect x="88" y="100" width="12" height="12" rx="4"/></g>
<g class="lv-badan">
<g class="lv-ekor"><path class="lv-kulit-gelap" d="M84 86c12 9 22 3 21-9-.4-4-1-6-1-9 0-3 4-3 5 0 2 6 3 13 0 20-5 12-18 14-29 7z"/><path class="lv-kulit-gelap" d="M106 70c-9-1-14-7-13-14 0-2 3-3 5-2 5 2 8 5 9 9 2-4 5-7 9-8 2-.6 4 1 3 3-1 7-6 12-13 12z"/></g>
<path class="lv-kulit-gelap lv-sirip lv-sirip-ki" d="M30 82c-10-1-17 4-18 10-.3 3 3 4 6 3 6-1 11-4 14-8z"/>
<path class="lv-kulit-gelap lv-telinga-ki" d="M33 52c-6-12-14-17-20-15-3 1-3 4-2 7 3 9 9 16 17 19z"/>
<path class="lv-kulit-gelap lv-telinga-ka" d="M87 52c5-11 11-16 17-15 3 .6 4 3 3 6-2 9-7 16-15 20z"/>
<path class="lv-kulit" d="M60 33c23 0 37 17 37 38 0 22-15 36-37 36S23 93 23 71c0-21 14-38 37-38z"/>
<path class="lv-perut" d="M60 79c15 0 26 5 30 11-6 11-17 17-30 17s-24-6-30-17c4-6 15-11 30-11z"/>
<path class="lv-lipit" d="M42 95c5 2.600 11 4 18 4s13-1.400 18-4"/>
<path class="lv-kulit-gelap lv-sirip lv-sirip-ka" d="M89 82c8 1 13 6 13 12 0 3-3 4-6 2.500-5-2-9-5-11-9z"/>
<g class="lv-lentera"><path class="lv-tangkai" d="M60 35c-2-12 3-21 15-22"/><circle class="lv-pendar" cx="82" cy="14" r="13"/><path class="lv-lidah" d="M83 3c.4 4 6.500 6 6.500 12a7.500 7.500 0 0 1-15 0c0-3 1.500-5 3-6 .2 1.800 1 2.800 2 3-.6-3.300.6-6.600 3.500-9z"/><path class="lv-inti" d="M82 13.500c.3 1.600 2.600 2.300 2.600 4.400a2.600 2.600 0 0 1-5.200 0c0-1.500 1.200-2.600 2.600-4.400z"/></g>
<g class="lv-muka">
<g class="lv-pipi"><ellipse cx="37" cy="77" rx="5" ry="3"/><ellipse cx="83" cy="77" rx="5" ry="3"/></g>
<g class="lv-mata lv-mata-buka"><ellipse cx="45" cy="65" rx="6" ry="8"/><ellipse cx="75" cy="65" rx="6" ry="8"/><circle class="lv-kilau" cx="47.300" cy="61.500" r="2.200"/><circle class="lv-kilau" cx="77.300" cy="61.500" r="2.200"/></g>
<g class="lv-mata lv-mata-garis lv-mata-senang"><path d="M38 67c2-6 12-6 14 0M68 67c2-6 12-6 14 0"/></g>
<g class="lv-mata lv-mata-garis lv-mata-tidur"><path d="M38 65c2 5 12 5 14 0M68 65c2 5 12 5 14 0"/></g>
<g class="lv-alis lv-alis-tanya"><path d="M39 53q6-3 12-1M69 47q6-5 13-1"/></g><g class="lv-alis lv-alis-cemas"><path d="M38 54q5-1 11-5M82 54q-5-1-11-5"/></g>
<path class="lv-mulut lv-mulut-senyum" d="M54 76c2 4.500 10 4.500 12 0"/>
<path class="lv-mulut lv-mulut-lebar" d="M52 75h16c-.5 6.500-4 9-8 9s-7.500-2.500-8-9z"/>
<ellipse class="lv-mulut lv-mulut-o" cx="60" cy="78" rx="3" ry="3.600"/>
<path class="lv-mulut lv-mulut-sedih" d="M54 80c2-4 10-4 12 0"/>
</g></g>
<g class="lv-gelembung"><circle cx="33" cy="31" r="3"/><circle cx="25" cy="21" r="4.500"/><circle cx="35" cy="9" r="6"/></g>
<g class="lv-tanda-tidur"><path d="M14 18h10l-10 11h10M31 5h7l-7 8h7"/></g>
</svg>`;

/** Keadaan otak → lentera. Istirahat tetap berpendar, karena ia bangun sendiri saat dibutuhkan. */
export const LENTERA = { siap: 'siap', memuat: 'hangat', mati: 'hangat', mengunduh: 'hangat', belum_ada: 'padam' };
const DUDUK = new Set(['diam', 'tidur']);
const acak = (a, b) => a + Math.random() * (b - a);

/** rupa: diam, simak, pikir, kerja, senang, tanya, maaf, waspada, tidur */
export function maskot(kelas = '') {
  const svg = document.importNode(new DOMParser().parseFromString(GAMBAR, 'image/svg+xml').documentElement, true);
  if (kelas) svg.classList.add(kelas);
  let dasar = 'diam';
  let kembali;
  let gerak;

  function pasang(rupa) { svg.dataset.rupa = rupa; }

  // Diam tidak dianimasikan terus: hanya kedipan dan lirikan sesekali, supaya laptop tetap bisa istirahat.
  function hidup() {
    clearTimeout(gerak);
    if (document.hidden) return;
    gerak = setTimeout(() => {
      if (DUDUK.has(svg.dataset.rupa) && dasar !== 'tidur') {
        const g = Math.random() < 0.7 ? 'kedip' : Math.random() < 0.5 ? 'lirik' : 'kibas';
        svg.dataset.gerak = g;
        setTimeout(() => { delete svg.dataset.gerak; }, g === 'kedip' ? 180 : 1200);
      }
      hidup();
    }, acak(3500, 8000));
  }
  document.addEventListener('visibilitychange', hidup);

  // Matanya mengikuti kursor selama kursor ada di jendela ini.
  document.addEventListener('pointermove', (e) => {
    const k = svg.getBoundingClientRect();
    const x = e.clientX - k.left - k.width / 2;
    const y = e.clientY - k.top - k.height * 0.55;
    const jauh = Math.hypot(x, y) || 1;
    const tarik = Math.min(1, jauh / 60);
    svg.style.setProperty('--lx', `${(x / jauh) * 4 * tarik}px`);
    svg.style.setProperty('--ly', `${(y / jauh) * 4 * tarik}px`);
  }, { passive: true });
  document.documentElement.addEventListener('pointerleave', () => { svg.style.removeProperty('--lx'); svg.style.removeProperty('--ly'); });
  pasang(dasar);
  hidup();

  return {
    el: svg,
    get kini() { return svg.dataset.rupa; },
    /** Rupa sementara kembali ke keadaan dasarnya setelah `ms`; tanpa `ms` bertahan sampai diganti. */
    rupa(nama, ms) {
      clearTimeout(kembali);
      pasang(nama);
      if (ms) kembali = setTimeout(() => pasang(dasar), ms);
    },
    dasar(nama) {
      const sedangDiam = svg.dataset.rupa === dasar;
      dasar = nama;
      if (sedangDiam) pasang(dasar);
    },
    lentera(keadaan) { svg.dataset.lentera = keadaan; },
  };
}
