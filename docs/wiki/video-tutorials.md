---
layout: wiki
title: Video tutorials (v2)
permalink: /wiki/video-tutorials/
---

Two walkthroughs recorded with version 2. They still explain the workflow, but the interface and
the installation steps have changed since: for version 3, follow the
[quick start]({{ site.baseurl }}/installation/) and the [overview]({{ site.baseurl }}/wiki/overview/).
The videos play from YouTube.

## Installation and updates {#legacy-v2}

This video shows the v2 steps, with an X11 server and the PyQt interface.

<div class="frame frame--video"><iframe src="https://www.youtube-nocookie.com/embed/jEhk5wpIAuA" title="Installation and updates (TI-Toolbox v2)" loading="lazy" allow="clipboard-write; encrypted-media; picture-in-picture; web-share" allowfullscreen></iframe></div>

How to install TI-Toolbox and start it, from the desktop app and from the command line: the
prerequisites, a project in the BIDS layout, and the launch steps. It shows how to organise your
imaging data (the minimum is a T1-weighted scan), the first DICOM-to-NIfTI conversion, managing
the Docker image, and the GUI and command-line routes for remote machines. You need Docker.

## Blender: pictures for publications {#advanced-topics}

<div class="frame frame--video"><iframe src="https://www.youtube-nocookie.com/embed/0c3J79PEe-M" title="Blender integration (TI-Toolbox v2)" loading="lazy" allow="clipboard-write; encrypted-media; picture-in-picture; web-share" allowfullscreen></iframe></div>

How to make 3D pictures of a temporal interference study with TI-Toolbox's Blender integration.
It covers the 3D visualizer's four modes, mostly the montage visualizer for placing electrode
geometry; exporting GLB files for the web; importing regions such as the thalamus; and rendering
with lighting and camera angles. It shows the GUI and the command line. You need TI-Toolbox,
Docker and Blender, and some familiarity with TI-Toolbox.
