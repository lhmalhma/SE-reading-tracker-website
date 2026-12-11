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

  // phone fields accept digits only (max 10)
  document.querySelectorAll('input[data-digits]').forEach(function (input) {
    input.addEventListener('input', function () {
      var clean = input.value.replace(/\D/g, '').slice(0, 10);
      if (clean !== input.value) input.value = clean;
    });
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

  // Discover: "+ Add" opens a small dialog to set status / page / rating, then adds without leaving the page
  var dlg = document.getElementById('add-dialog');
  if (!dlg) return;
  function field(name) { return dlg.querySelector('[data-f="' + name + '"]'); }
  function openAdd(book) {
    var manual = !book;
    book = book || {};
    ['title', 'authors', 'year', 'page_count', 'isbn', 'publisher', 'cover_url', 'description', 'category', 'language']
      .forEach(function (k) { var el = field(k); if (el) el.value = book[k] == null ? '' : book[k]; });
    if (manual) { field('category').value = 'General'; field('language').value = 'English'; }
    dlg.classList.toggle('manual', manual);
    var img = dlg.querySelector('[data-f-cover]');
    if (book.cover_url) { img.src = book.cover_url; img.hidden = false; } else { img.hidden = true; img.removeAttribute('src'); }
    dlg.querySelector('[data-f-title-text]').textContent = manual ? 'Add a book manually' : book.title;
    dlg.querySelector('[data-f-meta]').textContent = manual ? 'Fill in what you know - we will look for a cover.'
      : [book.authors, book.year, book.page_count ? book.page_count + ' pages' : ''].filter(Boolean).join(' · ');
    dlg.showModal();
    (manual ? field('title') : dlg.querySelector('select[name=status]')).focus();
  }
  document.querySelectorAll('[data-add]').forEach(function (btn) {
    btn.addEventListener('click', function () { openAdd(JSON.parse(btn.dataset.add)); });
  });
  document.querySelectorAll('[data-add-manual]').forEach(function (btn) {
    btn.addEventListener('click', function () { openAdd(null); });
  });
  dlg.querySelectorAll('[data-close]').forEach(function (btn) { btn.addEventListener('click', function () { dlg.close(); }); });
  dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });   // click on the backdrop
})();
