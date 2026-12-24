// Kramdown emits ```mermaid fences as <pre><code class="language-mermaid">.
// Convert them to <pre class="mermaid"> and let Mermaid render them.
(function () {
  var blocks = document.querySelectorAll('pre > code.language-mermaid');
  if (!blocks.length) return;
  blocks.forEach(function (code) {
    var pre = code.parentNode;
    var out = document.createElement('pre');
    out.className = 'mermaid';
    out.textContent = out.source = code.textContent;
    pre.parentNode.replaceChild(out, pre);
  });
  var s = document.createElement('script');
  s.type = 'module';
  s.textContent =
    "import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs';" +
    // htmlLabels:false draws labels as SVG <text>, which is never clipped; HTML
    // labels sit in a <foreignObject> sized by a measurement that can come out
    // narrower than the final render (macOS browsers), cropping the text.
    "var font = getComputedStyle(document.body).fontFamily;" +
    "function draw() {" +
    "  mermaid.initialize({ startOnLoad: false, theme: document.documentElement.isDark() ? 'dark' : 'neutral'," +
    "    fontFamily: font, htmlLabels: false, flowchart: { htmlLabels: false } });" +
    "  document.querySelectorAll('pre.mermaid').forEach(function (p) { p.removeAttribute('data-processed'); p.textContent = p.source; });" +
    "  return mermaid.run({ querySelector: 'pre.mermaid' });" +
    "}" +
    "document.fonts.ready.then(draw);" +
    "document.addEventListener('themechange', draw);";
  document.head.appendChild(s);
})();
