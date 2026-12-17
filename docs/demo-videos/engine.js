// Tiny timeline engine for the demo videos. Everything is driven by render(t).
// data-in / data-out: seconds when an element fades in / out (0.6 s, small rise).
// data-type="dur": types the element's data-full text over dur seconds after data-in.
// data-w="pct": a bar grows to pct% over 1 s after data-in.
// <video data-start="s">: plays from 0 at scene time s (seeked frame by frame when rendering).
(function () {
  const F = 0.6, ease = k => 1 - Math.pow(1 - k, 3), clamp = v => Math.max(0, Math.min(1, v));
  const all = [...document.querySelectorAll('[data-in]')];
  const vids = [...document.querySelectorAll('video[data-start]')];
  const DUR = +document.body.dataset.dur;
  const bar = document.getElementById('progress');
  window.DUR = DUR;
  window.render = async function (t, seek = true) {
    for (const el of all) {
      const a = +el.dataset.in, b = el.dataset.out ? +el.dataset.out : 1e9;
      const k = Math.min(ease(clamp((t - a) / F)), 1 - ease(clamp((t - b) / F)));
      el.style.opacity = k;
      if (!el.hasAttribute('data-still')) el.style.transform = `translateY(${(1 - Math.min(1, ease(clamp((t - a) / F)))) * 18}px)`;
      if (el.dataset.type) { const n = el.dataset.full.length, p = clamp((t - a) / +el.dataset.type); el.textContent = el.dataset.full.slice(0, Math.round(n * p)); }
      if (el.dataset.w) el.querySelector('i').style.width = (+el.dataset.w * ease(clamp((t - a - 0.3) / 1))) + '%';
    }
    if (bar) bar.style.width = (t / DUR * 100) + '%';
    if (seek) {
      const ps = [];
      for (const v of vids) {
        const want = Math.max(0, Math.min(v.duration - 0.05, t - +v.dataset.start));
        if (Math.abs(v.currentTime - want) > 0.001) ps.push(new Promise(r => { v.addEventListener('seeked', r, { once: true }); v.currentTime = want; }));
      }
      await Promise.all(ps);
    }
  };
  if (!/render=1/.test(location.search)) {
    const t0 = performance.now();
    (function f() {
      const t = ((performance.now() - t0) / 1000) % DUR; render(t, false);
      for (const v of vids) { const s = +v.dataset.start; if (t >= s && v.paused) v.play(); if (t < s) { v.pause(); v.currentTime = 0; } }
      requestAnimationFrame(f);
    })();
  }
})();
