---
layout: wiki
title: Electrode mapping
permalink: /wiki/electrode-mapping/
---

Electrode mapping moves free electrode positions, such as a [flex-search]({{ site.baseurl }}/wiki/flex-search/) result, onto distinct sites of an EEG net, so you can deliver the montage with a real cap. You need it whenever the positions you want are not net sites.

It uses the Hungarian algorithm (linear sum assignment) to make the total distance moved as small as possible. Distances are straight-line millimetres.

<span id="overview"></span>

## In the application

Three routes map positions onto a net:

1. **Simulator**: in a job row, choose Source ▸ **Flex result**, the run, then a net in **Placement**. The positions are mapped onto that net and saved in the run folder as `electrode_mapping_<net>.json`. **Optimised (XYZ)** keeps the free positions. See [Simulator]({{ site.baseurl }}/wiki/simulator/#montage-sources).
2. **Flex-search**: **After the search ▸ Run simulation with mapped electrodes** maps the winning placement onto the net (SimNIBS's own step) and simulates it. It writes the same `electrode_mapping_<net>.json`, so the Simulator reuses it. See [Flex-search]({{ site.baseurl }}/wiki/flex-search/).
3. **Results**: **Evaluated candidates ▸ Use in Simulator**, then a net in **Placement**, snaps a Flex candidate to distinct cap sites and keeps its currents and electrode settings. The view shows the original positions hollow, with dashed links to the sites (straight-line mm); choosing **Optimised (XYZ)** again restores the recorded positions. Nothing is saved. The candidate's metrics describe its original positions: evaluate a snapped montage with a new simulation.

<span id="from-python"></span><span id="input-format"></span><span id="electrode_positionsjson"></span><span id="eeg-net-csv"></span>

<details markdown="1">
<summary>In a script</summary>

To simulate a flex-search result on a net, as the Simulator does (the mapping is made and saved the first time):

```python
from tit import get_path_manager
from tit.sim import SimulationConfig, run_simulation
from tit.sim.montage_sources import resolve_flex_montage

pm = get_path_manager("/path/to/your/project")
montage = resolve_flex_montage(
    pm, "ernie", "motor_mean", "mapped", eeg_net="GSN-HydroCel-185.csv"
)
run_simulation(SimulationConfig(
    subject_id="ernie", montages=[montage], intensities=[1.0, 1.0]
))
```

`"motor_mean"` is the flex-search run's name. `"optimized"` instead of `"mapped"`, without a net, keeps the free positions.

To map positions yourself:

```python
from tit.tools.map_electrodes import (
    load_electrode_positions_json,
    read_csv_positions,
    map_electrodes_to_net,
    save_mapping_result,
    log_mapping_summary,
)

opt_pos, ch_arr_idx = load_electrode_positions_json("flex-search/<run>/electrode_positions.json")
net_pos, net_labels = read_csv_positions("m2m_ernie/eeg_positions/GSN-HydroCel-185.csv")
result = map_electrodes_to_net(opt_pos, net_pos, net_labels, ch_arr_idx)
save_mapping_result(result, "flex-search/<run>/electrode_mapping_GSN-HydroCel-185.json",
                    eeg_net_name="GSN-HydroCel-185.csv")
log_mapping_summary(result)    # per-electrode distances, via the tit.tools logger
```

`save_mapping_result` needs an explicit output path; the `eeg_net` key only appears in the JSON when `eeg_net_name` is given. Saved in the run folder as `electrode_mapping_<net>.json`, as here, the mapping is offered for that net in the Simulator.

It reads two files. `electrode_positions.json` holds the positions and, for each, its channel and which of that channel's two electrodes it is, both counted from 0 (shortened here to one channel):

```json
{
  "optimized_positions": [
    [-85.61, -29.0, -8.56],
    [72.81, -44.38, -16.95]
  ],
  "channel_array_indices": [
    [0, 0],
    [0, 1]
  ]
}
```

The net is a CSV in the SimNIBS layout, the format of the nets in `m2m_<id>/eeg_positions/`: `Type,X,Y,Z,Name[,…]`. Only rows of type `Electrode` are sites to map onto; a header, the reference electrode and fiducials are skipped:

```csv
Type,X,Y,Z,Name
Electrode,-85.5,-28.9,-8.4,E1
ReferenceElectrode,0.0,85.0,0.0,REF
```

</details>

<span id="output-format"></span>

<details markdown="1">
<summary>Files it writes</summary>

Routes 1 and 2 write `electrode_mapping_<net>.json` in the run folder, `derivatives/SimNIBS/sub-<id>/flex-search/<run>/`. Distances are in mm (shortened here to one channel):

```json
{
  "optimized_positions": [
    [-85.61, -29.0, -8.56],
    [72.81, -44.38, -16.95]
  ],
  "mapped_positions": [
    [-85.5, -28.9, -8.4],
    [72.9, -44.5, -17.1]
  ],
  "mapped_labels": ["E1", "E2"],
  "distances": [0.22, 0.21],
  "channel_array_indices": [
    [0, 0],
    [0, 1]
  ],
  "eeg_net": "GSN-HydroCel-185.csv"
}
```

</details>

## Good to know

### Mapping distance and target depth {#mapping-distance-and-target-depth}

{% include figure.html src="/assets/imgs/flex-search/mapping_distance.png" alt="Mean mapping distance per subject for three targets: right hippocampus, left insula and a sphere, with the mean and spread of each" caption="Distance the electrodes moved, 37 subjects." class="figure--paper" width="560" %}

Mapping distance grows with target depth. Mapping flex-search positions onto the inner 185 electrodes of the GSN-HydroCel-256 net moved electrodes 11.74 ± 5.33 mm for the hippocampus, against 7.30 ± 1.38 mm for the insula and 8.01 ± 1.43 mm for spherical ROIs. Deep targets favour widely separated electrodes low on the head, where net coverage is sparse. _Data from the supplementary information of the [TI-Toolbox reference](<https://www.brainstimjrnl.com/article/S1935-861X(25)00418-8/fulltext>)._

### Net density and field strength {#eeg-net-density-impact-on-optimization-performance}

{% include figure.html src="/assets/imgs/other/net_density_impact.png" alt="Mean TImax in the left insula for optimised positions and after mapping onto 10-5, 10-10 and 10-20 nets, one line per subject" caption="Mean TImax in the left insula, one line per subject." class="figure--paper" width="600" %}

For the left insula, mapping fully optimized positions onto denser or sparser nets lowered the mean TImax in the ROI by 1.3 % on a 10-5 layout, 4.4 % on 10-10 and 16.1 % on 10-20. The sparser the net, the further the electrodes move from where the search put them. _Data from the supplementary information of the [TI-Toolbox reference](<https://www.brainstimjrnl.com/article/S1935-861X(25)00418-8/fulltext>)._
