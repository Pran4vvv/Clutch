(function () {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;

  // intro overlay: remove from layout once it has wiped away
  const intro = document.getElementById('intro');
  if (intro) intro.addEventListener('animationend', e => {
    if (e.animationName === 'wipe') intro.remove();
  });

  // reveal rows, bracket and meters when they scroll into view
  const targets = document.querySelectorAll('.reveal, .bracket, .meter, .draw');
  if (reduce || !('IntersectionObserver' in window)) {
    targets.forEach(el => el.classList.add('in'));
  } else {
    const delay = document.documentElement.classList.contains('intro-on') ? 1900 : 0;
    const io = new IntersectionObserver(entries => {
      entries.forEach(en => {
        if (!en.isIntersecting) return;
        setTimeout(() => en.target.classList.add('in'), delay);
        io.unobserve(en.target);
      });
    }, { threshold: 0.15 });
    targets.forEach(el => io.observe(el));
  }

  // count-up numbers on the leaderboard
  document.querySelectorAll('[data-count]').forEach(el => {
    const end = parseInt(el.dataset.count, 10) || 0;
    if (reduce || end === 0) return;
    el.textContent = '0';
    const start = performance.now() + (document.documentElement.classList.contains('intro-on') ? 2000 : 300);
    const dur = 900;
    (function tick(now) {
      const p = Math.min(Math.max((now - start) / dur, 0), 1);
      el.textContent = Math.round(end * (1 - Math.pow(1 - p, 3)));
      if (p < 1) requestAnimationFrame(tick);
    })(performance.now());
  });

  // confirm before destructive actions
  document.querySelectorAll('form[data-confirm]').forEach(f =>
    f.addEventListener('submit', e => { if (!confirm(f.dataset.confirm)) e.preventDefault(); }));
})();

/* ===== motion layer v2 ===== */
(function () {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;

  // stagger index for each page section
  document.querySelectorAll('.wrap > *').forEach((el, i) => el.style.setProperty('--k', i));

  // page titles rise word by word
  if (!reduce) document.querySelectorAll('h1.display:not(.hero-title)').forEach(h => {
    if (h.children.length) return;
    const words = h.textContent.trim().split(/\s+/);
    h.setAttribute('aria-label', words.join(' '));
    h.textContent = '';
    words.forEach((w, i) => {
      const mask = document.createElement('span');
      mask.className = 'w';
      mask.setAttribute('aria-hidden', 'true');
      const inner = document.createElement('span');
      inner.textContent = w;
      inner.style.setProperty('--wi', i);
      mask.append(inner);
      h.append(mask);
      if (i < words.length - 1) h.append(' ');
    });
  });

  // header that hides on the way down and returns on the way up
  const bar = document.querySelector('.bar');
  let lastY = scrollY, queued = false;
  function onScroll() {
    const y = scrollY;
    bar.classList.toggle('stuck', y > 20);
    if (y > lastY + 4 && y > 120) bar.classList.add('hide');
    else if (y < lastY - 4 || y < 120) bar.classList.remove('hide');
    lastY = y; queued = false;
  }
  addEventListener('scroll', () => { if (!queued) { queued = true; requestAnimationFrame(onScroll); } }, { passive: true });
  onScroll();

  // cursor glow on rows
  document.addEventListener('pointermove', e => {
    const r = e.target.closest && e.target.closest('.row, .card');
    if (!r) return;
    const b = r.getBoundingClientRect();
    r.style.setProperty('--mx', (e.clientX - b.left) + 'px');
    r.style.setProperty('--my', (e.clientY - b.top) + 'px');
  });

  // bracket: hover a team to light up its whole path
  const br = document.getElementById('bracket');
  if (br) {
    const mark = (id, on) => {
      if (!id) return;
      br.querySelectorAll('.side[data-team="' + id + '"]').forEach(s => s.classList.toggle('hl', on));
    };
    br.addEventListener('mouseover', e => { const s = e.target.closest('.side'); if (s) mark(s.dataset.team, true); });
    br.addEventListener('mouseout', e => { const s = e.target.closest('.side'); if (s) mark(s.dataset.team, false); });
  }

  // flash messages dismiss themselves
  document.querySelectorAll('.flash').forEach(f =>
    setTimeout(() => { f.classList.add('out'); setTimeout(() => f.remove(), 450); }, 5000));

  // fade-out before navigating, only where View Transitions aren't available
  if (!reduce && !('CSSViewTransitionRule' in window)) {
    document.addEventListener('click', e => {
      const a = e.target.closest('a');
      if (!a || !a.href || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      if ((a.target && a.target !== '_self') || a.hasAttribute('download')) return;
      const u = new URL(a.href, location.href);
      if (u.origin !== location.origin || (u.pathname === location.pathname && u.search === location.search)) return;
      e.preventDefault();
      document.body.classList.add('leaving');
      setTimeout(() => { location.href = u.href; }, 220);
    });
    addEventListener('pageshow', e => { if (e.persisted) document.body.classList.remove('leaving'); });
  }
})();

/* ===== FAQ accordion and filters ===== */
(function () {
  document.querySelectorAll('.faq-q').forEach(btn => btn.addEventListener('click', () => {
    const item = btn.closest('.faq-item');
    btn.setAttribute('aria-expanded', item.classList.toggle('open'));
  }));
  const box = document.querySelector('[data-faq-filter]');
  if (!box) return;
  const input = box.querySelector('input'), chips = box.querySelectorAll('.chipbtn');
  const items = document.querySelectorAll('.faq-item'), none = document.getElementById('faq-none');
  let cat = 'all';
  function apply() {
    const q = input.value.trim().toLowerCase();
    let shown = 0;
    items.forEach(it => {
      const ok = (cat === 'all' || it.dataset.cat === cat) && it.textContent.toLowerCase().includes(q);
      it.classList.toggle('gone', !ok);
      if (ok) shown++;
    });
    none.hidden = shown > 0;
  }
  input.addEventListener('input', apply);
  chips.forEach(c => c.addEventListener('click', () => {
    chips.forEach(x => x.classList.remove('on'));
    c.classList.add('on');
    cat = c.dataset.cat;
    apply();
  }));
})();
