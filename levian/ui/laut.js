// Laut dalam di belakang Levian. Satu-satunya sumber cahaya adalah lenteranya: butiran di dekatnya hangat, yang jauh dingin.
// Diam digambar 24 kali per detik; hanya bekerja lebih cepat selama Levian berpikir.
const BANYAK = 150;
const acak = (a, b) => a + Math.random() * (b - a);

function butir(warna) {
  const c = document.createElement('canvas');
  c.width = c.height = 32;
  const g = c.getContext('2d');
  const r = g.createRadialGradient(16, 16, 0, 16, 16, 16);
  r.addColorStop(0, `rgba(${warna}, 1)`);
  r.addColorStop(0.35, `rgba(${warna}, .55)`);
  r.addColorStop(1, `rgba(${warna}, 0)`);
  g.fillStyle = r;
  g.fillRect(0, 0, 32, 32);
  return c;
}

/** `lentera()` memberi letak cahaya di layar. */
export function laut(kanvas, lentera) {
  const g = kanvas.getContext('2d');
  const dingin = butir('138, 186, 210');
  const hangat = butir('255, 178, 110');
  const tenang = matchMedia('(prefers-reduced-motion: reduce)');
  let lebar = 0;
  let tinggi = 0;
  let salju = [];
  let arus = 0; // 0 diam, 1 berpusar mengelilingi lentera
  let tuju = 0;
  let dorong = 0;
  let terang = 0;
  let terangTuju = 0;
  let x = innerWidth / 2;
  let y = innerHeight / 3;
  let lalu = 0;
  let jalan = 0;

  function ukur() {
    lebar = kanvas.width = innerWidth;
    tinggi = kanvas.height = innerHeight;
    salju = Array.from({ length: BANYAK }, () => ({ x: acak(0, lebar), y: acak(0, tinggi), r: acak(1.2, 4.6), laju: acak(4, 15), fase: acak(0, 7), redup: acak(0.12, 0.5) }));
    gambar(0);
  }

  function gambar(dt) {
    const l = lentera();
    if (l) { x += (l.x - x) * Math.min(1, dt * 5 || 1); y += (l.y - y) * Math.min(1, dt * 5 || 1); }
    arus += (tuju - arus) * Math.min(1, dt * 2.2);
    terang += (terangTuju - terang) * Math.min(1, dt * 1.6 || 1);
    dorong *= Math.max(0, 1 - dt * 2.4);
    const jangkau = Math.min(lebar, tinggi) * 0.46;
    g.clearRect(0, 0, lebar, tinggi);
    const cahaya = g.createRadialGradient(x, y, 0, x, y, jangkau * (1 + dorong * 0.5));
    cahaya.addColorStop(0, `rgba(255, 164, 92, ${0.3 * terang})`);
    cahaya.addColorStop(0.3, `rgba(190, 122, 84, ${0.12 * terang})`);
    cahaya.addColorStop(1, 'rgba(20, 60, 84, 0)');
    g.fillStyle = cahaya;
    g.fillRect(0, 0, lebar, tinggi);
    for (const s of salju) {
      const dx = s.x - x;
      const dy = s.y - y;
      const jauh = Math.hypot(dx, dy) || 1;
      const dekat = Math.max(0, 1 - jauh / jangkau);
      s.fase += dt * 0.5;
      const putar = arus * dekat * 150;
      s.x += dt * (Math.sin(s.fase) * 5 + (-dy / jauh) * putar + (dx / jauh) * dorong * dekat * 420);
      s.y += dt * (s.laju * (1 - arus * dekat) + (dx / jauh) * putar + (dy / jauh) * dorong * dekat * 420);
      if (s.y > tinggi + 10) { s.y = -10; s.x = acak(0, lebar); }
      if (s.y < -20) s.y = tinggi;
      if (s.x > lebar + 10) s.x = -10;
      if (s.x < -10) s.x = lebar + 10;
      const d = s.r * (2 + dekat * 1.6);
      g.globalAlpha = s.redup * (1 - dekat * terang * 0.7);
      g.drawImage(dingin, s.x - d, s.y - d, d * 2, d * 2);
      if (dekat > 0 && terang > 0.02) {
        g.globalAlpha = Math.min(1, dekat * terang * 1.15);
        g.drawImage(hangat, s.x - d, s.y - d, d * 2, d * 2);
      }
    }
    g.globalAlpha = 1;
  }

  function putar(kini) {
    jalan = requestAnimationFrame(putar);
    const sela = tuju || arus > 0.05 || dorong > 0.05 || Math.abs(terang - terangTuju) > 0.02 ? 16 : 41;
    if (kini - lalu < sela) return;
    gambar(Math.min(0.1, (kini - lalu) / 1000));
    lalu = kini;
  }

  function atur() {
    cancelAnimationFrame(jalan);
    if (tenang.matches) { terang = terangTuju; gambar(0); } else if (!document.hidden) { lalu = performance.now(); jalan = requestAnimationFrame(putar); }
  }
  addEventListener('resize', ukur);
  document.addEventListener('visibilitychange', atur);
  tenang.addEventListener('change', atur);
  ukur();
  atur();

  return {
    pikir(ya) { tuju = ya ? 1 : 0; },
    denyut() { dorong = 1; },
    terang(nilai) { terangTuju = nilai; if (tenang.matches) atur(); },
  };
}
