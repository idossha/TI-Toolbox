---
layout: wiki
title: Optional tools
permalink: /wiki/extension/
---

Optional tools are **panels** you switch on per project in **Settings &#9656; Extensions**. A change
takes effect after a reload of the app. An enabled panel gets its own row under Extensions in the nav rail. Quick notes is not a panel: it is always available, as a global drawer opened from the command palette or its shortcut.

{% include figure.html src="/assets/imgs/v3/settings-extensions.png" alt="Settings, Extensions tab: a checkbox for each of the six feature panels, all ticked" caption="Settings (&#8984;,) &#9656; Extensions. One checkbox per panel; enabled panels appear under Extensions in the sidebar." class="figure--wide" %}

The panels are [Source](#source-eeg-forward-model), [Cluster
permutation]({{ site.baseurl }}/wiki/cluster-permutation-testing/), [NIfTI group
averaging]({{ site.baseurl }}/wiki/nifti-group-averaging/), [Nilearn
visuals]({{ site.baseurl }}/wiki/nilearn-visuals/), the [3D visual
exporter]({{ site.baseurl }}/wiki/blender/) and [EEG caps]({{ site.baseurl }}/wiki/eeg-caps/).

Computational tools use the same layout as the main run pages: **inputs on the left**, with
the **plan and live terminal on the right**. Submitted jobs remain available in that terminal
after completion and when you return to the page. [Quick notes]({{ site.baseurl }}/wiki/quick-notes/) remains an autosaving note drawer, not a job runner.

The 3D visual exporter adds **Scene / Terminal** tabs. Its scene follows the selected export
type; see the [export preview guide]({{ site.baseurl }}/wiki/blender/#preview-and-export).

<div class="figures">
  {% include figure.html src="/assets/imgs/v3/extension-visual-exporter.png" alt="The 3D visual exporter panel: ernie's Thalamus simulation, the export modes, and the DK40 regions drawn on ernie's cortex" caption="The 3D visual exporter covers cortical regions, field vectors, montages, sub-cortical structures and white-matter networks." %}
  {% include figure.html src="/assets/imgs/v3/extension-cluster-permutation.png" alt="The Cluster permutation panel: classification or correlation, a subject table with responses, and the test and cluster settings" caption="Cluster permutation provides non-parametric group-level statistics." %}
</div>

{% include figure.html src="/assets/imgs/v3/extension-source.png" alt="The Source panel: a subject table showing which subjects have a head model, and the forward-solution settings" caption="Source builds EEG forward models for the selected subjects." class="figure--wide" %}

## Source (EEG forward model)

**Source** builds an MNE-compatible EEG forward model from a subject's SimNIBS head model, for
EEG source reconstruction. Pick subjects that have a head model (`m2m_<id>`), an EEG net and the
fsaverage source spacing (5, 6 or 7). Each subject gets, under
`derivatives/SimNIBS/sub-<id>/forward/`:

- `sub-<id>_net-<net>-fwd.fif` — the forward solution (gain matrix);
- `sub-<id>_net-<net>-src.fif` — the cortical source space;
- `sub-<id>_net-<net>-morph.h5` — a source morph onto fsaverage;

plus the point-electrode leadfield (`*_leadfield.hdf5`) and the head↔MRI transform (`*-trans.fif`)
they are built from. The FEM leadfield is computed once per subject and net; a re-run reuses it while the net CSV and head mesh are unchanged.
Source needs MNE-Python, which the Docker image includes.

By default the head frame comes from the EEG net's own template fiducials. To build the forward
in a real recording's head frame, call it from Python with that recording's `Info` (with
digitized fiducials) or an explicit head→MRI transform:

```python
import mne
from tit.source.config import ForwardConfig
from tit.source.forward import prepare_forward

cfg = ForwardConfig(eeg_net="GSN-HydroCel-185")
raw = mne.io.read_raw("sub-101_task-rest_eeg.fif")
fwd, src, morph = prepare_forward("101", cfg, info=raw.info)
# or: prepare_forward("101", cfg, trans=mne.read_trans("sub-101-trans.fif"))
```

Pass one or the other, not both. `info` must carry the recording's own digitized LPA, Nasion and
RPA points (`info["dig"]`); its head frame is coregistered to the head model's fiducials. An
`info` with no digitization, or whose fiducials MNE filled in itself (`set_montage` with a montage
that has none), is refused before any computation. `trans` must map MNE head → MRI coordinates
and is used as is. Either one always rebuilds the forward, reusing the cached FEM leadfield.

Electrode placement is the Simulator's
[free-hand mode]({{ site.baseurl }}/wiki/electrode-placement/), and subject information is the
[Overview]({{ site.baseurl }}/wiki/overview/) page; [mapping fields to fsaverage]({{ site.baseurl }}/wiki/simulator/#fsaverage-mapping) is a Simulator setting. None is an extension panel.

