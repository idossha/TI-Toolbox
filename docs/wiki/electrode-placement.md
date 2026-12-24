---
layout: wiki
title: Free electrode placement
permalink: /wiki/electrode-placement/
---

Free-hand placement lets you click electrodes onto a subject's scalp, wherever you want them, and simulate that configuration like any other montage. Use it when a montage does not come from an EEG net or a search.

Placement happens on the [Simulator]({{ site.baseurl }}/wiki/simulator/): you click in its 3D pane, and a saved placement is a **Free-hand** source you can pick in a job row.

## Placing electrodes

1. On the Simulator, press **New placement**. The editor opens with four rows already named
   `E1+`, `E1-`, `E2+`, `E2-` — the plan, before anything is clicked.
2. Choose the **subject** and give the configuration a **name**.
3. **Select a row**, then **click the head** in the pane. That row takes the point you clicked, in
   that subject's own millimetres. Clicking again _moves_ it rather than adding another.
4. Select the next row and click again. Each row has its own colour, and each dot is labelled.
5. Press **Save placement**. **Add channel** adds rows for an mTI placement; a placement saves with 4, 8, 12 … positions, each with its own label, and the button says what is missing when it cannot save yet.
6. In a job row, choose **Free-hand** as the source and pick the placement.

{% include figure.html src="/assets/imgs/v3/simulator-freehand.png" alt="The free-hand placement editor: E1+ and E1- placed on the left side of ernie's head, with their coordinates filled in the table" caption="Two positions placed. The selected row (E1-) is labelled in the pane, and its dot carries a ring." class="figure--wide" %}

## Good to know

A placement belongs to the head model it was placed on: its coordinates are that subject's millimetres, and on another head they would land somewhere else on the scalp without any error. So it is saved with that subject, a job row offers only its own subject's placements, and a plan step or an agent request that would run one placement on more than one subject is refused with *a free-hand placement belongs to one subject*. The same holds for a flex result's optimised (XYZ) positions. To simulate a similar placement on another subject, place it on that subject's head.
