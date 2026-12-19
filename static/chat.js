(function () {
  const box = document.getElementById('chat');
  if (!box) return;
  const log = document.getElementById('chat-log');
  const form = document.getElementById('chat-form');
  const err = document.getElementById('chat-err');
  const url = box.dataset.url, delUrl = box.dataset.del;
  const me = +box.dataset.me, admin = box.dataset.admin === '1';
  let last = 0, busy = false;

  function node(m) {
    const li = document.createElement('li');
    li.className = 'msg' + (m.uid === me ? ' mine' : '');
    li.dataset.id = m.id;
    const head = document.createElement('div');
    head.className = 'msg-head';
    const who = document.createElement('b');
    who.textContent = m.user;
    const time = document.createElement('time');
    time.textContent = new Date(m.at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    head.append(who, time);
    if (me && (m.uid === me || admin)) {
      const x = document.createElement('button');
      x.type = 'button';
      x.className = 'msg-del';
      x.textContent = '\u00d7';
      x.setAttribute('aria-label', 'Delete message');
      x.addEventListener('click', () => remove(m.id));
      head.append(x);
    }
    const p = document.createElement('p');
    p.textContent = m.body;            // textContent, so user input is never parsed as HTML
    li.append(head, p);
    return li;
  }

  function add(msgs) {
    const stick = log.scrollTop + log.clientHeight >= log.scrollHeight - 40;
    msgs.forEach(m => {
      if (log.querySelector('[data-id="' + m.id + '"]')) return;
      log.append(node(m));
      last = Math.max(last, m.id);
    });
    if (stick) log.scrollTop = log.scrollHeight;
  }

  function sync(live) {               // drop messages deleted by someone else
    if (!live.length) { log.textContent = ''; return; }
    const min = Math.min.apply(null, live);
    log.querySelectorAll('.msg').forEach(li => {
      const id = +li.dataset.id;
      if (id >= min && !live.includes(id)) li.remove();
    });
  }

  async function poll() {
    if (busy || document.hidden) return;
    busy = true;
    try {
      const r = await fetch(url + '?after=' + last);
      if (r.ok) { const d = await r.json(); add(d.messages); sync(d.live); }
    } catch (e) { /* offline: try again next tick */ }
    busy = false;
  }

  async function remove(id) {
    const r = await fetch(delUrl.replace('/0/', '/' + id + '/'),
      { method: 'POST', headers: { 'X-Requested-With': 'fetch' } });
    if (r.ok) { const li = log.querySelector('[data-id="' + id + '"]'); if (li) li.remove(); }
  }

  if (form) form.addEventListener('submit', async e => {
    e.preventDefault();
    const body = form.body.value.trim();
    if (!body) return;
    err.textContent = '';
    try {
      const r = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
        body: JSON.stringify({ body })
      });
      const d = await r.json();
      if (r.ok) { form.body.value = ''; add([d]); log.scrollTop = log.scrollHeight; }
      else err.textContent = d.error || 'Could not send.';
    } catch (e2) { err.textContent = 'Network problem. Try again.'; }
  });

  poll();
  setInterval(poll, 3000);
  document.addEventListener('visibilitychange', poll);
})();
