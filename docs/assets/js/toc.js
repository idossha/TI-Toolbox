// Builds the "On this page" list from the article's H2/H3 headings and
// highlights the section currently in view.
(function () {
  function init() {
    var toc = document.getElementById('docs-toc');
    var list = toc && toc.querySelector('.docs__toc-list');
    var article = document.querySelector('.docs__article');
    if (!toc || !list || !article) return;

    var headings = article.querySelectorAll('h2[id], h3[id]');
    if (headings.length < 2) { toc.hidden = true; return; }

    // data-group="major" (front matter toc_group: major) folds "vN.x.y"
    // headings under one <details> per major version; only the newest is open.
    var byMajor = toc.dataset.group === 'major';
    var groups = {};
    var newestMajor = null;

    var linkMap = {};
    headings.forEach(function (h) {
      var li = document.createElement('li');
      li.className = 'docs__toc-item docs__toc-item--' + h.tagName.toLowerCase();
      var a = document.createElement('a');
      a.href = '#' + h.id;
      a.textContent = h.textContent;
      li.appendChild(a);
      linkMap[h.id] = a;

      var major = byMajor && /^v(\d+)\./.exec(h.textContent.trim());
      if (!major) { list.appendChild(li); return; }
      major = major[1];
      if (newestMajor === null) newestMajor = major;
      if (!groups[major]) {
        var details = document.createElement('details');
        details.open = major === newestMajor;
        var summary = document.createElement('summary');
        summary.textContent = 'v' + major + (major === newestMajor ? '' : ' (legacy)');
        var sub = document.createElement('ul');
        details.append(summary, sub);
        var group = document.createElement('li');
        group.className = 'docs__toc-group';
        group.appendChild(details);
        list.appendChild(group);
        groups[major] = sub;
      }
      groups[major].appendChild(li);
    });

    // Below 1240 px the list opens from a button: a choice, Escape or a click beside it closes it.
    var toggle = toc.querySelector('.docs__toc-toggle');
    function close() { if (toggle.getAttribute('aria-expanded') === 'true') toggle.click(); }
    document.addEventListener('click', function (e) {
      if (!toc.contains(e.target) || (list.contains(e.target) && e.target.closest('a'))) close();
    });
    toc.addEventListener('keydown', function (e) { if (e.key === 'Escape') { close(); toggle.focus(); } });

    if (!('IntersectionObserver' in window)) return;
    var current = null, chosen = null, opened = null, timer = 0;
    function mark(id) {
      if (current) linkMap[current].classList.remove('is-active');
      current = id;
      linkMap[id].classList.add('is-active');
    }
    // A version group opens where the page comes to rest, not as it scrolls past, and closes again when the
    // page rests elsewhere, unless the reader opened it. The link just chosen is the current one, even when
    // the page ends before its heading can reach the top.
    function settle() {
      if (chosen) { mark(chosen); chosen = null; }
      if (!current) return;
      var group = linkMap[current].closest('details');
      if (opened && opened !== group) { opened.open = false; opened = null; }
      if (group && !group.open) { group.open = true; opened = group; }
    }
    function wait() { clearTimeout(timer); timer = setTimeout(settle, 150); }
    list.addEventListener('click', function (e) {
      var a = e.target.closest('a');
      if (a) { chosen = decodeURIComponent(a.hash.slice(1)); wait(); }
      else if (e.target.closest('summary')) opened = null; // now the reader's own choice
    });
    window.addEventListener('scroll', wait, { passive: true });
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) { if (entry.isIntersecting) mark(entry.target.id); });
      wait();
    }, { rootMargin: '-90px 0px -70% 0px', threshold: 0 });
    headings.forEach(function (h) { observer.observe(h); });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
