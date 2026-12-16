---
layout: about
title: Publications
permalink: /publications/
---

If you use TI-Toolbox in a publication, cite the article that describes it. Below that are the
papers and preprints that used the toolbox.

## How to cite {#how-to-cite}

Cite the journal article:

> Haber, I., Jackson, A., Thielscher, A., Hai, A., & Tononi, G. (2026). TI-Toolbox: An open-source
> software for temporal interference stimulation research. *Brain Stimulation*, 19(1), 103016.
> [https://doi.org/10.1016/j.brs.2025.103016](https://doi.org/10.1016/j.brs.2025.103016)
{: .cite-block}

```bibtex
@article{haber2026titoolbox,
  title   = {TI-Toolbox: An Open-Source Software for Temporal Interference Stimulation Research},
  author  = {Haber, Ido and Jackson, Aksel and Thielscher, Axel and Hai, Aviad and Tononi, Giulio},
  journal = {Brain Stimulation},
  volume  = {19},
  number  = {1},
  pages   = {103016},
  year    = {2026},
  doi     = {10.1016/j.brs.2025.103016}
}
```
{: .cite-block}

To name the exact version you used, cite its Zenodo archive as well: the concept DOI
[10.5281/zenodo.21627945](https://doi.org/10.5281/zenodo.21627945) resolves to the latest
release, and each release page there gives its own DOI. The repository's
[`CITATION.cff`](https://github.com/idossha/TI-Toolbox/blob/main/CITATION.cff) holds the same
facts for reference managers.

## Work that used TI-Toolbox {#work-that-used-ti-toolbox}

- [Transcranial temporal interference stimulation increases slow waves during human NREM sleep](https://doi.org/10.64898/2026.11.21.768349)

  Ido Haber, Erin L. Schaeffer, Simone Bruno, Zhiwei Fan, Beril Mat, Larissa Albantakis, Stephanie G. Jones, Mélanie Boly, Chiara Cirelli, Giulio Tononi

  *bioRxiv*, 2026 · preprint

- [Same currents, different field: Δf = 0 carrier-only stimulation is not temporal interference without the beat](https://doi.org/10.48550/arXiv.2611.14839)

  Ido Haber, Giulio Tononi, Larissa Albantakis

  *arXiv*:2611.14839, 2026 · preprint

- [Artefact-free EEG during temporal interference stimulation reveals phase-specific modulation of the human visual cortex](https://doi.org/10.64898/2026.10.13.757892)

  Edward Rhodes, Thomas Deegan, Ketevan Alania, Julia Borella, Mischa Sabathy, Myles Capstick, Niels Kuster, Jonathon Howard, David Bono, Nir Grossman

  *bioRxiv*, 2026 · preprint

- [Enhancement of sleep slow wave activity using transcranial electrical stimulation with temporal interference: an interim analysis of the STRENGTHEN study](https://doi.org/10.1038/s43856-026-01744-x)

  Erin L. Schaeffer, Ido Haber, Zhiwei Fan, Simone Bruno, Beril Mat, Tariq Alauddin, Giulietta Vigueras, Lindsey Neumann, Richard Smith, Florian Missey, Adam Williamson, Peter Achermann, Stefan Beerli, Myles H. Capstick, Esra Neufeld, Niels Kuster, Robin I. Goldman, Richard J. Davidson, William Marshall, Larissa Albantakis, Stephanie G. Jones, Chiara Cirelli, Mélanie Boly, Giulio Tononi

  *Communications Medicine* 6, 2026 · article

- [Precision Neuromodulation in Psychiatry: Focus on Temporal Interference Stimulation](https://doi.org/10.1176/appi.ajp.20250873)

  Larissa Albantakis, Giulio Tononi

  *American Journal of Psychiatry* 183(10), 721–733, 2026 · review

- [Thalamic transcranial electrical stimulation with temporal interference enhances sleep spindle activity during a daytime nap](https://doi.org/10.1093/sleepadvances/zpag069)

  Simone Bruno, Beril Mat, Erin L. Schaeffer, Ido Haber, Zhiwei Fan, S. Prahl, Mackenzie R Wilcox, Emma P. Strainis, M. Loring, Tariq Alauddin, Richard Smith, Peter Achermann, Stefan Beerli, Myles H. Capstick, Esra Neufeld, Niels Kuster, William Marshall, Larissa Albantakis, Stephanie G. Jones, Chiara Cirelli, Mélanie Boly, Giulio Tononi

  *SLEEP Advances* 7(3), zpag069, 2026 · article

- [TI-Toolbox: An open-source software for temporal interference stimulation research](https://doi.org/10.1016/j.brs.2025.103016)

  Ido Haber, Aksel Jackson, Axel Thielscher, Aviad Hai, Giulio Tononi

  *Brain Stimulation* 19(1), 103016, 2026 · article
{: .pub-list}

Used TI-Toolbox in your work? [Open an issue or a pull request on GitHub](https://github.com/idossha/TI-Toolbox)
to be listed.

<script>
// A copy button on each citation; without JavaScript the text is selectable as it is.
document.querySelectorAll('.cite-block').forEach(function (block) {
  if (!navigator.clipboard) return;
  var button = document.createElement('button');
  button.type = 'button';
  button.className = 'btn btn--secondary cite-copy';
  button.textContent = 'Copy';
  button.addEventListener('click', function () {
    var text = (block.querySelector('code') || block).innerText.trim();
    navigator.clipboard.writeText(text).then(function () {
      button.textContent = 'Copied';
      setTimeout(function () { button.textContent = 'Copy'; }, 2000);
    });
  });
  block.prepend(button);
});
</script>
