# Performance measurements

[TESTING](TESTING.md) owns correctness checks and verification receipts;
[CONTRIBUTING](../../CONTRIBUTING.md) owns setup. This page contains performance and resource
measurements only. Add a measurement when it informs a decision; include the source/image,
dataset, cache state, command or procedure, and limitations needed to repeat it.

Unless stated otherwise, these historical measurements used an Apple M2 host with an amd64
container under emulation and Dataset 000/sub-ernie. They are not current-build guarantees or
native-platform predictions. Local ignored receipts may expire; retain the configuration when
refreshing a benchmark. Never compare a warm cache with a first-ever load without labeling both.

## Target preview preparation — 2026-09-09

Dataset 000/sub-101, T1 grid 240×512×512 at 0.8×0.5×0.5 mm, same amd64 dev container
under emulation. Baseline source `bd71ec02`; improved implementation uses compact display anatomy,
cropped targets and a cached display-grid MNI deformation. These timings measure API preparation,
not the time from opening the page to a rendered frame.

| Request/cache state | Before | After |
|---|---:|---:|
| First subject-space sphere | 24.34 s | 2.62 s |
| First MNI volume mask, uncached registration | 126.37 s | 17.22 s |
| Different MNI mask, registration cached | — | 0.398 s |
| Identical MNI mask, target cached | — | 0.005 s |

Repeat authenticated `POST /api/scene/target-preview` requests with the same subject, mask and
space, timing the first request separately from repeated requests and a second mask. Use a copied
project with an empty target-preview cache for cold measurements. The first MNI request reads a
417 MB compressed registration; later masks share its compact deformation. MNI previews sample
the display grid; calculations retain the original mask and registration. A target below preview
resolution reports that limitation instead of silently displaying an empty selection.

A separate headless Chromium probe with the in-app Tetravox embed already initialized measured
1.27 s for a sphere request through `loaded`, then 0.28 s after changing radius from 10 to 11 mm.
Anatomy was cached on disk, and the second load retained its dataset ID. This confirmed reuse,
not cold-start browser performance. It cannot be repeated: the embed has since been retired, and
the run-page panes draw with the app's own renderer.

## Progressive viewer loading (retired embed) — 2026-09-09

One before/after observation on the same six-volume selection, 149.07 MB compressed, in the
in-app Tetravox embed. The embed has since been retired and the Viewer hands scenes to the native
TetraVox, so this measurement cannot be repeated; it is kept as a historical record.

| Measurement | Before | After |
|---|---|---|
| First visible layer | 9.211 s | 4.124 s |
| All six layers visible | 9.211 s | 4.800 s |
| Add four volumes after two loaded | — | Four new raw-file requests; original dataset IDs retained |

It was taken by opening the six-volume composition, recording elapsed time and adopted layer
count from Open through final load, then beginning with two volumes and adding the remaining four
while recording raw-file requests. Receipts: `dist/internal/tetravox-six-volume-{baseline,progressive}.json` and
`tetravox-incremental-receipt.json`. Local embed source:
`3b16a47ec1235640f5f392f71a609cc80dce75ed`, archive SHA-256
`298e9247e0ed55ec3e36780ceea7c0f5b2ed65760e6f46cc3e2390e5f8e37048`.
This is not a controlled cross-platform benchmark or evidence of an updated baked image.

## Scene and catalog performance — 2026-09-04–07

Use the [real e2e procedure](TESTING.md#hidden-end-to-end-tests), particularly
`desktop/tests/e2e/real/scene-electrodes.spec.ts` and `scene-atlas-border.spec.ts`, to refresh pane
measurements on the same anatomy. For API measurements, time repeated authenticated requests
with the same input and record separately the first response and subsequent responses.

| Measurement | Observation |
|---|---|
| Reference mesh read in container | 184 MB; 847,165 nodes / 5,899,838 elements; 1.7 s |
| Packaged guide with TVSC1 labels | 18.44 MB; 8.4 s build; per-surface budgets 150k triangles / 3 MB |
| Real native pane first paint, warm | 91–219 ms |
| Orbit, 222,434 triangles | About 122 fps; 0.10–0.20 ms CPU/frame |
| Overview, five subjects / 25 optimization runs | 3.4 s cold; 0.12–0.14 s warm |
| Viewer selection resolution | Previously 16.4 s; about 14–28 ms with persisted statistics/cache; first-ever resolve remained about 10.2 s |

Overview's cold cost was manifest parsing. Viewer statistics use full data and persist by file
size/mtime; a new process is not necessarily a cold cache. Scene timing is not scientific validation.

## Blender memory and output size — 2026-09-08

A full-net `ernie/L_Insula` export produced a 69,387,270-byte scene with 378 objects, 185 meshes,
668,092 base vertices and six cameras. The successful capped run used 12 GiB RAM plus about
1 GiB swap; this is not an uncapped peak. Earlier 3 and 8 GiB attempts were OOM-killed.
The resulting montage reservation is 16 GiB; lightweight exporters retain a separate budget.

Repeat through the real montage job with the saved subject/configuration and a recorded container
memory limit. `tests/test_blender_process_boundary.py` with `TIT_TEST_BLENDER_BIN` checks actual
Blender export/reopen, but its small fixture does not reproduce full-net memory consumption.
Scientific preparation and Blender run in separate supported dependency environments.

## Historical image size — 2026-09-09

For source `e3bee214cea67be1f0867b74aceaf9c718c9eaf3`, image
`sha256:56faec6cecce2c1645a8895f75d01ff2125eb006abb6b9152e03704573e8b0c9`,
`docker image inspect` reported `.Size = 2,403,717,605` bytes and `docker image ls` displayed
9.27 GB. Receipt: `dist/internal/image-receipt-before-security.json`.

Repeat both commands against the explicitly identified candidate; Docker local size/accounting
and compressed registry transfer are different metrics. These numbers precede subsequent fixes
and cannot be quoted as current download requirements. Registry transfer size remains unmeasured.

## Historical real-job duration — 2026-09-09

The same earlier baked candidate completed the simulation/analyzer pipeline in 16.7 minutes and
an EEG forward job in 727.9 s. Receipt: `dist/internal/real-final-baked-receipt.json`.
The simulation/analyzer duration came from the `pipeline.spec.ts` real spec, which left with the
pipeline canvas on 2026-09-13, so it cannot be repeated as measured. Repeat the forward-job timing
with the `desktop/tests/e2e/real/source.spec.ts` real spec, a copied project, the same recorded
configuration and an idle queue. Run one FEM workload at a time under emulation.
These are workflow durations, not latency guarantees or certification of later security changes.

## Native Apple Silicon FastSurfer acceptance — 2026-09-10

The managed FastSurfer 2.5.4 runtime completed a Docker-owned preprocessing job on the maintainer's Apple Silicon Mac in 80.1 seconds, including native handoff and derived NIfTI conversion. This used a 1 mm resampling of subject 101's T1 (193 × 257 × 257 input), MPS inference, CPU aggregation, batch size 1 and 10 threads. It is an integration fixture timing, not a full-resolution performance claim.

Job `fce5d3e9307d48b5` used the isolated `tit-native-acceptance` container and the current source checkout. The hidden Electron test declined then accepted native consent and reran managed installation before submission. Output under `derivatives/fastsurfer/sub-nativeMetalSmokeB20260910` was readable on both host and container: 256³ voxels, 96 label values and 1,285,285 nonzero voxels. Container-side comparison verified exact voxel equality and matching affine between MGZ and derived NIfTI. The generated label sidecar was present. These checks validate transport and conversion, not anatomical segmentation quality.

Reproduce with the opt-in script in [TESTING](TESTING.md#native-fastsurfer-acceptance), a new test subject and `TIT_NATIVE_TEST_INPUT` set to the same resampled fixture. Test inputs and receipts are retained in the project. A separate full-resolution cancellation run verified termination of the native process group after the Docker requester stopped.

## 2026-12-17 — Flex non-ROI observation re-measured, ernie volume smoke

The same `dev/flex_candidate_benchmark.py` configuration as 2026-09-13 below (ernie, subject-space
sphere (-35, -20, 50) mm r 15 mm GM volume, `max_TI`, 2 mA, 10 mm electrodes, two CPUs, one warm-up
plus three trials, the observed leg reusing the baseline's parameters), on branch
`fix/candidate-panel` (e9efeafd), in `idossha/ti-toolbox:pre-test` as `linux/amd64` emulated on the
maintainer's Apple Silicon Mac, legs run one after the other with nothing else running.
14,303 target samples; the observed leg added 1,323,264 complementary GM samples.

| Measurement | Target only | Non-ROI observed | Change |
|---|---:|---:|---:|
| Median warm evaluation | 1.162 s | 1.652 s | +42% |
| Setup | 310.9 s | 284.5 s | −8% (order/emulation noise) |
| Process peak RSS | 5,274,088 KiB | 5,777,440 KiB | +9.5% |
| Potential solves per evaluation | 2 | 2 | unchanged |

All four objectives were identical (−0.237644) and every candidate valid. Per-evaluation cost again
exceeds the 20% bar set for a Flex form control, so `observe_background` stays a scripting option.
Three samples under emulation: the size of the increase is uncertain, its sign is not.
Receipts: project `000` → `code/ti-toolbox/observe-background-overhead-20261217/{baseline,observed}/benchmark.json`.

## 2026-09-13 — Flex non-ROI observation, ernie volume smoke

Explicitly invoked `dev/flex_candidate_benchmark.py` in the existing Linux development container
(Python 3.11.14), serial fresh processes, two CPUs, scalar conductivity, `max_TI`, 2 mA per carrier,
10 mm circular electrodes. Subject-space sphere: (-35, -20, 50) mm, radius 15 mm, GM volume.
15,466 target samples and 1,324,563 complementary GM samples. One warm-up plus three measured trials;
small parameter perturbations retained the same discrete electrode footprint. This is a bounded
fixed-placement overhead measurement, not independent-search convergence evidence.

| Measurement | Target only | Non-ROI observed | Change |
|---|---:|---:|---:|
| Median warm evaluation | 0.6654 s | 1.3969 s | +109.9% |
| Setup | 104.74 s | 161.32 s | +54.0% |
| Process peak RSS | 5,534,400 KiB | 6,053,384 KiB | +9.4% |
| Potential solves per trial | 2 | 2 | unchanged |

All four objectives matched exactly and all four candidates remained valid. The 10% evaluation-time
budget failed; the 20% peak-memory budget passed. `observe_background` therefore remains opt-in.
Surface ROIs, searched ratios, varied placements and other heads remain unbenchmarked; these numbers
must not be generalized to them. No AUC was computed. Process peak RSS includes preparation.

Local receipts: project `000` → `code/ti-toolbox/candidate-observation-20260913-166c7a/`,
`baseline-final/benchmark.json` and `observed/benchmark.json`. Both record the patched optimizer SHA256
`5fffac207894bf3e5e207ef15d0f62cd7fca62f2928b0050a833f3c0b9b8036c`, configuration and saved parameters.
The receipts contain local subject paths and are not published as repository fixtures. Reproduce in
new output folders using the script's two-command example and the same subject/configuration.

### Actual threshold-free search and selected-candidate FEM

On the same target, a deliberate DE smoke (`seed=17`, `maxiter=1`, `popsize=1`, no polish)
made 16 evaluations: three valid placements and 13 rejected placements, with six potential solves.
The accepted contrast was 0.78227548. Solver status was `success=false`, maximum iterations exceeded;
a valid returned candidate is not convergence. Another candidate had a higher target mean
(0.37659901 V/m versus the winner's 0.20953420 V/m), demonstrating the intensity/contrast trade-off.

The live candidate list/detail endpoints returned HTTP 200. The standard Simulator SESSION matched
the saved centres, orientations, signed currents, dimensions and layers, then completed two serial
remeshed carrier solves and cortical mapping in 366.46 seconds. Finite fields were verified, with
identical GM mesh nodes/connectivity across carriers. Independently reduced final TI fields gave:

| Metric | Online estimate | Remeshed SESSION | Difference |
|---|---:|---:|---:|
| Target mean, V/m | 0.20953420 | 0.21860216 | +4.33% |
| Non-ROI p95, V/m | 0.26785219 | 0.27620445 | +3.12% |
| ROI mean / non-ROI p95 | 0.78227548 | 0.79145055 | +1.17% |

These are observations, not an accepted numerical-equivalence tolerance. SimNIBS reported electrode
flux-magnitude calibration differences of 9.6% and 3.5%; its code subsequently rescales potentials
using the requested current divided by mean electrode flux. This diagnostic is not the linear-solver
residual or proof of exact per-electrode flux equality. No solver settings were changed to hide it.

The test intentionally bypassed TI-Toolbox's full postprocessing runner, which can rewrite the
original subject's cached T1 MNI image. Thus full job orchestration, Analyzer workflow and repeated-seed
convergence remain unproven. This run predates the new mesh-digest recording guard and was explicitly
labeled unverified for historical mesh identity; the guard itself has synthetic change-detection tests.
The installed runtime was not replaced: the harness loaded the checkout integration in its process.

Local run: `derivatives/SimNIBS/sub-ernie/flex-search/validation-20260913-166c7a/` in project `000`.
Original receipts preserve effective-budget omissions in the early harness configuration;
`validation_run_meta.json` records the actual one-iteration options rather than rewriting history.
Replay receipts: `code/ti-toolbox/candidate-observation-20260913-166c7a/replay-v1/`.
(The one-off `dev/flex_candidate_replay.py` validation script was removed on 2026-09-17; the benchmark script above remains.)

## K≥2 envelope maximum: numba kernel vs NumPy vs the old sweep — 2026-10-26

`idossha/ti-toolbox:v3.1.2` (numba 0.64.0, NumPy 2.3.5) as amd64 under emulation on the M2 host,
which other jobs were loading (load average 20–70), so only same-run ratios mean anything: old and
new ran alternately, one process at a time, best of 3 after a warm-up call (compile or cache load
excluded). Fields: seeded Gaussian directions with log-normal magnitudes, 4,000 elements per K.
"Old" is `get_TI_vectors` with the `_mti_kernel` numba sweep from `chore/dead-code-removal`
(4778c014); "new" is `envelope_max` on `feat/calc-envelope-numba`.

| µs per element, 1 numba thread | K=2 | K=3 | K=4 |
|---|---:|---:|---:|
| old numba sweep (192 directions + refine) | 5.7 | 5.6 | 5.7 |
| new numba kernel (eigen-branch root-find) | 24.1 | 26.7 | 27.2 |
| new NumPy path (kernel off) | 202 | 256 | 331 |

End to end, `MExSearchEngine.compute_mti_field` on a synthetic float32 leadfield (19 electrodes
+ reference, 200,000 elements all in GM, ROI 2,000), 5 candidates after a warm-up, two rounds:

| s per mex candidate (200k elements) | all numba threads | 1 thread |
|---|---:|---:|
| main before the envelope API (numba sweep) | 0.18–0.22 | 1.18–1.19 |
| new numba kernel | 0.71–0.74 | 4.24–4.49 |
| new NumPy path | 36.6 | — |

Kernel profile (1 thread, 3,000 random K=2 elements): 21.96 µs per element in all, 13.07 µs with
the root-find and Newton polish switched off (the 34-point grid's eigen-solves and the
safeguards), 15.53 µs with only the root-find off; one cold Jacobi solve is ~0.31 µs. The grid's
34 eigen-solves per element are the floor of this algorithm; the old sweep evaluated 192 fixed
directions with no eigen-solve, which is why it was faster and why it fell up to 15 % short on
real grey matter. On W0's 2 × 200,000 real sub-101 grey-matter elements the kernel ran 3.9–4.2
µs/element (all threads) against 209–215 µs for NumPy and agreed with it to 4.8e-14 relative.

Repeat: run `envelope_max` (and, from a copy of 4778c014's `tit/`, `get_TI_vectors`) on the same
seeded fields in separate `simnibs_python` processes with `NUMBA_NUM_THREADS=1`, alternating old
and new. The NumPy path was deleted on 2026-10-27 (numba is a hard dependency); its rows are
reproduced from `feat/calc-envelope-api` at 1b2f629c with `tit.calc._sphere_kernel = lambda: None`.
Accuracy is pinned by `tests/test_calc.py` and `tests/numerical/test_calc_kernel.py`, not by this
page.

## Carrier focality in Ex/mEx, and hf_peak by sign enumeration — 2026-10-29

Apple M2 host, **native** (repo `.venv`, Python 3.11, NumPy 2.x, numba), not the emulated image;
best of 5–9 calls after a warm-up, two alternating rounds of old and new. Fields: seeded Gaussian
channel fields. "Before" is `tit/` of `3767f476` exported with `git archive`; "after" is
`feat/hf-focality`.

| `tit.calc.hf_peak` per call | 2 channels | 4 channels |
|---|---:|---:|
| `envelope_max` on the same fields, 300,000 elements | 46 ms | 0.70–0.81 s |
| `hf_peak`, zonotope vertices (before) | 11 ms | 0.42–0.44 s |
| `hf_peak`, every sign pattern (after) | 11 ms | 30 ms |

Per 16,384 elements, sign enumeration against the zonotope vertices: 0.4 vs 9.1 ms at 3 fields,
1.0 vs 20 ms at 4, 24 vs 160 ms at 8, 107 vs 310 ms at 10, 506 vs 575 ms at 12; `hf_peak`
enumerates up to 8 fields, where its `(patterns, chunk, 3)` work arrays stay under ~80 MB (70 MB measured at 8 fields per 16,384-element chunk).

End to end, `ExSearchEngine.compute_ti_fields` (one split) and `MExSearchEngine.compute_mti_field`
on a synthetic float32 leadfield (20 electrodes, 200,000 elements all in GM, ROI 2,000), with
`simnibs.utils.TI_utils.get_field` replaced by its arithmetic:

| per candidate | before | after (with `HFpeak_Focality`, `TI_Selectivity`) |
|---|---:|---:|
| Ex | 36.7–37.1 ms | 46.0–47.1 ms |
| mEx | 0.53–0.54 s | 0.55–0.60 s |

The Ex increase is the extra pass over the two channel fields (`_stack`'s float64 copy and check,
3.5 ms, plus `max(|E1+E2|, |E1-E2|)`, 5 ms, at 200,000 elements); the closed-form K=1 envelope
it sits next to is cheap, so the relative cost is large. Repeat by timing those calls on the same
seeded fields in separate processes, once per `tit/` tree on `sys.path`. Accuracy is pinned by
`tests/test_calc.py` and `tests/test_ex_carrier_focality.py`, not by this page.

## TI simulation outputs: one in-process central surface vs overlays + msh2cortex — 2026-10-30

sub-ernie (Dataset 000 `m2m_ernie`), montage AF3-PO10 / AF4-Oz on `EEG10-10_UI_Jurak_2007.csv`,
1 mA per channel, scalar conductivity, defaults otherwise (`TI_max`, `hf_peak`, `hf_rms`, no
NIfTIs, fsaverage projection on), `idossha/ti-toolbox:v3.1.2` emulated (amd64 on Apple Silicon),
one container at a time, `tit/` bind-mounted from the branch before and after the change.
Timings from the run's own `Simulator_*.log` timestamps; sizes from `ls -l` of every file under
the montage folder.

| | before (map_to_surf + msh2cortex) | after (`central_surface`) |
|---|---|---|
| surface overlays (SimNIBS, inside the solve call) | 291 s | — |
| `msh2cortex` | 224 s | — |
| central surface incl. `TI_normal` | (in the 22 s after the solve) | 90.6 s |
| whole run (wall) | 1011 s | 731 s |
| files in the montage folder | 53 | 17 |
| bytes | 1,519,895,618 | 1,251,545,498 |

Reproduce: `docker run --rm --platform linux/amd64 --entrypoint bash -e PYTHONPATH=/ti-toolbox
-v <checkout>/tit:/ti-toolbox/tit:ro -v <project>:/mnt/proj -v <cfg>:/cfg:ro
idossha/ti-toolbox:v3.1.2 -c 'simnibs_python -m tit.sim /cfg/sim.json'` with a config naming
that montage, once per checkout.

## A network's figure and scene — 2026-11-05

Dataset 000/sub-CHN, the amd64 dev container under emulation on the Apple M2 host, `idossha/ti-toolbox:v3.1.3` with the
checkout mounted, each job submitted from the Networks tab at Fast preview (four panels of 800x800 at 8 samples). Peak is the
job's `rss_peak` and time its `started_at` to `finished_at`, from `status.json`; repeat with
`desktop/tests/e2e/real/network-figures.spec.ts`, which writes them to `figures-results.json`.

| Network | Streamlines drawn | Colour | Peak | Time | `network.blend` |
|---|---:|---|---:|---:|---:|
| `2_regions_to_4_regions_v3` | 552 | TI_max / direction | 3.55 GB | 71 s | |
| `posterior_thalamocortical` | 1,407 | TI_max with scene / direction | 3.69 / 3.72 GB | 96 s | 10.84 MB |
| `interhemispheric_cortical` | 3,716 | TI_max / direction | 4.47 / 5.00 GB | 244 s | |
| `basal_ganglia_cortical_v3` | 8,000 of 19,035 | TI_max with scene | 4.89 GB | 272 s | 18.67 MB |
| `posterior_tc` | 1,598 | direction | 4.28 GB | 108 s | |
| `posterior_tc`, its turntable alone (96 frames, 960x540 at 6 samples) | 1,598 | direction | 5.30 GB | 50 min | |

One run in both colours, 2026-11-06, `d8203f4d`, the same procedure, four 800x800 panels per figure, on the host while it was in other use:

| Network | Streamlines drawn | Colours | Peak | Time | `network.blend` |
|---|---:|---|---:|---:|---:|
| chosen by connection | 552 | TI_max and direction | 4.07 GB | 169 s | |
| the same, one colour | 552 | TI_max | 3.54 GB | 109 s | |
| `posterior_thalamocortical` | 1,407 | TI_max and direction | 4.61 GB | 245 s | 10.84 MB |
| `interhemispheric_cortical` | 3,716 | TI_max and direction | 4.43 GB | 709 s | |
| `basal_ganglia_cortical` | 8,000 of 19,035 | TI_max and direction | 4.97 GB | 724 s | 18.67 MB |

A colour renders one after the other and the first's scene is released, so the peak grows by about 0.5 GB and stays under the 6 GB claim. Of
the one pair measured in one sitting, a second colour costs 55 % of the time of the first, since the tractogram, setup and shell are read once. The times
are not comparable across sittings: the 709 and 724 s ran while the host was busy. A turntable in both colours and Final quality were not measured.

Before this form, with two 960x640 stills, the same 1,407 and 8,000 peaked at 3.93 and 4.13 GB, so the 6 GB claim of a network's
render (`TRACT_RENDER_MEM_GB`) still holds at preview. Final quality (four 2000x2000 panels at 32 samples) was not measured, then or
now. `blend_size_mb`'s 9 MB plus 1.2 kB per streamline is a line through the two scenes above, for the Plan's "about"; a network's
fibre length and its shell move it. The assess job the render may wait for peaks near 6 GB by itself when it
measures the whole tractogram (5.9 to 6.15 GB; 6.9 GiB on sub-001, 2026-12-27, in 185 to 206 s). One network of sub-001 (1,363
streamlines) peaked at 2.8 GiB in 28 to 33 s, and one of 115 streamlines at 1.7 GiB in 12 to 13 s, the same day.

## Whole-cortex scenes, cold and warm — 2026-11-07

Dataset 000, this Mac, `idossha/ti-toolbox:v3.1.3` with the checkout mounted, emulated amd64. Before is commit 63e408ec, after the commit of the same date's decision. Build times are `build_surfaces` and `build_labels` called in one process with `simnibs` imported. Pane times are Playwright against a real server, from the click to the frame with the subject's cortex; a fresh profile refetches, a second launch revalidates by ETag. Transfer through the Docker port dominates and varies with the machine, so ranges are all the runs.

| sub-CHN (983,040 triangles), DK40 | Before | After |
|---|---|---|
| Cold `build_surfaces` | 4.71 s | 2.78 s |
| Cold `build_labels` | 19.65 s (mode filter 16.55 s) | 1.46 s (0.69 s) |
| Mode filter alone, same output | 11.7–12.5 s | 0.69 s |
| `gm` payload | 17.69 MB | 17.69 MB |
| DK40 labels payload | 6.88 MB | 0.98 MB |
| Cache for the two parts and one atlas, on disk | 59.3 MB | 19.9 MB |
| Fresh profile, to cortex drawn / labelled | 2.0–6.7 s / the same | 0.35–2.3 s / the same |
| Second launch, to labelled | 0.33 s | 0.23–0.66 s |
| Longest main-thread task while loading | 72 ms | 71 ms |
| Orbit | 120 fps | 120 fps (display cap) |

| MNI | Before | After |
|---|---|---|
| Pane on opening | CIT168 blocks, 47,298 triangles | Harvard-Oxford on the midlayer, 513,364 triangles |
| Fetched on opening | 3.1 MB, plus 4.9 MB of Ernie guide discarded | 11.8 MB |
| Switch of space, to cortex drawn | 0.5–1.1 s | 0.26–0.39 s |
| Switch to Harvard-Oxford cortical | 0.34–0.38 s (2.6 MB) | under 20 ms (labels cached) to 40 ms (0.5 MB) |
| Orbit | 120 fps | 120 fps |
| Regions clickable | 5 atlases | 7 atlases |
| `sub-MNI152` as a subject: cold `build_surfaces` | 2.89 s | 1.60 s |

| Packaged | Before | After |
|---|---|---|
| Ernie guide | 21 MB, `gm` 145,402 triangles with 3,370 boundary edges | 21 MB, `gm` 617,574 triangles, closed |
| MNI guide | 25 MB, `gm` 145,184 triangles with 2,412 boundary edges | 31 MB, `gm` 513,364 triangles, closed |
| Guide fetched by a subject's pane before the subject's manifest | 4.9 MB, then discarded | 0 |

Region borders in the pane's own pixels (`atlas-borders.spec.ts`, 1600x1000 window): sub-CHN DK40 53 islands, 1.74 % teeth, unchanged; MNI Harvard-Oxford cortical 100 islands, 2.98 % teeth.

## First load of a catalog list — 2026-11-07

Dataset 000, this Mac, `idossha/ti-toolbox:v3.1.3` with the checkout mounted read-only, emulated amd64. A fresh server for each row, so each first call pays for its own imports. `first` and `again` are `curl` totals for two consecutive calls; memory is the server's VmRSS after the first. Before is commit 66d041d7; after is the commit of the same date's decision.

| Route | First, before | First, after | Again, after | VmRSS before → after |
|---|---|---|---|---|
| `/api/catalog/montages` | 10.06 s | 0.025 s | 0.005 s | 467 → 143 MB |
| `/api/catalog/rois?subject=ernie` | 7.03 s | 0.068 s | 0.020 s | 468 → 144 MB |
| `/api/catalog/flex-runs?subject=ernie` | 1.27 s | 0.074 s | 0.020 s | 197 → 144 MB |
| `/api/catalog/overview` | 2.96 s | 1.87 s | 1.83 s | 197 → 144 MB |
| `/api/catalog/project-summary` | 0.24 s | 0.24 s | 0.08 s | unchanged |
| `POST /api/plan/mex` (ernie, two combinations) | 2.73 s | 0.038 s | 0.004 s | 467 → 139 MB |

The `plan/mex` row was measured later the same day, before 5da97eac and after the mEx decision, on a restarted server with the file cache warm.

Overview's remaining 1.8 s is on every call, so it is not an import: a profile of `build_overview` spends it listing directories and resolving paths (`subject_ids` 42 times, `is_within` about 2,000 times) and reading ex-search CSVs (`ex_runs` 14 times).

In the app, offscreen (a temporary real spec on a fresh server, Electron at 1280x800), from clicking **Simulator** to the job table: 16.06 s before, immediately after connecting. After: 0.94–1.35 s immediately after connecting, while the first page's own requests are still in flight, and 0.16 s after 6 s of settling.

## Overview, every call — 2026-11-07

Dataset 000 as it is on this date, this Mac, `idossha/ti-toolbox:v3.1.3` with the checkout mounted, emulated amd64, Dataset 000 mounted read-only. Server A has the jobs folder replaced by a writable copy (so the job manager starts); server B leaves it read-only (so every call retries the manager and fails its prune). Each server restarted before its row; `curl` totals for `GET /api/catalog/overview`. Before is 5da97eac, after is the commit of the same date's decision. In-process is `build_overview` in the image, three calls after a warm-up.

| | First, before | Again, before | First, after | Again, after |
|---|---|---|---|---|
| Server A | 0.28 s | 0.24 s | 0.28 s | 0.11–0.12 s |
| Server B | 0.38 s | 0.31–0.33 s | 0.36 s | 0.19 s |
| In process | — | 0.25 s | — | 0.10 s |

The 1.83 s of the table above no longer reproduces on today's Dataset 000, which holds four ex-search runs (largest `final_output.csv` 3.8 MB). Before, reading those CSVs was 0.29 s of a 0.47 s profile (`_ex_best`, 62,816 rows); after, `ex_runs` is 0.04 s and the rest is `subject_ids` (42 calls, 0.10 s) listing and resolving subject folders.

