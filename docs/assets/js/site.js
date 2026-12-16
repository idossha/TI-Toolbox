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

  // An empty search stays on the page.
  var search = document.querySelector('.site-search');
  if (search) search.addEventListener('submit', function (e) {
    var input = document.getElementById('search-input');
    if (!input.value.trim()) { e.preventDefault(); input.focus(); }
  });
})();
