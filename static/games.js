(function () {
  const sec = document.getElementById('games');
  if (!sec) return;
  const pin = sec.querySelector('.games-pin');
  const view = sec.querySelector('.games-view');
  const track = document.getElementById('games-track');
  const count = document.getElementById('games-count');
  const cards = Array.from(track.children);
  const VISIBLE = 5;
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const pad2 = n => String(n).padStart(2, '0');
  let pinned = false, over = 0, stickTop = 0, cur = 0, target = 0, raf = 0;

  function render() {
    track.style.transform = 'translate3d(' + (-cur * over) + 'px,0,0)';
    sec.style.setProperty('--p', cur.toFixed(4));
    const first = Math.round(cur * Math.max(cards.length - VISIBLE, 0)) + 1;
    count.textContent = pad2(first) + ' \u2013 ' + pad2(Math.min(first + VISIBLE - 1, cards.length)) + ' / ' + pad2(cards.length);
  }

  function frame() {                   // ease toward the scroll position for a smooth, inertial feel
    cur += (target - cur) * 0.12;
    if (Math.abs(target - cur) < 0.0005) cur = target;
    render();
    raf = cur !== target ? requestAnimationFrame(frame) : 0;
  }

  function progress() {
    const r = sec.getBoundingClientRect();
    return over ? Math.min(Math.max((stickTop - r.top) / over, 0), 1) : 0;
  }

  function onScroll() {
    if (!pinned) return;
    target = progress();
    if (!raf) raf = requestAnimationFrame(frame);
  }

  function layout() {
    pinned = !reduce && innerWidth >= 900;
    sec.classList.toggle('native', !pinned);
    if (!pinned) {
      sec.style.height = '';
      sec.style.width = sec.style.marginLeft = sec.style.marginRight = '';
      pin.style.top = '';
      sec.style.removeProperty('--cw');
      track.style.transform = '';
      sec.style.removeProperty('--p');
      return;
    }
    // span exactly the visible width (100vw would include the scrollbar and let a 6th card peek in)
    const parent = sec.parentElement, pr = parent.getBoundingClientRect();
    sec.style.width = document.documentElement.clientWidth + 'px';
    sec.style.marginLeft = -(pr.left + (parseFloat(getComputedStyle(parent).paddingLeft) || 0)) + 'px';
    sec.style.marginRight = '0';
    pin.style.top = Math.max(76, (innerHeight - pin.offsetHeight) / 2) + 'px';
    const cs = getComputedStyle(track);
    const pad = parseFloat(cs.paddingLeft) || 0, gap = parseFloat(cs.columnGap) || 16;
    sec.style.setProperty('--cw', ((view.clientWidth - 2 * pad - (VISIBLE - 1) * gap) / VISIBLE) + 'px');
    stickTop = parseFloat(getComputedStyle(pin).top) || 0;
    over = Math.max(0, track.scrollWidth - view.clientWidth);
    sec.style.height = (pin.offsetHeight + over) + 'px';
    cur = target = progress();
    render();
  }

  let t;
  addEventListener('resize', () => { clearTimeout(t); t = setTimeout(layout, 120); });
  addEventListener('scroll', onScroll, { passive: true });
  addEventListener('load', layout);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(layout);
  layout();

  // Netflix-style preview: wait a beat, then play the clip if there is one
  cards.forEach(card => {
    const v = card.querySelector('video');
    const yt = card.querySelector('.game-yt');
    let timer;
    function start() {
      clearTimeout(timer);
      timer = setTimeout(() => {
        card.classList.add('hot');
        if (yt && !yt.firstChild) {          // YouTube preview: muted, looping, no controls
          const id = yt.dataset.yt, f = document.createElement('iframe');
          f.src = 'https://www.youtube-nocookie.com/embed/' + id + '?autoplay=1&mute=1&controls=0&loop=1&playlist=' + id +
                  '&playsinline=1&modestbranding=1&rel=0&disablekb=1&iv_load_policy=3';
          f.allow = 'autoplay; encrypted-media';
          f.tabIndex = -1;
          f.setAttribute('aria-hidden', 'true');
          f.addEventListener('load', () => setTimeout(() => card.classList.add('playing'), 700));
          yt.append(f);
        }
        if (!v) return;
        if (!v.getAttribute('src')) v.src = v.dataset.src;
        const p = v.play();
        if (p && p.then) p.then(() => card.classList.add('playing')).catch(() => {});
      }, 260);
    }
    function stop() {
      clearTimeout(timer);
      card.classList.remove('hot', 'playing');
      if (yt) yt.textContent = '';
      if (v) { v.pause(); v.currentTime = 0; }
    }
    card.addEventListener('mouseenter', start);
    card.addEventListener('mouseleave', stop);
    card.addEventListener('focus', start);
    card.addEventListener('blur', stop);
  });
})();
