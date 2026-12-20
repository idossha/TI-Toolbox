// On every page: the menus, the theme switch and the search box.
(function () {
  function toggles(button, target) {
    if (!button || !target) return;
    button.addEventListener('click', function () {
      button.setAttribute('aria-expanded', String(target.classList.toggle('is-open')));
    });
  }
  toggles(document.querySelector('.nav-toggle'), document.getElementById('site-nav'));
  toggles(document.querySelector('.docs__sidebar-toggle'), document.getElementById('docs-sidebar'));
  toggles(document.querySelector('.docs__toc-toggle'), document.getElementById('docs-toc'));
  document.querySelectorAll('.sidebar-nav__toggle').forEach(function (b) { toggles(b, b.parentNode); });

  // A sidebar group the reader opens or closes stays so on the section's next page; docs.html
  // applies the choice before the first paint.
  var sidebar = document.querySelector('.sidebar-nav[data-store]');
  if (sidebar) sidebar.addEventListener('click', function (e) {
    var group = e.target.closest('.sidebar-nav__label') && e.target.closest('.sidebar-nav__group');
    if (!group) return;
    try {
      var kept = JSON.parse(sessionStorage.getItem(sidebar.dataset.store) || '{}');
      kept[group.dataset.group] = group.classList.contains('is-open');
      sessionStorage.setItem(sidebar.dataset.store, JSON.stringify(kept));
    } catch (err) { /* private window: for this page only */ }
  });

  // A header entry with a menu (Learn TI): it opens on hover, on keyboard focus and with its chevron,
  // and closes on Escape, when the pointer or focus leaves and on a click elsewhere. A click on the
  // chevron holds it open until the next click. Without this script it opens on hover and focus.
  document.querySelectorAll('.has-menu').forEach(function (item) {
    var more = item.querySelector('.site-nav__more'), menu = item.querySelector('.site-nav__menu');
    var timer = 0, held = false, quiet = false;
    function set(open) {
      clearTimeout(timer);
      if (!open) held = false;
      item.classList.toggle('is-open', open);
      more.setAttribute('aria-expanded', String(open));
    }
    more.disabled = false;
    set(false);
    more.addEventListener('click', function () { held = !held; set(held); });
    item.addEventListener('pointerenter', function (e) { if (e.pointerType === 'mouse') set(true); });
    item.addEventListener('pointerleave', function (e) {
      if (e.pointerType === 'mouse' && !held) timer = setTimeout(set, 200, false);
    });
    item.addEventListener('focusin', function (e) { if (!quiet && e.target.matches(':focus-visible')) set(true); });
    item.addEventListener('focusout', function (e) { if (!item.contains(e.relatedTarget)) set(false); });
    document.addEventListener('keydown', function (e) {
      if (e.key !== 'Escape' || !item.classList.contains('is-open')) return;
      set(false);
      if (menu.contains(document.activeElement)) { quiet = true; more.focus(); quiet = false; }
    });
    document.addEventListener('click', function (e) { if (!item.contains(e.target)) set(false); });
  });

  // The system's theme holds until the visitor picks one; the head script applies the choice
  // before the first paint. Scenes and diagrams listen for `themechange`.
  var root = document.documentElement;
  var system = matchMedia('(prefers-color-scheme: dark)');
  function announce() { document.dispatchEvent(new CustomEvent('themechange')); }
  root.isDark = function () { return root.dataset.theme ? root.dataset.theme === 'dark' : system.matches; };
  system.addEventListener('change', function () { if (!root.dataset.theme) announce(); });
  var button = document.getElementById('theme-toggle');
  if (button) button.addEventListener('click', function () {
    var next = root.isDark() ? 'light' : 'dark';
    root.dataset.theme = next;
    try { localStorage.setItem('theme', next); } catch (e) { /* private window: for this page only */ }
    announce();
  });

  // Stars and forks beside the GitHub link, asked of GitHub at most once an hour per visitor.
  var github = document.querySelector('[data-github]');
  if (github) {
    var short = function (n) { return n >= 1000 ? (n / 1000).toFixed(n >= 10000 ? 0 : 1) + 'k' : String(n); };
    var show = function (repo) {
      github.querySelector('[data-stars]').textContent = short(repo.stars);
      github.querySelector('[data-forks]').textContent = short(repo.forks);
      github.setAttribute('aria-label', 'TI-Toolbox on GitHub: ' + repo.stars + ' stars, ' + repo.forks + ' forks');
      github.classList.add('is-counted');
    };
    var kept = null;
    try { kept = JSON.parse(localStorage.getItem('github-counts')); } catch (e) { /* private window */ }
    if (kept && Date.now() - kept.at < 3600e3) show(kept);
    else fetch('https://api.github.com/repos/' + github.dataset.github)
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (!d || typeof d.stargazers_count !== 'number') return;
        var repo = { stars: d.stargazers_count, forks: d.forks_count, at: Date.now() };
        show(repo);
        try { localStorage.setItem('github-counts', JSON.stringify(repo)); } catch (e) { /* private window */ }
      })
      .catch(function () { /* offline: the icon stands alone */ });
  }

  // A copy button on every block of code. On the home page one box holds two blocks, the shared first
  // lines and the step's own: it has one button for both. The citation has its own buttons.
  if (navigator.clipboard) document.querySelectorAll('pre:not(.mermaid, .run__setup)').forEach(function (pre) {
    if (pre.closest('.cite-it')) return;
    var block = pre.closest('.run__box') || pre;
    var around = document.createElement('div');
    around.className = 'copy';
    block.replaceWith(around);
    var button = document.createElement('button');
    button.type = 'button';
    button.className = 'copy__button';
    button.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><g class="copy__sheets"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4V6a2 2 0 0 1 2-2h9v1"/></g><path class="copy__tick" d="m5 12.5 4.5 4.5L19 7.5"/></svg>';
    var say = function (words) { button.setAttribute('aria-label', words); button.title = words; };
    say('Copy code');
    around.append(block, button);
    var timer = 0;
    button.addEventListener('click', function () {
      var parts = block === pre ? [pre] : Array.from(block.querySelectorAll('pre'));
      var code = parts.map(function (p) { return p.textContent.trimEnd(); }).join('\n\n') + '\n';
      navigator.clipboard.writeText(code).then(function () { return true; }, function () { return false; }).then(function (done) {
        button.classList.toggle('is-done', done);
        say(done ? 'Copied' : 'Could not copy');
        clearTimeout(timer);
        timer = setTimeout(function () { button.classList.remove('is-done'); say('Copy code'); }, 2000);
      });
    });
  });

  // The search field says "Search the docs" where those words fit in it, else "Search" (header.html).
  var field = document.getElementById('search-input');
  if (field && field.dataset.placeholder && window.ResizeObserver) {
    var short = field.placeholder, pen = document.createElement('canvas').getContext('2d');
    var fit = function () {
      var cs = getComputedStyle(field);
      pen.font = cs.font;
      var room = field.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
      field.placeholder = pen.measureText(field.dataset.placeholder).width <= room ? field.dataset.placeholder : short;
    };
    new ResizeObserver(fit).observe(field);
    if (document.fonts) document.fonts.ready.then(fit);
  }

  // An empty search stays on the page.
  var search = document.querySelector('.site-search');
  if (search) search.addEventListener('submit', function (e) {
    var input = document.getElementById('search-input');
    if (!input.value.trim()) { e.preventDefault(); input.focus(); }
  });
})();
