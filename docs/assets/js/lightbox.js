// Click a picture in an article to see it in full, with its caption.
(function () {
  var pictures = document.querySelectorAll('.wiki-content-inner figure img, .wiki-content-inner .image-container img, .wiki-content-inner .split img');
  if (!pictures.length || typeof HTMLDialogElement !== 'function') return;

  var dialog = document.createElement('dialog');
  dialog.className = 'wiki-lightbox';
  dialog.innerHTML = '<button type="button" class="icon-button" aria-label="Close"><svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" d="m6 6 12 12M18 6 6 18"/></svg></button><img alt=""><p></p>';
  document.body.appendChild(dialog);
  var shown = dialog.querySelector('img');
  dialog.addEventListener('click', function () { dialog.close(); });

  function open(img) {
    var caption = (img.closest('figure, .image-container, .split > div') || img).querySelector('figcaption, em');
    shown.src = img.dataset.full || img.currentSrc || img.src;
    shown.alt = img.alt;
    dialog.querySelector('p').textContent = caption ? caption.textContent : '';
    dialog.showModal();
  }
  pictures.forEach(function (img) {
    if (img.closest('a, .flow')) return;
    img.tabIndex = 0;
    img.setAttribute('role', 'button');
    img.setAttribute('aria-label', 'See in full: ' + img.alt);
    img.addEventListener('click', function () { open(img); });
    img.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(img); } });
  });
})();
