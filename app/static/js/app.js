// Small progressive-enhancement helpers. The site works without JavaScript.
(function () {
  // auto-hide flash messages
  document.querySelectorAll('.flash').forEach(function (el) {
    setTimeout(function () { el.style.transition = 'opacity .4s'; el.style.opacity = 0; setTimeout(function () { el.remove(); }, 400); }, 5000);
  });

  // confirmation before destructive actions
  document.querySelectorAll('form[data-confirm]').forEach(function (f) {
    f.addEventListener('submit', function (e) { if (!confirm(f.dataset.confirm)) e.preventDefault(); });
  });

  // show / hide password
  document.querySelectorAll('[data-toggle-password]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var input = document.getElementById(btn.dataset.togglePassword);
      input.type = input.type === 'password' ? 'text' : 'password';
      btn.textContent = input.type === 'password' ? 'Show' : 'Hide';
    });
  });

  var csrfMeta = document.querySelector('meta[name="csrf-token"]');
  function esc(s) { var d = document.createElement('div'); d.textContent = s == null ? '' : s; return d.innerHTML; }

  // Lazily find covers for books that have none yet (Open Library -> Google Books -> ISBN covers).
  // Two requests at a time so the page stays fast; each book is only tried until the API answers.
  var needCover = Array.prototype.slice.call(document.querySelectorAll('[data-fetch-cover]'));
  var seen = {};
  function nextCover() {
    var el = needCover.shift();
    if (!el || !csrfMeta) return;
    var id = el.dataset.fetchCover;
    var job = seen[id] || (seen[id] = fetch('/api/books/' + id + '/cover', {
      method: 'POST', headers: { 'X-CSRF-Token': csrfMeta.content, 'Accept': 'application/json' }
    }).then(function (r) { return r.ok ? r.json() : {}; }).catch(function () { return {}; }));
    job.then(function (d) {
      document.querySelectorAll('[data-fetch-cover="' + id + '"]').forEach(function (box) {
        if (d.cover && !box.querySelector('img')) {
          var img = new Image(); img.alt = ''; img.src = d.cover;
          img.onerror = function () { img.remove(); };
          box.appendChild(img);
        }
      });
      nextCover();
    });
  }
  nextCover(); nextCover();

  // Add-book page: search first (our REST endpoint /api/metadata/search), then fill in personal details
  var lookup = document.getElementById('lookup');
  if (!lookup) return;
  var box = document.getElementById('lookup-results');
  var status = document.getElementById('lookup-status');
  var stepSearch = document.getElementById('step-search');
  var stepDetails = document.getElementById('step-details');
  var metaDetails = document.getElementById('meta-details');
  var timer = null;
  function set(id, v) { var el = document.getElementById(id); if (el) el.value = (v === null || v === undefined) ? '' : v; }
  function showDetails(m) {
    stepSearch.hidden = true; stepDetails.hidden = false;
    var img = document.getElementById('p-cover');
    if (m && m.cover_url) { img.src = m.cover_url; img.hidden = false; } else { img.hidden = true; img.removeAttribute('src'); }
    document.getElementById('p-title').textContent = m ? m.title : 'New book';
    document.getElementById('p-meta').textContent = m
      ? [(m.authors || []).join(', '), m.year, m.page_count ? m.page_count + ' pages' : ''].filter(Boolean).join(' · ')
      : 'Fill in the book details below.';
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  document.getElementById('manual-entry').addEventListener('click', function (e) {
    e.preventDefault();
    set('f-title', lookup.value.trim());
    showDetails(null);
    metaDetails.open = true;
    document.getElementById('f-title').focus();
  });
  document.getElementById('search-again').addEventListener('click', function () {
    stepDetails.hidden = true; stepSearch.hidden = false; lookup.focus();
  });

  lookup.addEventListener('input', function () {
    clearTimeout(timer);
    var q = lookup.value.trim();
    if (q.length < 3) { box.innerHTML = ''; status.textContent = ''; return; }
    timer = setTimeout(function () {
      status.textContent = 'Searching Open Library / Google Books…';
      fetch('/api/metadata/search?q=' + encodeURIComponent(q), { headers: { 'Accept': 'application/json' } })
        .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
        .then(function (res) {
          if (lookup.value.trim() !== q) return;                 // a newer search is on its way
          if (!res.ok) { status.textContent = res.data.error || 'Lookup failed. You can enter the details yourself.'; box.innerHTML = ''; return; }
          var items = res.data.results || [];
          status.textContent = items.length ? 'Pick your book:' : 'No results - try fewer words, or enter the details yourself.';
          box.innerHTML = items.map(function (m, i) {
            return '<div class="book-card" data-i="' + i + '" tabindex="0" role="button">' +
              '<div class="cover"><div class="fallback" style="background:linear-gradient(160deg,#1f5f5b,#0f2e2c)"><b>' + esc(m.title) + '</b><span>' + esc((m.authors || []).join(', ')) + '</span></div>' +
              (m.cover_url ? '<img src="' + esc(m.cover_url) + '" alt="" loading="lazy" onerror="this.remove()">' : '') + '</div>' +
              '<div class="book-meta"><div class="book-title">' + esc(m.title) + '</div>' +
              '<div class="book-author">' + esc((m.authors || []).join(', ') || 'Unknown') + (m.year ? ' · ' + m.year : '') + '</div>' +
              '<div class="book-foot">' + (m.owned ? '<span class="pill finished">In your library</span>' : '<span class="small muted">' + ({ openlibrary: 'Open Library', googlebooks: 'Google Books', tiki: 'Tiki' }[m.source] || m.source) + '</span>') + '</div></div></div>';
          }).join('');
          box.querySelectorAll('.book-card').forEach(function (el) {
            function pick() {
              var m = items[+el.dataset.i];
              set('f-title', m.title); set('f-authors', (m.authors || []).join(', ')); set('f-year', m.year);
              set('f-pages', m.page_count); set('f-isbn', m.isbn); set('f-publisher', m.publisher);
              set('f-cover', m.cover_url); set('f-desc', m.description);
              set('f-language', m.language || 'English');
              set('f-category', (m.categories && m.categories.length) ? m.categories[0].slice(0, 60) : 'General');
              showDetails(m);
            }
            el.addEventListener('click', pick);
            el.addEventListener('keydown', function (e) { if (e.key === 'Enter') pick(); });
          });
        })
        .catch(function () { status.textContent = 'Network error - you can enter the details yourself.'; });
    }, 450);
  });
})();
