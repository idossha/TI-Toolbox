# Testing strategy and evidence

[CONTRIBUTING](../../CONTRIBUTING.md) owns setup and workflow; [ARCHITECTURE](ARCHITECTURE.md)
owns behavior, [BENCHMARKS](BENCHMARKS.md) performance, and [ROADMAP](ROADMAP.md) remaining
acceptance work. This file owns test layers, fixtures, commands and verification limits.

## Strategy

Run the smallest meaningful regression checks during implementation and the full gate for a release
candidate. A full gate includes desktop static/unit tests, host Python, real-library numerical tests,
repository guards, hidden mock e2e, relevant real-container workflows and a final normal build.
Workflow or packaging changes add their specialized checks. Report numbers, skips and unrun legs;
a local success does not establish hosted CI, security review or artifact acceptance.

| Layer | What it proves | What it cannot prove |
|---|---|---|
| Desktop units and static checks | UI/state logic, types, lint | Actual drawing, native shell or scientific execution |
| Host pytest | API, jobs, config, path logic with controlled fixtures | SimNIBS and other mocked library behavior |
| Container numerical tests | Independent numerical claims against real libraries | A complete production workflow unless explicitly executed |
| Mock Electron e2e | Integrated UI requests, layout/pixels, interaction | Real server/scientific outputs |
| Real e2e and smoke matrix | Actual container/API jobs and produced artifacts | Other datasets/platforms, or completion when only start/cancel ran |
| Packaged acceptance | Runtime assets and actual installer launch | A different source/image/package pairing |

## Daily CI and the local release gate

CircleCI keeps the existing required check names. `build-and-run-tests` runs the **entire host
Python suite**, coverage, documentation/build self-tests, route guard and contract guard in a
Python 3.11 VM environment, plus the agent-plugin MCP stdio tests (`unittest discover -s
agent-plugin/mcp`), the test-inventory guard and the host numerical leg (below). The host suite
excludes `tests/numerical`. `desktop-checks` runs all TypeScript checks, lint, Vitest units, the
docs search page test (`node --test docs/tests/search-results.test.mjs`), the `schema.d.ts`
drift diff (below) and a normal production build. Coverage is host coverage, not proof of real
scientific execution; `.coveragerc` exclusions are anchored statement patterns and every omit
carries its reason (`tests/test_coveragerc.py` fails on a pattern that hides a block header,
a dead omit or flag path, or any `ignore` list in `codecov.yml`). Image verification remains an
explicit `build_image` pipeline choice.

The mock-server Electron e2e suite (Playwright `--project=default`) has a CircleCI job,
`desktop-e2e-mock`, that runs only when a pipeline is triggered with the boolean parameter
`run_e2e_mock=true` (workflow `e2e_mock`; CircleCI's Trigger Pipeline, or the v2 API's
`POST /project/gh/idossha/TI-Toolbox/pipeline` with `{"branch": "main", "parameters":
{"run_e2e_mock": true}}`). It runs offscreen under Xvfb, after asserting that
`TIT_E2E_SERVER_URL`, `TIT_E2E_TOKEN`, `TIT_E2E_PROJECT_HOST` and `TIT_DATASET_000` are unset, so
only the mock server is reachable. Its JUnit report goes through `dev/check_junit.py --leg
e2e-mock`, whose allowlist names the three skips of the measured macOS run (2026-10-22: 364 tests,
361 passed, 7.8 and 9.0 min; the step's ceiling is 18 min). Every store step in every job runs with
`when: always`, so a red run keeps its JUnit report, traces and screenshots.
`tests/test_circleci_e2e_mock_job.py` pins the job: the guard (run in bash) fails when a real
server is configured, `check_junit` is the Playwright step's last and unswallowed command, and only
the parameter-gated workflow runs it. Real-server specs (`tests/e2e/real`) and the mock suite on
macOS (`dev/verify_release.py mock-e2e`) stay in the local release gate.

It is opt-in because it was red on every `main` push of 2026-10-22 (CircleCI #1249-#1262) for
reasons of the Linux executor, not of the app: on the 2-vCPU `ubuntu-2204` machine the suite runs
about 7x slower than on macOS, so `timeout 18m` stopped Playwright near test 110 of 404 and no JUnit
file was written; about 290 specs have never run on Linux; and five fail there deterministically
on timing or layout: `caps.spec.ts:51`, `guide.spec.ts:179`, `jobs.spec.ts:379`,
`jobs.spec.ts:652` and `layout.spec.ts` (the run-page sizes). Putting it back on every `main` push
needs, in order: sharding (`parallelism` with `npx playwright test --shard`, one JUnit file per
shard, all of them handed to `check_junit`) or a larger `resource_class`, then the fonts the
layout and pixel specs measure with installed on the executor, then the five Linux-only failures
fixed and the rest of the suite run green on Linux at least twice. Then restore it to
`test_workflow` with the `main` branch filter, and update the pin above.

`tests/numerical` makes claims only real libraries can check, and runs in three places:

- **Host numerical leg** (`build-and-run-tests`): `pytest tests/numerical -m host_numerical`.
  Modules that need only real numpy, numba, scipy and nibabel are marked `host_numerical` (listed in
  `tests/numerical/conftest.py`, or `pytestmark` in a new module); every other module skips on a
  host without matplotlib. Its JUnit goes through `check_junit.py --leg host-numerical`, whose
  only allowed skips are the Dataset 000 tests (CI has no `TIT_DATASET_000`, and must not) and
  the one figure test that needs matplotlib; any other skip, such as a missing Pillow, fails it.
  The venv is `pip install -e '.[test]'`, so a library a host test imports for real belongs in
  the `test` extra of `pyproject.toml`; `tests/test_test_extra_imports.py` fails, naming the
  file and line, when `tit` imports a module that extra does not install and
  `tests/conftest.py` does not mock (image-only modules may be imported inside a function).
- **Image leg**: the nightly `numerical_nightly` workflow (`numerical-image` job) runs the whole
  directory in `idossha/ti-toolbox:v<tit.__version__>` with the checkout mounted read-only, and
  `build-and-smoke-image` runs it in the image it just built. It is red only on a regression:
  what depends on how the image was built is decided by reading the image, not its version.
  The nightly leg installs the Dockerfile's pinned pybids into a published image that lacks it
  (`v3.1.3`), and changes nothing else in it.
  `test_simnibs_vector_warp.py` is a strict `xfail` where the image's SimNIBS
  `transformations.py` still has the removed NumPy `nan_to_num` patch (`v3.1.1`), so an XPASS
  there fails, and an ordinary test in every image built from this source. Its allowlist
  (`--leg numerical-image`) carries any skip that names `TIT_DATASET_000`, whatever its module
  (`dev/run_realdata_tests.sh` selects every module that reads the variable and refuses the
  skip) and that xfail by its exact reason. `tests/test_ci_legs_image_expectations.py` runs
  pytest-written reports of both kinds of image through it, and fails on an entry whose text no
  skip of its module carries.
- **Release gate**: the `numerical` stage of `dev/verify_release.py`.

Every leg's JUnit XML goes through `dev/check_junit.py`: zero collected, any failure or error, or
a skip not on that leg's allowlist (each entry states why it may skip) fails the leg, so
"skipped" never passes for "checked". A read-only checkout needs
`PYTEST_ADDOPTS="-p no:cacheprovider -o log_file=/tmp/pytest.log"`, which nested pytest runs
inherit. `dev/test_inventory_guard.py` requires every tracked `test_*.py`, `*.test.*` and
`*.spec.ts` to match a runner read from pytest.ini, the CI files, Vitest's include globs or
Playwright's `testDir`, or a local layer it names (`tests/numerical`, real and mock Playwright,
`tests/smoke`); `tests/test_test_inventory_guard.py` drives it red.

### Real-data tests (Dataset 000)

Tests that need the maintainer's Dataset 000 gate on `TIT_DATASET_000` (the dataset root) and
skip with a reason when it is unset; new tests use that variable only, open the dataset
read-only and copy anything they write into `tmp_path`. Older suites keep their own variables:
`TIT_SCENE_TESTDATA` (`tests/test_scene_realdata.py`, `tests/numerical/test_caps_warp_realdata.py`),
`TIT_DOTCACHE_PROJECT`, `TIT_DTI_REAL` and `TIT_ERNIE_LABELING`. `tests/test_scene_realdata.py`
builds its scene cache in a symlinked copy under `tmp_path` and fails if a project file changes.

`dev/run_realdata_tests.sh --dataset /path/to/000` runs every module that reads one of those
variables inside the image, with the dataset mounted read-only, and fails on any skip except the
variables Dataset 000 cannot satisfy (`TIT_ERNIE_LABELING`: no `m2m_ernie/segmentation/
labeling.nii.gz`; `TIT_DTI_REAL` and `TIT_DTI_PROTO`: no QSIPrep output and no prototype tensor in the
dataset) and the inputs it
has lost with nothing equivalent left, each skip naming the missing path and listed with that
text in `dev/check_junit.py`'s `realdata` allowlist. A test re-pinned to today's dataset states
the date and the runs it reads beside its floor. Scene tests use
sub-101 there, because Dataset 000's `m2m_ernie` has no `segmentation/` atlases. It compares a
size/mtime/SHA-256 listing of the dataset before and after the run. `dev/verify_release.py` runs
it as the `realdata` stage (`--dataset-000`, default `$TIT_DATASET_000`).

Before an official release, run the existing full layers through the serial local entry point:

```bash
# First export TIT_E2E_PROJECT_HOST, TIT_E2E_SERVER_URL and TIT_E2E_TOKEN for a copied project.
# Use a clean committed candidate, installed host/desktop dependencies and an existing dev stack.
.venv/bin/python dev/verify_release.py \
  --image idossha/ti-toolbox:<candidate> --container <existing-copied-project-container> \
  --notebook-project /absolute/path/to/disposable-notebook-project \
  --package /absolute/path/to/TI-Toolbox.app \
  --real-spec tests/e2e/real/<applicable>.spec.ts \
  --smoke-row <applicable-row> --out /tmp/tit-release-evidence-<candidate>
```

Repeat `--real-spec` and `--smoke-row` for every workflow affected by the release. A major release
requires the applicable matrix, not a token smoke row. Smoke rows use `--full` (completion, not
start/cancel); the notebook adds a real flex search, FEM solve and analysis. The wrapper holds
`/tmp/tit-e2e.lock`, runs each stage serially, runs numerical tests in a fresh real-image Python
process (then checks its JUnit skips), runs the real-data stage against Dataset 000, verifies
the supplied package, and restores a normal build last even after a failed
stage. Coordinate all other heavy jobs before invocation; this E2E lock cannot stop a separately
launched FEM job. The quiet monitor currently requires macOS, and an inconclusive exit 2 fails.

The new output directory stores per-stage logs and `receipt.json` with the source SHA, immutable
local image ID, inspected container ID/image/mounts, selected real specs/rows and actual stage exit
codes (including failures). Numerical and notebook commands use the immutable inspected image ID.
The real-test container must mount this checkout at `/ti-toolbox`; this source-mounted acceptance
is distinct from a baked-image or installed-package acceptance run. A changed/dirty source
or any failed stage prevents a passed receipt. Review skips in the logs explicitly: a zero exit
with optional tests skipped does not certify missing hardware/data. The receipt certifies only its
selected stages and package; verify the dev stack's mounts/source and image pairing, retain native
installer first-launch/platform evidence, and run workflow-specific checks from the sections below.
It is a local operator gate, not a hosted publication interlock. Never publish solely because daily
CI is green. `tests/test_release_gate.py` verifies that failures, inconclusive monitor exits and empty
pytest collections remain failures and their logs survive.

## Launcher lifecycle checks

`tests/test_launch_image.py`, `test_loader_interactive.py`, `test_bash_loader_lifecycle.py`
and `test_electron_loader_handoff.py` use synthetic Docker records and recording executables.
They pin explicit cross-project selection, cancellation without mutation, replacement preflight,
that containers merely run from the image (scratch `docker run`, FreeSurfer siblings, GPU probes)
are never sessions, that a flag-implied recreate never picks another project's only session,
and CLI-to-Electron environment handoff. Desktop `stack-image-attach`, `dev-stack-start` and
`quitPlan` unit suites cover the matching Engine API and shutdown rules, including explicit
stop/quit confirmation when job status is unavailable and preservation after cancellation or stop failure. `launcher.test.ts`
covers typed/picked paths, inline destination cancellation, duplicate-start prevention and failed
starts. `dev-entry.test.ts` pins build-before-Electron, optional defaults and failure propagation.

`desktop/tests/e2e/launcher.spec.ts` runs the built Electron app against a fake Docker Engine
socket: it checks session choice, CLI startup and clearing its one-shot selection, window-close stop/remove, the disconnected navigation
and absence of backend requests, direct cross-project switching, and preservation of the old session
when a destination is invalid or confirmation is cancelled. Run it under the
same offscreen lock and quiet wrapper described below. These tests do not validate installed
executables against a real Docker engine; packaged host acceptance remains in the roadmap.

## Automatic FreeSurfer licensing

`tests/test_freesurfer_license.py` covers clean-install bundled resolution, optional override
precedence and license-independent FastSurfer segmentation. Worker-command tests in
`tests/test_pre_freesurfer.py` and `tests/test_pre_qsi_docker.py` check license staging and host
mount paths. Run these with `tests/test_surfer_settings.py` after changing provisioning.
`tests/test_apptainer_license.py` checks executed Apptainer/Slurm arguments, including optional
license overrides, and that `apptainer.def` builds from the compose default image and installs
nothing. It does not build an Apptainer image.
These host checks do not prove that a built image or wheel contains the resource: inspect the
package and resolve the bundled file in the real container before claiming packaged acceptance.
Never print the license contents in test failures or verification logs.

## Commands

Run from the repository root unless a command says otherwise. Use the host environment installed
by CONTRIBUTING. `tests/conftest.py` mocks SimNIBS, Blender and several scientific/plotting packages;
NumPy and numba are real (numba is a hard dependency of `tit.calc`; `tests/conftest.py` imports it
before the SciPy mock, whose missing `__version__` its import would trip on, so the host suite runs
the compiled K≥2 envelope kernel) and some tests restore SciPy. Never infer real-library success
from a host run.

The combined container runner `tests/run_tests.sh` adds PETSc's `-no_signal_handler` option before
Python starts, preserving other options. Otherwise real-library imports can replace Python's
SIGPIPE handling and abort subprocess tests (CircleCI #1048). `test_container_test_runner.py`
checks the executed runner's environment and argument forwarding.

```bash
.venv/bin/python -m pytest tests/ -q --ignore=tests/numerical
cd desktop
npm run typecheck
npm run lint
npx vitest run
```

In an existing development/test container with this checkout mounted:

```bash
docker exec -w /ti-toolbox <container> simnibs_python -m pytest tests/numerical -q
```

`tests/numerical/conftest.py` restores real libraries and reloads tested modules, so the host command
excludes that directory explicitly; numerical coverage is a separate container leg. Changes to the
scientific core require independent numerical coverage; use authored fixtures/reference calculations,
not expected values copied from the implementation. A real-library test with stubbed FEM is an
interface test, not a completed simulation. Published-output changes also need release-note guidance.

Repository guards:

```bash
python3 -m unittest tests.test_documentation_policy -v
python3 dev/documentation_policy.py
python3 dev/route_import_guard.py
.venv/bin/python dev/contracts_check.py   # builds the live app, which imports tit.calc: needs numba
```

The documentation-policy self-test drives absent, empty-directory, file, symlink and nested-content
fixtures before the guard rejects `docs/requirements` itself. Durable behavior goes directly to
ARCHITECTURE, rationale to DECISIONS, verification here and open work to ROADMAP; an intent archive is
not a second source of truth. The import guard prevents heavy scientific imports during route
registration. The contract guard
regenerates outputs in a temporary directory and checks byte drift against the authored contract.
Fix drift with `cd desktop && npm run gen`; never hand-edit generated output. With `CI` set and no
`desktop/node_modules` it exits 2 instead of skipping `schema.d.ts`; `build-and-run-tests` passes
`--no-schema-d-ts` because `desktop-checks` regenerates and diffs that file after `npm ci`. Request
bodies are compared in both directions where the server declares the body's properties. Contract
warnings (untyped `dict`/`list` responses and bodies, schemas with no server model) are ratcheted
against `dev/contracts_check_baseline.json` as a multiset: a new one (or a second copy of a listed
one) fails, and a fixed one fails until
`.venv/bin/python dev/contracts_check.py --write-baseline` lowers the baseline in the same commit
(`tests/test_contracts_check_unit.py` drives each case red). The responses themselves are checked
by `tests/test_contract_response_conformance.py`: every contract JSON GET is called on the real app
over the synthetic project in `tests/contract_project.py` (jobs and proposals from a real
`JobManager` running `tests/fake_runner.py`) and validated against `contracts/openapi.yaml`; open
violations are listed in its `KNOWN_VIOLATIONS`, each failing once fixed. `test_config_schema.py` compares full generated
schemas across fresh 1/4/12-CPU processes while asserting independent runtime QSI thread defaults
and explicit override preservation; generation must not embed the build host's CPU count.

The packaged example notebook (`tit/server/examples/example_workflow.ipynb`, the one source;
`examples/notebooks/` symlinks to it) is guarded two ways. `tests/test_example_notebook_api.py`, in the
host suite, resolves every import, keyword argument and `pm.` attribute of every cell against the
real `tit` API. `tests/test_docs_code_api.py` applies the same resolution to every fenced Python
block in `docs/wiki`, the README and the agent-plugin skills (a page's blocks share their imports
in document order) and to `examples/scripts`, and checks that every cited `python -m tit.<module>` names a
runnable module. `dev/run_example_notebook.sh` executes the
notebook in the release image against a fresh project (downloads ernie, runs the reduced flex
search, one TI FEM solve and the analyzer); it is the run that proves the notebook works and is
run before a release, not on every CI push, because it needs a real solve.

### Hidden end-to-end tests

Serialize every Playwright run under the shared `/tmp/tit-e2e.lock` and coordinate build ownership;
its mock server port and `desktop/out/` are shared. Do not start another build/test workload beside
measurement-sensitive GUI tests. The quiet-check wrapper monitors visibility; the caller must still
coordinate the shared lock. Never kill all Playwright processes to recover one run.

```bash
cd desktop
TIT_E2E_OFFSCREEN=1 npm run e2e:quiet
```

For a selected real spec against an existing container, set the copied dataset, server and session
credentials in the process environment (never commit or print the token):

```bash
TIT_E2E_PROJECT_HOST=/absolute/path/to/copied/project \
TIT_E2E_SERVER_URL=http://127.0.0.1:8765 TIT_E2E_TOKEN=<token> TIT_E2E_OFFSCREEN=1 \
  bash scripts/e2e-quiet-check.sh npx playwright test --project=real tests/e2e/real/<spec>.spec.ts
```

Use `--project=real`: the space form can consume the spec path as another project. Do not use
`npm run e2e` for real-server runs, because its prehook rebuilds the shared output. Build scene
hooks before scene specs (`npm run pree2e` includes both gallery and scene hooks); a narrower real
scene build can use `VITE_SCENE_HOOKS=1 npx electron-vite build`. Gallery tests also need
`VITE_INCLUDE_GALLERY=1`. `electron-vite build --mode` does not make `import.meta.env.DEV` true.
Restore `npm run build` after tests so the shared server no longer serves the hook-enabled bundle.

A quiet monitor exit 2 is inconclusive, not a pass. Launchd jobs and the children of root daemons
(cron) started during a run need not drain after exit; an orphan from anywhere else must, and a
window from either stays inconclusive; a window of another user's process, WindowServer's for one,
is not a test's. Keep functional assertions and native
visibility/focus certification separate. Do not rerun solely to replace unresolved shared-host
process attribution with a more convenient result.

### Network targets

`tests/test_tract_routes.py` pins `/api/tract/*`, the job kind and `TVSL1` on a tractogram written
byte by byte; `tests/numerical/test_tract_mask.py` pins the mask against the known coordinates with
real DIPY (image leg). `tests/numerical/test_roi_plate_many_components.py` (host numerical leg) pins
the ROI scene's framing of a mask with thousands of components: the plan equals the earlier
per-component implementation, kept in the test, and a 6,001-component mask frames within 60 s.
`tests/numerical/test_tract_metric_nulls.py` pins `ti_along`, `ti_max`, `ti_avg` and
`align_index` through `point_metrics` and `streamline_table` against values derived from their definitions
(parallel, perpendicular, one channel zero, the crossing angle swept, a helix), and the null that gives
`align_index` its meaning: random or shuffled tangents centre it on 1. `desktop/tests/e2e/scene-lines.spec.ts` is the analytic pane check: two
synthetic streamlines' midpoint pixels equal their swatches and picks return each group, and three lines
along the world axes are painted the direction colours. The mock flow
is `desktop/tests/e2e/network-target.spec.ts`. `desktop/tests/e2e/real/network-target.spec.ts` runs the
whole path on the subject `TIT_E2E_TARGET_SUBJECT` names, one with m2m, QSIPrep output, tractography and a
Cutini leadfield (rebuild the network, mask, one flex and one ex job, rank), and skips when it is unset; the smoke row `tract_track` uses sub-101, which has no QSIPrep output, so it only
proves the refusal at submission. `desktop/tests/e2e/real/network-chain.spec.ts` runs the chain end to end through the app on
a disposable subject (`TIT_E2E_CHAIN_SUBJECT`: QSIPrep output, m2m, leadfield, no tractography):
tractography from the Pre-processing row, a posterior preset's mask in both same-side states, an
ex-search, All-montage ranking, one simulation, then the Networks tab's automatic assess and render of
two networks. It writes `chain-results.json` beside its screenshots; comparing the tractogram and mask
with a reference is the operator's step. `desktop/tests/e2e/real/network-figures.spec.ts`
(`TIT_E2E_FIGURES_SUBJECT`, `TIT_E2E_FIGURES_SIMULATION`, `TIT_E2E_PROJECT_HOST`) renders a thalamocortical
preset with its `.blend`, a network chosen by connection and a bilateral preset, each one run in both colours and one new
dated folder, renders one colour again and checks the first folder is untouched, and writes each job's peak memory and time to `figures-results.json`; no text in the pixels is
judged by eye from its copies. `desktop/tests/e2e/real/network-own-file.spec.ts` (`TIT_E2E_OWN_FILES`, from
`dev/export_own_network_fixture.py`) loads the TCK and TRX of a network's own streamlines through the file
picker, renders them on the same overrides as that network's newest dated folder and compares the figures in pixels, and has a
shifted and an empty file refused with nothing queued. `desktop/tests/e2e/real/atlas-borders.spec.ts`
(`TIT_E2E_ATLAS_SUBJECT`, `TIT_E2E_ATLAS_SIMULATION`) counts islands and tooth pixels in
which region each pixel of the cortex belongs to (`window.__scene.regionFrame`, an id pass, so the colourless
cortex of the Networks pane serves), there and on the MNI template in the Optimizer, at a fixed camera; it needs a build with the scene hooks
(`npm run pree2e`), and the old clustered head-mesh surface fails it (123 islands, 3.19 %, against 53 and
1.74 %). `tests/numerical/test_tract_own_real.py` pins the fit check on sub-CHN's real tractogram, shifted
and flipped. `tests/test_network_setup.py` pins each automatic-setup rule, preset
resolution and the same-side counts, the file names, the panels and their one scale, and `network.json`'s
medians against `streamline_stats`; `tests/test_blender_process_boundary.py` (`TIT_TEST_BLENDER_BIN`, in the
image) renders a small bundle in the real Blender, opens `network.blend` with the bundle gone, checks its
objects, materials, cameras and that it names no external file, and compares a render from it with the
figure's top-left panel; `desktop/tests/unit/network-target.test.ts` and
`visual-exporter-network-run.test.tsx` pin the picker's pure functions and Run's assess-then-render;
`network-measure-all.test.tsx` pins the "Strongest here" button, its request and when it says a job is under way;
`network-chooser.test.tsx` what the form says of a choice that gives nothing or has an unusable name;
`analyzer-network-row.test.tsx` an Analyzer row's network when its simulation changes, and Done on a choice that cannot run;
`scene-stand-in.test.tsx` that no fibre is drawn on the reference head. The mock's
`POST /api/__mock/tract {"outdated": "<subject>/<simulation>"}` ages everything measured in that simulation: no whole tractogram, every network not `current`;
`tests/test_network_presets_realdata.py` (`TIT_DATASET_000`) checks the presets on sub-001's real labels.

The MRtrix3 reference for a cross-tool comparison is reference data in Dataset 000, not in git:
`derivatives/ti-toolbox/tract_validation/` holds the no-ACT run (`mrtrix_ref/`), the two ACT runs on a 5TT from
charm (`v1_compare/mrtrix_act/`) and the comparison's scripts, with a `README.md` and `SHA256SUMS`. No test
reads it automatically; TetraVox's real-data tract checks read it through their own variables. MRtrix is not in the
image, and the README has the install line. The comparison's result and its limits are in DECISIONS.

### Documentation screenshots

The app pictures in `docs/assets/imgs/v3/` and the home page's window come from
`desktop/tests/e2e/real/docs-shots.spec.ts`, run offscreen against a demo project of the SimNIBS
examples ernie and MNI152, never a maintainer dataset. The header of
[dev/capture_docs_screenshots.ts](../../dev/capture_docs_screenshots.ts) says how to make that
project. Then:

```bash
cd desktop
npx tsx ../dev/capture_docs_screenshots.ts --project ~/ti-study --fill            # once: run the jobs the pictures show
npx tsx ../dev/capture_docs_screenshots.ts --project ~/ti-study                   # every picture
npx tsx ../dev/capture_docs_screenshots.ts --project ~/ti-study -g "Viewer compose"  # one picture
```

Two answers have to be in the project first, or the pictures fail. Unless
`project_status.json` lists example data, the app opens by asking to add it, over the page: answer **Not
now**, or `PATCH /api/project/status` with `{"example_subject_prompted": true}`. The extension panels are off
in a new project and have no entry in the sidebar: switch them on in **Settings ▸ Extensions**.

The script starts or attaches to the project's dev container (or uses your own, given
`TIT_E2E_SERVER_URL` and `TIT_E2E_TOKEN`), builds with scene hooks, runs the spec under
`/tmp/tit-e2e.lock`, restores the plain build, and stops the container only if it started it. Only
`--fill` writes to the project; the picture run is read-only.

### Real-container smoke tests

Use a copied representative BIDS project; never substitute a maintainer dataset for destructive
fixtures. [dev/smoke.sh](../../dev/smoke.sh) drives `tests/smoke/` through HTTP:

```bash
dev/smoke.sh --list
dev/smoke.sh <row-id-or-kind>
dev/smoke.sh
dev/smoke.sh --full <row>
```

Select `TIT_SMOKE_CONTAINER` when multiple stacks exist. Heavy rows wait for an idle queue; never
run competing FEM jobs under emulation. Fresh output namespaces and cleanup manifests live under
`tests/smoke/artifacts/`; `--keep` preserves generated artifacts. State whether each check completed
computation or only tested start/cancel. Real UI specs record payloads for replay into
`tests/smoke/payloads/` only with `TIT_E2E_RECORD_PAYLOADS=1`; the bodies carry per-run names, so commit
a re-recording deliberately.

Before restarting a backend, inspect running/queued jobs. After reload, wait for health and probe
behavior proving the new source loaded; immediate health may still come from the old process.
Recreating changes the token. Neither restart nor recreation is safe for active jobs by default.

### Workflows, packages and final build

```bash
actionlint                                  # when workflows change
cd desktop && npm run verify:package        # after creating the package under test
cd desktop && npm run build                 # final frontend step
```

Artifact construction and signed/internal publication are in [RELEASING](RELEASING.md). A package
validator checks bundled content; actual first-launch acceptance must use the distributed pairing
without source/UI mounts. A later source fix invalidates claims based only on an earlier image.

## Fixtures and failure diagnosis

- Use deterministic synthetic fixtures and assert observable behavior. Real paths and symlinks need
  Linux/container checks; case-insensitive host results are insufficient.
- Use `tests/numerical/` for real SciPy/SimNIBS claims. Full scientific jobs use the smoke harness or
  real e2e with a copied project; numerical unit success is not equivalent to a completed FEM run.
- `tests/numerical/test_dti_roundtrip.py` pins the DTI transform chain and SimNIBS frame on a
  synthetic phantom (DIPY fit leg skips without `dipy`). `tests/numerical/test_dti_real.py` runs the
  whole DTI step on CHN when `TIT_DTI_REAL` names a Dataset-000-shaped root (read only; outputs go
  to a scratch project) and compares V1 with the prototype tensor at `TIT_DTI_PROTO` if set.
- Raw-input safety: `tests/test_pre_replace_safety.py` (raw scans survive Replace; failed or cancelled
  conversion keeps the old file; deletion rechecks inputs), `tests/test_pre_existing_output_contract.py`
  and `tests/test_plan_pre_removes.py` (the plan's deletion list equals what is deleted);
  `tests/test_bids.py` and `tests/test_pre_bids_inputs.py` pin the resolver (sessions, `acq-`/`run-`,
  ids such as `a_ses-1`, inherited sidecars, filters) through the real pybids.
- `tests/numerical/test_bids_fieldmap_tools.py` hands the DWI/fieldmap tree DICOM conversion writes
  to readers that are not ours: sdcflows `find_estimators` (PEPOLAR estimator), qsiplan 0.5, the grouping QSIPrep 26.1 runs,
  and QSIPrep 26.0.0's `collect_data` + `group_by_warpspace` (fmap `_epi` assigned; `dir-AP`/`dir-PA` DWI paired) and,
  when `TIT_BIDS_VALIDATOR` holds its command (`deno run -A jsr:@bids/validator`; it downloads), the
  BIDS validator (no errors). None of them is in the image, so each leg skips with its reason; the
  module docstring has the scratch-venv recipe. The BIDS file names and sidecar keys themselves are
  pinned from the spec text in `tests/test_pre_dicom.py::TestReversePhaseEncodingFieldmap`, because
  the validator does not enforce the `_epi` `dir-` requirement.
- `tests/test_pre_qsi_sdc.py::TestQsiprepFlags` pins the QSIPrep command line per version as text (26.0, 26.1,
  26.2 and later). No test runs QSIPrep's own parser, so before the default tag moves, parse the commands
  `build_qsiprep_cmd` makes for every option with `qsiprep.cli.parser._build_parser` of the new version and of each
  older one still supported, in a scratch venv, and compare the names and geometry of the files the DTI step reads.
- `tests/numerical/test_fsaverage_msh.py` pins the fsaverage projection `.msh` against real SimNIBS
  (subprocess; skips without it, so run it with `simnibs_python`): the morph's output index is the
  template vertex index, lh-then-rh layout, the vendored `resources/fsaverage` equals the template, the
  write → `load_group_surface_data` round trip, and Gmsh's own reader. Its FreeSurfer-sphere leg reads
  `$MNE_DATA` (default `~/mne_data`) `MNE-fsaverage-data` and skips without it. Its surface-stats legs run
  a correlation and a group comparison over planted subject projections and check `surface_stats.msh`,
  the three CSVs and the rendered PDFs against the inputs.
- `tests/numerical/test_simnibs_vector_warp.py` pins the image's SimNIBS + NumPy on a vector volume
  warped with an inverse deformation (an authored mirror field: (1, 2, 3) must come out (-1, 2, 3)),
  the path a `nan_to_num(copy=False)` build patch broke under NumPy 2. On an image that still has
  the patch (v3.1.1 and older) it is a strict xfail; with SimNIBS's own `copy=None` it
  runs, and passes.
- `tests/numerical/test_dti_advisories.py` pins the DTI advisories on synthetic phantoms (flip test finds a
  planted x flip, tract orientation on pure L–R fibres, a planted 3 mm residual shift), slice orientation
  for RAS/LAS/PSR grids, the report size budget, and `vn` conductivity against SimNIBS 4.6
  `cond2elmdata` (subprocess; skips without SimNIBS, so run it with `simnibs_python` in the image).
  `tests/test_reporting_dti_qc.py` checks the report's structure without pixels (sections, links, alt
  text, offline, rows vs `failures`, roles, citations) and that a failed gate still writes the record and
  report; `tests/test_plotting_slices.py` pins the neurological panel convention and that panels are
  drawn to scale (a world sphere stays round on 2 × 1 × 1, 1 × 1 × 3 and 0.8 × 0.5 × 0.5 mm grids);
  `tests/numerical/test_slices_anisotropic.py` (`host_numerical`) repeats that through real `canonical` on
  LPS, PSR and 10° oblique grids, `test_report_simulation_figure.py` and `test_dti_advisories.py` on the
  composed report figures, and `tests/test_no_raw_slice_rendering.py` fails on any other function in
  `tit/` that calls `rot90`, `imshow` or `fromarray` outside its allowlist. Rebuild sub-001's report,
  read-only on the dataset, with `python -m tit.reporting.generators.dti_qc <root> 001 --out /tmp/x`.
- `tests/test_reporting_runs.py` checks the simulator, flex-search and ex-search reports the same way
  (sections, links, alt text, offline, no checks or advisories, the simulator's grey-matter headline and
  peak location, flex-search's two embedded run figures, size budgets including a 48,000-montage search) on synthetic run folders in
  the pipelines' formats, and that each pipeline survives a report that cannot be written. The cap image
  is stubbed there; the real overlay (ImageMagick) runs in the rebuilds on sub-ernie, e.g.
  `python -m tit.reporting.generators.simulation <root> ernie L_Insula --out /tmp/x`
  (`flex_search <run folder>`, `ex_search <run name>` likewise).
- `tests/test_blender_process_boundary.py` enables real Blender through `TIT_TEST_BLENDER_BIN`.
  Report its skip when the executable is unavailable. Validate export and reopen separately from
  scientific-environment imports.
- Tract visuals: `tests/test_tract_viz.py` (host) pins the streamline array layer, the Blender
  bundle's coordinate passthrough, the web payload round trip and its 12 MB budget, and, on real TRX files
  dated before and after their inputs, which file labels a network and when a render is refused;
  `tests/test_tract_assess.py` kills an assess at each rename and pins what is left, resets and reverses
  every date of a measured project as a copy does, and reads folders of the shapes v3.2.0 and `71a3573c`
  wrote, alone, copied, after a new run beside them, and with a file a cancelled run replaced;
  `tests/numerical/test_tract_viz_real.py` reads a TRX written by the standard-library writer in
  `dev/tract_synthetic.py` back through trx-python and checks the endpoint patches against brute
  force. Renders are judged by eye: `python3 dev/tract_synthetic.py <m2m> <out>` makes a tractogram
  in a real brain, a `TractVisualConfig` job with `tractogram` pointing at it renders, and
  `blender --background --python tit/blender/tract_scene.py -- <out>/bundle_<colour>/manifest.json
  stills,turntable` re-renders the bundle in another Blender. The Networks tab's request and
  gates are pinned by `desktop/tests/unit/visual-exporter-*.test.ts` and
  `desktop/tests/e2e/visual-exporter.spec.ts`; `desktop/tests/e2e/real/visual-exporter-networks.spec.ts`
  renders a low-resolution figure and a short turntable through the app when `TIT_E2E_NETWORKS_SUBJECT`
  and `TIT_E2E_NETWORKS_SIMULATION` name a simulation with `tract/` outputs, and skips otherwise.
- An isolated `tests/test_scene_guide.py` pass diagnoses order-dependent state leakage; it never
  waives a failed full suite. Scope mock changes so subsequent tests restore real module state.
- `docs-shots.spec.ts` rewrites tracked screenshots. Use it only when that output is intended;
  review generated changes rather than treating a passing capture as permission to replace images.
- Existing seeded project notebooks do not automatically update when the template changes. Use a
  fresh fixture or deliberately migrate the example when testing a repaired template.
- [tests/README_TESTING.md](../../tests/README_TESTING.md) documents the two shell runners in that
  directory; it does not replace these desktop, numerical and artifact acceptance layers.

## Gotchas

- Directory scans in `tit/` go through `tit.paths.iter_real`, `is_junk` or `has_real_entries`, so
  `.DS_Store`, `._*` AppleDouble files, `Thumbs.db` and the like are never listed or counted.
  `tests/test_no_raw_dir_scans.py` fails on a raw `iterdir`/`listdir`/`scandir`/`glob` scan;
  `# junk-ok: <reason>` on the line is the escape. `agent-plugin/mcp/server.py` keeps a copy of
  `is_junk` that `tests/test_agent_plugin_inspect_project.py` pins.

- A script that works on the host can fail in the container, or the reverse: the image runs SimNIBS
  Python with NumPy 2.3.5 on a case-sensitive filesystem. Verify in the container.
- `pytest` INTERNALERROR `Read-only file system: tests/logs/pytest.log`: `pytest.ini` writes that
  log. On a `:ro` mount pass `-e PYTEST_ADDOPTS="-p no:cacheprovider -o log_file=/tmp/pytest.log"`
  to `docker run`; nested pytest runs (`test_target_preview.py`, `test_dot_cache_layout.py`)
  inherit it, a command-line `-o` does not reach them.
- `python: not found` in the container: use `simnibs_python`. `python3` there is the system
  interpreter, without SimNIBS.
- The image is amd64, so on Apple Silicon it runs under emulation: expect about a minute for the
  pytest suite in the container and minutes for real SimNIBS scenarios.
- `nibabel` `save()` to `.nii.gz` fails on a Docker bind mount: write the `.nii`, then gzip it with
  the stdlib `gzip` module.
- `ModuleNotFoundError: fsl` / `ants`: the image ships no FSL and no ANTs.
- `mne` missing: the image installs `mne>=1.5,<2` and `h5io` into SimNIBS Python; check that you
  run `simnibs_python` in the current image, not another interpreter or a legacy image.
- `dcm2niix` produced zero NIfTIs: `-r` means **rename**, not recurse; recursion depth is `-d 9`.

## Platform acceptance procedures

Run results are not recorded here: the committed suites and the commands above are the
reproduction surface, and a release's evidence is its `dev/verify_release.py` receipt. A source
test does not certify a later image rebuild; host numerical mocks and skips do not replace the
image leg; the overwrite regression stubs FEM and does not prove a complete simulation.

### Native FastSurfer acceptance

`npx vitest run src/main/fastsurferWorker.test.ts src/main/fastsurferInstall.test.ts tests/unit/native-fastsurfer-ui.test.tsx` covers the installer digest gate, UI states, real macOS sandbox restrictions, fixed arguments, cancellation and lost leases. macOS-only cases skip on other hosts.

The opt-in `desktop/scripts/test-native-fastsurfer.mjs` uses a hidden Electron window and the actual mounted Docker project. Set `TIT_NATIVE_TEST_PROJECT`, `TIT_NATIVE_TEST_CONTAINER` and a new alphanumeric `TIT_NATIVE_TEST_SUBJECT`; run under the shared e2e lock. It copies subject 101's T1 (or `TIT_NATIVE_TEST_INPUT`) to the new test subject, exercises consent responses, submits a real preprocessing job and checks standard outputs. The native dialog response is supplied by the test harness under maintainer authorization. Test inputs, job records and outputs are retained for inspection. This test performs a full segmentation and must not run alongside another heavy job.

Verified on 2026-09-10: 20 focused desktop tests and 54 backend tests passed (one upstream-checkout test skipped); typecheck, lint and production build passed. Lint retained three existing React Compiler warnings. A hidden Electron install/consent and real Docker-to-Metal completion run passed; measured fixture and output checks are in [BENCHMARKS](BENCHMARKS.md#native-apple-silicon-fastsurfer-acceptance--2026-09-10).

### GPU-preferred container acceptance

Run `python3 -m pytest tests/test_launch_gpu.py tests/test_launch.py tests/test_bash_loader_lifecycle.py tests/test_pre_fastsurfer.py tests/test_native_fastsurfer.py -q` for launcher and job selection. Desktop GPU probe cases are in `src/main/docker/gpu.test.ts`. The image's `verify_runtime.py` rejects CPU-only PyTorch and validates the scientific ABI. A build-time CUDA version assertion proves packaging only: an NVIDIA host must also run the same-image launcher probe and a real FastSurfer job to prove GPU execution. Apple Silicon validates the unavailable-CUDA and native fallback routes.

## Optimizer candidate and replay checks

`tests/test_flex_candidates.py` checks valid-only streamed records and scoring isolation;
`tests/test_candidate_catalog.py` uses authored histories and actual Ex CSV writers to test
pagination, containment and replay validation. `tests/test_candidate_replay.py` pins independent
per-carrier centres, orientation, current and layer settings. Their real-library siblings under
`tests/numerical/` exercise actual SciPy/SimNIBS boundaries without FEM; run them with the image's
`simnibs_python`, not the host scientific mocks.

`candidate-browser.test.tsx` and `candidate-history.test.ts` cover linked selection across table pages, missing metrics/anatomy, historical labels, bounded history loading and cancellation; frontier fixtures include ties and dominated points rather than only a monotonic happy path. The hidden `desktop/tests/e2e/optimizer-candidates.spec.ts` verifies the table/plot layout, cross-page selection, exact Simulator draft, cap snapping, displacement annotations and restoration of original XYZ without automatic submission. `tests/numerical/test_candidate_snap.py` compares candidate-specific cap assignment against exhaustive enumeration, including invalid caps and path confinement. These are UI, metadata and assignment checks, not a remeshed-field guarantee.

`dev/flex_candidate_benchmark.py` is an explicitly invoked real-subject benchmark. It requires a
project, subject and new output directory; run observation off/on in separate serial processes with
identical saved parameters. It loads the checkout integration only within that process. Receipts
record the configuration, source hash, sample counts, potential-solve counts, setup/evaluation time
and RSS. Its tiny `--optimizer-only` run checks execution and stopping status, not convergence.
Never run its FEM work concurrently with another simulation or optimization.

The developer-runtime regression is covered by `tests/test_flex_runtime.py` (source selection,
installed fallback, and failed-import propagation), and the real optimizer contract now uses the
production resolver. On 2026-09-13 the ordinary `simnibs_python -m tit.opt.flex` entry point completed
a one-iteration ernie run from `/tmp` in the existing container, without a custom class loader or
installed-package replacement. Output: `validation-loader-20260913` under the subject's flex-search
directory. This proves normal driver execution, not convergence; final electrode simulation was off.

### Flex objective regression case

`tests/numerical/test_flex_candidate_metrics.py` checks the real-library three-goal contract using
authored ROI samples 0..1000 and non-ROI [1,1,1,5]. Mean TImax is 500; Max TImax is 999
(linear 99.9th percentile); pure Focality is 250. At weight 1 the score is 125000. The solver
minimizes their negatives. The asymmetric non-ROI distinguishes mean from p95, and separate
candidates prove that intensity weighting can reverse the pure-focality ranking. Scaling and
invalid-field cases prevent accidental dose preference at zero weight and division artifacts.
This deterministic test verifies formulas, not convergence on a particular head.

The same fixture exercises the production builder for all three goals with current-ratio search
on and off, substituting only FEM field acquisition. A strictly positive parallel-carrier
fixture independently yields mean 501, percentile 1000, ratio 250.5, and weight-one score
125500.5. This covers native/callable scoring and recorder dispatch without a head solve.
Known upstream edge: exact zero vectors in both carriers produce NaN during maxTI normalization;
nonfinite candidate rejection remains active. This edge has not been corrected in the upstream
field routine and is not a claim about any observed dataset failure.

Completed-log regressions: `desktop/tests/unit/job-log-completion.test.tsx` verifies final-tail
retention and stability after succeeded/failed/cancelled states. `jobsStream.test.ts` covers
reconnect cursors and shared consumers; `tests/test_jobs_manager.py` and `tests/test_jobs_routes.py`
cover oversized backfill and ordered batch draining.

Agent proposals (ARCHITECTURE §6): `tests/test_proposals_routes.py` drives create/edit/approve/
reject/run against the real job manager on the fake runner, including a `sim_from_flex` step the
server queues after a fake flex job and a failed step skipping its dependant, a dry run's lock
waits and finished-plan retention; `tests/test_flex_simulation_resolver.py` pins the flex-run →
montage rule, including one electrode pairing (an out-of-order `channel_array_indices` fixture)
and cached mappings read without re-mapping; `tests/test_output_jail.py` refuses outputs outside
the project on plan, both submit routes and a proposal step; `tests/test_region_rois.py` pins the
region search over subject and MNI atlases against the shared ROI table, and its whole-word name
rule against the table's `search` cases; `tests/test_roi_target.py`
pins how a step's (and a report's) target is named from authored colour tables;
`tests/test_agent_plugin_jobs.py` runs the MCP verbs against a fake server and, in
`test_against_the_real_server_jobs_are_recorded_as_agent`, against the real app over HTTP;
`desktop/tests/unit/proposal-card.test.tsx` covers the card.


### Native viewer lifecycle release gate

ARCHITECTURE §7.1 defines the macOS arm64/x64, Windows x64 and Linux x64 acceptance matrix, including
Wayland and X11. Local suites cover application identity, concurrent initial setup, digest-verified downloads and
refusals, update-and-swap, rediscovery of earlier directories, legacy profiles, serialized handoff
and setup UI (there is no picker or machine-wide search to test: TI launches only its own copy). Fixtures also pin one shared
installation during startup/Retry/Results races and zero release-network requests on a second launch
with an identified installation. Run them with:

```sh
cd desktop
npx vitest run src/main/tetravoxNative.test.ts src/main/viewerHandoff.test.ts tests/unit/native-viewer.test.ts tests/unit/open-in-viewer.test.tsx tests/unit/tetravox-card.test.tsx tests/unit/viewer-page.test.ts
```

These fixtures do not prove package signing, native self-update, native window activation or completed
scene rendering. The Viewer mock E2E suite stubs native launch; a successful mock is not an upstream
TetraVox test. The legacy `tests/e2e/real/viewer-drop.spec.ts` still targets the retired iframe and
must be replaced with native acceptance coverage before release. The real package gate exercises clean
install, existing-install reuse, native update/relaunch, open/closed/minimized/no-window handoff, paths
with spaces and non-ASCII characters, preservation of busy/unsaved work and isolation from a second
installation on every matrix leg. Foreground assertions run only in an explicit QA desktop session;
ordinary automated tests remain hidden. Linux tar and Windows ZIP/NSIS update ownership must be
resolved upstream before claiming automatic setup support on those platforms.


### Live native scene saving

`nativeScenePreview.test.ts` covers bounded serialized capture, cached PNG reuse, confinement,
project changes, invalid sidecar preservation and render failures. The Viewer E2E covers lazy preview
publication, inline metadata, Escape/focus return and unchanged native open state. Native preview
smoke checks render actual saved scenes with `--job`, verify nonuniform PNG pixels and unchanged
scene hashes, and use the quiet monitor; fixture PNGs alone do not prove native rendering.

`src/main/nativeSceneBridge.test.ts` covers capture without a preceding TI open, attachment changes,
canonical project destinations, non-overwrite and receipts. `src/main/nativeSceneSave.test.ts` covers
host/server path mapping and project/session/trust changes during native readiness. The library test
`test_native_scene_without_metadata_uses_mtime_for_newest_first` verifies a native-only file can be
listed and read without companion metadata. These are fixture proofs, not native renderer tests.

`tests/unit/native-viewer.test.ts` validates confirmed-path receipts, cancellation, unavailable bridges
and incomplete/refused saves without HTTP recipe writes. `tests/e2e/viewer.spec.ts` adds mocked IPC
coverage for capability-disabled Save, confirmed-save list refresh and refusal without a saved claim.
It also checks the removed Save selection/Recent controls. These mock tests do not verify TetraVox.

The [upstream integration record](../../dev/upstream/tetravox-live-scene/README.md) identifies
TetraVox PR #44's generic scene API and TI's adapter boundary; it is not an acceptance checklist.
Do not mark live saving or macOS foreground recovery release-ready until the capability is tested in a
real native package and edited camera/layer state is reopened from the resulting project file. Include
closed, minimized and no-window states, existing-file refusal and unchanged originals. Installations without the declared capability show Save as disabled.

Native-scene verification on 2026-09-19: the source and local unsigned arm64 TetraVox package both
pass cold open, edited cursor snapshot, unchanged-original and no-window recreation tests using the
real engine. Source-run metadata monitoring passed; the packaged run's explicit hidden-window
assertions passed but its external metadata monitor ended inconclusive due to unresolved short-lived
process ancestry. This does not establish OS foreground behavior or Windows/Linux package support.
TI typecheck, lint (existing warnings), production build and 1,850 desktop unit tests pass; all 23
focused Viewer/Jobs/shell E2E tests pass. The 13 path/export tests also pass in Linux Python 3.11.

### Assistant pane (host terminal)

`desktop/src/main/assistant.test.ts` pins login-shell `PATH` discovery, CLI detection, the plugin
servers' Python (`findPython` on mocked macOS/Linux/Windows PATHs, passed as `TIT_PYTHON` and as
Codex's `command`), the exact Claude Code/Codex launch, the token's path (environment, never a log line) and one real node-pty run;
when `codex` is installed it also asks that Codex to parse the generated `-c` overrides, and prints
`skipping: …` otherwise. `tests/unit/assistant-page.test.tsx` covers the page states with xterm
stubbed. `tests/e2e/assistant.spec.ts` runs a stand-in `claude` from the page offscreen against the
mock (it never runs the developer's real CLI: automated runs search only their own `PATH`); its
second test draws a Claude Code–shaped screen (block-glyph logo, long transcript, full-width box,
status line on the last row) and asserts at 1280×900, 1024×680 and 1680×1050 in both themes, and
with the jobs rail expanded, that the grid and the PTY size fit the card with less than one row
spare, above the rail, with no page overflow, on the WebGL renderer. It reads the terminal through
the `xterm` handle an e2e build (`VITE_SCENE_HOOKS=1`) hangs on the host element, and writes
`assistant-<theme>-<w>x<h>.png` screenshots to `TIT_E2E_ARTIFACTS`; and
`tests/e2e/packaged-launch.spec.ts` proves the packaged main loads node-pty. `verify-package.mjs`
checks node-pty, its macOS `spawn-helper` mode and the staged `agent-plugin/`. Not covered by any of
these: Windows ConPTY sessions, the system-terminal routes on Linux/Windows, a real signed-in CLI
session, and notarisation of the unpacked native files.

### TI-Toolbox update notice

`desktop/src/main/updates.test.ts` pins version order (numeric, missing parts as 0), when checks run
(packaged only; never with `TIT_E2E_TOKEN`/`TIT_E2E_OFFSCREEN`; `TIT_UPDATE_CHECK` forces either
way), when GitHub is asked again (12 h; 1, 5, 30 min after failures), `prompt` until answered and then
not for a week, the installer chosen per platform, the summary read from release notes (including the
newest page in `docs/releases/`), and every failure (offline,
HTTP error, unreadable body, unparsable tag, draft, prerelease) returned as `error` with a fake
fetch; the versions are authored, not read from GitHub. `tests/unit/app-update.test.tsx` covers the
popup (on load or on returning to the window, never over another dialog; its buttons), the card's three states and Check
again, and the nav label. `tests/e2e/app-update.spec.ts` points `TIT_UPDATE_FEED_URL` at a local
fixture feed one minor above `package.json`'s version, asserts the centred popup at load, no second popup or
feed request after connecting, the popup of a project opened before a slow feed answers, none on the
next launch, the nav label and its fit in the icon rail, Settings ▸ Updates and
Check again, records `shell.openExternal` instead of opening a browser, and writes
`app-update-{popup,rail,settings}-{light,dark}.png` and `app-update-popup-project-light.png` to `TIT_E2E_ARTIFACTS`. Not covered: the real
GitHub feed (rate limits, a proxy) and a packaged build's default-on path.
