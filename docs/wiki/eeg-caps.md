---
layout: wiki
title: EEG caps
permalink: /wiki/eeg-caps/
---

Pre-processing puts every cap below on the subject's head automatically: when charm builds the head model, it fits all twelve to the scalp. There is nothing to turn on; pick any of them in the [Simulator]({{ site.baseurl }}/wiki/simulator/) or the optimizers.

{% include figure.html src="/assets/imgs/eeg-caps/eeg-caps-on-ernie.png" alt="The twelve EEG caps that come with TI-Toolbox, each fitted to ernie's head and drawn from the front left and above, with the electrode count and source under each cap's name" caption="The twelve caps as pre-processing fits them to ernie's head. Only electrodes on the near side are drawn; the ring marks Cz, or the electrode nearest to it." class="figure--wide" %}

## Caps included {#caps-the-image-ships}

| Source | Caps (electrodes, with the reference) |
|---|---|
| TI-Toolbox | GSN-HydroCel-128 (128), GSN-HydroCel-185 (183), GSN-HydroCel-256 (256), BioSemi-64-10-10 (64), BioSemi-128-A1 (128), BioSemi-256-A1 (256) |
| SimNIBS | EEG10-20_Okamoto_2004 (19), EEG10-10_Cutini_2011 (61), EEG10-10_Neuroelectrics (63), easycap_BC_TMS64_X21 (64), EEG10-10_UI_Jurak_2007 (76), EEG10-20_extended_SPM12 (343) |

EEG10-20_extended_SPM12's 343 include four second names, for T7, T8, P7 and P8. Each fitted cap is a file in the head model, `m2m_<id>/eeg_positions/<cap>.csv`.

## Bring your own cap {#add-your-own-cap}

The optional **EEG caps** panel fits your own cap to an existing head model, without re-running charm. Turn it on under [optional tools]({{ site.baseurl }}/wiki/extension/) first.

### Apply a cap

1. Press **Add MNI cap…** and choose a CSV in MNI millimetres, one electrode per row: `Electrode,x,y,z,name`. It is stored in the project, in `code/ti-toolbox/eeg_caps/`; its name must differ from the caps above.
2. Pick a subject, tick the cap and press **Apply selected**. It takes a few seconds, and the cap then appears in the Simulator and the optimizers.

The panel can also put an included cap on a head model that lacks it, such as one built outside TI-Toolbox.

### Inspect a net

Click a cap to see it on the subject's scalp, with each electrode's spacing and distance to the scalp. A warning marks electrodes closer than 2 mm, the sign of a file in the wrong coordinate space. **Compare with** draws a second cap beside it.
