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

  // An empty search stays on the page.
  var search = document.querySelector('.site-search');
  if (search) search.addEventListener('submit', function (e) {
    var input = document.getElementById('search-input');
    if (!input.value.trim()) { e.preventDefault(); input.focus(); }
  });
})();
