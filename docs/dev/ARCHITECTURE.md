# Architecture

This is the current system and interface contract.
[CONTRIBUTING.md](../../CONTRIBUTING.md) owns development; [TESTING.md](TESTING.md) owns verification, and
[DECISIONS.md](DECISIONS.md) records why the design changed. Performance measurements belong in
[BENCHMARKS.md](BENCHMARKS.md); outstanding work belongs in [ROADMAP.md](ROADMAP.md).
Section numbers remain stable because source comments and tests cite them. A contract change
requires a corresponding decision entry in the same change.

## 1. Boundaries and settled stack

TI-Toolbox has three cooperating parts:

| Part | Responsibility | Source |
|---|---|---|
| Python package | Scientific computation, typed configuration, project paths and artifacts | [`tit/`](../../tit/) |
| Container server | FastAPI endpoints, job admission, dependencies, locks, resource budgets, cancellation and events | [`tit/server/`](../../tit/server/), [`tit/jobs/`](../../tit/jobs/) |
| Host application | Electron lifecycle and native integration; React workflow interface | [`desktop/src/main/`](../../desktop/src/main/), [`desktop/src/renderer/`](../../desktop/src/renderer/) |

The desktop, scripts and notebooks use the same Python science implementation. Numerical logic and
project-path rules do not belong in TypeScript. Pipelines expose typed configurations through
[`tit/config_io.py`](../../tit/config_io.py); filesystem locations come from the project's path
manager. [`contracts/openapi.yaml`](../../contracts/openapi.yaml) is the hand-written wire contract;
generated schemas and renderer types are build outputs.

A request value that names a subject or an on-disk entity is validated by pydantic before a route
runs (`tit.server.schemas.SubjectId` / `EntityName`); `PathManager` joins every user name through
`tit.paths.resolve_under`, and a read, listing or write at a jail boundary goes through
`resolve_within` / `resolve_leaf_within` and uses the path they return. The contract, and the
shapes CodeQL recognises, are in
[`dev/security/SECURITY_MASTER_DOCUMENT.md`](../../dev/security/SECURITY_MASTER_DOCUMENT.md#the-path-sanitizer-contract-v3) (ADR 33).

The core container has no Qt GUI, X11 display or FreeSurfer installation. Dedicated viewing uses
native TetraVox on the host GPU; surface run previews use the application's WebGL2 renderer and volumetric previews open in TetraVox (§7).
Dependency versions belong in the package manifests, lockfile and container blueprint, not prose
copies. Replacing these boundaries or adding a dependency is an architecture decision.

### Optional FreeSurfer preprocessing

FastSurfer remains the default. Explicit FreeSurfer jobs run recon-all and/or T1 thalamic
and hippocampal/amygdala subregions in disposable sibling containers. Subregions require a
completed FreeSurfer reconstruction; FastSurfer segmentation-only output is insufficient.
Workers bind the selected project, retain results under `derivatives/freesurfer`, share the
job resource budget and cancellation lifecycle, and use no named data volume. The image may
remain cached; the worker and temporary license mount are removed after execution.

**TI-Toolbox supplies its bundled FreeSurfer license automatically.** Users must never be asked
to register, bring a personal license or paste a key into Settings. FreeSurfer, QSIPrep and
QSIRecon share the packaged license resolver and stage the resolved file for their runtime.
The fallback resource is `tit/resources/freesurfer/license.txt`, shipped with upstream terms.
Existing environment, stored-user and system-file overrides remain optional compatibility inputs;
the packaged license makes a clean installation usable without them. A missing bundled resource
is an installation error to repair, never a reason to request a user's license. FastSurfer
segmentation remains license-independent. This restores the v2 provisioning policy (DECISIONS,
2026-09-20).

### Launch modes

There is one launch model, and the desktop application is it. `loader.py` (implementation
`tit/cli.py`) and Python-free `loader.sh` bootstrap that app: they resolve
`TIT_ELECTRON_EXECUTABLE`, then a managed install under the per-user data directory, then download
and checksum-verify the release asset for the platform, and start it before Docker. Any failure
prints one reason and falls back to the browser; `--desktop` makes that failure an error instead,
and `--browser` or `--no-open` skips the download. Both loaders keep the resolution in one function
named `resolve_desktop_executable`, and `--print-config` reports the outcome as
`desktop_executable` without touching the network. `--dev [DIR]` (equivalently
`TIT_DEV_REPO_DIR`, or `TIT_DEV=1`) switches only the *source* of the server and renderer: the
checkout — the one the loader itself lives in when no `DIR` is given — is bind-mounted at
`/ti-toolbox`, the server reloads, and its built renderer is served. A missing or stale
`desktop/out` is built by the loader itself (`ensure_dev_bundle`, `npm ci` first when
`desktop/node_modules` is absent; `TIT_DEV_NO_BUILD=1` opts out). It
does **not** change the UI — a checkout opens the same Electron window a user gets, taking
Electron from `desktop/node_modules` and, when that is absent, the installed desktop app with
`TIT_DEV_REPO_DIR` set (`dev/launch-electron.sh` prints the `npm ci && npm run build` line it
would have preferred). Only `--browser` and `--no-open` select the browser.
Flags, port selection, container naming/hash, attach/recreate and stop semantics are identical in
both modes, so every entry point can attach to and stop the same container. `--print-config` output is byte-identical between `loader.sh` and `loader.py`.
Standalone downloads keep the loader and `docker-compose.yml` together. Regular users need no checkout.
There are exactly two entry points, `loader.sh` and `loader.py`; no developer-only wrapper exists
(removed 2026-09-17). Either can live outside the source tree: `--dev DIR` or `TIT_DEV_REPO_DIR`
selects the checkout, independently of the project data path. On WSL2 a Windows `--project` path
(`C:\Users\me\project`) is translated to its `/mnt/c/...` spelling by both loaders
(`tit/launch.py::translate_project_path`); macOS and Linux are untouched. WSL2 is a Windows host
to both loaders (`is_wsl`, decided from `WSL_DISTRO_NAME`/`WSL_INTEROP`, never the kernel string,
which a Docker Desktop container shares): the Linux AppImage cannot run there, so the default UI is
the browser, the session URL is opened on the Windows side (`wslview`, then PowerShell, then
`cmd.exe`) and printed regardless, nothing is downloaded, and `--desktop` is refused with a reason
naming the Windows installer. An adjacent YAML or explicit
`TIT_COMPOSE_FILE` selects the launch specification. Python bootstraps its
launcher in a cache from its own release tag (`RELEASE_TAG`, stamped per release; `TIT_SOURCE_REF`
overrides it), never a branch, and forwards the adjacent YAML via `TIT_COMPOSE_FILE`; Bash without
an adjacent YAML downloads that tag's copy. An invalid explicit path fails rather than selecting a
different configuration.
Explicit browser/headless modes and development wrappers use the same Compose service and
container identity. All Docker launch paths require an explicit Attach or Replace decision when
any TI-Toolbox session is running, including another project's session. A session is a container
carrying the labels launchers stamp (`tit.stack`/`tit.project`, service `tit`); a container merely
run from the image — a scratch `docker run`, a job's FreeSurfer sibling, a GPU probe — is never
listed, selected or stopped. Multiple sessions require selection; only that selected session may be
replaced. `--existing recreate` (`TIT_LAUNCH_EXISTING=recreate`) without `--container` replaces the
only running session only when it is the requested project's own; another project's session must be
named or picked. Attach keeps its actual project and image; Replace uses the requested project and
YAML. This prevents accidental reuse or job interruption.

Electron owns its started or explicitly adopted Docker session. Closing the window or choosing Quit stops/removes that session and exits Electron.
Overview embeds the project path and folder picker when disconnected, served locally without
backend queries. The full labeled navigation is visible, with project tools disabled until connected.
Switch project first collects a new directory inline. Native confirmation grants the new host
mount and warns that jobs stop; the app validates the destination and Compose plan before
shutdown, then starts the new session and reloads its data. Cancel or an invalid destination retains
the current session; a failure after shutdown returns to welcome with a visible error. Named volumes
and project files survive session shutdown. Only running and queued jobs count as active;
shutdown errors cannot silently approve closure. Manually connected remote servers are not adopted
as local Docker sessions. Browser-only development remains persistent until
explicitly stopped. Development mounts the launched checkout; explicit `--host` runs the API
locally and stops it on exit. Host-only execution is not an image acceptance test.

## 2. Project and tab lifetime

Visited pages retain their component trees until the project session ends. Navigation hides and
inerts them rather than reconstructing forms, canvases or iframes. Form drafts, section choices,
scrolling, selected rows, camera and loaded data survive a return. Collapsing or expanding a pane
uses the same preservation rule.

Only the active page owns page commands, keyboard shortcuts and subject context. Hidden portals
must not capture focus or cover another page. A new page may inherit the active subject; an explicit
destination link may replace its selection. Project close or switch clears page memory and disposes
retained rendering resources, preventing one dataset's drafts from appearing under another.

Session drafts are distinct from machine preferences such as theme and pane width. Keeping a page
alive does not authorize restoring an unfinished scientific configuration after an application restart.

Sources: [`RetainedPages.tsx`](../../desktop/src/renderer/app/RetainedPages.tsx),
[`pageSession.ts`](../../desktop/src/renderer/app/pageSession.ts),
[`pageActivity.ts`](../../desktop/src/renderer/app/pageActivity.ts).

## 3. Run-page visualization

Run previews select scientific inputs without duplicating the full Viewer. The packaged guide has
coordinate space `guide-ras`; a guide pick may select an electrode name, net channel or atlas region,
but must never become a research subject's coordinate. Optimizer and Analyzer use this fixed guide.
Changing a subject must not rebuild or refetch a guide scene.

The Simulator draws subject-specific anatomy: the head of the job (or form) the user is working on.
Its subject-scoped scene is the coordinate authority for scalp placement; when subject geometry is
unavailable, the guide remains a visual fallback and does not authorize coordinate picking.
Typed subject coordinates remain valid inputs independently of the guide.

A payload change preserves the camera. Framing occurs on first load or explicit reset. Skin opacity
maps directly to normalized opacity, including both endpoints; grey matter remains opaque. Changing
opacity does not reload geometry or change configured electrodes or targets. Orientation cues remain
visible. Atlas-required previews wait for the atlas, and a failed build stays visible until retry;
old pending responses must not restart endless polling.

Sources: [`ScenePane.tsx`](../../desktop/src/renderer/pages/_shared/scene/ScenePane.tsx),
[`Simulator`](../../desktop/src/renderer/pages/simulator/index.tsx),
[`guide routes`](../../tit/server/routes/guide.py).

## 4. Controls and conventions

Section 11 defines the shared interface grammar. Pages use the existing UI primitives,
semantic tokens and schema-driven forms. Scientific scope appears with the work it controls;
commitment belongs to a predictable primary action. Long values, errors and dropdowns must remain
usable inside their pane and viewport. Every interactive node has an accessible name.

Computations return jobs rather than blocking the interface. Output paths and eligibility come from
server planning and validation. A client preview is not authority to bypass server admission checks.

A montage's electrodes have one name wherever a user reads them — the app, the reports, the cap
image and the docs: channel k (1-based) is electrodes **Ek+** and **Ek-**, and "Channel k" names the
pair (`electrodeSlotName` / `channelElectrodes` in `pages/_shared/scene/model.ts`,
`channel_electrodes` in `tit/reporting/generators/common.py`). Never "Pair k" or "A"/"B": those
read as the two channels of one beating pair. The rule is display text only — `electrode_pairs`, API fields
and on-disk names (mTI's lettered `TDCS_A…` files) are unchanged. Tests:
`desktop/tests/unit/scene-pane-model.test.ts` ("channel k is electrodes Ek+ and Ek-"),
`tests/test_overlay_colour_legend.py`.

## 5. Verification and frozen interfaces

Generated configuration schemas omit machine-dependent default values. QSI OpenMP thread fields
remain optional; omitting them resolves the existing host-dependent runtime default, while an
explicit value is preserved. A producer machine's CPU count must not become a wire-contract
constant. Desktop preprocessing continues to send resolved user resource preferences.

The verification procedure is [TESTING.md](TESTING.md). Host tests with mocked heavy
libraries do not prove numerical correctness; science changes require independent assertions against
real libraries. Published-result changes also require [release-specific scientific correction notes](../releases/v3.0.0.md#scientific-corrections).
UI tests run hidden and assess state, geometry and rendering assertions. An unavailable quiet check
is unverified, not passed.

Frozen paths are [`tit-bridge.d.ts`](../../desktop/src/shared/tit-bridge.d.ts) and [`contracts/`](../../contracts/).
The preload bridge has 25 top-level entries, enforced by `desktop/tests/e2e/smoke.spec.ts`;
`checkAppUpdate` (optional: absent means no update notice) reads TI-Toolbox's newest published
release in main ([`updates.ts`](../../desktop/src/main/updates.ts)) and never rejects — `{current,
latest, available, url, error, publishedAt, installer, highlights, prompt}`. The renderer polls it
once a minute; main asks GitHub again only 12 h after a good answer, or 1, 5, then 30 min after
failures. `prompt` is true until `snoozeAppUpdate` (optional, no arguments) records that the popup
was answered, which silences that version for 7 days (`updateReminder` in the user settings). The
popup opens on a page load's first answer or when the window regains focus, never mid-task.
`highlights` comes from the release notes and `installer` is this computer's asset. The check takes only `force`, makes no request in unpackaged or automated runs unless
`TIT_UPDATE_CHECK=1`, and reads `TIT_UPDATE_FEED_URL` in place of the GitHub feed;
`saveNativeTetravoxScene` adds native snapshot saving; `onNotificationSound` lets main have the
window play a job banner's TI-Toolbox sound; `assistant` (optional: absent means no Assistant pane)
is the host terminal of §6's user-run agent — `detect`, `start`, `write`, `resize`, `kill`,
`onEvent`, `openInTerminal`, `openPath` — all but `openPath` taking only `"claude" | "codex"` (plus
terminal size or typed input), validated in main; `start` and `openInTerminal` also take an optional options object of
enums only (`effort`: low, medium, high, default; `model`: default, opus, sonnet, haiku, fable —
Codex: default only), checked against an allowlist in main, which builds the flags itself; `start`
also returns the session's host project folder (`cwd`), and `openPath` takes one path string a
session printed, which main resolves against that folder, accepts only when its real path
(symlinks resolved) exists inside the folder's real path, and then reveals (a file) or opens (a
folder). Changes require this contract and a decision entry. Optional additions preserve prior behavior when
absent. This review requirement does not imply that every platform or runtime gate is automated.

## 6. Project overview, batch execution, the shared terminal, the guide and the Viewer

**Overview is an aggregate, not a client fan-out.**
`GET /api/catalog/project-summary` independently supplies identity, a background file-size scan
cached for five minutes, and retained job activity. Storage never blocks the subject matrix;
calendar days count job submissions in UTC, not file modifications or project visits.
`GET /api/catalog/overview` supplies project-wide
counts and readiness. Disk evidence wins; job state supplies pending or failed status only while the
artifact is absent. The vocabulary is `present`, `absent`, `partial`, `pending`, `failed`. Detailed
output browsing belongs to Results. Sources: [`catalog.py`](../../tit/catalog.py),
[`Overview`](../../desktop/src/renderer/pages/overview/).

**The server schedules batches.** `/api/jobs/groups` accepts a template plus optional per-subject
configs, tags and overwrite intent. The server assigns each generated config its own subject.
**One job per product runs at a time**: `tit.jobs.scheduler.PRODUCT_OF` maps kinds to Preprocessing
(`pre`), Simulator (`sim`), Optimizer (`flex*`, `ex`, `mex`, `leadfield`) and Analyzer (`analyzer`),
and a job of a product waits while another job of that product runs, whether it came from the same
group or a separate submission; other kinds are bounded by locks and the CPU budget only. There is
no concurrency setting: the retired `parallel_subjects` request field and `JobSpec.group_cap` are
ignored if an older client or `spec.json` still carries them. Parallelism inside a job is the job's
own (worker pools under the global CPU limit). Excluded alternative: a user-set per-group cap — it let
several FEM-class jobs of one product contend for the same machine. Cohort analyses remain single
jobs. Sources: [`jobs routes`](../../tit/server/routes/jobs.py),
[`scheduler.py`](../../tit/jobs/scheduler.py).

**An agent submits through the same routes.** `POST /api/jobs` and `/api/jobs/groups` take an
optional `created_by` (`gui`, `browser`, `api`, `notebook`, `agent`); absent means `gui`, any other
value is a 422. It is recorded in `spec.json` and passed to the runner as `TIT_INTERFACE`, and
nothing else depends on it, so an agent's job queues, runs, reports and renders exactly like the
app's, except that an agent's config gets the run pages' defaults (next paragraph). The agent
plugin's job server (`agent-plugin/mcp/jobs_server.py`) is a host-side client of these routes: it
sends `agent` and only the fields the agent chose, and writes nothing on the host — raw scans are
copied into `sourcedata/sub-<id>/<T1w|T2w|ct|dwi|fmap>/` by the agent's own file tools, under its CLI's
permission prompts. An agent's target region comes from `GET /api/catalog/regions?subject=&q=`
(`tit.catalog.find_regions`): the regions whose names have the query's words as whole words
("thalamus" is not "Hypothalamus"; side words dropped) in the subject's own atlases
and then in the shipped MNI volume atlases the Optimizer's picker lists for MNI space, each entry
with its `space` and ready `rois.all|left|right` (an MNI one a `SubcorticalROI` with
`atlas_space: "mni"`). A shipped MNI atlas's regions are named from the colour table
`resources/atlas/manifest.json` gives it (`tit.atlas.segstats.manifest_lut`), for the picker too. Its ROI construction (`tit.catalog.region_roi`) and the ROI picker's
`roiToConfig` are one rule kept in two languages — the picker rebuilds its ROI synchronously on
every selection for the live plan — and `tests/fixtures/region_rois.json` drives both. Excluded
alternative: a server-side "agent" API or an in-container agent, which would need the user's AI
credentials; the user's own agent runs on the host instead.

**App defaults: one table, served.** What the Pre-processing, Simulator and Optimizer pages start
with, where it differs from or adds to the config class's own defaults, is
[`tit/server/app_defaults.py`](../../tit/server/app_defaults.py) `APP_DEFAULTS` (per job kind:
`pre`, `sim`, `flex`, `flex_adaptive`, `flex_multi_threshold`, `ex`; `mex` starts at `MExConfig`'s own).
`dev/build_schema.py` writes it into `config.schema.json` as `x-app-defaults`, which
`GET /api/schema` serves; each run page renders once that document has loaded
([`forms/appDefaults.tsx`](../../desktop/src/renderer/forms/appDefaults.tsx)) and builds its form
from `x-app-defaults[kind]` over the class's schema `default`s. The server fills the same entry
(one level deep; sent fields win) into a config sent with `created_by: "agent"` —
`POST /api/validate/{kind}`, `/api/plan/{kind}`, `/api/jobs/preflight`, `/api/jobs`,
`/api/jobs/groups` including each `subject_configs` entry — and into every proposal step (a
`sim_from_flex` step takes `sim`'s). The app's own requests are unchanged: they send whole configs.
The Simulator puts the user's own defaults over that table: **Settings ▸ Simulator** renders the
Job settings form (`SimulationSettings`) and stores only its changes from `defaultJobSettings()`
in `localStorage` (`tit-simulator-defaults`, `pages/simulator/userDefaults.ts`, the way
`app/executionPrefs.ts` keeps Execution's). A row without settings of its own runs with them and
its dialog's **Reset to defaults** returns to them; a row's own settings never reach them or a new
row. They are the desktop's only: an agent's or a script's omitted fields still get the table.
The same document carries `x-kind-classes`, the job kind -> config class table the validate and
plan routes use (`tit.server.routes.validate`), which the plugin's `get_config_schema` reads
instead of keeping a copy.
Excluded alternatives: a copy of the table in the plugin or the renderer (the two drifted from the
pages by hand); filling defaults for every creator (a script that omits a field means the
dataclass default); a page-side fallback while the schema loads (a second copy, and a first frame
with values the server does not have).

**An agent proposes; the user approves; the server runs.** The project setting
`agent_auto_submit` ("Agent may submit without approval", `GET/PUT /api/settings`, default off)
decides whether those routes accept `created_by: "agent"`; off, they answer 403 naming
`propose_pipeline`, and every other creator is unaffected. The agent instead posts a proposal
(`POST /api/proposals`: title, rationale, ordered steps `{id, kind, config, subject_ids, after,
note, overwrite}`), stored as `code/ti-toolbox/proposals/<id>.json` by
[`proposals.py`](../../tit/server/proposals.py), which plans every step with the validate, plan
and preflight functions the run pages use (outputs, replacements, ETA and the plan route's lock
waits, `plan.lock_conflicts`, on a dry run as on a stored proposal; a flex/ex/mex step's target by
name, `plan.target`, from `tit.opt.roi_spec.config_target` — atlas labels through `region_name`,
the same naming the flex/ex reports' `roi_summary` uses, spheres by centre and radius, ex ROI CSV
names — which the card shows as the step's Target) and pushes `{"type": "proposal"}` on `/ws/jobs` (the
renderer toasts a newly pending plan; main's job notifier shows a native banner for it while the
window is unfocused and notifications are on). While
pending the user may edit a step's config, subjects or `overwrite` (re-planned on each edit), on
the card (subjects, run name, currents, the replace permission and the config JSON) or on the
step's own run page: **Open in form** opens Pre-processing, the Simulator (a `sim_from_flex` step
as a Flex-result row naming its flex step's run) or the Optimizer with the page's draft put aside
and the step loaded through that page's config→form mapping
([`stepForm.tsx`](../../desktop/src/renderer/app/proposals/stepForm.tsx)); the primary becomes
**Save to plan**, which sends the form back through the page's own builder as the step's edit, and
Cancel restores the draft. A step keeps its kind and runs one config on all its subjects, so a
form that would change the kind or differ per subject is refused with the reason, not saved.
`proposed_steps` keeps the agent's version and what is approved is what runs. Besides the Jobs
badge, the Overview lists each pending plan on one line with **Review**, which opens its card. Approval re-plans
every step and is refused (409) while a step has an error, a step waiting on nothing lacks an
input, or a step would replace output without `overwrite`. **The server queues approved steps
itself**: steps with no `after` at once, as jobs with the proposer's `created_by` and a
`proposal:<id>` tag; a dependent step when every job of the steps it names has succeeded (a
watcher follows the job manager's status stream), `skipped` when one did not. A `sim_from_flex`
step names an earlier flex step or a finished run and is resolved at that moment by
`tit.sim.montage_sources.resolve_flex_simulation`, which `GET /api/sim-from-flex` also serves to
the agent plugin's `simulate_flex_result`. **A flex run's electrodes are paired one way
everywhere:** by the optimiser's own `channel_array_indices` (`tit.catalog.pair_by_channel`;
consecutive only when that record is missing), with every channel kept, for the Simulator's flex
rows (`GET /api/catalog/flex-runs`), its Map-to-net (`…/mapping`), `/api/plan`'s flex montage
sources and `resolve_flex_simulation`, which all build the montage through
`resolve_flex_montage`. A net the run is already mapped to is read from its
`electrode_mapping_<net>.json`; the Hungarian mapping runs and the cache is written only the first
time. A flex search run with **Run simulation with mapped electrodes** (`enable_mapping`) leaves its own mapping under that same name
(`run_flex_search` renames SimNIBS's `electrode_mapping.json`); readers still take a run's
`electrode_mapping.json` by its `eeg_net` field when that net has no file of its own. Excluded alternative: consecutive pairing of the first four electrodes (it disagreed with
the catalog for an out-of-order record and dropped the extra channels of an mTI run). Step and proposal states are derived from the jobs at
read time. A finished plan (done, rejected or failed) can be dismissed (`POST /api/proposals/{id}/dismiss`,
stored as `dismissed_at`; the default list omits it); the Jobs page shows only pending and
in-flight plans as cards and finished ones in a collapsed "Finished plans" list. Finished
proposals are kept as long as finished jobs: `tit.jobs.registry.expired` (older than 30 days, or
beyond the newest 200) prunes both, jobs when the job manager starts and proposals when the
proposal watcher starts. Excluded
alternatives: a second form inside the card for every setting (a parallel UI drifting from the run
pages); queuing dependent steps up front with job-level `after` (the
submit-time preflight refuses a flex job whose head model a queued `pre` will make, and a
`sim_from_flex` montage does not exist yet); an agent that waits and submits each step (it
would have to stay connected for hours). The setting and the proposal routes are rules for a
cooperating agent, not a security boundary: anything holding the server token can call every
route, including approve.

**The user's own agent runs in a host terminal.** The Assistant page (`pages/assistant`, pinned
above System) hosts xterm.js over a node-pty pseudo-terminal that Electron main spawns on the host
— not in the container, where neither the CLI nor its login lives. The renderer can name only
`claude` or `codex`; main resolves the executable on the user's login-shell `PATH` (an interactive
login shell's `$PATH`, plus `~/.local/bin`, `/opt/homebrew/bin`, `/usr/local/bin`; Windows uses the
inherited `PATH`), runs it with cwd = the session's host project folder and adds
`TIT_SERVER_URL`/`TIT_SERVER_TOKEN` of the connected session to its environment, so the job server
reaches this app's server in Docker and native runtimes alike. The bundled `agent-plugin/`
(`Resources/agent-plugin`, or the checkout's) is attached for that session only: Claude Code with
`--plugin-dir`, Codex with `-c mcp_servers.ti-toolbox{,-jobs}.*` overrides, `env_vars` forwarding
the two variables and a `developer_instructions` pointer to `ti-run-pipelines`. The plugin's
`.mcp.json` starts both servers with `${TIT_PYTHON:-python3}` (Claude Code has no per-platform
command; it expands variables with a default); main resolves the interpreter on the same PATH
(`findPython`: `python3`; on Windows `py`, then `python`, then `python3`) and passes it as
`TIT_PYTHON` to Claude Code (unless the user set it) and as the Codex servers' `command`. A
plugin installed from the marketplace uses `python3` unless the user sets `TIT_PYTHON`. Both CLIs
also get `TI_TOOLBOX_REF=v<app version>` unless the user set it (Codex forwards it to the read-only
server with `env_vars`), so the packaged plugin, which has no checkout beside it, reads the wiki and
`tit` source of the installed release from GitHub instead of `main`. Nothing is written
to `~/.claude` or `~/.codex`; login state is the exit status of the CLI's own status command
(`claude auth status`, `codex login status`), its output discarded. The token is never an argument
and never logged. A session needs the main window's top frame, a loopback server origin and an
existing local project folder; there is at most one per CLI, a new start replaces it, and every
session ends on a main-frame navigation (connect, project switch or close, reload), window close
and app quit. **Open in system terminal** starts the same launch in Terminal (macOS: a self-deleting
`.command` script in user data, because LaunchServices passes no environment), the first of
`$TERMINAL`, `x-terminal-emulator`, `gnome-terminal`, `konsole`, `xfce4-terminal`, `kitty`,
`alacritty`, `xterm` found on the login-shell `PATH`, each with its own directory and command flags
(Linux; none found is an error that says what to install), or a new console (Windows). **Effort and Model** are per-CLI
session options the page keeps in `localStorage` and sends with `start`/`openInTerminal`; main maps
them to `--effort <level>` and `--model <alias>` (Claude Code) or `-c model_reasoning_effort="<level>"`
(Codex; no model flag), and passes nothing for "My CLI default". The default is Medium for both CLIs,
a change while a session runs applies on the next Start, and nothing is written to the CLIs' own
configuration. Claude Code sessions also get
`CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS=5000` unless the user set it: the job server's waits
(`watch_proposal`, `wait_for_job`) block until the next change, Claude Code moves a call still
running after that delay to a background task and wakes the agent with its result, and the job
server answers each `tools/call` on its own thread so the agent's other calls are not held up.
Excluded alternatives: running the CLI inside the container (no
CLI, no login there); a renderer-supplied command line (a served page could run anything on the
host); writing MCP entries into the user's CLI configuration (persistent side effects outside the
app). The pane draws with xterm's WebGL renderer, falling back to its DOM renderer when no GPU
context is available or one is lost; WebGL is what draws box-drawing and block characters as
joined cells (`customGlyphs`), which the DOM renderer leaves to the font. The page is a fixed-height
column at every window width, the terminal's host carries no padding (FitAddon counts its host's
height), and the grid is refitted on every host resize and the new size sent to the PTY. Printed
http(s) links open through `openExternal`. Printed file paths are links too
([`pathLinks.ts`](../../desktop/src/renderer/pages/assistant/pathLinks.ts)): an absolute path inside
the session's project folder, or a relative one starting `./`, `../` or a project top-level folder
(`derivatives/`, `sourcedata/`, `code/`, `rawdata/`, `sub-<id>/`), matched on the logical line (rows
xterm soft-wrapped, `isWrapped`, joined), so a wrapped path is one link from any of its rows; a click goes to
`assistant.openPath`, never the app-wide `openPath`, which maps server paths, not the host paths a
CLI prints. Main's containment check is the authority; the renderer's match only decides what is
underlined, and a refusal is a toast. Sources: [`assistant.ts`](../../desktop/src/main/assistant.ts),
[`Assistant page`](../../desktop/src/renderer/pages/assistant/index.tsx).

**There is one interactive log renderer.** [`logLines.ts`](../../desktop/src/renderer/app/jobs/logLines.ts)
normalizes and merges events; [`JobConsole`](../../desktop/src/renderer/ui/Jobs.tsx) renders them.
Clear hides lines through a local sequence watermark and never deletes server events or log files.
Run terminals retain jobs started by their own page session, including completed output; they do not
adopt unrelated historical jobs simply because a page was opened. Diagnostic excerpts remain excerpts.

**Guide assets are packaged and immutable.** `/api/guide/*` requires neither subject data nor a build.
The manifest enumerates available atlases and nets; responses are content-addressed. The `TVSC1`
surface budget remains 3 MB and 150,000 triangles per packaged surface, except each guide's `gm`, which is
its head's whole central surfaces, as on a subject. Subject eligibility is checked separately from guide availability.

**Viewer opening is a command.** `POST /api/view/open` resolves once and returns URL-addressed data
as host-addressed native scene data. Selection-only links prepare the Viewer; explicit Open in viewer actions load the selected artifact. Optional atlas selection retains the server default when absent or unavailable. See §7.1.

Completed job logs use an authoritative final event snapshot after the worker exits and its event
tail is drained. Live subscriptions resume from the next sequence and are reference-counted
across views; a closed terminal view cannot consume delayed replay as new output.

## 7. The viewer, the run-page renderer and the selection grammar

### 7.1 TI-Toolbox's own TetraVox is the only one it launches

TI-Toolbox installs its own TetraVox under its user-data runtime directory
(`runtimes/tetravox-<platform>-<arch>`) and launches nothing else: no application in a system
location, on PATH, or chosen through a picker is ever consulted (decision 2026-09-22). Each ordinary
desktop launch checks that directory without blocking the UI; an existing copy needs no network. When
none exists, setup asks GitHub for the newest TetraVox release, downloads the official package for
this platform — macOS arm64/x64 zip, Linux x64 tarball, Windows x64 zip — verifies it against the
SHA-256 digest GitHub publishes for that asset, unpacks it in a private staging directory (`ditto`
on macOS, `tar` elsewhere; Windows ships bsdtar), confirms the unpacked application's identity and
version, and renames it into place without administrator privileges. Startup, an explicit retry and
a Results open share one in-flight setup. No viewer window opens just because TI started. Errors
remain retryable while TI stays usable. Automated app sessions do not perform ambient downloads.

**TI owns updates.** Settings ▸ Viewer checks the newest release on open (and on **Check for
updates**), shows it beside the installed version, and its **Update to X** replaces the copy with that
release the same way, into a fresh directory swapped over the old one; it is refused while TI's viewer
is open, and a release already installed downloads nothing. "Open" means TI's managed executable or
any process in TI's viewer profile — a TetraVox the user installed neither blocks Update nor counts as
TI's viewer. The viewer is launched with `TETRAVOX_MANAGED_BY=TI-Toolbox` (the name its popup shows) and
`TETRAVOX_MANAGED_UPDATE_REQUEST=<userData>/tetravox-update-request.json` (decision 2026-09-22):
a TetraVox with the handshake keeps its own launch check and native **Software Update** popup, and
the popup is the consent. On **Update to X** it asks about unsaved edits, writes
`{protocol: 1, action: "update", id, version, current}` to that path (temporary file renamed into
place), and waits up to 15 s for `<path>.receipt.json` carrying the same id. TI polls the path with
`fs.watchFile` (1 s; the same on macOS, Linux and Windows, no URL scheme or file association),
consumes the request, answers `{protocol: 1, id, ok}`, waits up to 60 s for TI's viewer to quit (the
viewer quits on the receipt), runs the same verified update as Settings, and relaunches the viewer
with the last scene TI opened when it is still inside the active project — also after a failed
update, whose reason TI shows in a dialog. The request names no URL or path; TI installs the newest
release it verifies itself. No receipt within 15 s (TI not running, or a TI without the handshake)
withdraws the request and TetraVox stays open with an error. "Skip This Version" is TetraVox's
per-version skip, stored in TI's viewer profile. A TetraVox without the handshake ignores the second
variable and keeps its updater off; Settings' Update still works. On Linux the viewer is launched
with `--no-sandbox`, because the tarball's
`chrome-sandbox` cannot be made setuid-root by a user install. Earlier version-addressed
directories and a swap's `.previous` directory still identify as installed, so an upgrade of
TI-Toolbox never loses a working viewer. Version display is informational; minimum scene support
does not reject future majors. TI's copy always runs in its own profile
(`--user-data-dir=<userData>/tetravox-profile`), never Electron's default one, so it shares neither
settings nor the single-instance lock with a TetraVox the user installed, and with its own
TetraVox home (`TETRAVOX_HOME=<userData>/tetravox-home`, created if missing), so it shares neither
the rc file nor installed extensions in the user's `~/.tetravox`; `--user-data-dir` does not move
that directory. Plate captures and saved-scene previews use a throwaway profile with a
`tetravox-home` inside it. Nothing of TI's viewer is shared with a user's own TetraVox. Scenes reach
TetraVox only through TI's copy: `openPath` refuses `.tetravox.json`.

The Viewer page and Results actions build native `.tetravox.json` scenes. Main maps and validates the
scene against the active project's real path before launch and revalidates after confirmation. Dataset
paths are host-addressed; reference assets are staged into the project when needed. Export creates a
native copy without overwriting the saved source. A remote project without local filesystem access
cannot be opened natively; a downloaded scene JSON does not include its referenced datasets.

The TetraVox scene API is caller-independent: TI supplies the canonical project output path and an
optional expected attached scene path. TetraVox imposes no TI directory structure, session nonce, naming
convention, or native Save As default. The project policy remains in TI's main process and server.

TetraVox owns camera, layer editing, dialogs and scene serialization. **Saved scenes ▸ Save scene**
requests the live native serializer, then writes a new `.tetravox.json` under the active project's
`code/ti-toolbox/viewer/scenes/`. It captures the currently active TetraVox scene, including files
opened directly in that app, without requiring a prior TI open or matching its previous attachment.
Saving requires a running TetraVox process before requesting capture.
Visible saved-scene rows may request a cached sibling PNG through a jailed native preview IPC.
TetraVox's isolated offscreen job restores the saved scene's grid; a serial bounded queue avoids
competing capture jobs. Preview failure never prevents saving or opening. Inline scene information
uses actual dataset/layer counts and filesystem modification time; creation is shown only when a
filesystem birth time exists, never inferred from ctime.

Native saved scenes reopen at their original project path so scene-relative datasets retain their
anchor; only legacy server-URL scenes are exported into a localized copy.
Existing files are never overwritten. The builder recipe is not a
fallback: it cannot contain edits made in the native window. The optional `supportsSceneSave` capability
is false when absent; Save stays unavailable until a capable native app is selected. A correlated,
validated native receipt and destination path are required before TI claims a save or refreshes the list.
The builder's Save selection and Recent controls are removed; its file-list Reset remains. Installation under the TI user directory is
not a filesystem sandbox. Existing standalone installations retain their updater ownership and profile.

Scene handoffs serialize and require confirmation when a scene might replace an existing view or
process inspection is unavailable. Cancellation launches nothing. Blank launches only open/focus the
app. macOS scene launches explicitly request reopen/activation through the selected app bundle after
queueing the file; this avoids relying on file-open alone to reveal a minimized window. A successful
legacy request returns `launch-requested`: process handoff does not prove the scene loaded
or the OS granted foreground activation. A capable native app exchanges versioned requests and
receipts through a private per-user temporary directory rather than an unauthenticated listener.
Request IDs correlate replies; stale receipts cannot satisfy a later request, repeated dispatch is
serialized, and cancellation or unknown busy/unsaved state cannot discard user work. A minimized
window is restored and an upstream process with no window recreates one before accepting a request.

The Viewer remains one bounded workspace: independently scrolling builder on the left, launch and
saved-scene library on the right. Deletion removes no dataset; scene health describes reference
availability rather than numerical validity. External references are not probed by the server.

**Release boundary:** verified initial setup is currently wired for macOS archives. Linux tar installs
remain discoverable but are not automatically downloaded because their native updater is notify-only.
Windows automatic setup awaits an updater-compatible per-user package that cannot replace another
installation. Existing installations can still be located on both platforms. These are outstanding
implementation/platform gates, not a reduction of the requested three-platform release scope. Local
unit checks do not prove signing, native updates, scene rendering or OS foreground behavior.

Acknowledged live-scene requests and native no-window recovery are implemented in TetraVox PR #44.
The [upstream integration record](../../dev/upstream/tetravox-live-scene/README.md) identifies that
generic API and TI's adapter boundary; verification evidence is in TESTING and outstanding release
acceptance is in ROADMAP. Installed builds without `sceneApiProtocol: 1` cannot use TI live saving;
the capability becomes available when a compatible TetraVox package is installed.

Official-release acceptance remains a real package matrix: macOS arm64 and x64, Windows x64, and
Linux x64 under Wayland and X11. Each leg covers clean setup, reuse and native-owned update/relaunch;
closed, minimized and no-window handoff; paths with spaces and non-ASCII characters; preservation of
busy/unsaved work; and isolation from a second installation. Linux adds no display server, and OS
foreground restrictions may yield activation/attention feedback rather than unconditional focus.
Sources: [`native setup`](../../desktop/src/main/tetravoxNative.ts),
[`handoff`](../../desktop/src/main/viewerHandoff.ts),
[`native scene bridge`](../../desktop/src/main/nativeSceneBridge.ts),
[`scene export`](../../tit/server/routes/viewers.py), and
[`saved-scene library`](../../tit/server/routes/viewer_library.py).

### 7.2 Run-page surface selection and volumetric previews

[`scene/`](../../desktop/src/renderer/scene/) renders surfaces, screen-space markers and atlas
selection without an iframe or a second graphics dependency. Guide labels align with their geometry.
A head's `gm` part, subject or packaged guide, is its two central surfaces, whole and with their own triangulation, which is
what TetraVox and Blender's glass read and what the atlas annotations label vertex by vertex
(`tit/scene/build.py`); with no central surfaces a subject falls back to the head mesh's tag 1002, and `guide_build` refuses. It has no
cerebellum or brainstem. The head mesh's floor still frames the head (`mesh_floor_z`). Excluded
alternative: simplifying it, since grid clustering opens holes in a closed surface (2,471 boundary edges at
150,000 triangles on sub-CHN, 969 at 500,000). `desktop/tests/e2e/real/atlas-borders.spec.ts` bounds
the fragmentation of the region borders in the pane's own pixels.
On the MNI guide, a cortical label volume (Harvard-Oxford cortical, Schaefer, Glasser) is frozen as per-vertex labels on that cortex
(`guide_build.paint_on_cortex`), each vertex looking only on its own side of the midline. Its ROI stays the label volume, so its manifest `kind` stays
`subcortical` and `aligned_to` says `gm`. Every sub-cortical atlas, on either guide, keeps its own marching-cubes surface of the NIfTI, drawn with the skin and without the cortex. The Simulator's pane neither fetches nor draws a cortex (`ScenePane.cortex`). Every `/api/guide/*` payload URL carries the manifest's `content_hash` as `v`, because the payloads are cached for a year per URL. Only the Visual exporter's Networks pane offers to hide the cortex: `ScenePart.switchable` puts a switch in **Layers** that sets the part's opacity to 0, which takes it out of every draw and pick pass without moving the camera or uploading again.
A labels payload carries its surface's first and last vertex in place of all of them (`tvsc.encode_labels`, flags bit1), which the pane still compares; `gii` is written only when asked for.
A triangle's majority region label controls flat shading and picking; rotating its vertices preserves
winding and prevents the provoking vertex from assigning a minority label. Triple junctions retain
their original ordering.

Electrode color expresses availability and channel membership, with no additional selection ring.
EEG electrodes (occluded markers) are drawn as the Blender exporter's electrode model — its profile,
revolved, 192 triangles, plus a 72-triangle gel slab, from `dev/export_electrode_model.py` into
`scene/electrodeModel.ts` — in one instanced draw per pass. Each stands with its base on the skin
and its axis along the outward scalp normal (`scene/electrodePose.ts`: skin vertex normals within
5 mm, base on their plane) and is bent onto the scalp by a least-squares quadric of the skin around
it; poses and quadrics are computed once per net and skin. By default every electrode is the 6 mm
cap marker. The montage pane's **Actual size** switch draws the electrodes in a channel at
the job's `electrode_shape`, `electrode_dimensions`, `rubber_thickness` and `gel_thickness`
(`SceneMarker.pad`), the rest hidden (`SceneMarker.hidden`, kept in place so indices do not move) —
except while a montage is being written (the page passes `onPairsChange`), when the rest stay cap
markers, because the net is what the next click picks from;
a size, gel or switch change only rewrites per-instance buffers. The two switches share one
wrapping row under the legend. Depth-tested against the skin, so
electrodes touch the scalp at every view angle and are hidden on the far side. Names sit on the
model's top and show only while that top faces the viewer along the electrode's scalp normal (the
direction the depth test hides it by; the direction from the head's centre left names on hidden
electrodes near the silhouette); picking draws the same instances. Markers drawn over everything (placement dots, sphere
centres) stay screen-facing dots. Excluded alternatives: turning the marker depth test off (the far
side of the net shows through the head), lifting a screen-facing dot off the scalp (it floats at the
silhouette), and drawing every net electrode at the configured size (a 185-electrode net at 25 mm
is a solid carpet).
The form, channel legend and preview share one palette and one selection model. Atlas clicks and ROI
chips edit the same region list. While the Simulator's **New montage** form is open the pane draws
the net its EEG net select names, and the form and the pane share one slot cursor (E1+, E1-, E2+, …,
owned by the page): opening a slot's picker aims the next click at it, a pick in either fills it and
moves on to the next empty slot, a click on a set electrode clears it, and an electrode set in one
slot is listed but not pickable in another. Coordinate picking remains constrained by §3.

**The Simulator's scene draws one focus, and nothing else.** The focus is what the user last
touched — a job row (the row or any control in it), the open New montage form, or the open New
placement form — and the pane's props are a pure function of it and the page's data
(`pages/simulator/sceneFocus.ts`: `resolveFocus`, `sceneFor`). The head is always the focused
row's own subject (the montage form's row's; the placement's subject) — the guide stands in,
labelled in the hint, only while that head is unavailable, and a net the subject lacks is said to be
missing, never drawn on another subject. A row draws only the net its cells show (a montage row's
net, a flex run's placement) and its channels, and the hint says what a click does or what to
choose; the montage form draws the net its draft names (it opens on the focused row's net, else
none) and takes the picks; the placement form takes the clicks. Opening a form focuses it; clicking
a row while a form is open focuses the row and leaves the form and its draft open; touching the
form, or a scene pick, focuses it again; a closed form or a removed row falls back to a row that
exists. A row's action buttons (remove, settings) leave the focus where it is; Duplicate focuses
the copy. No button discards a draft: New montage shows the open one, the placement form opens over
it, and Edit with a draft open shows the draft and says why. Excluded: a "last net touched" or a
preview pushed up from the table by an effect — two sources of truth that drifted (a fresh page
drew a net no row had, a draft hid the row the user clicked).

Optimizer and Analyzer select cortical and subcortical atlas regions on precomputed, packaged
Ernie reference anatomy, including translucent skin. The scene atlas selector and target form share
atlas/mode/region state; switching atlas clears incompatible labels. Subcortical targets default to
`labeling.nii.gz`; its build-time label filter excludes background, CSF, ventricles and other
non-subcortical compartments. No subject atlas extraction runs when browsing these guides.
Only the selected atlas surface and skin are fetched. Guide coordinates never become scientific
coordinates. Masks, spheres and saved coordinate targets retain explicit native TetraVox inspection.
Peeling and isolation controls are omitted. `POST /api/scene/target-preview` remains the explicit native volume path.

Optimizer mask targets explicitly declare Subject or MNI space. Subject masks retain their
coordinates; MNI masks use SimNIBS’ subject registration with nearest-neighbor resampling,
not only the conformation affine. The existing volumetric ROI config carries whole-mask targets
with a null label. In stacked layouts, run panes fill the page width and receive viewport-scaled
height; desktop pane widths remain remembered for the wide layout.

Analyzer reuses that mask registration and picker through additive `analysis_type="mask"`
and `mask_path` fields; absent `mask_path` preserves existing ROI behavior. Positive voxels
select nodes on the subject GM surface (area statistics) or voxels in the subject field grid
(volume statistics, intersected with the selected tissue). Group masks require MNI coordinates
so each subject gets its own registered target. Nearest-neighbor sampling preserves membership;
`tests/numerical/test_analyzer_masks.py` pins transformed landmarks, membership, and units.
Analyzer `analysis_type="subcortical"` takes a volume atlas (`atlas`: a subject atlas the catalog
lists, or a shipped MNI atlas id with `coordinate_space="mni"`) and region names or labels; an exact
label name wins over a longer name containing it. The labels, islands removed, become one binary
mask in the atlas's own space that goes through the mask path above, so an MNI atlas gets the same
registration and a deep structure in mesh space fails with "does not overlap the gray-matter
surface". Output folders are `subcortical_<region>_<atlas>`, and `mask_<file>_<space>_<digest>` for a mask;
`tests/numerical/test_analyzer_subcortical.py` pins label membership.

**A network target adds lines, not a viewer.** The Optimizer's `network` ROI mode draws the subject's
grey matter in the network's own atlas (the pane never offers another) and the listed edges' streamlines over it
(`GlScene.setLines`, `SceneLines`). Lines are `LINE_STRIP` with primitive restart, about two device
pixels (half-pixel offset draws, since `gl.lineWidth` is a no-op), drawn over the finished head because a
streamline runs inside the cortex, whose depth would hide it, and depth-tested against each other only. Each is
shaded by its angle to the view, over a dark rim. The chosen network is coloured by local direction in the
subject's world axes (red left-right, green front-back, blue up-down; a `null` in `SceneLines.colors`). No key
is drawn; the wiki explains the colours. A connection only on offer is `OFFERED_LINE`, grey, and lies behind
(`SceneLines.behindFrom`). The cortex is see-through and colourless, and only the regions the chosen
connections join are tinted in their atlas colours (`ScenePane.tinted`). Subcortical ends are not tinted: a
subject's scene serves the skin and the cortex and no subcortical surface. Decision S1 still holds: no
colormap and no field. A click within 4 CSS px
of a line wins over the surface and reports pick kind 3 with the line's group; the pane holds no
selection, and the page toggles that pair. Only By connection takes line clicks. No click on the
brain picks a region; regions are chosen in the form. At most 64 edges are drawn: the selected ones, then the 12 largest
others; `thinLines` keeps about 700 streamlines, every k-th of each edge. The fibres and tints are the
subject's own, so `ScenePane` draws neither on a stand-in head and says which head it is. A payload held on
screen while the next edge list loads is renumbered by pair (`regroupLines`). The value, table and mask form are
`pages/_shared/roi/NetworkPanel.tsx`, the pane is `pages/_shared/scene/NetworkPane.tsx`. Editing the
selection, thresholds or name drops the mask and sets `stale`, which is what disables Run until **Use this
network** is pressed; a current mask of the same name, pairs and threshold is reused, not rewritten.

### 7.3 Pipeline canvas (removed)

The graphical pipeline feature was removed on 2026-09-13. Dedicated processing pages submit
existing jobs and job groups; standalone Notebooks remain available for scripted workflows.
This section number is reserved. See the removal decision in [DECISIONS.md](DECISIONS.md).

### 7.4 One selection grammar

Set selection uses [`SelectionList`](../../desktop/src/renderer/ui/SelectionList.tsx): plain click
selects one, Shift-click extends a range, modifier-click toggles, modifier-A selects the filtered set
and Escape clears. All/None affect visible rows while preserving hidden selections. Selection order
determines submission order. Unavailable rows remain visible with their reason and cannot enter a
run through bulk selection. Participant row lists preserve repeats needed by paired studies.

A run's grid and action digest derive from one `PlanModel`. They do not maintain separate counts.
Registry order owns navigation and shortcut numbering; subroutes do not create extra page instances.

### 7.5 A run page that submits many jobs describes them as a table

Simulator, Analyzer and Optimizer use explicit job rows. A row owns its subject and all inputs that
differ between jobs; duplicate-and-edit expresses repeated work without implicit cross-products.
Incomplete rows remain editable but are not submitted. A cohort mode uses those same rows and rejects
incompatible shared settings. Submission preserves the table. Mixed job kinds require separate group
submissions, so the UI must not imply atomicity across them.

Flex planning resolves the exact absolute subject output folder before submission and reuses that
configuration. Automatic names refresh after successful submission. Python's literal output-folder
semantics remain unchanged. Simulator rows own `map_to_fsavg`, default false in the UI, including old
saved settings without the key. The Source panel builds forward solutions; standalone Python mapping
remains available.

### 7.6 Notebooks

Notebooks are `.ipynb` files inside the project's notebook directory. The server owns one SimNIBS
kernel per active notebook and the kernel budget/reaper; clients read those limits from the API.
Kernel execution has the container user's project access and is not a sandbox.

Outputs are attributed by parent message ID. Completion waits for both execution reply and idle;
restart joins message pumps before closing sockets and recreates channels. Completion/signature
requests use an existing kernel and never start one on a keystroke. Saves validate nbformat and
preserve unknown fields. The getting-started example is seeded once, so deletion stays deleted.

Navigation preserves the kernel and flushes unsaved edits. Window close releases kernels; the server
reaper and shutdown are backstops. Rich interactive widgets are outside this notebook surface;
static outputs remain supported.

Sources: [`kernels.py`](../../tit/server/kernels.py), [`notebooks.py`](../../tit/server/notebooks.py),
[`notebook session`](../../desktop/src/renderer/pages/notebooks/session.ts).

## 8. The science pipelines, end to end

All entry points use these same Python modules and path-manager output locations:

| Workflow | Computation and outputs | Source |
|---|---|---|
| Simulation | SimNIBS solves each montage channel, then TI metrics are derived; high-frequency and TI field artifacts belong to the simulation | [`tit/sim/`](../../tit/sim/), [`calc.py`](../../tit/calc.py) |
| Flex search | Differential evolution over electrode placement, optional multi-start selection, net mapping and full-resolution simulation | [`tit/opt/flex/`](../../tit/opt/flex/) |
| Ex / mEx search | Exhaustive evaluation within configured electrode buckets and current discretization | [`tit/opt/ex/`](../../tit/opt/ex/), [`tit/opt/mex/`](../../tit/opt/mex/) |
| Analysis and statistics | Subject/cohort metrics over selected fields, spaces and targets | [`tit/analyzer/`](../../tit/analyzer/), [`tit/stats/`](../../tit/stats/) |

Flex-to-simulation uses the electrode mapping as a montage input. A simulation is not an optimizer;
Flex does not promise a global optimum; exhaustive search is exhaustive only within its configured
discretization. Flex's CPU setting does not imply parallel differential-evolution candidates.
Run names and output folders identify real destinations, so replacement rules apply to repeated names.

**A simulation's output is its field mesh; NIfTIs are opt-in and everything not saved is produced
on demand.** A run writes the selected fields into one volume mesh,
`<sim>/<TI|mTI>/mesh/<sim>_<TI|mTI>.msh` (default `TI_max`/`mTI_max`, `hf_peak`, `hf_rms`:
`tit.constants.DEFAULT_OUTPUT_FIELDS`, or its carrier fields for a carrier-only run) and one
central surface mesh, `<sim>/<TI|mTI>/mesh/surfaces/<sim>_<TI|mTI>_central.msh`, and keeps the
channel meshes in `high_Frequency/mesh/`. The surface is written in process by
`tit.volume_fields.central_surface`: the volume fields and each channel's `E` interpolated onto the
m2m central surfaces (lh then rh) in one stacked `interpolate_to_surface` per hemisphere inside
the grey-matter tetrahedra -- what `msh2cortex` does -- with `TI_normal`, the envelope of the
channel fields along the node normals, beside them (none for a carrier-only run). SimNIBS's
surface overlays, `msh2cortex`, FreeSurfer `lh|rh.*` files, a separate
`_normal.msh`, `grey_`/`white_` meshes, mTI per-pair `TI_AB`… meshes and Gmsh `.opt` views of our
meshes are not written. `map_to_vol` (the Simulator's **Write NIfTI volumes**) adds one 3-D NIfTI
per mesh field for all head tissues (electrodes and gel removed) and its grey- and white-matter crops (`grey_`/`white_`
names, cropped on the fly, `tit.tools.mesh2nii.TISSUE_TAGS`), and `map_to_mni` (which requires
it) their MNI copies and the MNI T1; the NIfTI set must equal the mesh field set or the run fails
(`check_niftis_match_meshes`). The Viewer shows the volume mesh as grey matter only (the scene's
per-tag `tagStyle` hides every other tissue; `ViewLayer.visible_tags`), windowed on grey-matter
element values. A field or NIfTI a
step needs and the run did not save is produced by [`tit/volume_fields.py`](../../tit/volume_fields.py)
with the simulator's own `compute_volume_fields` on the kept channel meshes, persisted into the
simulation (volume mesh and central surface; or `<mode>/niftis/`) and announced in one
sentence before the work; a run whose central surface is missing or lacks a volume field or
`TI_normal` (one made before the surface carried it) gets it rebuilt from the volume mesh, with
`TI_normal` copied from its old `_normal.msh` when present, else computed from the channel meshes,
after checking that the m2m central surface has the run's node count (a re-segmented subject is
an error); old files are never deleted and nothing reads them; the analyzer records it as `on_demand_note`. Writes are staged in a
hidden `<sim>/<mode>/.on-demand-*` folder and renamed into place, the volume mesh last, so "the
volume mesh carries the field" implies its derived files are complete. A voxel analysis asks the
field selector first and produces only what it does not find. A run whose record has
`map_to_vol` also gets every produced field's NIfTIs (all converted meshes, its spaces), so its NIfTI
set stays its mesh field set; a run without NIfTIs has no such set, and its `niftis/` (created only
when something is written) holds just the NIfTIs voxel steps asked for. Missing channel meshes,
an envelope of a carrier-only run and an unsaved `hf_power_density` are errors naming what is
missing, never a fallback. Excluded: NIfTIs by default (most of a run's post-processing for files
most analyses never read) and on-demand results that are not persisted (every later step would
redo them).

**A field has a saved name and a display label, both from `tit.constants.FIELD_REGISTRY`.** The
saved name (`TI_max`, `mTI_max`, `TI_normal`, `TI_avg`, `hf_peak`, `hf_rms`, `hf_power_density`)
is what files, configs, IDs and scripts use; the label (`TI_{max}`, `mTI_{max}`, `TI_{normal}`,
`TI_{avg}`, `HF_{peak}`, `HF_{rms}`, `p_{HF}`) is what a person reads, with `X_{sub}` drawn as a
subscript. The desktop mirrors the registry in `desktop/src/renderer/pages/analyzer/fields.ts`
(`tests/test_field_registry.py` holds name, label and units equal) and renders labels with one
helper, `fieldLabel()` + `<Subscripted>`; a place that holds no markup (a `title`) shows the
saved spelling. It copies no description: the Simulator's Output fields link to the wiki's
definitions (`wiki/field-definitions/#quantities-of-interest`; the carrier-only control to
`wiki/simulator/#carrier-only-control`) instead of tooltips.
The TetraVox scene writes `fields: {<name>: {label, units}}` on every field-mesh
layer from the same registry. `hf_peak` is zero-to-peak; `hf_rms` = √`hf_power` is the RMS
carrier field over time; `hf_power_density` is the absorbed (Joule) power density, never called
SAR. Every field is described neutrally (what it is, its formula, units and peak/RMS convention):
none is designated the one to compare with exposure limits or called a compliance metric, and none
is hidden, disabled or steered against for policy reasons; a field option is disabled only when
the field cannot be produced (`tests/test_field_registry.py`,
`desktop/tests/unit/field-descriptions.test.ts`). The analyzer's carrier
metrics are `hf_peak_*` / `hf_rms_*` (`hf_peak_focality`, `hf_rms_focality`,
`hf_peak_focality_{50,75,90,95}_area`, their ROI/GM means) and `ti_selectivity`; Ex/mEx write
`HFpeak_Focality` and `TI_Selectivity`, the group summary `HFpeak_Focality`, `HFrms_Focality` and
`TI_Selectivity`. The retired spellings are kept out of everything but the history files by
`tests/test_field_rename_guard.py`. Excluded: deriving labels from names in each consumer (three
spellings drifted within a week), and reading an old run's retired field (its `hf_rms` is produced
on demand from the channel meshes like any missing field).

Ex previews count the engine’s electrode arrangements and valid current splits separately;
total iterations are their product, including one split for fixed balanced currents.
Ex runs one balanced split by default: `ExConfig.channel_limit=None` is `[(total/2, total/2)]`
(`generate_current_ratios`), and the page and `APP_DEFAULTS["ex"]` start at a 1.0 mA limit for
2.0 mA total; only an explicit limit above half the total sweeps. `run_config.json` records the
limit enumerated (`total/2` when unset); a null there is a run from before 2026-10-24, which swept
to `total - step`.
`ExConfig.min_electrode_distance` (mm, 0 = off) is applied inside the enumeration
(`_electrode_combinations`), from the leadfield HDF5's own `electrode_pos`
(`tit.opt.leadfield.leadfield_electrodes`, read once per run with the names). The client has no
positions, so with a distance set the Ex count shown is `POST /api/plan/ex`'s
`search_space.n_combinations` only when `search_space.min_electrode_distance_applied`; otherwise,
and until the row's own plan arrives, the line is the unfiltered count marked as an upper bound.
The plan never fails on an unreadable leadfield (a dependent step's leadfield does not exist yet).
A leadfield is the field of one electrode placed at every position of its net, so that electrode
is part of what the leadfield is. `LeadfieldConfig` carries `SimulationConfig`'s
`electrode_shape`, `electrode_dimensions`, `gel_thickness` and `rubber_thickness` (defaults: ellipse
8 × 8 mm, 1 mm gel, 2 mm rubber); `LeadfieldGenerator.generate` sets them on SimNIBS's
`TDCSLEADFIELD.electrode` (thickness `[gel, rubber]`, as the Simulator does) and, once SimNIBS has
written `<sid>_leadfield_<net>.hdf5`, records them in `<sid>_leadfield_<net>.json` beside it (a
sidecar from an earlier run is removed before SimNIBS starts). `GET /api/catalog/leadfields`
reports the sidecar as `electrode`, `null` when it is missing or malformed; the Optimizer shows the
electrode beside each leadfield and a `null` as "electrode not recorded", never as today's
defaults, because a leadfield without a sidecar may have been computed with any electrode. There
is one leadfield per subject and net (SimNIBS names the file), so another electrode for the same
net replaces it (`overwrite`). The Optimizer's **Generate leadfield** opens a step with the shared
Electrodes section, at those defaults, and queues the job only when it is confirmed; for a net that
has a leadfield, the row editor's **Regenerate…** opens the same step at the electrode it records
(defaults when none is recorded). The step always sends `overwrite: true` in the config, so the
plan marks an existing leadfield as replaced, the submission's 409 opens the shared existing-outputs
dialog, and only **Replace and rerun** resends it with the request's `overwrite`. Excluded: the
electrode in the file name (SimNIBS names the file and every reader takes the net from it) and
SimNIBS's own HDF5 attributes (names, centres, cap and tissues; no geometry).
Flex exposes Mean TImax, Max TImax (ROI 99.9th percentile), Threshold-free focality and
Threshold-based focality. The latter retains fixed, adaptive and multi-threshold execution;
Multi-threshold (`flex_multi_threshold`) runs the threshold-based objective once per pair of thresholds; it is
not a new objective and computes no Pareto front.

The fsaverage projection of a simulation is one SimNIBS surface mesh per spacing,
`PathManager.sim_fsaverage_fields` (`<sim>/fsaverage/sub-<id>_sim-<sim>_space-fsaverage<N>_fields.msh`):
SimNIBS's fsaverage central template, lh nodes then rh, one node field per quantity, with its Gmsh
`.msh.opt` and a same-stem `.json` provenance sidecar — the layout of SimNIBS's own `fsavg_overlays`,
so it opens in the Viewer and Gmsh. It is the only projection format written or read: surface statistics
(`tit/stats/surface.py`) read its node fields, and a missing `.msh` is a missing input that names the
re-projection. Writer and reader both run under `simnibs_python` with SimNIBS's mesh I/O; node order is
pinned by `tests/numerical/test_fsaverage_msh.py`. A surface statistics run writes its maps the same way,
through the same writer, as `surface_stats.msh` (`t`, `p`, `sig_mask`, `cluster_id`, `r` for correlation,
and the group or cohort mean field) with a `.json` of its settings, and its tables as CSV
(`significant_clusters.csv`, `null_distribution.csv`, `cluster_subject_values.csv`). fsaverage data is
`.msh` end to end; no fsaverage output is `.npz`.

**EEG caps are warped onto an existing head model the way charm warps them, by a request, not a
job.** The optional `caps` panel (Settings ▸ Extensions) calls `/api/caps/*`
([`routes/caps.py`](../../tit/server/routes/caps.py)), which calls [`tit/caps.py`](../../tit/caps.py):
`warp_caps` reads `m2m_<id>/<id>.msh` once, crops it to its skin triangles (tag 1005) and calls
SimNIBS `warp_coordinates(cap, m2m, "mni2subject", out_name, out_geo, mesh_in=skin, skin_tag=1005)`
per cap — charm's own final step — writing `m2m_<id>/eeg_positions/<cap>.csv` and `.geo` through a
hidden temporary name, so a failed warp leaves the previous file. Sources are SimNIBS's
`resources/ElectrodeCaps_MNI` (the image adds TI-Toolbox's caps there; `tit.caps.TIT_CAPS` names them so their `source` is `ti-toolbox`) and the project's
`code/ti-toolbox/eeg_caps/`, filled by `POST /api/caps/upload` (validated `Type,x,y,z,name` rows in
MNI millimetres, at most 256 KiB; a name the image ships is refused). Replacing a net already on the
subject is a 409 until `overwrite`, answered in the panel by the existing-outputs dialog. Cap names
are single path components that must be listed by `GET /api/caps/available`; writes are confined to
the project. `GET /api/caps/inspect` reports per-electrode nearest-neighbour spacing, the distance to
the nearest full-resolution skin node, pairs closer than 2 mm (collapsed), duplicate labels and, with
`compare`, each electrode's nearest electrode in a second net. Its skin nodes come from the scene
service's cached `skin` surface (one shared build, keyed on the mesh's size and mtime), falling back
to reading the mesh only when that surface was simplified. The panel opens on the current subject
if it has a head model, else the first that does, with its first net inspected. A cap's status is only whether it
is on the subject, with the subject copy's mtime as its applied date. The warp is pinned against charm's own
output by `tests/numerical/test_caps_warp_realdata.py`. Excluded alternative: re-running charm
(minutes, and it rebuilds the head model) or a `caps` job kind (a warp is 2.4 s plus a 0.8 s mesh
read on ernie; a job would add queueing and a lock for no benefit).

**Tract renders are a `blender` job, `_type: TractVisualConfig`.** [`tract_publication.py`](../../tit/blender/tract_publication.py)
reads a simulation's `tract/` directory (`<bundle_or_all>.trx` with per-vertex `ti_along`/`ti_max`
in m2m world mm; the reader is [`tract_data.py`](../../tit/blender/tract_data.py), which takes a file's
edge ids from its own record in `summary.json`), subsamples to `max_streamlines` with odds rising
with each streamline's `ti_along_max`, and writes into `visual_exports/sub-<id>/<sim>/networks/<datetime>/` a
self-contained web viewer and, where the whole tractogram has a current measurement, a connectome figure (both on by default) and, through a
`bundle_<colour>/manifest.json` bundle rendered by [`tract_scene.py`](../../tit/blender/tract_scene.py)
in the pinned Blender's own Python, one PNG figure per colour and opt-in turntable and propagation MP4s.
The bundle's paths are relative to the manifest, so another Blender can re-render it. Colours are
averaged along each fibre over ±3 mm for display (tractography tangent noise makes per-point
`ti_along` jitter ~28 % per millimetre) and `network.json` says so; thresholds and edge rankings use
the tract pipeline's own per-streamline and per-edge statistics; `vmax_v_per_m` fixes the colour
window so runs compare on one scale. Figures and videos are network-focused by default (`focus`):
the montage's bundle (`network_bundle`) and its strongest `summary.json` top edges (from a
current whole-tractogram run, drawn from `all.trx`; without either, the bundle alone, and the log says why) with at least `network_min_streamlines` are drawn as whole tubes of one width per streamline (only colour varies
along a fibre), the endpoint regions they reach most are lit from the subject's own labels (charm
annotation on the central surface, `labeling.nii.gz` or the FastSurfer aparc+aseg for the rest);
`network.json` states bundle-level medians, which hold across tractography tools, not a single top
edge, which does not. `align_index`
(`ti_along / ti_avg`, a diverging map about 1 on a log2 scale) is a second colour mode and the
viewer's default when the TRX carries `ti_avg`. Every quantity is named as a field descriptor, and the propagation video's caption says it shows where
fibres project, not evoked activity. Excluded alternative: STREAM-4D's code and `template.blend`
(non-commercial licence, incompatible with GPL-3); one curve object per streamline keyframed per
frame (their design) instead of one polyline mesh whose shader reads the frame.

**A named network is one `Selection`, set up by one pure function.** `TractVisualConfig.selection` is
`tit.tract.config.Selection(kind="edges")`, the definition the mask sidecar and the ranking also read; no
other format exists. `regions` holds its seeds. `tit/blender/network_setup.py::resolve_network_setup`
(selection, streamlines per edge, overrides) decides lit regions, the lateral panel's side, budget, tube
radius, colour window and shell, one commented rule each, with a reason per automatic value.
It reads counts only, so `POST /api/plan/blender` (`resolved.network_setup`, from `network.npz`) and the
render (`manifest.json` `setup`, from the bundle) agree and no field decides what is drawn; a key of
`TractVisualConfig.overrides` replaces any one value, unknown keys refused. Excluded alternative: a camera
or threshold search over renders, which would be neither explainable nor testable.
Applying the setup draws what `network_from` draws, the approved glass-thalamus look. An existing bundle
(`network_bundle`, `network_top_edges: 0`) is first read as the Selection of the edges it holds; it and
`network_from`/`network_to` stay for scripts, and no form offers them.

**A network from the user's own file.** `POST /api/tract/own` stores a TRX, TCK or TRK as
`tractography/own/<name><ext>` beside `<name>.npz` (each streamline's two endpoint regions, from the
network stage's `assign_endpoints` on the head model's atlas) and `<name>.json` (source filename, counts,
checks, written last), all in `tit/tract/own.py`. A file is refused unless it holds streamlines with
finite points and at least `MIN_IN_BRAIN` of them inside the head model's brain tissues in
`final_tissues.nii.gz`; coordinates are never transformed. An assess job with `own_network` writes
`tract/own_<name>/`, so it cannot touch the simulation's tractogram outputs, and a render with
`TractVisualConfig.own_network` draws every streamline, with the same automatic setup and
`metrics.source` in `network.json` holding the source filename, the checks and the unlabelled count.
The checks cannot prove the file was made for this subject (`NOT_PROVEN`, shown in the form and stored in
the sidecar). The Optimizer does not offer it: a mask needs the network's fingerprint and sidecar logic.

**A figure holds the model and its fibres; numbers live in the sidecar.** `run_tract`'s stills are one
`<colour>.png` of the four panels `network_setup.PANELS`, tiled two to a row by `tract_scene.tile_panels`:
one orthographic width across all of them (`figure_scale`, the widest view at 94 % of a panel), one
framing of the head down to the chin, the black background, and no text, colour bar or label objects in
the scene; `width` and `height` are the figure's, each panel a quarter. Panel PNGs are written to a
temporary folder and only the whole figure is moved in. Turntables hold no text either. Only the
propagation video, reachable by config and offered by no form, keeps overlays (`_legend`, `_text`,
`build_overlay`). Excluded alternatives: separate per-view PNGs (several
files to crop and align by hand for what is one figure); composing panels in `simnibs_python` with PIL
(a kept bundle must re-render in another Blender, which has only numpy and `bpy`).

**One folder per run.** `visual_exports/sub-<id>/<sim>/networks/<datetime>/`, named `%Y%m%d_%H%M%S` as an
ex-search run's folder is, holds for `metric` and each of `extra_metrics` `<colour>.png`,
`<colour>_turntable.mp4`, an opt-in `network.blend` and `network.json`: the selection, code version,
per colour the config that renders it again in a new folder (`-m tit.blender network.json <colour>`), the setup and files, and
`metrics`: what holds for the network (streamlines total, opposite-hemisphere counts with the QC count,
streamlines per region, median TI_max, ti_along and align_index over the network, montage) and in
`metrics.images` per file what holds for that render (streamlines drawn and sampling, shell level and
percentile, `colour_scale` or `colour_key`, panels). A render's bundle (`bundle_<colour>/`) is deleted on
success, kept on failure or with `keep_bundle`. Blender writes a movie to a temporary folder and it is copied
in whole, so a killed render leaves nothing there. `export_blend` saves the scene just rendered as
`network.blend` by `save_as_mainfile`, compressed, after the figure (or the turntable when no figure was
asked for): every mesh and material is in the file, a camera per panel, nothing external, independent of the
bundle; `network.json`'s `blend` records its colour and bytes and outlives renders that do not ask for one.
The Plan's `resolved.planned_outputs` are the files this run writes, `resolved.replaced_outputs` those it
would replace, `resolved.blend_size_mb` the scene's estimate (`blend_size_mb`, measured in
[BENCHMARKS.md](BENCHMARKS.md)), and `will_overwrite` is true only for replaced files; an assess plans an overwrite only over its own `<name>.trx` and `<name>.csv`, and over `edges.json` and
the folder's `.npz` files when it measures the whole tractogram, the only run that writes them, and `exists` says
the same of it, not that the shared folder is there. Two queued
jobs conflict (`refuse_outputs_of_active_jobs`) only over the same network and colour, or two asking for
that network's `network.blend`. `summary.json`'s
`bundles` keeps other networks' records and now holds `pairs` and `n_selected`, which
`GET /api/catalog/simulations/{name}/networks` returns as `assessed`, each with whether it is `current`, beside `has_edges` (the whole
tractogram was measured here and is current); its `renders` carry
`network`, `colour` and `view`, empty for a colour's figure, and `kind` `scene` for a `.blend`; a folder from
before the one-figure form reads with one view per still, untouched. Excluded alternative: names that carry
the network in one flat folder, which gave 101 files and a bundle per render on one simulation.

**The Visual exporter's Networks tab submits those jobs.** `NetworkChooser`
(`pages/_shared/roi/`, also the Optimizer's Network target) offers a preset (`GET /api/tract/presets`,
`tit/tract/presets.py`), by region, by connection and, with a simulation, the top N in a metric the user
must name (`GET /api/tract/connections`). Thalamocortical presets (`Preset.same_side`) resolve to
same-hemisphere pairs by atlas label, not a midline plane, so nothing downstream knows about it;
`TractVisualConfig.preset` lets the Plan and `network.json` state what was left out, with a QC
count of kept streamlines more than 5 mm past the plane midway between the hemispheres' mean x and back.
By-region, by-connection, strongest and other presets are unfiltered. A network this simulation cannot
draw (no matching `<name>.trx`, no `all.trx`) is assessed first by a `tract` job the render names in
`after`; there is no other chaining. Measuring a network for its numbers is the Analyzer's: its
**Network** target (the same `NetworkChooser`, no mask) submits the `assess` stage with that one
selection, and Results lists it as an analysis (§15). A top N belongs to one simulation, so an Analyzer row moved to
another is ranked again or cleared (`networkForSimulation`); the form offers **Measure every connection** only when the
route's 404 says the connections "cannot be ordered". `networkNameProblem` is the one rule for a name, `all` included.
On this tab the Plan is a one-line `<details>` over the pane
(`ExtensionRunPanel.planLine`), the setup is in the form beside its overrides, and renders are a third tab
(`RunPaneTabs.extra`). `SceneCanvas` keeps the legend and sliders behind **Layers** on every page, closed by
default and over the canvas rather than beside it; `desktop/tests/e2e/network-scene-layout.spec.ts` holds the
canvas to at least 60 % of the window's height, in px. `quality: preview` spends 8 samples per panel and 960x540 at 6 samples per video frame. Jobs render in the image's Blender (`TIT_BLENDER_BIN`, set
to `/opt/blender/blender`, 4.4.3 by `verify_runtime.py`), never a host one; the bundles stay
re-renderable in another Blender. Excluded alternative: a host Blender launched by the desktop app (a
second render route that exists on one machine and that no job, lock or cancel would govern).

## 9. DWI preprocessing runs as sibling containers

QSIPrep and QSIRecon run as sibling containers through the Docker socket, not inside the core image.
Bind sources must be host paths resolved using `LOCAL_PROJECT_DIR`. A license needed by a sibling
travels through the shared filesystem and is supplied through its required environment and CLI forms.
Each image has its own version constant. Platform emulation and runtime requirements belong in the
operations documentation, not as timing promises here.

**QSIPrep before 26.1 needs an x86-64 Docker host.** `run_qsiprep` reads `docker info`'s
`Architecture` and refuses those versions on arm64 before anything runs: their SynthSeg needs AVX,
which emulation lacks. From 26.1 QSIPrep ships a TensorFlow built without AVX and runs emulated.

**QSIPrep defaults come from the data, advanced options stay opt-in.** Susceptibility distortion
correction is mandatory: a reverse phase-encoding `fmap/*_epi` for the DWI (TOPUP; `IntendedFor` and
a derived `TotalReadoutTime` are written into that fieldmap's own sidecar only when missing), else
reverse-PE DWI series, else fieldmap-less SyN (`--sdc-fieldmapless-method syn --sdc-anat-reference invt1w`). DWI fieldmaps that exist but cannot be used are a
preflight problem when none is usable, never a silent fallback. Unringing `auto` is `rpg` for
`PartialFourier < 1`, else `mrdegibbs`; output resolution defaults to the finest native DWI axis
(0.1 mm); `--hmc-method eddy --sdc-method topup --b0-threshold 100` are always explicit;
the output grid is `--output-spaces acpc:res-<size>mm` (`1p7` for 1.7), with `MNI152NLin2009cAsym` added
only when `mni_normalization` is set or SyN SDC runs (SyN places its prior through the MNI transform). Absent settings (`output_resolution: null`,
`unringing_method: "auto"`, `mni_normalization: false`) reproduce these defaults. `use_gpu: true`
(default off; JSON and saved preferences only, no UI control) adds `--gpus all` and `--gpu eddy`.
QSIPrep itself sets eddy to one thread and one Nipype slot in that mode, so
`--nthreads`/`--omp-nthreads` are unchanged. Job costs do not count the GPU, so two GPU jobs at once
share the card. An `image_tag` keeps the command line its version understands. Before 26.2
(`qsiprep_has_output_spaces`): `--output-resolution`, and `--skip-anat-based-spatial-normalization` when MNI is
not needed. A tag older than 26.1 also keeps the command line it understands
(`qsiprep_has_26_1_cli`): `--hmc-model eddy --pepolar-method TOPUP`, `--use-syn-sdc warn`, a FreeSurfer
license mount and `--fs-license-file`, and for `use_gpu` `--eddy-config` with
`resources/qsiprep/eddy_params_gpu.json` and a shim at `/usr/local/bin/eddy_cuda10.2`, because the 26.0.0
image ships only `eddy_cuda11.0`; both files are staged into the project root as `.qsiprep_eddy_*`.

**The DTI tensor is fitted from QSIPrep output, not QSIRecon.** `extract_dti_tensor` fits DIPY WLS on
b ≤ 1500 using QSIPrep's `.b` table (scanner RAS), maps ACPC → raw T1 with the exact chain
([`tensor_math.py`](../../tit/pre/qsi/tensor_math.py)), resamples with
validity-normalised trilinear interpolation, rotates every tensor by the map's polar factor, masks to
charm labels 1–3 (WM ∪ GM dilated 2 voxels), and stores `inv(M) T inv(M)ᵀ` with SimNIBS's exact
`correct_FSL` matrix `M`. A rigid same-modality NCC refinement is a QC measurement only. The gate
(NCC ≥ 0.90, chain-vs-NCC ≤ 1 mm, PD ≥ 99 %, WM+GM uncovered ≤ 5 %, 0 out of brain, WM median MD in
0.5–1.1e-3 mm²/s; values and citations in `tit/reporting/qc_rules.py`) must pass before
`DTI_coregT1_tensor.nii.gz` is written; `DTI_coregT1_qc.json` and the DTI QC report (§14) are written
either way, and only then does a failed gate raise. Non-blocking advisories and provenance
(`tit/pre/qsi/dti_advisories.py`: distortion correction, residual shift, tract orientation, b-table flip
test, motion, QSIPrep image QC, versions, input SHA-256, configuration hash) join the QC record; an
advisory that cannot be measured is recorded as `advisories_error` and never blocks. The m2m T1 must be on the raw T1w's grid. The DTI stage (G6) depends on QSIPrep
(G4) and charm (G2a) only. QSIRecon is an optional advanced step; the shipped `dsi_studio_gqi` spec
is scalar-only (no tractography, no connectivity node); atlases require QSIPrep's MNI normalization.
Other upstream reconstruction specs are not validated by this integration.

**The ACPC → T1 map follows the QSIPrep version that wrote the output.** With `X` the RAS form of
`from-ACPC_to-anat`, it is `inv(X)` from QSIPrep 26.1.0, which straightens an oblique T1w by resampling and
keeps world coordinates, and `A_lps · inv(A_anat) · inv(X)` up to 26.0, which rewrote the header instead
and recorded no transform. The two agree for a T1w that is not oblique; the wrong one is off by about 3 mm per
degree of tilt. `dti_extractor.resolve_chain`, shared with tractography (§15), reads the version from the
latest `log/*/qsiprep.toml`; a version that is not recorded is taken as current. The gate's registration limits
(`ncc_chain`, `chain_vs_ncc_mm`) are the only block on a wrong map, for the tensor and for tractography, and the
error names the QSIPrep version. One advisory guards a future change: `qsiprep_version_checked` (newer than 26.2,
or not recorded; raise the limit only after reading that version's `Conform` and ACPC transform code). `frames` records axis codes, voxel size, tilt and handedness of each image from the raw T1w to
the tensor. DWI file names are matched with or without the `res-<size>` entity 26.2 adds.

Sources: [`tit/pre/qsi/`](../../tit/pre/qsi/), [`structural.py`](../../tit/pre/structural.py),
[`GQI scalar spec`](../../resources/qsirecon_pipelines/dsi_studio_gqi_scalar.yaml). Verified by
`tests/test_pre_qsi_tensor_math.py`, `tests/test_pre_qsi_sdc.py`, `tests/test_pre_qsi_dti.py`,
`tests/numerical/test_dti_roundtrip.py`, `tests/numerical/test_dti_advisories.py`, `tests/test_reporting_dti_qc.py`
and, with `TIT_DTI_REAL`, `tests/numerical/test_dti_real.py`.

## 10. Internal builds and public availability

Unsigned builds and public releases use the same executable packaging pipeline. Docker image
construction, scientific acceptance and push are manual; executable CI only checks published image
manifest availability for Linux amd64. That check does not establish exact source provenance or
runtime behavior. Neither executable mode changes Docker tags. Release recovery may use newer
workflow control code but must package the existing immutable release tag's source SHA and attach
assets to that tag. Public releases cannot be overwritten by recovery.

Internal builds and public releases use the same product. An internal cohort
records its source revision and immutable image identity; launchers and installers resolve the same
image. An explicit image request retains mismatch protection. Publishing a container or preparing
an internal build does not create a public release, move `latest` or rewrite stable announcement
metadata. [RELEASING.md](RELEASING.md) owns distribution procedures and current availability.

### Runtime dependency boundaries

The scientific environment retains SimNIBS's dependency pins. Blender scene creation uses the pinned
Blender distribution's own Python in a cancellable child; prepared geometry crosses the boundary,
not imports of SimNIBS. The parent retains scientific extraction and artifact reporting. Optional
checkpoint caches require verified digests and fixed extraction destinations; download failure never
authorizes disabling TLS verification. Source: [container blueprint](../../container/blueprint/).

### Branch lifecycle

Production and release stabilization follow [root CONTRIBUTING](../../CONTRIBUTING.md). Branch pushes
do not publish releases. Promotion preserves tested ancestry; official publication is a separate
maintainer-controlled action.

Daily CircleCI verifies all host Python and desktop static/unit regressions plus production build;
it does not run scientific-image tests or Electron E2E. Official release acceptance additionally
requires the serial local gate in [TESTING](TESTING.md#daily-ci-and-the-local-release-gate), including
real-library numerical tests, hidden E2E, applicable completed real workflows, the example notebook
and package inspection. Candidate SHA/image identity and per-stage logs must accompany that evidence.
A failed or inconclusive stage cannot be called passed; daily green status alone cannot establish
release readiness. Publication remains a separate operator action, with platform acceptance intact.

### Terminal launcher setup

Terminal setup starts the desktop app; `--browser` selects a browser session, which is also the
fallback when the app cannot be resolved, and which asks for the project. Container discovery
must precede any automatic reuse. Attach/Replace/Cancel is explicit; noninteractive invocation
requires an explicit decision and, when ambiguous, a container identifier. Missing or cancelled
input launches nothing. Selected existing project/image information must remain visible.

Mounted development uses the launched checkout for Python and UI when creating a new session.
Choosing Attach intentionally uses the selected session unchanged; an incompatible legacy server
must fail clearly without replacement. Configuration mismatches no longer authorize automatic idle
recreation. See [TESTING.md](TESTING.md#launcher-lifecycle-checks) for executable lifecycle coverage.

### Extension run panes and export selection

Extensions retain returned job IDs and share the live terminal beneath a bounded plan. Export previews
follow their selected subject and configuration; volume inspection opens explicitly in native TetraVox. Preview geometry is context, not proof that export computation completed.
Participant CSV/TSV import validates all rows before replacing any; exports use the existing host
save-file bridge or browser download.

### Overwrite permission

Existing outputs require a fresh UI choice, including Rerun; old confirmation state and saved
config flags confer no authority. The shared dialog offers Skip, Replace and rerun, or Cancel --
"Replace and rerun" is the one control for replacing outputs, always available (no separate
project setting gates it). Skip states whether new jobs will run; job Rerun Skip queues nothing.
Submission routes still require explicit `overwrite`/`replace_existing_outputs` confirmation
before single jobs, groups or reruns replace existing outputs (409 pending that confirmation).
A run page treats that 409 as the existing-outputs question, not an error, so the dialog opens even
when its cached plan lagged the disk; Skip submits only the jobs a freshly fetched plan calls new.
Simulation overwrite intent reaches the subprocess and native SimNIBS session; ordinary runs
retain native existence protection. Caller environment variables cannot supply permission.

**Outputs stay inside the project.** The plan route resolves every job's output folder, and any
that lies outside the project (an absolute `output_folder`/`output_dir` elsewhere, or a run,
montage, analysis or output name that climbs out) is a 422 on `/api/plan`, on `/api/jobs`,
`/api/jobs/groups` and reruns whatever `overwrite` says (`check_overwrite_permission` always plans),
and a planning error on a proposal step, which blocks its approval. The run pages only send folders
the server resolved under the project. Excluded alternative: a jail per config field (every new
output field would need its own; the plan already names each job's destination).

**A queued or running job's output folder is taken.** `POST /api/jobs`, `/api/jobs/groups` and a
proposal step's approval refuse (HTTP 422, `refuse_outputs_of_active_jobs`) a job whose named output
folder another queued or running job will write, whatever `overwrite` says: the 409 check reads the
disk, where a queued job has written nothing yet. A finished, failed or cancelled job releases its
folder, so Replace and rerun and retries are unaffected.

**Pre-processing Replace never touches a raw scan conversion cannot rebuild.** A raw scan is a
conversion output only when `sourcedata/sub-<id>/<modality>/` holds files; the plan's `removes`
(every path Replace permanently deletes, with the user content inside a folder) comes from the
function the runner deletes with, and each derivative is deleted only after its inputs and
environment are checked again. Conversion stages into a hidden folder and swaps a modality after its
new NIfTI exists. Decision: ADR 36. Tractography (G7) deletes nothing first: its `tract` job overwrites
in place, so its `removes` are the existing files its track and network stages write
(`tit.tract.config.stage_files`, the names the writers use) and nothing else in the folder.

**One resolver answers "which raw file is this subject's X".** [`tit/bids.py`](../../tit/bids.py), on
pybids with an adjusted config, serves charm, FastSurfer, FreeSurfer, preflight, the plan
(`resolved.inputs`), the QSIPrep helpers and the DTI grid check; `PreprocessConfig.bids_filters`
(the fMRIPrep `--bids-filter-file` shape) is its only selection input, and several candidates without
one are an error. The catalog uses its stdlib `datatype_dirs`, so listing subjects and `tit launch`
never import pybids.

Sources: [`overwrite_policy.py`](../../tit/server/overwrite_policy.py),
[`ExistingOutputsDialog.tsx`](../../desktop/src/renderer/pages/_shared/run/ExistingOutputsDialog.tsx),
[`JobDetailPane.tsx`](../../desktop/src/renderer/app/jobs-rail/JobDetailPane.tsx).

### Missing inputs are refused at submission

A job is never queued when a file it needs is not on disk. `POST /api/jobs` and
`POST /api/jobs/groups` run `tit.jobs.preflight.preflight(kind, config, project_dir)` after the
config-shape check and before any job record exists; a non-empty result is HTTP 422
`{detail: "Missing inputs", missing: [{what, expected_path, how_to_fix}]}`, and
`POST /api/jobs/preflight` returns the same list without submitting. The sweep is one small
checker per kind, filesystem existence and name-correctness only (no SimNIBS import, no mesh or
volume loaded), built on `PathManager` and the runner's own resolution rules so the two cannot
disagree: the analyzer's `select_field_file` and `Analyzer._SURFACE_ATLAS_VOLUMES` (a voxel
analysis of the surface atlas id `DK40` needs FastSurfer's DKT volume; the mesh analysis needs no
parcellation), the flex mapping-net rule, `ExConfig`'s `.csv` suffixing, the stats/nilearn MNI
NIfTI patterns resolved by `simulation_nifti_path` (the loader's own rule: `TI/niftis/`, or
`mTI/niftis/` with `_TI_` read as `_mTI_` for an mTI run), `tit.pre.preflight` for preprocessing.
A field or simulator NIfTI the run did not save is not missing when the job can produce it
(`tit.volume_fields.check_producible` / `check_nifti_producible`: the field mesh, the run record and
the channel meshes are on disk); when it cannot, the finding is the producer's own error. Each finding names the input, the exact
path it was expected at and what produces it ("run FastSurfer for sub-101", "run the L_Insula
simulation first", "analyze in mesh space instead"). A `pre` group is checked with the whole
group's flags, not per stage, because an early stage supplies what a later one needs. The
desktop turns the body into one persistent notice, one line per input (`notifySubmitError`,
`notify.blocked`); `ApiError.missing` carries the list. A `tools` job of
`tit.tools.electrode_overlay` has its simulation config, reference NIfTI and `--eeg-positions-dir`
checked, read with the tool's own argument parser; other tools, and `project_init`, which creates
the tree, return nothing.

Preflight also refuses another subject's files: an `ex`/`mex` `leadfield_hdf`, or a subject-space
flex/ex atlas or mask, that lies outside that subject's own SimNIBS, FastSurfer and FreeSurfer folders
(its folder resolved, a symlinked file counted as its own) is a missing input, because an absolute path
wins the join with the subject's leadfields folder. A plan step runs one config on every subject, so the
Optimizer refuses to save a multi-subject step whose per-subject configs differ.

Sources: [`preflight.py`](../../tit/jobs/preflight.py), [`jobs.py`](../../tit/server/routes/jobs.py),
[`client.ts`](../../desktop/src/renderer/api/client.ts), [`Toast.tsx`](../../desktop/src/renderer/ui/Toast.tsx).

## 11. Interface design

The interface supports configuring scientific work, monitoring expensive computations and reaching
results. Use compact, readable controls, sentence case and consistent action verbs. Numbers, units,
filenames and scientific scope take precedence over decoration. Lifecycle, coordinate authority and
submission rules remain in §§2–3 and §§6–10; this section defines their presentation.

### Layout and navigation

[`PageLayout`](../../desktop/src/renderer/ui/Layout.tsx) supplies three shapes:

| Shape | Work area | Secondary area |
|---|---|---|
| Run | Inputs and a bottom action bar | Bounded plan above Terminal, with Scene where supported |
| Browse | Table, catalog or results tree | Selected item detail or preview |
| Bleed | Canvas or dedicated viewing surface | No additional inspector |

Use the available width. An unselected detail pane is absent; an idle run terminal reserves useful
space for logs. The action bar sits outside the work scroller, with its primary action on the right
and at most one secondary action. Controls cannot scroll beneath it. Wide tables scroll internally;
no page has horizontal overflow. Pane resize supports drag, keyboard, reset, collapse and expansion,
with remembered widths and the retention guarantees in §2.

Sizing and responsive behavior live in [`tokens.css`](../../desktop/src/renderer/ui/tokens.css),
[`pane.css`](../../desktop/src/renderer/ui/pane.css),
[`paneState.ts`](../../desktop/src/renderer/ui/paneState.ts) and
[`shell.css`](../../desktop/src/renderer/app/shell.css). Support the desktop minimum of 1024 × 680;
narrow panes become drawers and forms respond to their own container width.

The run shape's split is sized in pixels of its own box, not the window: the work pane (the Jobs
table) stays between 640 px (the measured width at which no Jobs table truncates) and 800 px, the
Terminal/Scene pane gets at least 400 px and the rest, and the 6 px handle sits between them.
`runPaneLimits` in `paneState.ts` owns the numbers; the drag (both the controlled separator and the
controller-less handle) clamps with it, and `PageLayout` exposes the same values as custom
properties that the stylesheet's `min-width`/`max-width` read, so a remembered width is re-clamped
on load and on every window resize while the preference itself is kept. Below a 1140 px window
(`@media (max-width: 1139px)`, pinned to the constants by `tests/unit/pane-state.test.ts`) the
panes stack instead. Expand gives the pane the whole box and hides the work pane until Esc or
restore; collapse hides the pane behind a 16 px rail. The scene's controls share the line of the
Terminal/Scene tabs, or wrap under it as a group when they do not fit; Expand and Collapse stay at the
right of the first line (`RunPaneTabs`, `paneTools.ts`). The Terminal does not wrap; long lines
scroll sideways. Results' preview and Jobs' detail column keep a 320 px floor and a 70 vw ceiling.

The context bar owns command search, connection state and running-job count. Scientific scope stays
in the page or palette. The jobs rail remains available throughout the app, with Jobs/Host views,
raw logs and artifacts. There is no separate bottom status bar. System, Settings and Help have page
headers; workflow pages use their navigation context. [`registry.ts`](../../desktop/src/renderer/app/registry.ts)
owns navigation order, gating, palette destinations and shortcuts, including Viewer subroutes.
Enabled extension pages are grouped under a collapsible Extensions item; grouping does not change
their routes or retained page instances.

Simulator's saved-definition manager deletes montage or freehand definitions only. Confirmed
deletion clears matching draft job selections, preserving completed simulation outputs. Freehand
deletion is subject-scoped through `DELETE /api/catalog/freehand/{name}?subject=...`.
A free-hand placement, like any XYZ montage (`freehand`, `flex_free`), is one subject's: it is
saved in and listed from that subject's `m2m_<id>/stim_configs/`, a job row's subject change clears
it, and one sim config carrying an inline XYZ montage is refused (422 / plan error) wherever it would
reach more than one subject: `POST /api/plan/sim`, `POST /api/jobs/groups`, a proposal's sim step and
the agent plugin's `plan_job`/`submit_job` all apply `tit.sim.config.check_xyz_montages_one_subject`.
The desktop plan step never copies one subject's points to another (`pages/simulator/planStep.ts`).
Per-subject `montage_sources` resolve from each subject's own folder and are unaffected.
The manager uses a fixed-height scroll region. Bulk deletion reports partial success and leaves
failed definitions selected for retry rather than claiming the entire selection was deleted.

### Visual system and controls

[`ui/`](../../desktop/src/renderer/ui/) owns layout, controls, selection, feedback and overlays;
[`pages/_shared/`](../../desktop/src/renderer/pages/_shared/) owns shared domain components. Exported
TypeScript props are the component reference. Use semantic tokens from `tokens.css`, not copied
colors or a page-specific design vocabulary. Panes use thin rules; elevation belongs to overlays.
Accent denotes actions and selection, semantic state colors have accompanying text, and scientific
field colors keep their own meaning. Muted placeholder/disabled ink is not normal body copy.

Use IBM Plex Sans for prose and IBM Plex Mono for values, paths and logs, with tabular numbers.
Normal copy has a 12 px floor; shared tokens own the remaining scale and 4 px spacing grid.
Disabled controls are distinguishable and expose a reason where needed. Loading keeps button labels
and widths stable. Dialogs, dropdowns and tooltips fit the viewport and remain keyboard accessible.

Light is the initial theme. Light, dark and system preferences apply before paint through the
[theme store](../../desktop/src/renderer/app/theme/store.ts). Scientific canvases retain their dark
ground in either theme; authored figures retain their background. Both themes support readable
contrast, visible focus and reduced motion. App shortcuts use Cmd/Ctrl; unmodified keys belong to
the focused editor or canvas. Escape closes the innermost overlay first.

### Forms, tables and feedback

Forms use shared label rows, help popovers and unit suffixes. Wide tables, coordinate editors, paths
and consoles span the row. Flush `FormSection` groups have nonsticky headers; collapsed sections
summarize values and retain changed/error indicators. Essential choices remain exposed, and advanced
non-default settings remain apparent. User-touched disclosure choices outrank automatic layout.
Schema defaults, changed values and field validation use [`forms/`](../../desktop/src/renderer/forms/).
Blocked actions explain their reason; output replacement is decided at commitment (§10).

Tables retain their headers and inline empty state, use shared row density and right-align numbers.
Job rows align identifying fields in columns, with richer pairs, currents and targets on a second
line where needed. Inapplicable cells show a reasoned dash; incomplete rows remain editable (§7.5).

| State | Presentation |
|---|---|
| Initial load | Skeleton or dataset progress sized for expected content |
| Empty | Inline explanation and relevant action, preserving table or console shape |
| Load failure | Persistent local error and retry |
| Refetch | Existing content remains visible with a refresh indication |
| Disconnected | Editable drafts survive; unavailable submission has a reason |

Submission toasts supplement the persistent job record. A rendering failure retains successful
layers where possible. Errors name what failed and a usable next step.

### Workflow presentation

[`RunPanel`](../../desktop/src/renderer/pages/_shared/run/RunPanel.tsx) bounds the plan above live output.
The shared [`PlanModel`](../../desktop/src/renderer/pages/_shared/run/planModel.ts) supplies counts,
paths, waits and representative per-job CPU/memory cost; do not multiply these into an invented batch
budget. Chip precedence is `blocked > wait > overwrite > skip > new`. Blocked-chip detection currently
matches prose warnings because the wire plan lacks structured per-cell blockers; it is a preview
limitation, not server admission authority. The terminal header identifies the actual job and state.

Resource and duration figures are the run's own. CPU counts come from
[`tit/cpu.py`](../../tit/cpu.py) — the container's cgroup/cpuset limit, not the host's core count —
and the job runner exports the admitted budget as `TIT_JOB_CPUS` alongside the OpenMP/MKL/Numba
thread variables, which every "use all cores" default reads, so the panel's CPU figure is the
number the solver receives.

**The global CPU limit is the scheduler's CPU budget.** `tit.cpu.cpu_limit()` =
`max(1, floor(percent / 100 × effective_cpus()))`, where the percent is the user-wide
`cpu-limit.json` in `PathManager.user_config_dir()` written by Settings → Project → Execution →
**CPU limit** (`GET/PUT /api/cpu-limit`, 10–100 %), else **70 %**. That file is the only source —
there is no environment override, so the UI and every script always agree.
`scheduler.discover_budget()` takes its CPUs from it, and `JobManager` re-reads it at every admission
pass, so a change applies to the next admitted job while running jobs keep their CPUs; a queued job
costed above a lowered limit has its claim shrunk to the limit instead of waiting forever. Every
"all cores" default resolves to it: `n_jobs < 1` for `ex`/`mex`/`stats` (cost and
`tit.cpu.resolve_n_jobs`), flex's `cpus=None`, pre-processing tool threads
(`surfer_settings.available_threads`) and NIfTI conversion workers; outside a job `job_cpus()` falls
back to it. Explicit per-job values (`n_jobs`, `cpus`, tool threads) remain an API override but are
clamped to the limit, since a claim above the budget could never be admitted. Exhaustive-search
workers share the job's budget with numba: `workers × numba threads ≤ TIT_JOB_CPUS`. RAM is not
limited by it: the budget's memory is the container limit clamped by available memory, read once
at server start. A queued job costed above it claims the whole memory budget instead of waiting
forever: it starts once nothing else runs, nothing is admitted beside it, and one line in its log
says it needs more memory than the container has and runs alone. Excluded
alternative: only per-page or per-job thread controls — they cannot stop two jobs together from
taking the whole machine. The global CPU limit is the only resource setting. The duration tile is an estimate from the per-kind models documented in
[`tit/jobs/eta.py`](../../tit/jobs/eta.py), calibrated against [BENCHMARKS](BENCHMARKS.md); it is
labelled `≈` with its basis in the tooltip, and a kind with no measured baseline shows no number.

The Viewer Menu's subject/space tree and editable composition share selection. Meshes, surfaces,
volumes and attachments retain server-classified kinds, filenames and size. Native TetraVox owns
camera/layer controls. TI reports installation and launch errors; opening Settings checks the local
managed installation without fetching a release index. Project overwrite permission is separate
from machine preferences. See §7.1 for the native scene handoff boundary.

Notebooks place the file list beside a single cell scroller. Execution controls and kernel state
remain visible, with recovery actions. CodeMirror completion uses the existing kernel; editor
preferences remain separate from document content. Selected cells use an accent rule; stderr and
error outputs have distinct warning/danger treatment. Kernel and save guarantees remain in §7.6.

### Interface verification contract

Hidden tests assert useful occupied space, reachable essential controls, no action-bar occlusion and
no contentless detail pane. Executable thresholds belong to the tests, not copied historical numbers:
[`_metrics.ts`](../../desktop/tests/e2e/_metrics.ts),
[`layout.spec.ts`](../../desktop/tests/e2e/layout.spec.ts) and
[`screens.spec.ts`](../../desktop/tests/e2e/screens.spec.ts). Screenshots supplement assertions.

Preserve work/right-pane test IDs, `data-tier="1"`, user-touched disclosure markers and chosen pane
tab markers. Shell `data-page`/`data-subject` identify active context because MemoryRouter navigation
is not described by the browser URL alone. Tests distinguish active content from hidden retained pages.


### Terminal container prompt

Interactive terminal prompts list TI-Toolbox image references (repository and version), numbered when selection
is needed. Recreate is the default accepted by Enter; Attach is the second choice. EOF, Ctrl-C and
invalid answers do not authorize replacement. Noninteractive launches still require explicit flags.
A short line states that recreation stops the selected container and its jobs, without exposing
Docker IDs, generated container names or YAML paths in the choice UI.

Default `npm run dev` builds and opens the same welcome Overview as desktop users; it waits for
project selection before starting Docker. `dev:web` retains Vite hot reload. The connected page
may invoke a native project picker, but arbitrary `stack.start` stays restricted to the local
origin; switching destinations requires native confirmation.

## 12. Optional native FastSurfer

An explicitly approved Apple Silicon desktop session can install FastSurfer in the app's user-data `runtimes` directory. The installer pins and verifies the upstream source, bootstrap tool and checkpoints, uses upstream pinned Python requirements, and checks MPS availability before marking the runtime ready. No global Python or administrator installation is used.

The Docker job server remains the owner of scheduling, project locks and derived outputs. A session-specific mailbox within the verified mounted project transports only a subject, relative input, thread count and, for a T1w with voxels finer than 0.7 mm, the voxel size to segment at (0.7; an absent field leaves FastSurfer's own choice) to the host. No executable, environment or output path comes from a request. The host runs the fixed segmentation workflow with MPS inference and CPU aggregation. A macOS sandbox confines data access to the project and runtime/system dependencies, writes to job output/mailbox/temporary paths, and denies networking.

The Settings explanation is the single explicit Apple GPU consent dialog; the main process validates the sender and active local project before installation. Apple GPU consent is a persistent user preference in the desktop user settings. On a verified local connection, an enabled preference resumes an already-installed runtime for that project. Switching or quitting stops the worker without clearing the preference; disabling clears it. Each worker remains scoped to its active project. Missing or broken installations require explicit setup again rather than background downloads. Host and requester heartbeats prevent a crashed client from leaving orphan computation. Auto selection first probes actual CUDA computation in the container, then uses an enabled native mailbox, then logs a CPU fallback. An explicit device override is respected; a stale mailbox fails visibly rather than silently selecting CPU. Remote connections and browser-only launchers do not install or invoke a local runtime.

Verification: [native FastSurfer acceptance](TESTING.md#native-fastsurfer-acceptance).

The image ships CUDA 12.6-enabled PyTorch 2.7.1 and its user-space runtime. Host NVIDIA drivers and Docker GPU integration remain host prerequisites. Launchers probe GPU computation in a temporary, mount-free container before requesting GPUs on the project container. CPU-only hosts can still launch. Verification: [GPU-preferred container acceptance](TESTING.md#gpu-preferred-container-acceptance).

FastSurfer and FreeSurfer thread preferences live in the shared user configuration, not project settings. Automatic defaults use the whole global CPU limit (above), at least one, respecting container limits; explicit values are clamped to it. Plans and new jobs resolve these defaults consistently; explicit scripting overrides remain available. The Pre-processing UI routes users to Settings → Pre-processing and does not keep per-project thread overrides.


Settings groups project preferences, preprocessing defaults, extensions, viewer management, and server details into horizontal tabs. Inactive panels retain unsaved drafts. The preprocessing page selects stages; FreeSurfer operation defaults and reconstruction/QSI resources are edited in Settings and resolved into each submitted configuration.


## 13. Optimizer candidate records and replay

Flex writes valid evaluation metrics to `candidates.csv`, electrode poses to
`candidate_geometry.jsonl`, and configuration/metric definitions to `candidate_manifest.json`.
Restart records survive final-result promotion. New records include a head-mesh content digest and effective solver settings. Replay checks the digest on selection and again at execution; older records explicitly lack this verification. MATLAB export is omitted for callable or ratio goals because it cannot preserve their scoring function. Only finite, field-valid evaluations may become winners or replayable records; an all-invalid history fails rather than promoting a penalty. Scalar and interval mutation settings both reach the installed optimizer in its accepted tuple form. Records carry stable IDs; missing or invalid geometry
cannot become a simulation. Read-only catalog endpoints constrain paths to the project and paginate
results. Raw objectives with different definitions are not compared as a common frontier.

Simulator montages may carry subject-space `electrode_poses` and source `provenance`. Poses preserve
centre, electrode y-direction, signed currents, shape, dimensions and layer thickness with a validated
orthonormal frame; the replayed layout includes configured gel plus the 2 mm rubber layer. Unequal-axis
ellipses are rejected explicitly until true ellipse support exists rather than silently becoming an
average-radius circle. Legacy montages remain valid without replay metadata. The normal simulation
configuration remains authoritative. Changing the montage or subject clears exact-replay metadata;
edits to scientific settings invalidate the source estimates. Native viewer handoff and analysis
continue through their existing project workflows.

Candidate cap placement resolves the selected history record through
`GET /api/catalog/optimization-candidates/{candidate_id}/mapping`, scoped to its subject, run and
project-confined cap data. It does not modify recorded history or substitute the run winner.
Simulator retains the original configuration for reversible placement selection and blocks submission
while mapping is pending; cap mode removes optimized poses so labels determine placement. Preview
annotations use the same ordered pairs and subject-space cap coordinates, never reference-guide
coordinates. Displacement distances are Euclidean millimetres, not travel along the scalp.

Flex jobs resolve the TI-Toolbox integration from `resources/map-electrodes` relative to the
running Python package, once per process. This keeps a developer checkout and its integration in
sync without modifying installed SimNIBS or recreating Docker. Source-load failures remain errors;
only installations without that resource fall back to the image's integration and its capability
check. Ratio postprocessing uses the same resolved module.

Flex exposes Mean TImax (ROI arithmetic mean), Max TImax (ROI 99.9th percentile), and
Focality (mean ROI TImax raised to `1 + intensity_weight`, divided by mean non-ROI TImax),
with `intensity_weight` constrained to [0, 1]. Weight zero is a pure ratio; larger weights favor ROI
intensity while retaining the non-ROI penalty. Candidate manifests distinguish this mean-denominator
definition from historical p95 objectives so old scores cannot silently acquire a new scientific
meaning. Intensity-only runs may opt into target-complement observation metrics over eligible GM;
those measurements record domain, tissue, resolution, weighting and envelope, remain distinct from
explicit avoidance regions, and do not alter the objective, valid-candidate set, chosen current split
or FEM solve count. Empty or nonfinite background observations remain missing with diagnostics.

Candidate review links table rows, scatter points and the existing subject-space montage renderer
through a single selection. Plot history is independent of table pagination; a plot selection
reveals the corresponding row. Responsive columns use the preview pane width. Missing metrics,
incompatible definitions and loading limits stay visible; the frontier is only over recorded
comparable candidates. No new 2D coordinate projection or visualization dependency is introduced.

Ex and mEx review is their `final_output.csv`. Each candidate carries its row as written (`csv`,
keyed in the file's column order); the table renders exactly those columns and cells, and
`GET /api/catalog/optimization-candidates` sorts on any of them over every row (`Montage` as text,
empty cells last; default `Composite_Index`, descending). The plot's vertical axis offers only the
CSV's metric columns that hold a number, against `TImean_ROI`, with round-number ticks. Flex review
shows only the metrics its rows recorded as columns, sort options and axes, and names the rest once.
Each flex candidate carries its manifest's `goal`; the horizontal axis and the default sort are the
ROI intensity that goal optimised (`roi_p99_9` for `max`, otherwise `roi_mean`, descending), and the
default vertical axis is the recorded ROI / non-ROI ratio, else a non-ROI metric, else the other ROI
intensity. `objective_label` says the optimizer objective is SimNIBS's minimised value and names the
goal; it never stands in for the optimised quantity itself. Candidate `positions` list each channel's
positive electrode first, the order replay uses. An ex/mEx run folder without `final_output.csv`
lists no candidates rather than failing.

The candidate plot loads at most 10,000 records in the selected sort order, using abortable
500-record requests and an O(n log n) frontier calculation. The limit is displayed and does
not limit table pagination or recorded files. This bounds client geometry/SVG work without
silently presenting a page-local plot as a complete history.

## 14. Reports built on the shared HTML layer

**One components module, one stylesheet.** `tit/reporting/html/components.py` holds the page shell
(contents rail, masthead, light/dark tokens with an in-page theme toggle), the components a report
uses (section, callout, figure, flicker, plane tabs, slice scrubber, table, definition list,
disclosure, methods with a copy button, references), hand-written SVG charts and the QC-check row;
`report.css` holds the tokens and layout. Pages are self-contained: CSS, a small script, the IBM Plex
fonts (OFL, embedded once as `data:`) and WebP/PNG images are inline; the only links are `doi.org`
references, and the report CSP allows `font-src data:`. A component exists only when a report uses
it (two reports at least): all four generated reports use it, and it is the only report layer (the
reportlet/assembler layer was removed on 2026-09-28). `tit/reporting/references.py` is the cited-paper
registry, as data. A report inside the desktop app follows the app's theme: the Results iframe no longer
pins `color-scheme`.

**Five report kinds, nothing around them.** Preprocessing has two: SimNIBS's own charm report and the
DTI QC report, which shows orientation three ways: a table of every image's axes, voxel size and tilt; QSIPrep's
T1w carried by the tensor's own map, flickered against the head-model T1; and V1 as line segments beside the DEC
map, because `|V1|` colour looks the same after an axis flip. The rest are flex-search, ex-search and simulator reports; `tit.catalog` titles only those
kinds ("Head model (charm) report" for `charm_report`). A report is one HTML file: no PDF export or print
stylesheet, no metadata or sidecar file, no links to other reports and no index page. There is no combined
preprocessing report and no DICOM, atlas, tissue, QSIPrep, QSIRecon or FreeSurfer report.

**The charm report is SimNIBS's, copied.** When `charm` exits 0, `tit.pre.charm.copy_charm_report` copies
`m2m_<id>/charm_report.html` to `derivatives/ti-toolbox/reports/sub-<id>/charm_report.html` (overwriting
the copy of an earlier head model) and records it as a `report` artifact of the charm job. It copies
rather than moves because SimNIBS and users expect the file in m2m. The file is self-contained (inline
CSS and scripts, every image a `data:image/webp` URI; the only links are to the SimNIBS site and
two papers), so the one file is the whole report and the report CSP (`script-src 'unsafe-inline';
style-src 'unsafe-inline'; img-src data:`) shows it unchanged. A missing or uncopyable report is a
warning and never fails the head model. `charm_log.html` stays in m2m; the report does not link to it.

**QC rules live in one dict, with a role and a citation.** `tit/reporting/qc_rules.py` `RULES[section]`
gives every check its rule, value, unit, role, citations (DOIs in the reference registry), note and one
plain sentence. Roles: `gate` (blocks, shown to the user), `internal` (a software consistency check that
blocks but is shown only under Technical details), `advisory` (warns, never blocks), `report` (a value
beside a cited reference, no pass/fail). A blocking row's status comes only from the record's
`failures`, so a table never disagrees with the verdict. For DTI the only user-facing gate is white-matter
median MD; NCC, chain agreement, positive-definiteness, coverage and out-of-brain are internal.

**The DTI report is lean by default.** Verdict (a headline in terms of what the page shows, such as
"Quality gate passed · 2 advisories need attention" or the failed checks by name; the gate table; a
callout per advisory that needs attention; the masthead gives the tensor's write time), a short
preprocessing list, one registration flicker (T1w vs FA with charm contours, three planes), one
direction-encoded colour scrubber with its orientation sphere, FA/MD by tissue;
everything else (all checks, residual shift by region, a one-line `vn` conductivity note, motion per
volume, methods and references, versions, input hashes, the QC record) is collapsed under Technical
details. Budget 2.5 MB (CHN: 1.2 MB). `python -m tit.reporting.generators.dti_qc <project> <subject>
[--out DIR]` rebuilds a report from the written tensor and QC record, measuring advisories when the
record predates them.

**Slice figures share one convention.** `tit/plotting/slices.py` reorders every volume to the closest
RAS voxel order, draws neurological panels (subject left on image left, anterior up in axial,
superior up in coronal and sagittal, anterior right in sagittal), and picks slices by MNI coordinate
through charm's `Conform2MNI_nonl` warp, never on a slice with under 200 brain voxels. Panels are drawn to
scale: `oriented(vol, affine, axis, i)` takes the affine (required) and resamples each panel by linear
interpolation to square pixels of the volume's smallest voxel size, so an anisotropic grid
(0.8 × 0.5 × 0.5 mm, 1 × 1 × 3 mm) is not stretched and every panel of a mosaic shares one mm per pixel;
an oblique grid is drawn in its closest-canonical axes at that scale. A volume drawn over another must
share its grid (shape and affine), or the figure is not drawn and the report says why. Only
`tit/plotting/slices.py` turns a volume slice into pixels; `tests/test_no_raw_slice_rendering.py` holds
the allowlist of other drawing functions. A panel is never cropped:
it is the whole slice of the volume in a black frame of `MARGIN` pixels (a brain crop cut the scalp). Without the warp,
coordinates are approximate and captions say so.

**Simulator, flex-search and ex-search reports are written by their pipelines and read only the run's
outputs.** `BaseSimulation.run` writes a simulator report after each montage; `run_flex_search` after
`flex_meta.json` (also when every run failed); `run_ex_search` after `final_output.csv`. A report that
cannot be written is a warning and never fails the run, and each is recorded as a `report` artifact of
its job. Each has `python -m tit.reporting.generators.<simulation|flex_search|ex_search> <project>
<subject> <run>` to rebuild it. None of the three has checks; the default view is the verdict with key
numbers; methods, references and the run's configuration are under Technical details. The simulator
report leads with the grey-matter envelope (99.9th percentile, median, and the hot spot's MNI coordinate
through charm's warp, read at one voxel; no atlas lookup and no raw maximum) and shows the montage on the EEG cap and the envelope
through the hot spot; it reads no Analyzer result. Flex-search names the ROI from the run's ROI
confirmation, embeds the run's own `roi.png` and `valid_skin_region.png` as WebP, states the score in
words and lists every multi-start run; ex-search charts every montage's ROI mean against focality and
lists the top 25 in a sortable table. Budgets:
simulator 1.5 MB, flex-search and ex-search 1 MB (ernie, 2026-09-28: 0.32, 0.29, 0.30 MB).

**Montages are drawn on the app's own EEG-cap overlay.** `tit.tools.montage_visualizer.montage_webp` runs
`visualize_montage` (the image a simulation writes to `montage_imgs/`) into a temporary folder and
returns WebP; nets without a cap template get the channel list only. Only the simulator report draws the
cap: flex electrodes are free positions (listed by coordinate) and ex-search gives the winner as text. No
report draws its own head.

**Optimiser rules are `RULES["opt"]`; the run reports have no checks.** The simulator's current and
current-density advisories, its target-field range and its software checks were removed on 2026-09-28
(`RULES["sim"]` is gone); `RULES["opt"]` holds only the goal definition and dose record the optimiser
reports cite as prose.

**A page lists only the references something on it cites.** Every citation goes through the page's
`Cites`, which builds the reference list from what was rendered; no generator passes a fixed list, so a
removed row takes its reference with it. Background and self-citations that support nothing shown are not
cited, and `references.py` holds only entries some report cites.

Sources: [`tit/reporting/html/`](../../tit/reporting/html/), [`qc_rules.py`](../../tit/reporting/qc_rules.py),
[`generators/`](../../tit/reporting/generators/), [`tools/montage_visualizer.py`](../../tit/tools/montage_visualizer.py),
[`generators/dti_qc.py`](../../tit/reporting/generators/dti_qc.py), [`plotting/slices.py`](../../tit/plotting/slices.py),
[`plotting/dti_qc.py`](../../tit/plotting/dti_qc.py), [`pre/qsi/dti_advisories.py`](../../tit/pre/qsi/dti_advisories.py),
[`pre/charm.py`](../../tit/pre/charm.py).
Verified by `tests/test_reporting_dti_qc.py`, `tests/test_reporting_runs.py`, `tests/test_pre_charm.py`, `tests/test_plotting_slices.py`,
`tests/numerical/test_dti_advisories.py` and `desktop/tests/unit/cssRules.test.ts`.

## 15. White-matter networks from tractography (`tit.tract`)

**A job kind and a form control, not a viewer.** `tit.tract` targets, assesses and exports TI on
tractography-defined white-matter networks. Entry point: `simnibs_python -m tit.tract config.json`
runs the configured stages in the order track -> network -> assess -> target; each stage is also a
public function (`run_track`, `run_network`, `run_assess`, `run_target`). The desktop reaches it as
the `tract` job kind (`TractConfig` in `CONFIG_CLASS_REGISTRY`), and `/api/tract/*`
(`tit/server/routes/tract.py`) serves the optimizers' `network` target mode. TetraVox display of
tractograms is outside this repository's scope for now; Blender and the HTML viewer stay the
inspection routes.

**Tractography is DIPY, one route, written in m2m T1 world.** It needs only QSIPrep-preprocessed
ACPC DWI and the charm m2m folder: a subject without QSIPrep output is refused before any work,
with the missing path and the `tit.pre` step that makes it (`run_qsiprep`); the m2m DTI tensor is
not read. The tracker fits single-shell CSD on b0 + one shell
(`MultiShellDeconvModel` needs cvxpy, which the image lacks): by default the shell whose b-value is
closest to 3000 s/mm^2 among shells with at least 30 directions, ties to the shell with more
directions (`tracking.pick_shell`; b1200/3000 -> b3000, b300/1000/2000/4100 -> b2000), unless
`TrackConfig.shell` names one; `qc.json` records `shell`, `shell_directions` and `shell_rule`. It constrains tracking with charm's
WM/GM/CSF labels mapped into the DWI grid through the exact QSIPrep chain
(`dti_extractor.resolve_chain`, §9; refused when the DTI gate's NCC or displacement limit is
missed; `qc.json` records both as `ncc_chain` and `chain_vs_ncc_mm`) and tracks with DIPY's probabilistic direction getter;
streamlines are then mapped through the same 4x4 to m2m T1 world, and also written in ACPC world
as `tractogram_acpc.tck` for comparison with MRtrix3. There is no tensor-only route and no choice
of direction getter. DIPY tracks in voxel index space, so gradient and peak directions are
converted with `d_vox = M^-1 d_world`, `M = A[:3, :3] / column norms`. `qc.json` holds an
8-axis-flip frame check and the run fails when a flipped frame wins: the median `|t . e1|` between
streamline tangents and the principal eigenvector of a reference tensor where FA > 0.4 (also
reported for the whole tractogram), on a central 48-voxel block per flip, in ACPC world. The
reference is fitted in the track stage on the same DWI and brain mask (DIPY `TensorModel` WLS, the
DTI extractor's `fit_tensor`, on b0 + the shells up to 1500 s/mm^2, or the lowest shell when none
lies there; `qc.json` `dti_reference` records the shells). ACT also treats the label volume's deep grey nuclei (thalamus, caudate, putamen,
pallidum, hippocampus, amygdala, accumbens) as grey matter, since charm's tissue map calls the
pallidum WM, and treats brain-stem, cerebellar-WM and spinal-cord voxels that have no fitted
fibre orientation (below the DWI brain mask) as a valid end: MRtrix ACT's convention for the
inferior exit, without which DIPY drops corticospinal streamlines that run out of the mask while
still tracking. A streamline that ends in CSF is still rejected. `max_angle`, `pmf_threshold`,
`step_mm` and `n_seeds` are config fields. No home-grown tracking, no MRtrix3/FSL/ANTs.

**Endpoints are matched to the nearest labelled point within a radius.** A KD-tree holds the
subject's annotation labels on an m2m surface (`segmentation/{lh,rh}.*_<atlas>.annot`, default
`DK40` on `central`) and the voxel centres of the label volume's grey-matter labels (charm
`segmentation/labeling.nii.gz`, else FastSurfer `aparc.DKTatlas+aseg.deep.nii.gz`; without an
annotation every region comes from the volume). An end further than `radius_mm` (default 3) from
every labelled point is unassigned. This re-implements the method of STREAM-4D (Atalay et al.
2025, doi:10.1016/j.brs.2025.06.015) without its code, whose non-commercial licence is not
GPL-compatible; it differs in taking the nearest point (one label per end) rather than the union of
all vertices within the radius.

**Fields are sampled at the element containing each point.** A SimNIBS carrier field is constant per
tetrahedron, so the element lookup (`Msh.find_tetrahedron_with_points` on the brain tissues of
each `high_Frequency/mesh/<sid>_TDCS_<k>_<cond>.msh`) is exact and is the only sampler; SimNIBS's
`ElementData.interpolate_scattered` is the comparison in `tests/numerical/test_tract_fields.py`,
not an option. The measured streamlines are
first oriented: `region_a` -> `region_b` (lower region index first) when its ends differ, else from
the end with the lower x, y, z, so `E_c . t`, the activating function and the profiles have one sign
convention per edge. Streamlines are resampled to a uniform arc step (`step_mm`, default 0.5)
before sampling. Per point: `E_c . t`, `ti_along = envelope(fields, t)`, `ti_max =
envelope_max(fields)`, `ti_avg = envelope_mean(fields)`, `ti_along / ti_max`, its random-direction
baseline `ti_avg / ti_max` and the alignment index `ti_along / ti_avg` (above 1: more envelope
along the streamline than along a random direction), `sum |E_c . t|`, `1/2 sum (E_c . t)^2`, and
the activating function `-d(E_c . t)/ds` with its envelope. The derivative is taken of `E . t`
smoothed by a triangle of half-width `af_scale_mm` (default 2, recorded in `summary.json`): the
field is constant per tetrahedron, so a pointwise derivative grows as the step shrinks. Any number
of pairs goes through `tit.calc`. These are field descriptors, not activation predictions, and no
metric is designated over another. Threshold fractions are reported only for thresholds the user
supplies; there is no default threshold.

**Output contract (consumed by the visualisation exporters).** `derivatives/SimNIBS/sub-<id>/tractography/`
holds `tractogram.trx` (whole brain, m2m T1 world RAS mm), `qc.json`, `network.npz` (`labels` (S, 2),
`edge_id`, `pairs`, `names`, `counts`), `network.json` and `connectome_count.npz`. `tract/<name>.csv`
(`write_connections_csv`) is a pair-made selection as a table, whole network first;
`GET /api/catalog/analyses` lists each such selection in `summary.json` as `tract__<name>`.
Beside it `tit/tract/visuals.py` writes `<name>.tetravox.json` and `<name>_histogram.png`, and the desktop
photographs the scene to `<name>.png` (`desktop/src/main/roiPlates.ts`); none of them can fail the job. The scene's 3D camera looks along
the network's direction of least variance (head upright, or front up within 20 degrees of straight above), its slices carry the fibers within 5 mm and are framed on the cortex, and the
photograph of a scene that holds a tractogram has its own page (black, no crosshair, 2x2). Each assessed
simulation's `Simulations/<sim>/tract/` holds, per selection, `<name>.trx` (resampled streamlines, same
space) with data_per_vertex `ti_along`, `ti_max`, `ti_avg`, `e1_par`, `e2_par` (`e<2K>_par` for
mTI; float32, V/m) and data_per_streamline `length_mm`, `ti_along_max`, `ti_along_mean`, `edge_id`
(int, -1 = unassigned), and `summary.json`.

**An assess measures what it was asked for**: the union of its selections' streamlines, or the whole
tractogram when it has no selection or one of kind `all` (which is what `own_network` becomes). Only a
whole-tractogram run writes, and no other run touches, `edges.json` (every edge: `region_a`, `region_b`, `n_streamlines`,
`share`, median/IQR/p5/p95 summaries); `connectome_<metric>.npz` (`matrix`, `labels`, `definition`) for `count`,
`ti_along_mean`, `ti_along_max`; `streamline_metrics.npz` (every per-streamline
metric, keyed by `tractogram_index`); and `profiles.npz` (per-edge node medians, node 0 at
`region_a`). Per-streamline values do not depend on what else is measured, so a network's `.trx` and
`.csv` are the same from either run (`f_am` in `summary.json` differs by rounding, about 1e-10 of its value).
**A measurement counts while `tractogram.trx`, `network.npz` and the carrier meshes are the files it was
made from** (`tit/tract/group.py`), because a simulation run again keeps its `tract/` folder and a rebuilt
network renumbers the edges. That is told by content, so a copy of the project that keeps no file dates
stays current: each record in `summary.json` has the fingerprint of its own `.trx` (`trx_fingerprint`) and of
each input by file name (`input_fingerprints`), and a whole-tractogram run writes its inputs' at the top level
too. A fingerprint (`tit/tract/io.py`) is the file's size and a SHA-256 of 16 evenly spaced 64 KiB blocks, the
first and the last among them. A `.trx` or `.npz` is a zip whose last block holds a checksum of every array;
in a carrier mesh about nine of the 16 lie in field values, which a new simulation changes throughout. An
input's is taken before it is read, a `.trx`'s as soon as it is written. It is cached per process by path and
`stat`, and costs 5 to 14 ms a file.
A tractogram, a network file or a whole set of carrier meshes that was deleted has not changed: the measurement
is still drawn, ranked and compared, and the exporter logs what is missing. Carrier meshes that are not the
recorded set by name are a change: a simulation of four carriers replaced by its first pair alone has two
identical files. So is a set of which a part was deleted by hand, the safe side. A simulation replaced by a
carrier-only one counts as changed.
**Nothing is replaced without a question, and nothing is used that cannot be confirmed.** `record_of` is the one
answer to whether a record in `summary.json` is of the `.trx` that is there: its fingerprint is that file's. A
`.trx` without such a record (its run was stopped, `summary.json` was lost or cut off, the file is damaged or cannot be read)
stays in the catalog's `networks`, is not `current` and is not in Results, `bundle_problem` refuses it with the
reason, and the Plan and a group ask before a run replaces it, as for an outdated one. The Plan of an assess
counts the measurement's own files that are there: `<name>.trx` and `<name>.csv`, and for a whole-tractogram run
`edges.json` and every `.npz`. It does not count what is made from them (`<name>.tetravox.json`, `<name>.png`,
`<name>_histogram.png`), nor `summary.json`, which every run writes and which keeps the other networks' records.
*Records without fingerprints* are earlier versions' (v3.2.0 and the development builds after it). Such a record
is of the `.trx` when its number of streamlines, its edge ids and its medians of `length_mm`, `ti_along_mean` and
`ti_along_max` are those of the file, which holds one value of each per streamline. For its inputs there are only
the dates (`_since`): one newer than the measurement is a change. The first run that records fingerprints writes
down what they say (`with_inputs`): the inputs' fingerprints for a measurement that is current, `{}` for one that
is not, which stays out of date for good. A v3.2.0 record has no `edges`; `edges.json` explains its ids, and
without one that is as new as the `.trx` (a cancelled whole-tractogram run removes it) the network has to be
measured again.
A run that finds a `summary.json` it cannot read stops before it measures: writing a new one would drop every
other network's record. One that was cut off is replaced.
The catalog lists an outdated network in `assessed` as not `current` and leaves an outdated `all` out
of `networks`, where it would stand in for any network, so the page measures the network again first, under its own name and after asking, and the
exporter refuses one with what to do. `whole_tractogram_problem` asks about the inputs for `edges.json`, which answers for all the whole-tractogram files and `top_edges`: the run removes it before it
touches the first and writes it last, after `summary.json`. When it is outdated the connections route, the exporter
and `has_edges` treat them all as absent. `edges.json`, `summary.json`, `<name>.csv` and every `.trx` are renamed
into place, so a cancelled job leaves whole files. Results leaves an unconfirmed network out and
keeps one whose inputs changed, which is what was measured then. Files
outside the simulation's own `tract/` (`own_<name>/`, an absolute path) are not checked. A script must not run
two measurements of one simulation at once: the later `summary.json` would drop the other's records. The app's
jobs hold a lock.
**A `.trx` is labelled by its own record, never by another file's numbers.** A bundle and top edges are joined by
region pair and each streamline is drawn once; a pair the file read does not explain gets a number above all of
that file's. `edges.json` explains only a file whose record holds no `edges`, or that has none (a file of the
user's own, given by its path), and only when it is as new as the file.
`summary.json`'s `bundles` has one record per selection measured here by any run whose `.trx` is still
there: definition, `step_mm`, `af_scale_mm`, thresholds, its own `n_points` and `points_outside_brain_mesh`,
distributions, fingerprints, and `edges` (edge id -> its two regions, because a rebuilt network renumbers ids). The name `all`, in any
case, is refused for every other kind: it would write the file that stands for the whole tractogram. Its top-level `n_streamlines`, `n_points`, `step_mm`, thresholds,
`seconds`, `top_edges` and `input_fingerprints` are the last whole-tractogram run's and are absent without one. `top_edges` ranks
edges with at least `min_streamlines` (default 5), each with its count, its share of the assigned
streamlines and the IQR of its streamlines' mean `ti_along`, because edge rankings depend on the
tractography tool while bundle-level values agree across tools. Edges are unordered region pairs numbered by descending streamline count; counts are
unweighted and are not a connection strength. Selections: `all`, `between`, `from`, `through` (a
mask), `to_cortex` (seed regions to any cortical label; thalamocortical) and `top_edges` (the most
populated edges of a seed).

**Groups.** `analysis_type="network"` (group mode only) runs `tit.tract.run_group_network`. It resolves
the `NetworkDefinition` for every subject before computing, reuses or runs each subject's `assess` output
under that simulation's write lock, and writes `group_summary.csv`, `group_connections.csv` and
`group_comparison.pdf` to `group_analysis/<sim>_network_<name>_<stamp>/`. `/api/catalog/group` lists each
group analysis's files as `artifacts`.

**Targeting reuses the optimizers.** The target stage and `POST /api/tract/mask` write a
tract-density mask (voxels crossed by >= `min_count` streamlines of a selection) on the m2m T1 grid
as `m2m_<id>/masks/tract-<name>.nii.gz` with a sidecar `tract-<name>.json` (`selection`, counts,
`fingerprint`), where the ROI pickers already find custom masks; it is used as
`FlexConfig.SubcorticalROI(atlas_path=mask, label=None, tissues="WM")` or
`ExConfig.AtlasROI(atlas_path=mask, label=None)`. `fingerprint` is
`tit.tract.network.network_fingerprint`, over the tractogram and `network.npz`; flex and ex preflight
refuse a mask whose sidecar names another (a rebuilt network), and a mask with no sidecar is not
checked. `Selection(kind="edges")` is the union of region-name `pairs`. With a leadfield, the target
stage also ranks candidate montages (explicit, from an electrode pool, or the top rows of a two-pair
ex-search run or all of them, `top_n: null`, refused for any other run) by the statistic `assess` reports, the median over
streamlines of each streamline's arc-mean `ti_along`, loading the leadfield through `ExSearchEngine`;
the pooled point mean, the same statistics of `ti_max` and `ti_avg`, the alignment index and both
ranks are reported beside it, and `ranking.ex_run` names the run. It keeps a mask already current for
that selection rather than rewriting one an optimizer may be reading.

`FlexConfig.postproc="ti_along"` needs a `SubcorticalROI` on `masks/tract-<name>.nii.gz` (label `None`,
subject space) whose sidecar matches the current network, and goal `mean` or `max`. Config checks the
form; preflight and the runner check the sidecar. `tit.tract.target.fiber_points` supplies the points and
tangents.

**The `tract` job and route contract (additive to every other kind).** One job per subject.
`TractConfig` = `{subject_id, stages, track, network, assess, target, skip_existing}`; `stages` is any of
track, network, assess, target. The Pre-processing page plans track + network as stage `G7` of its one
run (`run_tractography`), after `G4` and `G2a`; the optimizer's empty state submits the same job
directly. Locks: `subject:<id>:tract` (write for track, network or target; read for
assess alone), `subject:<id>:m2m` read, `subject:<id>:sim:<sim>` write per assessed simulation, and,
for a ranking, `subject:<id>:leadfields` and `subject:<id>:ex:<run>` read. A plan names
`tractography/` and each `Simulations/<sim>/tract/`; replacing an existing output needs the job's
`overwrite`. Routes, no client path anywhere, requests name edges by region pairs because edge ids
renumber on rebuild:

| Route | Answer |
|---|---|
| `GET /api/tract/manifest?subject=` | `{available, qsiprep_available, tractogram_available, atlas, n_streamlines, n_edges, frac_both_ends_assigned, qc_passed, fingerprint, regions: [{name, cortical}]}`; 200 with `available: false` before the job ran, 404 for an unknown subject |
| `GET /api/tract/edges?subject=&seed=..` | `{edges: [{edge_id, region_a, region_b, n, share}]}`, most streamlines first; 404 no network, 422 unknown seed |
| `GET /api/tract/streamlines?subject=&pair=A\|B..&wait=` | `TVSL1` (`tit/scene/tvsl.py`) of at most 64 edges, each at most 100 uniformly drawn streamlines, about one point per 2 mm; `group` = position in `pair`; 202 + `Retry-After` on a cold cache, 422 on a bad pair |
| `POST /api/tract/mask` `{subject, name, pairs, min_count=1, min_n=5, overwrite=false}` | 201 `{name, path, fingerprint, stale, pairs, min_count, n_edges, n_streamlines, n_voxels, volume_mm3}`; 409 an existing name without `overwrite`, 422 a bad name, unknown region or pair, an edge below `min_n`, or an empty mask |
| `GET /api/tract/masks?subject=` | `{masks: [...]}` of the same shape, `stale` when the network was rebuilt |
| `GET /api/tract/rankings?subject=&ex_run=` | `{rankings: [{name, ex_run, n_streamlines, current_mA, n_points, n_points_in_leadfield_mesh, montages: [...]}]}` |
| `GET /api/tract/presets?subject=` | `{presets: [{id, label, seeds, same_side, pairs, n_edges, n_streamlines, opposite_pairs, n_opposite, right_thalamus_to_left_cortex, left_thalamus_to_right_cortex, missing, reason}]}`; 404 no network |
| `GET /api/tract/connections?subject=&simulation=&network=` | `{connections: [{region_a, region_b, n, ti_along_mean, ti_max_mean, ti_avg_mean, align_index}]}`, medians per edge: with `network`, that network's from its `<name>.csv` (Results), or, measured before it had one, its recorded pairs in a current `edges.json`, else 404; without, every edge from `edges.json` ("Strongest here"), 404 when the whole tractogram was never measured or was measured before its inputs changed (`detail` says which) |

The streamlines route is the scene service's cold-cache grammar: one per-subject subsample, built on
a background thread and stored under `.ti-toolbox/cache/scene/`, keyed by the tractogram and network;
a request is a slice of it. The subsample is uniform, seeded by edge id, so the pane does not favour
any field.

Sources: [`tit/tract/`](../../tit/tract/). Verified by `tests/test_tract_geometry.py`, `tests/test_tract_assess.py`,
`tests/test_tract_routes.py`, `tests/numerical/test_tract_mask.py`,
`tests/numerical/test_tract_association.py`, `tests/numerical/test_tract_fields.py` and
`tests/numerical/test_tract_frames.py`.
