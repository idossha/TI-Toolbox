// Marks the visitor's system on a page that offers downloads.
//   Every element with data-system="macos|windows|linux" that matches gets the class is-yours;
//   a table row that matches moves to the top of its table. <html data-system> names the system.
//   Nothing changes when the system is unknown (a phone, a tablet, ChromeOS): every link
//   already works without this script. A browser cannot tell Apple Silicon from Intel
//   reliably, so both Mac rows are marked and the visitor chooses.
// window.tiSystem = { detect(navigator) -> 'macos' | 'windows' | 'linux' | null, mark(root) }
(function () {
  function detect(nav) {
    var ua = nav.userAgent || '';
    var p = (nav.userAgentData && nav.userAgentData.platform) || nav.platform || ua;
    if (/android|iphone|ipad|ipod|cros/i.test(ua)) return null;
    if (/mac/i.test(p)) return nav.maxTouchPoints > 1 ? null : 'macos'; // an iPad asks for the desktop site as a Mac
    if (/win/i.test(p)) return 'windows';
    if (/linux/i.test(p)) return 'linux';
    return null;
  }

  function mark(root) {
    var system = detect(navigator);
    if (!system) return null;
    document.documentElement.dataset.system = system;
    var yours = root.querySelectorAll('[data-system="' + system + '"]');
    for (var i = yours.length - 1; i >= 0; i--) {
      var el = yours[i];
      el.classList.add('is-yours');
      if (el.tagName === 'TR') el.parentNode.insertBefore(el, el.parentNode.firstElementChild);
    }
    return system;
  }

  window.tiSystem = { detect: detect, mark: mark };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', function () { mark(document); });
  else mark(document);
})();
