---
layout: wiki
title: Viewer
permalink: /wiki/visualizers/
---

The Viewer opens a subject's head, fields and analyses in 3D. TI-Toolbox does not draw them itself: it hands them to [TetraVox](https://github.com/idossha/tetravox), a separate desktop viewer it installs and manages. You pick what to look at; TetraVox shows it.

<div class="figures">
{% include figure.html src="/assets/imgs/v3/viewer/ti-max-mesh-2x2.webp" alt="TetraVox, ernie L_Insula simulation. TI_max on the head mesh: filled cross-sections in the slice panes and the brain in 3-D" caption="`TI_max` on the head mesh: filled cross-sections in the slices, the brain in 3D." %}
{% include figure.html src="/assets/imgs/v3/viewer/ti-max-central-surface-2x2.webp" alt="TetraVox, ernie L_Insula simulation. TI_max on the central cortical surface: outlines in the slice panes, the coloured surface in 3-D" caption="The same field on the central cortical surface: outlines in the slices, the coloured surface in 3D." %}
</div>

## Open a result

1. On the **Viewer** page, pick a **subject** and a **space** (subject or MNI).
2. Tick the files you want: anatomy, simulation fields, analysis outputs.
   Everything the subject has is listed. Greyed rows tell you what is missing and why.
3. Check the **What will open** list. Drag to reorder layers, remove what you don't need.
4. Click **Open in viewer**. TetraVox opens with your scene.

{% include figure.html src="/assets/imgs/v3/viewer-compose.png" alt="The Viewer's composer: ernie's anatomy files as a checklist with T1 and a label volume ticked, the two files that will open, in order, and the Open in viewer button" caption="Tick what belongs in the scene. The list below shows what will open, in that order." width="640" %}


Results and jobs pages also have a direct open button, so you rarely need to build a scene by hand.
A simulation opens on its field mesh shown as grey matter only (the other tissues are hidden, one
tick away in TetraVox's tissue list), coloured by `TI_max` (`mTI_max` for mTI, `hf_peak` for a
carrier-only control) and windowed from its grey-matter values; every other field the simulation
saved is on the same mesh, one field switch away, under its display name ($$TI_{max}$$,
$$HF_{peak}$$, …) and units. A simulation that wrote NIfTI volumes opens them too.

Good to know:

- **One subject per scene.** Switching subjects clears the previous one's files.
- **Nothing loads until you click Open.** Ticking boxes is free.
- **Meshes are big** (up to a few hundred MB). They take a moment to open.

## Setup

Nothing to do: the desktop app installs its own TetraVox on first launch (one download, needs
internet). **Settings ▸ Viewer** shows the version, offers **Retry setup** if that download failed,
and **Update to X** when a newer release exists. TI-Toolbox only ever launches this copy, not one
you installed yourself.

## Scenes

A scene is a small file that lists which datasets to show, in what order. It points at your data
instead of copying it, so keep the data next to it if you move or archive it.

- **Save scene** snapshots the live TetraVox scene, including camera and appearance changes, into
  `code/ti-toolbox/viewer/scenes/` in your project. It is listed under **Saved scenes** on the
  right; click one to reopen it.
- Opening a scene while TetraVox is already running asks before replacing its current view, so
  save any changes in TetraVox first.
- A browser session cannot start TetraVox; it offers a **Download prepared scene for TetraVox**
  link instead. Open that file in TetraVox on a machine where its dataset paths exist: a scene file
  does not copy the volumes or meshes to your computer.

Scene files live under `code/ti-toolbox/viewer/` in your project.

## Updating

Two ways, same result — TI-Toolbox always does the install:

- **Settings ▸ Viewer** shows the newest release beside yours; click **Update to X** (close
  TetraVox first), or **Check for updates** to ask again.
- Inside TetraVox, a **Software Update** window appears when a newer release exists (or use its
  **Check for Updates…** menu item). **Update to X** closes TetraVox; TI-Toolbox downloads and
  verifies the release, then reopens TetraVox with your last scene. **Skip This Version** stops the
  reminder for that version.

## Troubleshooting

- **Blank or "no WebGL2" message**: your graphics driver does not support WebGL2. The rest of
  TI-Toolbox keeps working.
- **A layer is missing**: the file is not on disk. Check that the simulation or analysis finished
  and produced that output.
- **TetraVox does not open**: check **Settings ▸ Viewer** shows an installed version.
