---
layout: wiki
title: Montage visualizer
permalink: /wiki/montage_visualizer/
---

The montage visualizer draws a montage's electrodes on a top-down EEG-cap diagram, so you can check at a glance where each channel sits. You do not run it yourself: it runs after every simulation on a supported net, writes a PNG next to the simulation's outputs, and the same picture is the cap figure in the [simulation report]({{ site.baseurl }}/wiki/reports/).

## TI and mTI {#simulation-modes}

Unipolar (standard TI) montages use **4 electrodes** arranged in **2 channels** and write one image per montage. Multipolar (mTI) montages use **8 or more electrodes** arranged in **4 or more channels** and are drawn as a single combined image.

<div class="figures">
{% include figure.html src="/assets/imgs/simulator/unipolar.png" alt="An EEG cap diagram with four ringed electrodes, two blue and two red" caption="Unipolar: channel 1 (E1+ `E034`, E1- `E020`) in blue and channel 2 (E2+ `E095`, E2- `E070`) in red, on the GSN-HydroCel-185 net." class="figure--paper" %}
{% include figure.html src="/assets/imgs/simulator/multipolar.png" alt="An EEG cap diagram with eight ringed electrodes in four colours" caption="Multipolar: four channels; channels 1 and 2 (blue and red) beat together, as do channels 3 and 4 (green and purple)." class="figure--paper" %}
</div>

## Where the picture goes {#output-location}

```
derivatives/SimNIBS/sub-{ID}/Simulations/{montage}/
├── TI/montage_imgs/{montage}_highlighted_visualization.png     # unipolar
└── mTI/montage_imgs/combined_montage_visualization.png         # multipolar
```

## Supported EEG nets {#supported-eeg-networks}

Every supported net is drawn on one diagram, `resources/amv/GSN-256.png`, through one of two label-to-pixel maps:

| Map           | EEG nets                                                                                                             |
| ------------- | -------------------------------------------------------------------------------------------------------------------- |
| `GSN-256.csv` | `GSN-HydroCel-185.csv`, `GSN-HydroCel-256.csv`                                                                       |
| `10-10.csv`   | `EEG10-10_UI_Jurak_2007.csv`, `EEG10-10_Cutini_2011.csv`, `EEG10-20_Okamoto_2004.csv`, `EEG10-10_Neuroelectrics.csv` |

Any other net has no map, so its simulations get no PNG: the log records a warning, and the simulation report lists the channels without a cap figure. That includes caps TI-Toolbox ships (`GSN-HydroCel-128`, `BioSemi-64-10-10`, `BioSemi-128-A1`, `BioSemi-256-A1`), `easycap_BC_TMS64_X21`, `EEG10-20_extended_SPM12`, caps you added yourself, and free-hand or flex-search XYZ montages, which have no net labels.

## Calling it directly {#calling-it-directly}

```python
from tit.tools.montage_visualizer import visualize_montage

visualize_montage(
    montage_name="my_montage",
    electrode_pairs=[["E034", "E020"], ["E095", "E070"]],
    eeg_net="GSN-HydroCel-185.csv",
    output_dir="/mnt/my_project/derivatives/scratch",
    sim_mode="U",          # "U" = one image per montage, "M" = combined image
)
```
