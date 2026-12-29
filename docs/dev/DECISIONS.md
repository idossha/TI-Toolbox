# Decisions and development history

[ARCHITECTURE.md](ARCHITECTURE.md) defines current behavior; this record explains consequential
choices, reversals and development milestones. [Interface design](ARCHITECTURE.md#11-interface-design) owns UI details, [BENCHMARKS.md](BENCHMARKS.md)
owns performance measurements, and [ROADMAP.md](ROADMAP.md) owns outstanding work.

This combined record was condensed on 2026-09-09. The numbered decisions explain why;
the milestone section records what shipped. Citations that once named `HISTORY.md` point here; detailed
retired program specifications remain in Git history. Git history retains full earlier narratives. Add an entry
for a meaningful decision or milestone, not each fix or test run. Record **Decision / Why / Cost /
Revisit if**; mark reversals explicitly and update the current contract with them.

## The numbered ADR index

“ADR row N” in code refers to these stable identities. Do not renumber them. The compact
rationale below consolidates later amendments without treating superseded designs as current.

| # | Date | Decision | Status |
|---|---|---|---|
| 1 | 2026-08-27 | Bridge is a Python job server (`tit.server`, FastAPI) in the container; Electron is a thin shell | live |
| 2 | 2026-08-27 | UI served by `tit.server`; Electron `loadURL`s `127.0.0.1:<port>`; `?token=` exchanged once for a cookie | live |
| 3 | 2026-08-27 | Freeview and Gmsh stay in the container on X11 for 3.0 | superseded by 15, then 21 |
| 4 | 2026-08-27 | An internal viewer is a separate later track over the same ViewSpec | superseded by 15 |
| 5 | 2026-08-27 | New `desktop/` for v3; legacy `package/` untouched until Phase 6 | Phase 6 done 2026-09-07 |
| 6 | 2026-08-27 | React 18 + Vite + TypeScript strict + Tailwind + react-hook-form/ajv; TanStack Query; Zustand | live |
| 7 | 2026-08-27 | Contract-first: hand-authored OpenAPI, server dump must diff clean, TS types generated | live |
| 8 | 2026-08-27 | Optional panels in 3.0; 3D Visual Exporter and Electrode Placement to 3.1 | placement landed in Simulator; exporter subsequently implemented |
| 9 | 2026-08-27 | `loader.py` shrinks to a wrapper sharing Electron's env computation | live |
| 10 | 2026-08-27 | Windows: unsigned NSIS, no `electron-updater` in 3.0 | live |
| 11 | 2026-08-27 | Per-project compose stacks; docker socket stays mounted; per-subject QSIPrep `-w` | live |
| 12 | 2026-08-27 | X11 hygiene: `xhost` scoped and reverted on exit | moot — X11 removed (21) |
| 13 | 2026-08-27 | Decide PEP 562 lazy imports from the import-timing spike | done: the server imports SimNIBS lazily |
| 14 | 2026-08-27 | Preload bridge budget: no growth without an ADR line. **13** top-level entries at the time; **21** after the native TetraVox surface and FastSurfer API, with the two TI-owned viewer update actions removed and live scene saving added on 2026-09-19; **24** after `onNotificationSound` (2026-09-23) and the `assistant` namespace (2026-10-07; `assistant.start`/`openInTerminal` gained an options argument 2026-10-08, and `assistant.openPath` a method of that namespace the same day, no new entry); **25** after `checkAppUpdate` (2026-10-09); 24 when the unused `selectFile` went, and **25** again after `snoozeAppUpdate` (2026-12-24). `smoke.spec.ts` enforces the exact list | live, amended 2026-12-24 |
| 15 | 2026-09-02 | Tetravox as a service: a released embed bundle in an iframe, no Tetravox source in this repo | supersedes 3–4; viewer half re-decided by 27 then 29 |
| 16 | 2026-09-02 | Freeview/Gmsh/X11 kept only as the no-WebGL2 fallback | superseded by 21 |
| 17 | 2026-09-02 | Workflow-first IA and the density rules; one subject switcher; Panels group dissolved | live |
| 18 | 2026-09-03 | Native bundled Python runtime as the deployment target | parked by 22 |
| 19 | 2026-09-03 | FreeSurfer not required by default (charm + `subject_atlas` + FastSurfer `--seg_only`) | live |
| 20 | 2026-09-03 | Dependency-free typed Docker Engine API client; no dockerode; CLI only for `docker context inspect` | live |
| 21 | 2026-09-03 | X11 removed from the product with the viewers | live |
| 22 | 2026-09-03 | **Docker stays the single runtime**: one image `idossha/ti-toolbox:<ver>`; native runtime parked, not deleted | live |
| 23 | 2026-09-03 | The embed ships inside the image and is drawn on the host GPU; no X11 anywhere | superseded by 27, restored by 29 |
| 24 | 2026-09-03 | Compose remains the stack definition; the app realises it through the Engine API client | live |
| 25 | 2026-09-05 | Landing page = Overview; batch = a scheduler cap; one shared terminal; run-page panes draw a packaged guide; the Viewer loads on command | live |
| 26 | 2026-09-05 | Tetravox updates itself against a protocol range; electrode dots; one selection grammar; a pipeline is a job group | pipeline portion superseded 2026-09-13; native panes replace the embed-specific electrode implementation (27) |
| 27 | 2026-09-06 | Native run-page panes; the viewer is a separate desktop application; jobs tables | pane half live; viewer half superseded by 29 |
| 28 | 2026-09-06 | Managed host install of Tetravox; the pipeline's Subjects node and readiness gating; jobs tables on all three run pages | install half superseded by 29; pipeline portion superseded 2026-09-13; job tables live |
| 29 | 2026-09-06 | **The embed is restored, baked in the image, on the Viewer's own two sub-pages.** Nothing installs Tetravox on the host | superseded by native TetraVox decision, 2026-09-13 |
| 30 | 2026-09-07 | External audit response: the six scientific corrections, the server hardening, one release workflow | live |
| 31 | 2026-09-15 | One TetraVox resolution order (configured, managed, system, PATH) and feed-verified managed updates | amends the install half of 2026-09-13 |
| 32 | 2026-09-17 | A plan's CPUs, threads and duration are the run's: one CPU detector, one budget env var, one estimate model per kind | live |
| 33 | 2026-09-18 | Path validation at the boundary: one name grammar, one lexical join, one physical containment check; CodeQL alerts resolved by shape, not suppression | amends 30 |
| 34 | 2026-09-19 | A job's CPU/RSS are its process tree's, sampled once a second; peak and average persist with the record; the Jobs table drops STAGE | live |
| 35 | 2026-09-19 | The Artifacts tab lists the job's output folder from disk (`GET /api/jobs/{id}/artifacts`); a runner registers where it wrote, not what | live; folder rule amended 2026-12-17 |

## Runtime and distribution

### 2026-09-03 — Docker remains the runtime (ADR 18–24)

**Decision.** Ship Electron with one Docker image containing the server, scientific environment,
UI and viewer embed. Compose is the run specification; Electron realizes it through the typed
Docker Engine API. Native deployment remains parked. FreeSurfer, X11 and the old Qt GUI are not
part of the current product.

**Why.** The native spike worked on Apple Silicon, but distribution and DWI still needed Docker;
a second runtime added platform and packaging ownership without removing that dependency.
**Cost.** Docker remains required; native-platform and licensing questions from the spike remain
unsettled. **Revisit if.** A supported native distribution can cover the whole workflow.

### 2026-09-06 — Viewer embed and native workflow panes (ADR 27–29)

**Superseded 2026-09-13:** the managed native TetraVox decision replaces the embed portion; run-page
WebGL panes remain.

**Decision.** Tetravox is baked into the image and served in the retained Viewer sub-page.
Nothing installs Tetravox on the host. The Menu composes files; appearance belongs to Tetravox.
Workflow panes use the app's own WebGL2 renderer and packaged reference anatomy.

**Why.** The briefly adopted external-app design confused “no display in the container” with
“no browser renderer”; the embed draws on the host GPU. Native panes provide controlled picking
and editing without waiting for another project's release.
**Cost.** Two renderers remain. Guide coordinates cannot silently become subject coordinates;
subject-space placement requires the explicit subject-anatomy mode. **Revisit if.** Their feature
and lifetime requirements converge.

### 2026-09-05/06 — Independent Tetravox delivery

**Superseded 2026-09-13:** native package delivery replaces browser-bundle protocol negotiation.

**Decision.** Pin protocol compatibility and required features, not a Tetravox version. Resolve
published embed assets through the GitHub Releases API; verify digests and archive containment
before atomic installation. Automatic compatible updates default on, with rollback and pinning.
Mounted frames retain their current bundle.

**Why.** A viewer fix should not require a toolbox image release. Reading the manifest before
the archive rejects incompatible releases cheaply. The update baseline is release-install
provenance, so a locally named development version cannot suppress real updates forever.
**Cost.** The installer, update channel and compatibility tests remain product responsibilities;
o network or failed checks must degrade honestly. **Revisit if.** An update breaks compatibility,
or upstream changes its protocol or release index.

### 2026-09-07/09 — One product pipeline and explicit publication

**Decision.** Retire the legacy launcher. Build and validate the current app through the existing
release workflow; verify packaged runtime files and dependencies, then sign/publish only through
explicit release gates. Internal image delivery is distinct from public promotion. Use protected
main, short-lived topic branches and bounded release branches; `release/3.0.0` replaced `develop`.

**Why.** The old release path would have published v2 launchers under a v3 tag. The maintainer
subsequently requested current-product documentation and deferred Docker Hub publication until
manual testing. This supersedes the September 8 preview/teaser documentation decision.
**Cost.** Each distributed source/image/package pairing needs its own acceptance evidence; a
generated installer is insufficient. **Revisit if.** Parallel supported releases need maintenance
branches. Current commands, workflow names and gates live in [RELEASING.md](RELEASING.md).

### 2026-09-08 — Blender has a separate supported environment

**Decision.** Keep SimNIBS's scientific NumPy environment intact; run the official pinned Blender
executable in background mode with prepared geometry/electrode data. Preserve public job/config/
artifact interfaces. A checkpoint-cache fallback needs an explicit archive digest and independent
publisher checksum/size evidence; never bypass TLS.

**Why.** Installing `bpy` downgraded scientific NumPy; permissive wheel metadata did not establish
ABI compatibility. **Cost.** A second runtime and a narrow data boundary; actual export/reopen and
scientific imports need separate verification. **Revisit if.** Upstream supports both in one environment.

### 2026-09-09 — Launch the requested image and checkout

**Decision.** Keep the shared Python/Bash launchers and existing Node dev loop. Argument-free
terminal launch asks only for the remembered project. Explicit image requests must match the
running container. Mounted development verifies the actual checkout bind and import precedence,
reload setting and local renderer; it never silently falls back to baked UI.

**Why.** An obsolete worktree mount made local fixes appear ineffective. Marker environment
variables alone did not prove which source was executing. **Cost.** Python-only browser testing
needs a renderer build; Vite supplies frontend live updates. Incompatible active or uninspectable
jobs prevent automatic replacement. **Revisit if.** Remote Docker makes host-path identity insufficient.

## Interaction and job ownership

### 2026-09-04/06 — Retained state and explicit view lifetime

**Decision.** Retain visited pages for the project session; inactive pages relinquish command,
keyboard and status ownership. Camera resets require explicit intent. Viewer selection is a draft
until Open; failed loads retain the previous scene. An explicit “Open in viewer” deep link carries
open intent. Preview build errors require explicit retry rather than endless polling.

**Why.** Navigation and incidental selector edits destroyed expensive live state. Consumed server
build errors could trigger repeated builds and conceal the original failure.
**Cost.** Retained memory and an explicit recovery action. **Revisit if.** Memory pressure requires
serialization, or the server gains durable build-error identities.

### 2026-09-05/06 — One job table and one scheduler

**Pipeline portion superseded 2026-09-13:** job tables and the shared scheduler remain supported.

**Decision.** Simulator, Optimizer and Analyzer describe one job per row. Shared selection controls
own selection semantics; the plan grid and action digest state the batch. The extra sticky run
receipt was removed on September 6. A batch uses server groups and admission caps; a pipeline is
one existing-job DAG, never a second executor. Subjects nodes and readiness validation prevent
known-invalid edges. Dynamic bindings resolve between producer completion and consumer admission.

**Why.** Subject × montage fan-out could not express independent jobs, and awaited client POSTs
did not enforce concurrency. **Cost.** Caps count jobs, not distinct subjects; mixed-kind UI runs
may use separate groups. No loops, conditionals or retry engine. **Revisit if.** Those semantics
become requirements; they need an explicit scheduler/contract change.

### 2026-09-05/06 — Pipeline canvas and notebook export

**Superseded 2026-09-13:** the graphical pipeline feature was removed; see the removal decision below.

**Decision.** Use controlled React Flow for the canvas and optional `nbformat` support for export.
Export deterministic notebooks calling documented public APIs; retain the pipeline document in
metadata. Do not reconstruct graphs by parsing arbitrary edited Python.

**Why.** Interaction geometry is established library work; notebook execution is a public-API
promise. **Cost.** Dependencies and complete handling of canvas change events; missing export
support returns an honest error. **Revisit if.** Import or richer execution becomes required.

### 2026-09-06/07 — Notebook kernels belong to the container

**Decision.** Use the SimNIBS Jupyter kernel, CodeMirror and kernel completion/inspection. Reserve
kernel capacity before starting; idle time starts after requests finish. Stop/join message pumps
before closing sockets. Revisioned saves cannot clear later edits. Sanitize rich HTML and render
SVG as an image; interactive plots without a safe output scheme remain unsupported.

**Why.** Host kernels reintroduce environment installation; language servers cannot see the live
notebook namespace. Earlier implementations could exceed caps, reap busy kernels, abort the API
on restart, lose edits or execute stored output in the app origin.
**Cost.** Kernels are intentionally unsandboxed; hung work requires explicit recovery. Interactive
plots and external kernels need additional architecture. **Revisit if.** Those capabilities are required.

### 2026-09-07 — Reserve resources and validate at boundaries (ADR 30)

**Decision.** Reserve scheduler locks before runner acquisition. Unknown dependencies are errors,
not satisfied preconditions. Validate subject IDs where they become paths and contain tools,
notebook, scene and job storage paths. Reconnect snapshots are authoritative with protection for
in-flight live updates. Quit policy applies to every owned backend and awaits cancellation.

**Why.** Split check/acquire steps admitted conflicting work; permissive paths escaped the project;
add-only reconnect left stale jobs; backend-specific quit could discard work silently.
**Cost.** Stricter inputs and less aggressive admission. Filesystem containment is not a sandbox
against malicious concurrent local mutation. **Revisit if.** Multi-user trust or storage ownership changes.

### 2026-09-18 — The FreeSurfer license is the user's own, pasted once; FastSurfer needs none

**Superseded 2026-09-20:** the personal-license policy and its redistribution premise below are
reversed by *FreeSurfer licensing is supplied by TI-Toolbox*. The FastSurfer heartbeat fix stands.

**Decision.** The toolbox never bundles, fetches or returns a FreeSurfer license: it is issued per
registered individual and may not be redistributed. The one place a user adds theirs is
**Settings → Pre-processing → FreeSurfer license** (`PUT`/`DELETE
/api/surfer-settings/freesurfer-license`, body `{text}`); the server keeps it as
`<user config dir>/freesurfer-license.txt` (mode 0600), a directory every launcher already
bind-mounts at `/root/.config/ti-toolbox`, and `resolve_fs_license_path()` resolves
`$FS_LICENSE` → that file → `/usr/local/freesurfer/license.txt` (an empty file — the Apptainer
placeholder — does not count). Every job that runs FreeSurfer binaries then receives it the way
it already did: the FreeSurfer worker stages a 0600 copy into the project and binds it at
`/run/license.txt` with `FS_LICENSE`; QSIPrep/QSIRecon get `--fs-license-file`. `GET
/api/surfer-settings` reports `freesurfer_license: {configured, source, email}` — the registered
email so the user recognises it, never the key. Preflight (`tit.pre.preflight.LICENSED_STEPS`)
asks for a license only for `recon-all`, thalamic nuclei and hippocampus/amygdala, and its one
message names exactly the selected stages that need it, the registration URL and where to paste
it; FastSurfer `--seg_only` is never gated.

**Why.** In the v3 app no launcher set `FS_LICENSE` or mounted a license, so the FreeSurfer stages
could never be licensed at all, and the only guidance was "configure the license". Separately,
the report "FastSurfer is blocked" was not the license: a stale
`code/ti-toolbox/native-fastsurfer/availability.json` left by a force-quit desktop app made
every FastSurfer job fail with *Native FastSurfer host is disconnected* before `run_fastsurfer.sh`
started. A stale heartbeat *before* a request now means "no host" (warning, container fallback);
a host that vanishes *mid-run* still fails the job rather than restarting it on CPU.

**Cost.** One new frozen-contract path and one new required property on `SurferSettings`
(`contracts/openapi.yaml`, regenerated). A user who wanted the GPU and submitted with the desktop
app closed now gets a slower CPU run with a warning in the log instead of a refusal.
**Revisit if.** FreeSurfer drops the license requirement for the subregion tools, or a project-
scoped license (per dataset, not per user) is asked for.

### 2026-09-18 — Path validation at the boundary; CodeQL alerts (ADR 33, amends 30)

**Decision.** Every user-supplied value that becomes a path component passes through one of three
functions in `tit/paths.py`, and CodeQL must be able to see it. `validate_subject_id` (existing)
and the new `validate_name` are the allowlists: one grammar for subject ids, one for everything
else (simulation, run, montage, ROI, atlas, EEG net, analysis, stats names — letters, digits,
`._-`, an inner space for v2's legacy names, never a leading dot, never a separator, ≤ 128).
`resolve_under(root, *parts)` is the lexical join every `PathManager` accessor uses
(`normpath` + `startswith(root/)`, no filesystem access, symlinks not followed);
`resolve_within(jail, path)` is the physical check at the I/O boundary (`realpath` +
`startswith(realpath(jail)/)`, returning the resolved path so what is checked is what is opened);
`resolve_leaf_within` is its write/delete form, which resolves the parent and keeps the leaf so an
alias is replaced rather than its target. Request values are validated by pydantic before a route
body runs (`tit.server.schemas.SubjectId` / `EntityName`, as `Annotated[..., Query()]` so FastAPI
keeps the validator; a bare `T = Query(...)` silently drops it): a path-shaped value is a 422
naming the rule, never a 404 from deep inside a listing. Boolean helpers (`is_within`,
`_project_paths_safe`) stay for callers that only ask; anything that then *opens* uses the
returning form. No `# lgtm`, no `# noqa`, no CodeQL path exclusions.

**Why.** 178 open `py/path-injection` alerts and one `py/polynomial-redos`. Every one traced to a
FastAPI request value (subject, simulation, run, name, atlas, net, notebook name, viewer preset
name, a layer path in a body) reaching `open`/`listdir`/`stat` through `PathManager` or
`tit.catalog`. The code already had the checks — `validate_subject_id`, `is_within`,
`Path.resolve().is_relative_to`, `_source_path`'s `resolved == root or resolved.startswith(...)`
— but in shapes CodeQL does not recognise as barriers: a regex allowlist is not one; a boolean
helper's result is not one; `is_relative_to` is not modelled; an `or` around the `startswith`
guard breaks it. The only recognised idiom is *normalise (or realpath), then `startswith` on that
same value in the true branch*, so the sanitizers are written in exactly that shape and return
the guarded value. Two findings were real: `POST /api/view/args` stat'ed every layer `path` and
probed every `attachments` entry from the body before jailing (an existence oracle), and the
mask-upload filename regex backtracked quadratically on a run of dots.

**Cost.** `PathManager.simulation`/`*_run`/`stats_output` now raise `ValueError` for a name with
a separator or a leading dot where they used to return a path that later failed to exist; routes
return 422 rather than 404 for such names (four tests updated). Local CodeQL is the proof:
`codeql database analyze … PathInjection.ql PolynomialReDoS.ql` went 178 + 1 → 0 + 0 on this
checkout. **Revisit if.** A legitimate project name falls outside `NAME_RE` (widen the grammar in
one place and add it to `tests/test_request_name_validation.py`'s Dataset 000 walk), or CodeQL's
Python barrier set gains regex validation.

### 2026-09-06/09 — UI consistency without duplicate state

**Decision.** Keep shared controls, selection and region-toggle models. Terminal Clear uses a
watermark, never deletes logs; pages do not auto-pin completed jobs. Overview replaces Subject
Info. The rail uses digits 0–9, Settings uses its own shortcut, and the preload budget was 13 host
entries including `saveFile`, not a viewer launcher (the 2026-09-13/15 native TetraVox decisions
raised it to 22; ADR row 14). Computational extensions use the common
inputs/plan/terminal layout; controls share a left-aligned label column.

**Why.** Parallel page conventions produced inaccessible controls, mismatched selections and
redundant views. Content-sized labels were tried September 9 and superseded by aligned control
starts the same day. **Cost.** Pages must extend shared components; another host action or rail
row needs a deliberate decision. **Revisit if.** A workflow cannot be represented by the common model.

### 2026-09-06 — Native pane anatomy and labels

**Decision.** Opaque grey matter sits under adjustable skin. Preserve cameras across data changes.
Use atlas colors, aligned TVSC1 labels and majority-labeled provoking vertices without changing
triangle winding. Electrode color encodes state; freehand editing belongs in Simulator.

**Why.** Two translucent surfaces obscured anatomy, arbitrary flat-shading vertices caused border
spikes, and duplicate region models could disagree with submitted ROIs.
**Cost.** Bounded transparency and unresolved idle-marker contrast; real electrode solids need
solver-consistent tangent frames and geometry. **Revisit if.** Measurements require a different renderer
or marker design. Current visual rules and open work live in ARCHITECTURE and ROADMAP.

### 2026-09-07/09 — Viewer composition, scenes and incremental loading

**Decision.** A composition records file choices to re-resolve; a scene preserves the embed's
serialized camera and layers. File basenames remain layer names; surfaces and FEM meshes are
different kinds. Cache full-data statistics by file identity. Dataset concurrency and reuse belong
in Tetravox; the toolbox reconciles progress and preserves successful layers after partial failure.

**Why.** Selection reproducibility and picture reproducibility age differently. Re-reading volumes
and recreating retained datasets made small edits expensive. **Cost.** Concurrent decoding uses
more memory; unchanged URLs may retain overwritten data until explicit Reload.
**Revisit if.** File revisions enable reliable automatic freshness or memory pressure requires a queue.

### 2026-09-09 — Per-job mapping and pinned search destinations

**Decision.** Simulator owns opt-in fsaverage mapping per job; Source exposes forward preparation.
Optimizer resolves an explicit unique folder before preview/submission and refreshes automatic
names after submission. Solver and post-search settings remain directly exposed.

**Why.** Mapping belongs with the simulation, and independently generated timestamps made previews
disagree with runs. **Cost.** An extra path-resolution request; raw API clients without pinned
folders retain timing warnings. **Revisit if.** Additional projection controls are required.

### 2026-09-09 — Project permission and per-run overwrite confirmation

**Decision.** Existing-output replacement requires project `allow_unsafe_overrides` (default false)
and a fresh run choice. Shared dialogs default to Skip; server submission checks groups before
creating jobs. Simulation propagates confirmed overwrite to SimNIBS's supported SESSION option.

**Why.** Dialogs offered replacement without the project setting, and persisted confirmation never
reached SimNIBS. **Cost.** Server/API submissions need project opt-in; direct Python calls retain their own policy.
Prior confirmation cannot authorize rerun.
**Revisit if.** Authenticated per-user roles replace the current project trust model.

### 2026-09-15 — Remove `allow_unsafe_overrides`; "Replace and rerun" is the one replacement control (reverses 2026-09-09)

**Decision.** Dropped the project-scoped `allow_unsafe_overrides` setting and the redundant
"Output safety" settings card. Existing-output replacement is now gated only by the per-run
"Replace and rerun" choice plus its existing confirmation dialog (`overwrite`/
`replace_existing_outputs`); `check_overwrite_permission` no longer 403s for a disabled project
setting, only 409s pending that confirmation. Non-critical `/api/validate` findings were never
server-enforced blockers, so nothing changed there beyond removing the stale settings-page text
claiming otherwise.

**Why.** The setting duplicated the "Replace and rerun" control it gated, and its text also
described a "queue despite non-critical findings" effect that no route ever implemented. Two
controls for one decision confused users without adding real safety.
**Cost.** None measured; a stale `allow_unsafe_overrides` key in an old project's `settings.json`
is now silently ignored rather than read.
**Revisit if.** A real severity-graded validation model (critical vs. warning findings) is added
and needs a queue-time gate again.

## Scientific decisions

### 2026-09-07 — Correct statistics, geometry and exposure (ADR 30)

**Decision.** Preserve separate signed cluster components and tail-oriented comparisons; reject
mismatched voxel grids; use affine geometry and explicit area/volume units; distinguish sampled
from exhaustive permutation p-values; preserve IEEE degeneracy and exclude untestable voxels.
Rationalize weak-modulation arithmetic and compute pooled variance from sums of squared deviations.

**Why.** These defects could produce valid-looking wrong results, including uniformly null maps
for singleton groups. **Cost.** Some old results require reruns or rescaling. The sole user-facing
impact/remediation record is [scientific corrections](../releases/v3.0.0.md#scientific-corrections), SCI-01–09;
do not duplicate its version ranges or correction factors here.
**Revisit if.** New numerical evidence changes an algorithm or its valid input domain.

### 2026-09-07 — Positional carrier model and one pair-count rule

**Decision.** One electrode pair is one current channel/carrier; positional pairing defines TI/mTI.
Valid field/pair counts are even and at least two, stated once in `is_valid_pair_count`. Exposure
is coherent within a carrier and incoherent across carriers; the shipped wiring needs no
`channels=` argument. Quasi-static exposure is a worst case over unknown phases.

**Why.** The v2.5.0 merge removed shared-carrier configuration; retaining a grouping argument would
advertise unsupported wiring. Config and math previously disagreed on odd pair counts.
**Cost.** Shared-carrier montages are inexpressible and need coherent presumming plus a common
configuration contract if restored. No released version shipped the short-lived grouping API.
**Revisit if.** Hardware supports multiple phase-locked pairs on one source, or allowed pair counts change.

## Development milestones

### 2026-08-27 — Electron and the job server

Established `desktop/`, FastAPI routes, the hand-authored OpenAPI contract and the server-owned
queue, dependencies, groups, locks, progress, events and cancellation. Contract-first development
survived later UI redesigns. The early flat navigation and NiiVue evaluation did not.

The spike established why SimNIBS imports must be lazy and why field display percentiles need
a GM mask. GIfTI export must preserve scanner RAS; passing volume geometry can shift surfaces
by `c_ras`. Test telemetry was isolated after tests were found making production network calls.

### 2026-09-02 — Workflow-first navigation and Tetravox

Replaced the flat page collection with workflow navigation, merged optimization interfaces and
an iframe/postMessage viewer. In-process engine vendoring was rejected because it would also
require maintaining viewer chrome. Same-origin fetch and session cookies avoided a custom scheme.

### 2026-09-03 — Native desktop research (parked)

A native Apple Silicon runtime completed real simulation and matched the emulated container;
FastSurfer segmentation and Python replacements for FreeSurfer utilities were also evaluated.
The native deployment path was parked, not certified: no Windows or x86_64 machine was used,
full runtime signing/notarization was not attempted, and DWI still required Docker. Platform wheel
availability and commercial redistribution terms remained questions for any future native effort.

The retained useful outcomes were POSIX process-tree cancellation, labels for cancellation of
QSIPrep/QSIRecon sibling containers, and evidence for removing FreeSurfer as a mandatory runtime.
Measured numerical comparisons and the single-subject FastSurfer limits are in BENCHMARKS.

### 2026-09-03 — One Docker image and a real development loop

Kept Docker, removed X11 and the separate FreeSurfer image, and moved desktop orchestration onto
the typed Docker Engine API. The image owns the scientific package, server, UI, embed and
FastSurfer segmentation. Worktree mounting became an explicit development choice after an
unconditional mount was found replacing packaged source.

Added `dev`, `dev:web`, `dev:down` and a real-job smoke harness. Run pages gained the common
plan/terminal layout and measured layout checks. Production Docker images and ordinary host
launchers share the run specification; development adds checkout/reload/renderer overrides.

### 2026-09-04 — Scene service and retained pages

Built compact scene payloads, shared WebGL2 panes, subject selection and retained page state.
Real picking exposed inward-wound anatomy; outward orientation and a cache-version change fixed
it. Preview build failure handling became explicit instead of hiding errors behind endless retries.
The Tetravox delivery/update machinery shipped; migrating workflow panes into that embed was
subsequently reversed.

### 2026-09-05 — Overview, batch execution and explicit viewing

**Pipeline portion superseded 2026-09-13:** graph execution and its dynamic binding adapter were removed.

The R1–R5 program delivered aggregate Overview, a shared clearable console, scheduler-enforced
batch caps, packaged Ernie guide anatomy and draft-versus-loaded Viewer state. The A–D program
added compatible Tetravox updates, color-coded electrode dots, shared selection controls and the
pipeline canvas with public-API notebook export. These historical requirement labels still appear
in code; current behavior belongs in ARCHITECTURE.

A container restart during FEM exposed the importance of job recovery semantics. The Jobs layer
remains independent of pipeline UI code; dynamic bindings live in the Jobs package.

### 2026-09-06 — Native panes, job rows and notebooks

Restored native workflow panes and interactive atlas selection. Simulator, Analyzer and Optimizer
became per-job tables instead of subject × montage fan-outs. A host-installed external viewer was
adopted briefly, then explicitly reversed the same day: the image ships the embed, with Menu and
Tetravox as retained Viewer sub-pages. ADR rows 27–29 preserve that reversal.

Added container-backed notebooks, CodeMirror and kernel completion. Live testing caught a ZMQ
restart crash, editor command-mode interception and completion-range bugs that mocks missed.
The extra sticky run receipt was removed; report output later became an attachment of its job.

### 2026-09-07 — Scientific audit and v2.5.0 integration

Reproduced and corrected cluster-tail, grid, unit, affine, p-value and degenerate-statistic defects;
exposure conventions and weak-modulation arithmetic were clarified. SCI-01–09 in
[scientific corrections](../releases/v3.0.0.md#scientific-corrections) retain affected outputs and remediation.
Singleton-group pooled variance was a code defect, not evidence of an intrinsically untestable
voxel set. Fixing it does not overcome the inference limits of a tiny cohort.

Merged v2.5.0 and its positional TI/mTI API. Callers, notebooks and generated contracts needed
updates even where Git found no conflict. A second envelope implementation in the accelerated
path required the same numerical correction. Existing project copies of seeded notebooks do not
automatically inherit source-template repairs.

Server hardening added resource reservations, dependency rejection, path containment, revisioned
notebook saves, reconnect reconciliation and rich-output sanitization. Packaging review found the
old release workflow would publish the v2 launcher and that required compose/assets were omitted
from packaged builds. The legacy launcher was retired and artifact inspection became a release gate.

### 2026-09-07 — Viewer composition and documentation consolidation

The Viewer became a subject/space tree distinguishing volumes, tetrahedral meshes and surfaces.
Compositions save choices to re-resolve; scenes save Tetravox's actual camera/layer state. Layer
names use filenames. Persisted full-data statistics and client caching removed repeated volume
reads; meaningful windows and fitted cameras replaced arbitrary defaults. Results and job artifacts
now carry explicit “Open in viewer” intent.

Developer documentation was folded to nine files and per-lane note trees removed. The follow-up
found stale citations, stale test selectors and an order-dependent mock leak; an isolated test pass
had previously hidden a failed full suite. Full-suite failures remain failures until resolved.

### 2026-09-08 — Internal distribution and Blender isolation

Rebuilt the runtime instead of treating a mounted development image as release evidence. `bpy`
had downgraded scientific NumPy; Blender moved to its supported background executable with a
prepared-data boundary. Actual subject export/reopen established the larger montage memory need.
Image-identity checks prevented loaders from silently attaching to an old image, and internal
publication was serialized by resolved tag.

Real validation repaired stale UI selectors, missing fixtures and an obsolete mEx carrier field.
These runtime/planner fixes did not add scientific-formula corrections. Validation used a copied
dataset; individual earlier successes did not certify the rebuilt artifact.

### 2026-09-09 — Security and development closeout

Hosted analysis prompted further concrete path, symlink, WebSocket and search-DOM containment
fixes. Filesystem fixtures were checked in Linux as well as on the host. Kernels remain
unsandboxed; this work does not claim defense against malicious concurrent local filesystem races.
A packaged first launch failed on an external `yaml` dependency, then passed after bundling it.
Earlier failed jobs and inconclusive native-monitor runs remain distinct from later functional passes.

A clean internal image and wheel were retained for local testing. The development branch became
`release/3.0.0` without rewriting ancestry. Documentation now describes the current product;
installation owns actual artifact availability. Main merge and Docker Hub publication were deferred
until manual testing. Current delivery status is in ROADMAP, not inferred from this milestone.

### 2026-09-09 — Workflow polish and progressive viewing

Unified extension inputs/plan/terminal layouts and selection-aware export previews. Moved optional
fsaverage mapping into individual simulation jobs, stabilized participant table actions and CSV/TSV
interchange, pinned automatic optimization folders before submission, and exposed solver settings.
Form controls retain aligned starts. Results reopens its selected preview and passes exact artifact
paths to the Viewer.

Tetravox now adopts completed layers progressively and retains datasets when selections grow;
TI-Toolbox reconciles progress and keeps successful layers visible after partial failure. This was
locally activated through the existing installer, not published as a new toolbox image.

Missing ImageMagick had left copied blank cap templates appearing successful. Restored the runtime
dependency/fonts and made montage rendering atomic with explicit failures. Two confirmed blank
images were repaired from saved configuration without rerunning simulations.

### Retired root plan — 2026-09-09

Removed root `TODO.md`: its August plan mixed completed work, superseded designs and an incorrect
public-release claim. Contributor invitations and unresolved work moved to
[RELEASING.md](RELEASING.md). Historical `TODO §2.x` citations refer to the
[original plan in Git history](https://github.com/idossha/TI-Toolbox/blob/b6304f7fbae6d5ebd4f90881e8383ad728282b7e/TODO.md),
not the current contract. Agent integration gained direct stdio registration and plain-file fallbacks;
protocol process tests do not claim full native-client acceptance.

### 2026-09-09 — Current checkout and overwrite safety

Replaced an idle development container mounting an obsolete secondary checkout. The existing dev
loop now verifies the primary checkout and local frontend instead of trusting environment markers
or baked files. Obsolete runtime containers/images and secondary worktrees were removed after
inspection; dirty source was archived under `~/TI-toolbox-worktree-backups/20260909-023601/`.
Datasets, the retained internal image and unrelated unmerged branches were preserved.

A confirmed replacement job still failed because `JobSpec.overwrite` never reached SimNIBS.
The runner now forwards confirmation to SESSION's supported option. The existing project setting
also gates replacement in dialogs and server submission; old confirmation does not authorize a new
rerun. Tests used temporary fixtures and did not rerun existing user outputs.

### Lessons retained from the migration

- Test the actual boundary: Python 3.11 archive extraction and case-sensitive container paths do
  not behave like the macOS host. A passing mock cannot prove filesystem or numerical behavior.
- Follow deleted APIs/test IDs through callers, generated schemas and seeded examples. A clean
  merge can preserve an obsolete formula or broken example without a conflict.
- Inspect the packaged artifact, not only its build configuration. Ignore rules can hide required
  icons; packaging allowlists can omit compose files; unresolved externals can break first launch.
- A successful request or emitted artifact event does not establish a visible pane or a file on
  disk. Check dimensions/pixels and produced files at the consuming boundary.
- Shared build output, concurrent GUI tests and high machine load corrupt measurements. An
  inconclusive native visibility monitor is not a pass, even when functional assertions pass.
- Global mock assignments can poison later tests. Diagnose scene-guide failures in isolation but
  require the failed full suite to pass after the cause is repaired.
- Electron does not provide browser `prompt` or reliable blob-download behavior automatically;
  file export uses the owned host bridge. Auto-open effects must not recursively depend on the
  draft state they update.

## 2026-09-09 — Documentation ownership

Adopt the roster in [AGENTS.md](../../AGENTS.md#where-things-are-written-down). Contributor setup
lives at the root; architecture includes UI design; testing, release procedure, performance,
roadmap and automation have separate owners. The earlier combined release/roadmap and separate
design pages were superseded to reduce overlap. CHANGELOG moves into this roster while retaining
its public site route. Revise current-state references; append only significant decisions and
release history. Revisit when an additional topic has a distinct reader and owner.

## 2026-09-09 — Explicit loader and development modes

The Bash entry point must not require Python. It uses Docker Compose and the same run spec and
project labels as the Python/Electron launchers, rather than bootstrapping Python. Dev loaders
mount their own checkout/worktree; missing local UI output must not select the baked UI instead.
Keep Docker-backed `pnpm dev` as the reproducible default and add explicit `--host`/`dev:host` for
local API/UI work. Host science dependencies remain the developer's responsibility. This preserves
existing Docker workflows while making container-free development a deliberate choice.

## 2026-09-09 — Custom optimizer masks and stacked panes

**Decision:** Reuse volumetric ROI configuration for explicit Subject/MNI NIfTI masks in Flex
and Ex; use SimNIBS’ subject registration for MNI conversion. Give stacked run panes full width
and viewport-scaled height while preserving the saved desktop width.
**Why:** Conformation alone is not anatomical registration, and a desktop width should not constrain
portrait viewing. **Cost:** MNI targets require the subject’s registration files.
**Revisit if:** Additional mask coordinate spaces or non-SimNIBS registrations are supported.

## 2026-09-09 — FastSurfer selects devices in its own environment

**Decision:** Delegate automatic CPU/CUDA/MPS selection to the pinned FastSurfer runtime,
with an explicit device override and an 8 GB default job reservation. Preserve the bundled
CPU-only image and the separate interpreter override for native FastSurfer installations.
**Why:** Host GPU presence does not imply the container or its PyTorch build can use it.
Replacing the shared SimNIBS environment with FastSurfer’s package environment would risk
incompatible dependencies. **Cost:** GPU acceleration needs a compatible native environment
or custom GPU-enabled image/runtime. **Revisit if:** Supported GPU image variants are added.


## 2026-09-09 — Analyzer imports registered mask targets

**Decision:** Extend Analyzer with the optimizer's NIfTI import and subject-registration path.
Masks select positive voxels with nearest-neighbor sampling; mesh statistics retain surface-area
weights and voxel statistics retain volume weights and tissue selection (§7.2 of ARCHITECTURE.md).
**Why:** A shared picker must produce a runnable target without duplicating nonlinear transforms
or treating subject coordinates as MNI. **Cost:** Group masks require MNI input and each subject's
m2m registration. **Compatibility:** `mask_path` is optional and appended to AnalyzerConfig;
existing sphere and atlas configurations retain their behavior. **Verification:**
`tests/numerical/test_analyzer_masks.py` covers native geometry and real nonlinear registration.

## 2026-09-09 — Read-only volumetric target previews

**Decision:** Use a separate Tetravox viewport for non-surface targets, backed by a cached
subject-space binary volume. Keep cortical picking in the existing surface renderer and make
the form authoritative. **Why:** Reference anatomy cannot accurately show a subject-space mask.
**Cost:** Previews need subject T1 and, for MNI targets, registration; geometric extent is shown
before tissue or mesh filtering. The main Viewer remains mounted for direct file drops.

## 2026-09-09 — Saved montage management

**Decision:** Place confirmed deletion of net montages and subject-specific freehand definitions
in Simulator's Manage montages dialog. Keep job removal separate and preserve simulation outputs.
**Why:** Creation had a visible entry point while definition deletion did not. **Verification:**
Catalog deletion tests cover subject/path boundaries; simulator UI tests cover cancel, confirm
and clearing referencing job selections.

## 2026-09-09 — Compact management and extension navigation

**Decision:** Bound the montage manager's list height, support confirmed multi-selection deletion,
and group enabled extension links beneath Extensions. **Why:** Long catalogs expanded the dialog
beyond a useful size and flat extension links crowded the workflow rail. **Compatibility:** Keep
the existing deletion endpoints and extension routes; partial deletion failures remain selected.

## 2026-09-09 — Overview project context

**Decision:** Load identity, cached file-size totals and retained job activity through a separate
project-summary endpoint. **Why:** Recursive storage scans must not delay the subject matrix.
The calendar counts job submissions by UTC day; filesystem timestamps do not establish project
creation or access history. File-size totals are distinct from System's allocated disk usage.


## 2026-09-09 — Explicit container selection and browser-first terminal launch

**Decision:** Terminal loaders open the browser by default; `--desktop` explicitly delegates to
Electron. Every Docker launcher asks before using a running TI-Toolbox session, including another
project's session. Attach preserves its actual project/image/mounts; Recreate replaces only the
selected session from the requested Compose configuration. Noninteractive calls require an explicit
decision and an unambiguous selection. **Why:** Implicit reconnect and idle configuration replacement
hide consequential session choices. The initially proposed Electron CLI default was reversed because
terminal users can use the same scientific backend through their browser. This supersedes implicit
reuse/recreation in “Explicit loader and development modes”; source mounts and Python-free Bash remain.

**Prompt:** Display image repository/version references with a separate actions section, Recreate as
the Enter default and Attach second. This incorporates the later display refinement from generated
container names to image references. EOF, Ctrl-C and invalid input do not authorize replacement.
A short introduction precedes setup, and the consequence line explains that recreation stops jobs.
Executable coverage is mapped in [TESTING](TESTING.md#launcher-lifecycle-checks).

## 2026-09-09 — Overview owns project selection and desktop lifetime

**Decision:** Welcome Overview contains the editable path, native picker and Open action within the
normal app shell, including the full navigation with disconnected project tools disabled. There is
no separate user-facing launcher or server/token form. Switch project collects and validates the
new path and Compose plan before native confirmation and shutdown; cancellation preserves the
current project. Navigation to the new session clears project state while preserving machine
preferences. **Why:** One application gives users context before opening data and lets them change
projects without an intermediate launcher. This supersedes the earlier separate-launcher and
close-to-launcher proposals and the initial return-home switch flow.

Electron stops/removes the session it started or explicitly adopted when its window closes or Quit
is chosen, then exits on every OS; it does not stop manually connected remote servers. Failed shutdown
keeps the app open with an error. Named volumes and project files remain. Browser sessions remain
persistent until explicitly stopped. Successful CLI desktop completion returns the shell with a
closure message; errors preserve failure status. See [ARCHITECTURE](ARCHITECTURE.md#launch-modes)
for the current contract and [TESTING](TESTING.md#launcher-lifecycle-checks) for its coverage limits.

## 2026-09-09 — Desktop development uses the same welcome flow

**Decision:** `npm run dev` builds and opens welcome Overview without requiring project configuration
or starting Docker. A failed build prevents launch. `dev:web` retains Vite hot reload and
`dev:launcher` remains an alias. **Why:** Developers must be able to test the desktop project workflow
before packaging through the ordinary development command. See [CONTRIBUTING](../../CONTRIBUTING.md)
for commands; real packaged lifecycle acceptance remains in [ROADMAP](ROADMAP.md).

## 2026-09-09 — Consolidate development records by purpose

**Decision:** Accepted requirements live in ARCHITECTURE, rationale in this log, verification and
limits in TESTING, and open work in ROADMAP. **Why:** The maintainer requires
one authoritative home per topic; accumulating dated request files duplicates current behavior and
leaves superseded proposals looking actionable. Dates remain useful within the decision log rather
than as a parallel development-document hierarchy.

## 2026-09-10 — Optional disposable FreeSurfer workers

**Decision:** Retain FastSurfer as default and restore explicit FreeSurfer reconstruction and
T1 subregion operations through on-demand sibling containers. This reverses the earlier
removal of all FreeSurfer execution, while keeping it out of the core image. **Why:** Some
projects need full reconstruction or finer nuclei/subfields. Project bind mounts preserve
results without a persistent service or named volume; job labels and cleanup cover cancellation.
Subregion-only execution requires completed recon-all and must preserve that reconstruction.

## 2026-09-10 — Downloaded launch files and independent development checkouts

**Decision:** Regular users need one launcher and its YAML, without a manual checkout.
Developer wrappers may live elsewhere and select a local source checkout through
`TIT_DEV_REPO_DIR`, independently of the project data directory. Direct CLI starts honor
adjacent YAML or explicit `TIT_COMPOSE_FILE`; invalid explicit paths fail. **Why:** Download
location should not determine which code or data is mounted. Standalone Python uses the
matching v3 launcher rather than silently bootstrapping the older default branch.

## 2026-09-10 — Stable application tag and dated FreeSurfer worker

**Decision:** Publish patch builds to mutable `idossha/ti-toolbox:v3.0.0` and the optional
worker to `idossha/ti-toolbox:freesurfer-20260910`. Replace the internal launcher default.
**Why:** The maintainer distributes small patches under the same application tag; the
rarely changing worker keeps a dated identity. Digests and source commits identify exact
builds. Fresh starts refresh the application image; Attach never replaces a running session.

## 2026-09-10: Optional managed Apple Silicon FastSurfer

Use a consented, user-owned native runtime for local Apple Silicon FastSurfer, with project-scoped file transport and a sandboxed worker. Linux containers cannot expose Metal; copying macOS code into the core image would not provide GPU access. Keep Docker job ownership and standard derivative generation. CPU aggregation avoids the high-resolution Metal buffer limit observed in the maintainer benchmark. FreeSurfer stays an explicit alternative, not an automatic fallback. Pins and checksum sources are recorded in `desktop/src/main/fastsurferInstall.ts`; upstream pinned requirements control the native Python environment. See ARCHITECTURE §12 and the testing guidance in TESTING.md for verification boundaries.

### 2026-09-10 — Prefer accessible GPUs for FastSurfer

Replace CPU-only PyTorch packaging with CUDA 12.6-enabled wheels. A same-image launcher probe checks access before adding Docker GPU requests; FastSurfer validates computation at job time. Native Apple Silicon remains consent-based, and CPU fallback is explicit in logs. This reverses the image-size-driven CPU-only choice because it prevented usable NVIDIA hardware from accelerating segmentation. Host drivers remain outside the image. See ARCHITECTURE §12 and TESTING.md for the verification boundary.

### 2026-09-10 — User-wide reconstruction preferences

Move Apple GPU setup and FastSurfer/FreeSurfer thread controls to Settings → System. Apple GPU approval persists for the desktop user while filesystem permissions remain per active project. New sessions resume an installed runtime without asking again. Shared user configuration owns thread preferences; automatic defaults use 80% of available CPUs. This replaces session-only GPU consent and per-project UI thread inputs to reduce repeated setup and keep Pre-processing focused on pipeline selection.


### 2026-09-10 — Group Settings by workflow

Settings uses horizontal Project, Pre-processing, Extensions, Viewer, and Server tabs. Pre-processing owns user-wide reconstruction operations and resource defaults, including CHARM and QSI. FreeSurfer defaults to reconstruction plus both supported subregion pipelines; its run-page checkbox selects the tool, not its configuration. GPU setup remains discoverable in browser sessions, but native installation consent requires Electron. Mounted tab panels preserve unsaved drafts.

### 2026-09-10 — Persistent QSI and scoped CHARM overrides

QSI processing choices share user preferences between Settings and run-page dialogs; resources
remain separate. Dialogs use stacked labels and a bounded scrolling body to prevent overlap
and keep actions visible. Structural stages are grouped in two columns, with reconstruction
configuration links attached below their owning tools.

CHARM exposes only validated denoising, final segmentation resolution, and scalp facet size.
The runner copies the installed INI and changes explicit values, preserving all other installed
settings. It does not synthesize a new meshing profile or modify the installed file.


### 2026-09-10 — Consolidate v3 development on main

Retire `release/3.0.0` after merging its accepted work into `main`. Development continues on
`main` until the official release; this reverses the active release-branch arrangement above.
Do not create a release tag or change the notification version (`version.py`, 2.5.0) as part of
this consolidation. Resume isolated topic work after the official release.

Apple GPU setup now uses the Settings dialog as its single consent surface, including source,
permissions and third-party notices. Remove the duplicate native dialog while retaining sender
validation, local-project checks and project-change cancellation in the main process.


### 2026-09-11 — Canvas fidelity to existing jobs

**Superseded 2026-09-13:** the graphical pipeline feature was removed; see the removal decision below.

**Decision:** preserve complete node configurations through edits, resolve explicit producer outputs,
and make exported notebooks faithfully execute existing job functions. The canvas remains a visual
composition layer, not a second scientific implementation.

**Why:** the audit reproduced lost scientific settings after loaded-node edits, incomplete notebook
configurations, and validation that hid planner errors. The maintainer authorized correcting these
behaviors with incremental local tests.

**Cost:** configuration round-trip and notebook execution tests must cover the same non-default inputs
as the underlying jobs. Unsupported bindings must report an error rather than guess an output.

**Revisit if:** a new job kind needs a binding the existing job functions cannot represent.


### 2026-09-11 — Plain notebook calls and shared processing forms

**Superseded 2026-09-13:** the graphical pipeline feature was removed; see the removal decision below.

**Decision:** exported notebook cells are ordered calls to existing scientific functions with
explicit configurations. Canvas inspectors reuse the dedicated pages' settings components.

**Why:** the maintainer clarified that notebook readers want the functions and inputs, not an
embedded graph or execution framework, and that nodes need the same options as their pages.
This supersedes the notebook adapter mechanism introduced with the earlier canvas fidelity change;
full configuration preservation and exact producer bindings remain required.

**Cost:** export tests must exercise the emitted direct calls and compare complete inputs. Shared
form tests must prove settings survive page and node edits without duplicate state or submission.

**Revisit if:** an existing scientific function cannot express a supported job configuration;
report that limitation rather than creating notebook-specific science.


### 2026-09-13 — Remove the graphical pipeline feature

**Decision:** remove the Canvas page, graph documents/API, graph execution adapters and graph-to-notebook
export. Architecture §7.3 is retired without renumbering. Standalone Notebooks, dedicated processing
pages, scientific functions and job groups remain supported.

**Why:** the maintainer requested complete removal instead of maintaining the graphical workflow layer.
This reverses the Canvas decisions of September 5–6 and September 11; the shared processing controls
and standalone notebook workflow remain useful independently.

**Alternatives rejected:** hiding the navigation entry would leave an unsupported graph API and
execution path. Retaining graph import/export would preserve the same maintenance surface.

**Compatibility:** existing graph files are not migrated or deleted from user projects. They are no
longer executable by the application. Existing notebooks remain ordinary editable Python notebooks.
React Flow is removed with its only consumer; notebook dependencies remain for standalone notebooks.


### 2026-09-13 — Replace browser embedding with managed native TetraVox

**Amended 2026-09-19:** native-only viewing remains; pinned-version ownership and setup consent are replaced by automatic initial setup and TetraVox-owned updates.

**Narrowed 2026-12-21:** one page of the website draws with TetraVox's engine in the browser; the app stays native-only. See the Montage explorer decision below.

**Decision:** remove the browser viewer transport, bundle installation/update service and iframe
presentation. Full scenes and volume/target previews open native TetraVox explicitly; the run pages'
existing WebGL2 surface renderer remains. The desktop installs the official pinned 0.4.0 platform
package into its per-user runtime directory after SHA256 verification, then opens project scene
paths with a separate viewer profile. TetraVox runs with host-user permissions, without an
additional TI-Toolbox operating-system sandbox. No new live external control channel is introduced.

**Why:** the maintainer requested native-only viewing and removal of the duplicate integration
surface. This reverses the September 4 embed-convergence/protocol-range/update policy and later
iframe viewport decisions. Scene generation, scientific coordinate distinctions and project-native
selection/scene storage remain useful independently. Dedicated embedding code is retired in both
projects; native rendering, scene loading, CLI and batch interfaces remain TetraVox responsibilities.

**Compatibility:** browser sessions can prepare/download scenes but cannot launch host software;
datasets must be reachable from the viewing host. TI-Toolbox saves prepared scene compositions;
TetraVox saves camera and appearance changes made in its own window. The pinned 0.4.0 release
predates TetraVox's new external-manager updater refusal, so that protection is not claimed for
currently downloaded artifacts. An upstream release containing it is needed before relying on it.

### 2026-09-13 — Bounded Viewer workspace and scene reference checks

Viewer uses a scene builder on the left and native launch controls above a saved-scene library on the right. Each panel owns its scrolling so a growing library cannot stretch the page. Scene deletion removes only the saved document and its thumbnail/metadata; filesystem failures remain visible for retry. The scene-list API adds optional reference-health metadata from bounded JSON reads and project-local file checks, without loading scientific datasets or probing arbitrary external paths. External references are explicitly unchecked rather than reported as available. These checks describe file availability, not scientific validity or native rendering success.

### 2026-09-15 — One resolution order for TetraVox, and updates without a TI-Toolbox release

**Superseded 2026-09-19:** initial setup only; TetraVox owns updates and system/PATH installations precede the TI-local copy. See the native lifecycle decision below.

**Decision.** A single rule picks the viewer: a path the user located in Settings, then the managed
copy TI-Toolbox installed, then a compatible system installation, then a compatible executable on
PATH. Identity and version are still checked at every step and no candidate is executed to identify
it. The managed copy is version-addressed under `runtimes/tetravox-<version>-<platform>-<arch>`, so
Settings can check GitHub for the newest release on demand and install it after verifying the
SHA512 the release's own `latest-<os>.yml` update feed publishes for that exact asset; the pinned
baseline 0.4.0 keeps its SHA256 so a first install works without a feed. A release that publishes no
checksum for this platform's asset installs nothing. Downloads run in the main process, stream to a
temporary directory, are verified, moved into place atomically and report progress to the renderer;
older managed versions are pruned after a successful update. Update checks are never automatic.

**Why.** The maintainer asked for detect-or-download with an explicit override, and for TetraVox
updates that do not wait on a TI-Toolbox release. Amends the 2026-09-13 decision below in one
respect: the managed copy now outranks a system installation, because only the managed copy has a
verified update path TI-Toolbox controls — which also removes the "reuse the sole running managed
copy" special case. A user who prefers their own installation says so once with **Locate TetraVox…**.

**Cost.** TI-Toolbox trusts the release's published update feed for non-baseline versions rather
than a digest reviewed in this repository. Windows managed setup still awaits a verified portable
package. **Revisit if.** TetraVox publishes signed checksums, or ships an installer TI-Toolbox
should defer to.

### 2026-09-13 — Reuse installed native viewers and confirm scene replacement

**Amended 2026-09-15:** the managed copy now precedes a system installation in the resolution order.

Compatible system installations take precedence over creating a managed copy; the sole running managed copy is reused instead when applicable. Discovery checks package identity and version in conventional locations without executing candidates. System launches keep the normal profile and updater ownership; managed launches retain their separate profile. This amends the earlier always-managed native installation decision.

TetraVox exposes second-instance file handoff but no public query for unsaved scene state. TI-Toolbox therefore confirms scene replacement whenever the selected application is running or process inspection is unavailable. It serializes requests, freezes the selected executable for consent and launch, and revalidates project access after confirmation. Blank launches only focus/open the application. A successful process handoff is not proof of completed scene rendering; an external application launch racing the final process check remains outside this coordination.

### 2026-09-13 — Evaluated optimizer candidates and explicit replay

**Decision:** retain valid Flex evaluations as scalar CSV records plus full-precision electrode poses,
joined by candidate ID and accompanied by a configuration/metric manifest. Ex uses its existing CSV.
One Results browser shows sortable estimates and the frontier among displayed comparable candidates.
A selection becomes an editable Simulator draft, with provenance and no automatic execution.
New desktop Flex jobs use intensity or threshold-free contrast; legacy threshold-based configurations
are not silently reinterpreted. The durable record and replay scope is ARCHITECTURE §13; verification
and its limits are in TESTING's optimizer candidate section.

**Why:** a single returned optimizer solution hides useful alternatives and a finite objective does
not establish convergence. Threshold selection can produce an uninformative objective landscape.
Recorded alternatives make the limitations and the montage-to-simulation transition inspectable.

**Cost:** streamed geometry and metrics add disk I/O. Background observations for intensity remain
opt-in until real-head time/RSS checks meet the approved budget. No full-field history, surrogate
optimizer, exhaustive-search claim or cross-domain objective comparison is introduced.

**Revisit if:** observed overhead exceeds the budget, the standard Simulator cannot reproduce a
candidate geometry, or scientific validation finds the contrast unsuitable. Such cases must be
reported rather than hidden by approximate replay or permissive success handling.


### 2026-09-13 — Developer Flex uses the checkout integration

**Decision:** resolve the Flex patch relative to the running TI-Toolbox checkout, under a separate
SimNIBS sibling module name. Do not overwrite the container's installed package. Wheel deployments
without the source resource retain the installed-runtime capability guard.

**Why:** the developer loader mounts Python code but cannot refresh dependencies copied during image
build. The new builder guard exposed that mismatch; the earlier custom benchmark loader bypassed it.
Tests now exercise the production resolver and ordinary Flex CLI path. **Cost:** one source-module
load per worker. **Revisit if:** integration packaging moves wholly inside the Python distribution.

## 2026-09-13 — Restore the requested Flex objective definitions

The maintainer corrected the candidate-review objective presentation: Mean TImax, Max TImax
(ROI 99.9th percentile), and Focality. This supersedes the preview labels Target intensity,
Target peak, and Target/background contrast. Focality now uses mean ROI / mean non-ROI, with
the existing ROI exponent `1 + intensity_weight`; weight zero has no absolute-intensity
preference. The earlier p95 denominator is not the requested focality definition. Historical
records and study measurements retain their original definitions; new manifests identify the
mean-denominator score. See §13 of ARCHITECTURE.md and TESTING's Flex objective regression case.

## 2026-09-13 — Link candidate history, trade-off plot and montage

The maintainer requested an intensity–focality scatter plot beside the table with shared selection.
Reuse the existing native WebGL montage renderer rather than add a 2D projection. Plot loading is
independent of the table page; selection navigates to the appropriate row. Missing non-ROI
measurements are not synthesized. Frontier claims remain limited to compatible recorded points.
See ARCHITECTURE §13 and TESTING's optimizer candidate and replay checks.


Cap placement follows the same selected-candidate identity: map that record rather than the run winner, keep the original poses for restoration, and clear poses when cap labels determine placement. Existing one-to-one Euclidean assignment is reused. The preview shows original-to-cap displacement in millimetres; this is not a scalp-geodesic calculation.


## 2026-09-14 — Explicit simulation outputs and optimizer choices

At the maintainer’s request, MNI conversion follows its opt-in flag end to end, with the control
beside fsaverage. Ex preview counts follow the engine enumeration and current splits rather than
assuming symmetry reduction. Flex restores threshold-based choices beside threshold-free focality;
Multi-threshold names the existing `pareto` strategy without claiming a Pareto-front algorithm.
This supersedes the desktop restriction to three goals in the September 13 presentation decision.
Scientific objective definitions remain unchanged. See ARCHITECTURE §8.


## 2026-09-14 — Inspect volume targets in the shared surface viewer

The maintainer requested local volumetric atlas surfaces and access to buried regions. Reuse the
run-page renderer with per-label visibility and picking. Peeling and isolation preserve anatomical
coordinates; exploded displacement was rejected because it adds picking and coordinate ambiguity.
Atlas metadata determines default subcortical visibility; explicit selections remain available.
This replaces the native-only volumetric preview decision in ARCHITECTURE §7.2; native viewer
export remains available independently. Cached meshes are display approximations, not analysis inputs.


## 2026-09-14 — Bundle atlas guides instead of building subject previews

Supersedes the earlier local-volume-surface and peel decision above at the maintainer’s request.
Atlas browsing now reads precomputed Ernie surfaces through the existing guide endpoints, with
synchronized target selection and translucent skin. No peel/isolate controls or request-time atlas
meshing remain. Individualized inspection belongs in native TetraVox; actual Simulator XYZ
placement still requires subject geometry. See ARCHITECTURE §7.2.

## 2026-09-15 — One launch model for users and developers

**Decision:** There is a single launcher implementation. `loader.py` (backed by `tit.cli`) and the
Python-free `loader.sh` each own one code path, and a `--dev [DIR]` flag — equivalently
`TIT_DEV_REPO_DIR`, or `TIT_DEV=1` — switches only the *source* of the server and renderer:
the checkout mounted at `/ti-toolbox`, `TIT_SERVER_RELOAD`, and `TIT_STATIC_DIR` pointing at the
checkout's built renderer. Everything else is identical in both modes: the flag set
(`--desktop`/`--browser`/`--no-open`), browser-by-default UI opening, port selection, the project
hash and container name, attach/recreate prompts and stop semantics. `--print-config` prints the
resolved settings without touching Docker and produces byte-identical output from every front
door. `dev/loader/loader_dev.{sh,py}` are now thin shims that only select a checkout, and
`dev/loader/docker-compose.dev.yml` is deleted — its three overrides are already parameters of the
root `docker-compose.yml` and are now set in one place.

**Why:** the user and developer paths had drifted (Electron-by-default for the Bash dev loader,
browser for the user one; `--build`/`--web`/`--no-mount-repo` living only in a second Python
launcher; a dev compose file that the shims did not even reference, since they looked for
`dev/loader/docker-compose.yml`). Divergent launch behaviour meant developers were not exercising
what users run. **Cost:** `--dev` no longer opens Electron by default; add `--desktop` for the
Apple GPU consent flow. **Revisit if:** a developer-only setting appears that cannot be expressed
as a source override. Supersedes the launcher parts of "Explicit loader and development modes"
(2026-09-09); `loader.py` and `loader.sh` remain the user CLI entry points at the repository root.

## 2026-09-15 — One experience: the loaders bootstrap the desktop app

**Decision:** The desktop (Electron) application is the only user experience. `loader.sh` and
`loader.py` (implementation `tit/cli.py`) are bootstrappers for it: in user mode they resolve
`TIT_ELECTRON_EXECUTABLE`, then a managed install at `<data>/app/<version>/` (`~/Library/Application
Support/TI-Toolbox` on macOS, `${XDG_DATA_HOME:-~/.local/share}/ti-toolbox` on Linux,
`%LOCALAPPDATA%\TI-Toolbox` on Windows), then download the asset for the platform from GitHub
release `v<version>` of `idossha/TI-Toolbox` — the names electron-builder produces
(`TI-Toolbox-<ver>-arm64-mac.zip`, `TI-Toolbox-<ver>-mac.zip`, `TI-Toolbox-<ver>.AppImage`) —
verify its SHA256 against the release's new `SHA256SUMS` asset, install it atomically and prune
older versions. Any failure prints one reason and falls back to the browser; `--desktop` makes it
an error instead, `--browser` and `--no-open` skip the download, and `--print-config` reports the
decision as `desktop_executable` (a path, `download`, or empty) with no network. `--dev` is
unchanged: the checkout is mounted and Electron comes from `desktop/node_modules` via
`dev/launch-electron.sh`. Both loaders keep the resolution in one function named
`resolve_desktop_executable`; `tests/test_desktop_bootstrap.py` asserts the two agree offline.

**Why:** a separately maintained browser edition is a second product with its own defects, and the
features users actually need — native TetraVox viewing, Apple-GPU FastSurfer consent,
reveal-in-file-manager — require the Electron main process and cannot exist in a tab. Making the
loader fetch the app removes the "install the app *or* run the loader" fork: both now end in the
same binary. **Cost:** first run downloads ~120 MB, and the download can only work once a `v<ver>`
release with those assets is published; until then every user-mode run falls back to the browser.
**Revisit if:** a signed release cannot be produced for a supported platform, or a genuinely
browser-only deployment (a shared remote server) becomes a supported product.


## 2026-09-17 — The plan's numbers are the run's numbers (ADR row 32)

**Decision.** Three rules, one each for the three kinds of number the plan panel shows.

1. **CPUs come from the container, not the host.** `tit/cpu.py` is the only answer to "how many
   CPUs may this process use": cgroup v2 `cpu.max`, then cgroup v1 `cpu.cfs_quota_us` /
   `cpu.cfs_period_us`, then the effective cpuset, then `os.sched_getaffinity`, then
   `os.cpu_count()`, smallest wins, never below 1. `tit.jobs.eta`, `tit.jobs.scheduler`,
   `tit.surfer_settings`, `tit.pre.qsi.utils` and `tit.opt.ex.parallel` all call it. Memory is
   unchanged: it already came from the cgroup limit clamped by what is available.
2. **A solver receives what the plan promised.** The runner exports the admitted budget as
   `TIT_JOB_CPUS` beside the `OMP_NUM_THREADS`/`MKL_NUM_THREADS`/`NUMBA_NUM_THREADS` it already
   set, and every "use all the cores" default now reads it: `tit.opt.ex.parallel.resolve_n_jobs`
   (`n_jobs=-1`, the UI default, forked `os.cpu_count() - 1` workers behind a plan that said
   "2 CPU") and `tit.opt.flex` (SimNIBS got `cpus=None` behind the same "2 CPU"). The ex/mEx
   plan cost therefore reports the worker count the run will actually fork, and
   `POST /api/plan/pre` clamps `parallel_subjects` to what the scheduler's budget could admit,
   with a warning, so a plan never multiplies a per-stage cost into cores that do not exist.
3. **One documented estimate model per kind, or no number.** The models stay where they were
   written down (`tit/jobs/eta.py`'s module docstring) — `minutes = (fixed + per_unit × units) ×
   mesh_scale × system.factor / parallel`, with `units` the electrodes in the cap (leadfield),
   electrode pairs (sim), evaluated combinations (ex/mEx), multistart runs × DE budget (flex) or
   the stage list (pre) — and `tests/test_plan_accuracy.py` now checks each one against the
   measured run it was calibrated on, including the two-carrier SESSION of 366.46 s in
   [BENCHMARKS](BENCHMARKS.md#2026-09-13--flex-non-roi-observation-ernie-volume-smoke). Kinds with
   no measured baseline (analyzer, stats, FreeSurfer preprocessing) return `None` and the panel's
   new **Est.** tile shows a dash; where there is a number it is prefixed `≈` and its tooltip names
   the machine it was computed for and the benchmark page it came from.

**Why.** Every one of these numbers was read by a user deciding whether to press Run, and each was
wrong in a different direction: `os.cpu_count()` inside a container reports the Docker VM's cores
regardless of `--cpus`, the exhaustive searches oversubscribed the container by five times what
the plan showed, and a `parallel_subjects` request inflated the previewed cost by a factor the
scheduler would never admit.

**Cost.** An ex/mEx job now declares (truthfully) most of the container's CPUs, so two of them
queue rather than thrash. `tit/cpu.py` is one more module every layer imports.

**Revisit if** the constants drift from the machine they were measured on — the calibration tests
fail rather than the estimates quietly lying — or if per-job CPU limits (cgroups per job, not per
container) ever become real, at which point `TIT_JOB_CPUS` becomes an enforcement point.
## 2026-09-17 — One hidden directory for everything the toolbox can rebuild

**Decision:** Every regenerable file TI-Toolbox writes into a project now lives under one
dot-directory at the project root, `.ti-toolbox/`, created lazily by `tit.paths` and nowhere else:

```
<project>/.ti-toolbox/
    README                     says the tree is regenerable and safe to delete
    cache/scene/sub-<id>/      surface payloads the viewer panes stream (.tvsc/.gii + sidecars)
    cache/masks/sub-<id>/      MNI ROI masks warped into subject space for flex-search
    cache/stats/               per-volume intensity statistics for viewer windowing
    cache/storage/storage.json the project disk-usage scan behind the Overview page
```

`PathManager` is the single source: `dot_dir()`, `cache(*parts)`, `ensure_cache(*parts)`,
`viewer_stats_cache()`, `storage_cache()`, plus the project-dir-taking `scene_cache_dir_for` for
callers that hold a path rather than a manager. `tit.scene.cache`, `tit.viewspec`, `tit.storage`
and `tit.opt.flex.utils` all resolve their directory through it; none of them joins a cache path by
hand any more. `ensure_cache` is the only creator — it migrates legacy locations, writes the
README, and appends `.ti-toolbox/` to the project's `.bidsignore` so bids-validator ignores the
whole tree (the old per-cache `derivatives/ti-toolbox/scene_cache/` line in existing projects is
harmless and left alone).

What each thing the toolbox writes is, and where it stays:

| Written | Class | Location |
|---|---|---|
| `sub-*/`, `sourcedata/`, `derivatives/{SimNIBS,fastsurfer,freesurfer,qsiprep,qsirecon}` | user output | unchanged |
| `derivatives/ti-toolbox/{reports,stats,tissue_analysis,nilearn_visuals,nifti_average,visual_exports,logs,notes.txt}` | user output | unchanged |
| `code/ti-toolbox/config/` (settings, montages, `project_status.json`, `.initialized`) | project state a user may want to read and copy | unchanged |
| `code/ti-toolbox/jobs/` (spec/status/events/stdout per job) | project state — the run history | unchanged; already `.bidsignore`d, and under `code/`, not a scientific-output tree, so nothing moves and no job history is touched |
| `code/ti-toolbox/notebooks/`, `code/ti-toolbox/viewer/{scenes,presets,compositions,*.tetravox.json}` | user output — a person opens these | unchanged |
| `derivatives/ti-toolbox/scene_cache/` | cache | → `.ti-toolbox/cache/scene/` |
| `m2m_<id>/masks/.prepared/` | cache | → `.ti-toolbox/cache/masks/sub-<id>/` |
| `code/ti-toolbox/viewer/cache/` | cache | → `.ti-toolbox/cache/stats/` |
| `code/ti-toolbox/cache/storage.json` | cache | → `.ti-toolbox/cache/storage/storage.json` |
| `<ex-search run>/masks/` prepared masks, `<atlas>_labels.txt` sidecars beside their volume | cache, but provenance of the run/volume it sits in | left in place; they are part of what a user copies with the result |

**Migration:** on first `ensure_cache` for a project, each legacy location is *moved* — a plain
`os.rename`, so a 60 GB scene cache migrates instantly and nothing is rebuilt — and only when the
destination does not exist. A rename that fails (cross-device, read-only, a race) is ignored: the
legacy directory stays where it is and the new cache is rebuilt, which costs time, never
correctness. Nothing is deleted. Existing projects need no user action.

**Why:** a user opening their project saw six directories of toolbox bookkeeping mixed in with
their data, and one of them (`derivatives/ti-toolbox/scene_cache/`, 61 MB on Dataset 000 and
unbounded on a large one) sat inside the derivatives tree that is supposed to hold scientific
output. A single hidden, self-describing, deletable directory makes "what may I delete" answerable
without documentation, and the disk-usage page now attributes it to its own **Rebuildable cache**
kind. **Cost:** one more path family in `PathManager`, and a hidden directory is easy for a user to
miss when archiving — which is the point, but it does mean a `cp` that skips dotfiles drops the
caches (harmless) along with `.bidsignore` (not). **Revisit if:** a cache must outlive the project
directory (then it belongs in the user config dir), or a second tool needs to read these payloads.
## 2026-09-17 — `--dev` changes the source of the code, never the UI

**Decision:** `--dev [DIR]` (and `TIT_DEV_REPO_DIR` / `TIT_DEV=1`) no longer implies the browser.
`loader.sh` and `tit/cli.py::wants_desktop` resolve `ui=desktop` unless `--browser` or `--no-open`
is explicit, in dev mode exactly as in user mode. A checkout still takes Electron from
`desktop/node_modules` via `dev/launch-electron.sh`; when that is absent the helper now falls back
to the *installed desktop app* with `TIT_DEV_REPO_DIR` and `TIT_STATIC_DIR` set, printing the
`npm --prefix desktop ci && npm --prefix desktop run build` line it would have preferred, rather
than dropping to a browser tab. `--print-config` stays byte-identical between the two loaders in
dev mode, including the `--dev` with no `--project` case (the app opens its own project page).

**Why:** `loader.sh`'s `|| [ -n "$repo" ]` and `wants_desktop`'s `or root is not None` meant every
developer ran a *different product* from every user: no native TetraVox open
(`window.tit.openNativeTetravox`), no container GPU probe (`stack.ts::probeContainerGpu`), no Apple
GPU consent, no native file dialogs. Defects in exactly that surface could not be found by the
people writing it, which contradicts the 2026-09-15 "one experience" decision that this amends.
**Cost:** `bash loader.sh --dev` now needs either a built `desktop/out/main` + `node_modules` or an
installed TI-Toolbox app; a developer who wants the old behaviour types `--browser`. The built
renderer (`desktop/out/renderer`) is still required because the container serves it as
`TIT_STATIC_DIR`. **Revisit if:** Vite HMR inside Electron (`ELECTRON_RENDERER_URL`) becomes the
default dev renderer, at which point the built-renderer precondition can be dropped.

## 2026-09-17 — Detached islands in `labeling.nii.gz` are upstream, and are removed at the ROI

**Diagnosis first.** A user reported Left-Putamen rendering with a detached blob and grey debris
far from the putamen. Measured in the container on the packaged Ernie head model
(`scipy.ndimage.label`, 26-connectivity, per label of `m2m_ernie/segmentation/labeling.nii.gz`):

| region | components | voxels | minor | minor % | farthest minor centroid |
|---|---|---|---|---|---|
| Left-Putamen | 10 | 6109 | 77 | 1.26 % | 38.2 mm |
| Right-Thalamus-Proper | 13 | 7346 | 70 | 0.95 % | 44.3 mm |
| Right-Putamen | 3 | 5727 | 3 | 0.05 % | 13.2 mm |
| Left-Hippocampus | 2 | 4298 | 2 | 0.05 % | 19.4 mm |

Left-Putamen is one 6032-voxel body, one 67-voxel blob 36.9 mm away, and seven specks of one or
two voxels 22–38 mm away — exactly the screenshot. **Verdict: upstream charm labeling, not our
pipeline.** `tit/scene/volume_surfaces.py` was doing its job: it crops to the label's bounding box
and runs marching cubes over every voxel of the label, islands included. The left/right asymmetry
(10 components against 3 for the same structure in the same subject) is what rules out a
systematic bug of ours; a crop or affine defect would not be lateralised.

**Decision:** the cleanup lives in `tit/atlas/islands.py` and is applied to the ROI *mask*, not to
the picture. A connected component is kept when it has at least `max(5 % of the largest component,
50 voxels)` voxels; the ratio distinguishes a genuinely bipartite structure from debris, and the
50-voxel floor keeps a small region (Ernie's Optic-Chiasm is 90 voxels) from collapsing to one
component. Removed voxel counts are logged. `TIT_ROI_KEEP_ISLANDS=1` disables it everywhere.
It is applied in flex (`_subcortical_mask_lists`), ex/mEx (`atlas_roi_entries`), the analyzer's
voxel ROI and `volume_surfaces.surfaces`, so the pane draws the voxels that will be optimised and
measured. A label that is already one body is untouched and no file is written, so the common case
is byte-identical to before.

**Why not leave it:** the islands were never only cosmetic. 77 voxels sitting 37 mm outside the
putamen are averaged into the ROI field and into a focality denominator exactly like the other
6032. **Cost:** a subcortical ROI with islands now differs, by ~1 % of its voxels, from what the
same config produced before; flex and ex write a small derived `.nii` under
`<masks>/.prepared/` for those labels. **Known gap:** the *packaged* reference guide
(`tit/scene/guide/`) was frozen from Ernie before this change, so the bundled subcortical preview
still shows the islands until `python -m tit.scene.guide_build --project <ernie project>` is re-run
and its assets committed. **Revisit if:** a subject's segmentation is legitimately multi-component
at these ratios, or SimNIBS fixes the labeling upstream.

## 2026-09-17 — One space, two controls; the pane draws the subject, or MNI152

**Supersedes the 2026-09-06 native-panes rule "what it draws is the fixed guide, never the selected
subject" (R4).** That rule bought three things — a pane that paints on a project with no head
model, no cache-cold 184 MB extraction on every subject tick, and no subject-RAS coordinate picked
off someone else's anatomy — and cost the one thing the pane exists for: showing *what will
actually be optimised*. charm's islands, an atlas a subject does not have, and an MNI atlas warped
into this particular head are all invisible on a stand-in. The user's decision (2026-09-17) is that
the pane draws the head the row names.

**1. One value, two controls.** Every `RoiValue` mode carries one `space: "subject" | "mni"`;
`SubcorticalRoiValue.atlasSpace` is renamed to it and `CorticalRoiValue` gains it. The Subject | MNI
segmented control appears **twice** — above the scene pane (`TargetPreview`) and inside the ROI
picker's panel — and both are the same `<RoiSpaceControl>` reading and writing that one field, on
the Optimizer and on the Analyzer. *Failure it prevents:* two fields let a user set MNI above the
pane, leave the picker saying Subject, and get a job that ran on whichever one the config builder
happened to read. Switching space clears an atlas and its regions (they are space-specific) and
says so in one sentence; coordinates, radii, mask paths and saved-ROI names are kept, because
reinterpreting them in the new space is exactly what asking for MNI means.

**2. Subject space draws the row's subject.** `<ScenePane subject=…>` already existed for the
Simulator's free-hand placement; the targeting panes now pass it. Three states, each a sentence,
never an error box: *building* (the scene routes' own 202, polled), *no head model yet* (the
packaged guide is drawn and the server's 404 detail is quoted verbatim), *error* (verbatim). The
islands cleanup applies to the drawn subcortical surfaces, so the putamen debris is gone in subject
mode by construction rather than by a second fix.

**3. MNI space draws MNI152.** A second packaged guide, `tit/scene/guide-mni/`, built by the same
`tit.scene.guide_build` from the `mni152` example head, carrying the MNI152 skin and grey matter
and the shipped MNI atlases as pickable label surfaces. `tit.scene.guide` and `/api/guide/*` gain
one `guide` id (`default` | `mni`), checked against a dict the server wrote itself; there is still
no `subject` parameter anywhere in those routes. The manifest answers `guide_id` and `guides[]`, so
the pane offers only the anatomy this installation actually has.

**4. MNI at job start.** Every runner that accepts an MNI ROI (flex, ex/mEx, recip, analyzer)
transforms it into the subject with `mni2subject` *first*, then writes `roi_confirmation.png` (three
orthogonal slices of the subject-space mask on the subject T1 at its centroid) and
`roi_confirmation.json` (centroid in subject RAS, voxel count, GM overlap fraction) into the job's
own output directory, and prints one line. *Failure it prevents:* a silently misplaced ROI is the
one error in this pipeline that no later number can reveal — every metric downstream is
self-consistently wrong.

**Cost:** the targeting panes now issue per-subject scene requests, so ticking a new subject can
cost a cold build (the 202 state is what makes that legible); the installation carries a second
packaged guide. **Revisit if:** the per-subject build cost on a large cohort makes the pane feel
slow enough that a "draw the guide instead" preference is worth having.
## 2026-09-17 — ROI plates: framing rules, two renderers, host-side TetraVox pass *(superseded the same day — see “One scene per target”)*

**Decision:** `tit/figures/roi_plate.py` replaces the MNI-only matplotlib confirmation
(`tit/roi_confirmation.py`, which is now its caller). Three parts:

**1. The ROI is centred in the view and fills it, by a rule that is written down.**
`plan_framing` reads the subject-space mask and returns the cursor and the zoom, recording in the
sidecar which of five rules it used. *single*: one region — cursor at its centroid, **snapped to
the nearest in-mask voxel**, because a C-shaped hippocampus's centroid is in the ventricle beside
it; zoom so the bounding box fills 60 % of the panel with a 4 mm margin, one zoom shared by all
three panels so the scale bar means the same thing in each. *union*: several regions spanning
**≤ 60 mm** (bilateral thalami, an ROI union) — one row, cursor at the union's centroid snapped
into the **largest** region, zoom to the union. *per-region*: several regions spanning more than
60 mm, where one zoom would shrink each to nothing — one A/B/C row per region, largest first, each
with its own cursor and zoom and labelled with its name and voxel count, four rows at most and the
rest counted in `omitted_regions`. *sphere*: the centre and radius the user typed, not the
rasterisation's centroid and bounding box. *empty*: no plate, a JSON naming the reason and one
terminal line. 60 mm is a little over both thalami plus the third ventricle: wider than that is two
targets, not one. Connected components below `max(10 voxels, 2 % of the largest)` are *islands*,
not regions — a real segmentation label carries dozens of single-voxel specks and each would
otherwise be a row — and they are drawn in the largest region's colour and counted.

**2. Two renderers, one framing.** matplotlib in the container (so a headless run still gets a
plate) and TetraVox on the host (so the plate and the viewer the user inspects with cannot
disagree). The job document is written by the **Python** side, once, whoever runs it; Electron only
rewrites its absolute container paths to host paths. The mask TetraVox loads is the plate's own
region map written beside it, not the source file: for a binary mask the plan's region values are
*component* indices, and pointing TetraVox at the original made it colour and reveal labels that
were not in it — the first single-region plate came out with no ROI on it at all.

**3. The pass runs from Electron main.** The container cannot run TetraVox (a host GPU
application), so the job writes the matplotlib plate plus a `*.plate-request.json` and the job
document, and `desktop/src/main/roiPlates.ts`, on the `/ws/jobs` completion event, runs
`Tetravox --job … --quiet` offscreen per request and lets it overwrite the PNG in place. No
TetraVox, an unmapped path, a non-zero exit or a timeout: the matplotlib plate stands and one line
goes to the log.

**`TETRAVOX_VERSION` stays 0.4.0.** Every action these documents use (`figure`, `mmPerPx`,
`labelColors`, `visibleLabels`, `threshold.mode`, `save-scene`) was verified by running the real
plates against the installed **0.5.2**, and the resolution order accepts any 0.4+ install, so the
pass works on both. Bumping the managed-download baseline needs the three per-platform release
SHA256s, which is a release-engineering change with none of this feature's risk; it is left to
whoever next touches the download.

**Cost:** two extra NIfTIs beside each plate (the region map, and the field masked to the ROI) and
one extra GPU process per job on the host. **Revisit if:** a batch of many targets makes the
per-job TetraVox pass (capped at 8 plates) contend with the user's own window, or if TetraVox
gains a `figure` whose panels may each carry their own cursor — a per-region plate is matplotlib
only today for exactly that reason.

## 2026-09-17 — One scene per target: `roi.tetravox.json` and nothing else

**Supersedes “ROI plates: framing rules, two renderers, host-side TetraVox pass”** (above, same
day). That design left, per target, `roi_mask.nii` (125 MB), `roi_plate_roi.nii` (125 MB),
`roi_plate.png`, `roi_plate.json`, `roi_plate.plate-request.json` and `roi_plate.tetravox-job.json`
beside an analysis's own four files. Maintainer, on seeing one such directory: *“We are saving too
much information … only create a simple `.json` scene compatible with Tetravox and TI-Toolbox's
architecture, quick and lightweight, that points to the existing outputs inherent to the operations
themselves.”*

**Decision:** every optimizer and analyzer target leaves **one file**, `roi.tetravox.json` — a
Tetravox `ViewSpec` v2, the same format *File ▸ Save Scene* writes and *Open in Tetravox* reads —
and the analyzer's field target leaves a second, `roi_field.tetravox.json`. Four consequences:

**1. The scene references files that already exist.** The subject's `m2m/T1.nii.gz`; for a
subcortical or mask target the **atlas or mask the user named**, with `visibleLabels` and
`labelColors` selecting and colouring the target's labels; for a cortical target the hemisphere's
`surfaces/<hemi>.central.gii` with the `.annot` attached through `sidecars.fields` and
`annotation.visibleLabels` selecting the region; for the field scene the analysis's **own**
`TI_max` volume with the threshold the ROI's p99.9 sets. Nothing is rasterised, resampled or copied
to make any of it. `_annot_mask` is gone: a cortical cursor comes from the labelled vertices of the
central surface, in memory, and no file is written to get it.

**2. `visibleLabels` on a `.annot` names the packed FreeSurfer id, not the dense index.**
`read_annot` returns an index into the colortable and that is what selects the vertices;
`crates/tvx-mesh-io/src/freesurfer.rs` builds `LabelEntry.id` as `r | g << 8 | b << 16` and
`layers/mesh.ts::buildLabelPalette` matches on **that**. Sending the dense index matches no entry,
every label's alpha goes to zero, and the parcellation renders as nothing at all — which is exactly
what the first cortical scene did.

**3. One legitimate intermediate, and only for MNI.** An MNI target is not the ROI that runs and
exists in no file the user has, so the transformed mask is written once — compressed `uint8` on the
**atlas's** voxel grid, not the subject's 0.5 mm conform grid. CIT168 label 1 into sub-101:
**15.9 KB**, against the 125 MB the same mask cost on the T1 grid.

**4. Paths are relative to the scene.** That is the one addressing correct both in the container
that writes the scene and on the host that opens it, so nothing re-roots anything: `roiPlates.ts`
no longer rewrites a document, and *Open in Tetravox* on the artifact row opens the file directly
(`viewableKind` returns `"scene"` for `*.tetravox.json`; `useOpenInViewer` skips `openView` for one).

**What was deleted.** The matplotlib renderer, `roi_plate.json`, `*.plate-request.json`,
`*.tetravox-job.json`, `roi_plate_roi.nii`, `roi_mask.nii` on the T1 grid and `*_field-in-roi.nii`.
The numbers the sidecar carried — centroid, voxel count, GM overlap, framing rule, per-region counts
— are in the scene's own `meta` block (Tetravox's `parseScene` checks `version`, `datasets` and
`layers` and carries every other key through) and in the one terminal line, which stays.
`plan_framing` stays: it is small, pure and the reason the ROI is centred and fills the view.

**The picture is optional and host-side.** `desktop/src/main/roiPlates.ts` builds a three-line
`--job` document *from the scene, at that moment, never persisted*, runs Tetravox offscreen and
writes `roi.png` / `roi_field.png` beside the scene. No Tetravox, a non-zero exit or a timeout: one
log line, and the scene is still there. The PNG is not in the job's artifact list — the server has
no endpoint to add one after a job ends — but it is in the job's own folder, which *Open folder*
reaches.

**Verified in the container** (`idossha/ti-toolbox:v3.0.0`, Dataset 000, sub-101) for a subcortical
label, a bilateral cortical `.annot`, an MNI CIT168 label, a sphere and a mask analysis with its
field; each directory held the operation's own outputs plus the scene(s), and all five scenes were
then rendered by the installed Tetravox 0.5.2 with `--job`.

**What Tetravox cannot draw yet.** A **sphere** target: `ViewSpec` has no marker or sphere layer
(`sphere` exists only inside a mesh `IsolateSpec`), so a spherical ROI's scene is the T1 with the
crosshair on the centre and the zoom set by the radius, and the smallest addition that would fix it
is a points/sphere layer kind with a centre, a radius and a colour. A cortical target's regions all
take the `.annot`'s **own** colours rather than one palette colour per region, because
`SurfaceLayer.annotation` has no `labelColors`; the smallest addition is that field, mirroring
`VolumeLayer.labelColors`.

**Cost:** a mask analysis writes two small JSON files instead of one picture, so a person who wants
to *see* the ROI without a viewer needs Tetravox installed. **Revisit if:** that turns out to matter
for a headless or CI reader — the answer would be a Tetravox CLI render in the container, not a
second renderer in Python.

## 2026-09-17 — One loader, `--dev` is a bind mount, `loader_dev` is gone

**Decision:** `loader.sh` and `loader.py` are the only entry points. `dev/loader/loader_dev.sh`
and `dev/loader/loader_dev.py` are deleted, and every reference now reads `bash loader.sh --dev`
or `python3 loader.py --dev`. `--dev [DIR]` — default: the checkout the loader file lives in —
bind-mounts that checkout at `/ti-toolbox` exactly as the v2 dev loader did, so `tit/` edits are
live under the server's reloader and the renderer served is the checkout's `desktop/out/renderer`.
When that bundle is missing or older than `desktop/src`, the loader builds it (`npm --prefix
desktop run build`, preceded by `npm ci` when `node_modules` is absent) after printing one line,
instead of telling the developer to; `TIT_DEV_NO_BUILD=1` opts out. No `--dev` is a regular user
run. With no arguments at all, both loaders open the desktop app's own project page and never say
"pass --project"; `--browser` keeps the terminal welcome prompt. On WSL2 a Windows `--project`
path is translated to `/mnt/<drive>/...` in both loaders (`translate_project_path`); macOS and
Linux are unchanged.

**Why:** three scripts implemented one idea. The shims only exported `TIT_DEV_REPO_DIR`, which
`--dev` already means, and every doc had to explain which of the three to type; the loaders had
also drifted apart on `--print-config` with no project (bash demanded one, Python printed an empty
line). The build instruction was the other half: a developer who forgot `npm run build` got an
error telling them to run a command the loader could run itself. **Cost:** a `--dev` start can now
take a minute on its first run while npm builds, and `TIT_DEV_NO_BUILD=1` is a new thing to know
when running `npm run dev` beside it. **Revisit if:** the renderer moves to Vite HMR inside
Electron by default, which would remove the built-bundle precondition altogether.

## 2026-09-17 — An atlas manifest with a kind, one documented MNI transform, and the licence table

**Context.** Two user reports, and one thing behind both: nothing in the repository said what a
shipped MNI atlas *is*. The MNI list was `MNI_ATLAS_FILES`, four filenames in
`tit/atlas/constants.py`, so the ROI picker could not tell a surface parcellation from a label
volume and offered every packaged MNI atlas to whichever mode asked; and flex-search, having no
reason to treat an MNI label specially, passed SimNIBS the whole multi-label atlas with
`mask_space="mni"` and let it warp internally. Every MNI run also printed
`RuntimeWarning: invalid value encountered in dot` from `simnibs/utils/transformations.py:147`,
which was read as a failed registration.

**Decisions.**

1. **`resources/atlas/manifest.json` is the one description of every shipped MNI atlas** — file,
   `kind` (`volume` | `surface`), template space, labels/LUT file, licence, required attribution,
   `redistribution`, citation. `tit/atlas/manifest.py` is the only reader; `MNI_ATLAS_FILES` and
   `DEFAULT_MNI_ATLAS` survive as lazy re-exports resolved from it (lazy because reading a file at
   import time trips `dev/route_import_guard.py`). `GET /api/catalog/atlases` serves the MNI list
   from the manifest with `kind` on every row and filters by the asking mode; subject-space atlases
   carry the same `kind`, still detected from the extension. `kind` describes the **file**, not the
   anatomy: Glasser HCP-MMP1.0 is a cortical parcellation distributed as a label volume, so it is
   `volume` and is targeted through the subcortical/volumetric flow. All four shipped MNI atlases
   are volumes; a surface one would route to the cortical flow without further change.

2. **An MNI atlas label is warped into the subject by TI-Toolbox, once, before anything else.**
   `tit/opt/flex/utils.py::_mni_labels_to_subject` binarises the label, calls
   `tit.opt.masks.prepare_mask` (SimNIBS `mni_mask_to_sub`, nearest-neighbour), cleans islands in
   *subject* space, and hands on a subject-space binary NIfTI with mask value 1 — byte-for-byte the
   shape a subject-space target already produced. The transform is now the only difference between
   an MNI target and a subject one. Before this the island cleanup ran on the atlas in MNI voxels
   and the ROI confirmation plate, which documents itself as making "the same `prepare_mask` call
   the runner makes", transformed a different thing from the search.

3. **The `dot` RuntimeWarning is noise and is suppressed at our one call site.** SimNIBS samples
   the deformation field with `cval=np.inf` (`transformations.volumetric_nonlinear`, SimNIBS 4.6,
   line 142), so every target voxel outside the warp's field of view — the corners of any subject's
   T1 grid — arrives as infinity, is multiplied by a zero off-diagonal term on line 147 and becomes
   NaN, then samples as background, which is correct. `prepare_mask` filters exactly that message
   and checks the *result* (a mask that does not overlap the subject is still an error).

4. **The template mismatch is accepted and measured, not corrected.** SimNIBS's warps target
   `file_finder.Templates().mni_volume` = FSL's `MNI152_T1_1mm.nii.gz` = **MNI152NLin6Asym**;
   `charm` writes `m2m_<id>/toMNI/{MNI2Conform_nonl,Conform2MNI_nonl}.nii.gz` against it, and
   `mni_mask_to_sub` uses `conf2mni_nonl`. CIT168 and Glasser are MNI152NLin2009cAsym and MASSP is
   2009b, about 1.3 mm from NLin6Asym globally. We do **not** ship a TemplateFlow
   2009c→NLin6 resampling step. Measured on `ernie`, warped-label centroid against `charm`'s own
   `labeling.nii.gz` centroid for the same structure: CIT168 putamen **1.05 mm**, CIT168 caudate
   **2.20 mm**, MASSP thalamus left **2.00 mm**, right **1.19 mm**. That is the same order as the
   disagreement between two segmentations of one structure, so a second interpolation would cost
   more than it buys. The ROI plate every job writes is the per-run check that replaces it.
   (MASSP *Striatum*-left against charm's Left-Putamen is 6.75 mm and is not a transform error —
   striatum is putamen **plus** caudate.)

5. **Morel stays shipped and stays flagged.** It is CC BY-NC-SA 4.0, which a GPL-3 project cannot
   redistribute; the manifest carries `"redistribution": "no (CC BY-NC-SA)"`, and the README and
   the wiki say it must move to an optional user-fetched download before the next release. It is
   **not** removed here — removing a shipped atlas changes what existing configurations resolve,
   and that is the maintainer's call. *(Reversed the same day: see the next entry.)*

## 2026-09-17 — Morel is removed; Harvard-Oxford, Cerebellum and Schaefer are added; a NOTICE file

**Context.** The previous entry left the Morel thalamus atlas shipped under a CC BY-NC-SA licence
and named it the maintainer's call. The maintainer made it: remove it now rather than carry a
non-redistributable file into the v3.0.0 image, and fill the gap with atlases whose licences a
GPL-3 project can pass on. The survey in `resources/atlas/README.md` already named the candidates.

**Decisions.**

1. **The Morel atlas is deleted, not moved.** `resources/atlas/MorelMNI152_labeling_1mm.nii.gz`,
   its LUT, and its `parts`/`atlases` entries and files in `tit/scene/guide-mni/` are gone; the guide was
   then rebuilt (`guide_build.py --atlases mni` against the `mni152/headmodel` example part in
   the container) — skin, gm, CIT168, MASSP and every net came out byte-identical, and the
   Harvard-Oxford (cortical and subcortical) and Cerebellum surfaces were added, so the MNI
   pane can draw them; Schaefer's 400 parcels exceed the 256-region surface budget and it is
   picker-only. The manifest gains a `not_shipped` list
   with the sentence a user must read, and `tit.atlas.manifest.not_shipped_message` /
   `check_shipped` are called at every boundary that resolves an MNI atlas name —
   `tit.opt.masks.validate_mask` (so `prepare_mask`, hence flex/ex/mEx and the analyzer's mask
   path), `validate_mask_paths`, `tit.opt.roi_spec.resolve_volume_atlas_path`, and the
   target-preview route — so a configuration that still names it fails with *"The Morel atlas is
   no longer shipped (CC BY-NC-SA); see docs/wiki/atlases.md"* and never with "file not found".
   The name survives only in the not-shipped notes (`resources/atlas/README.md`,
   `manifest.json § not_shipped`, `tit/scene/guide-mni/PROVENANCE.md`);
   `tests/test_atlas_manifest.py::TestNotShipped` greps `tit/` and `resources/` for it. The path
   to reinstating it as an optional download is written in the README's *Not shipped* section.

2. **Four label volumes are added, all on the template's own grid.** Harvard-Oxford cortical
   (48) and subcortical (21) maximum-probability maps at threshold 25, 1 mm, and the
   Cerebellum-MNIfnirt map (28), taken unmodified from the NeuroDebian `fsldata` 5.0.7-2 packages
   (URLs and sha256 in the manifest), CC BY-SA 4.0 by the FSL licence page's own sentence; and
   Schaefer 2018 400 parcels / 7 networks, 1 mm, from ThomasYeoLab/CBIG at commit `35b5664b`
   (MIT, `LICENSE.md` re-read). Each header was checked in the container against the shipped
   `MNI152_T1_1mm.nii.gz`: 182×218×182, 1 mm, identical sform — so they are MNI152NLin6Asym and
   need no template correction; the manifest records that under `grid`, and the test re-derives
   it from the NIfTI headers with no nibabel. The FSL LUTs are generated from FSL's XML with
   ids = XML index + 1 (what a `maxprob` image encodes), names hyphenated, colours ours; the
   Schaefer LUT is CBIG's own, so `roi_spec._find_volume_lut` now asks the manifest for a shipped
   atlas's `labels` file before falling back to the stem rules. Total added: 8 files (4 volumes, 4 LUTs), 680 KB.

3. **A repository-root `NOTICE` carries every third-party data notice.** Copyright holder,
   licence, required attribution (the HCP clause-5a acknowledgement verbatim, the MNI/McGill
   notice verbatim, CBIG's MIT text verbatim) and citation for CIT168, MASSP, Glasser, the
   MNI152 template and the four new files, plus the FreeSurfer colour tables. `LICENSE` points at
   it in one line and the README has a Licence section. `docs/wiki/atlases.md` and
   `resources/atlas/README.md` list the new atlases and the not-shipped note.

**What did not change.** The interactive atlas browser on the wiki page still shows CIT168,
Glasser and MASSP only (`dev/build_atlas_assets.py` was not re-run for the new files); a
follow-up, not a regression.

**Not done.** Harvard-Oxford, Cerebellum-MNIfnirt and Schaefer 2018 were **not** added. Schaefer's
MIT licence was re-verified from `ThomasYeoLab/CBIG/LICENSE.md`; the FSL licence page is a
client-rendered app and could not be re-fetched, so the CC BY-SA 4.0 claim for Harvard-Oxford and
Cerebellum still rests only on the 2026-09-17 survey in `resources/atlas/README.md`. Adding them
also means committing tens of megabytes of binaries to the repository and the image, which needs
the maintainer's decision, not an agent's.

## 2026-09-18 — An analysis folder is data, one histogram and one scene (amends "One scene per target")

**Decision.** An analysis leaves `results.csv`, `analysis.json`, the overlay it computed from
(`roi_overlay.msh` + `.opt`, or `roi_overlay.nii.gz`), **one** `histogram.png`
(`tit.analyzer.visualizer.save_histogram`: the whole-head distribution with bars coloured by
ROI contribution fraction, as the old PDF drew it, area- or volume-weighted, 150 dpi PNG) and **one** `scene.tetravox.json`
(`tit/analyzer/scene.py`) that points at that overlay: the field masked to the ROI over the
anatomy, cursor on the ROI, colour bar on. The analyzer's `roi.tetravox.json` (ROI only, no
field) and `roi_field.tetravox.json` (the whole unmasked field with a threshold, voxel only), the
600-dpi `histogram_histogram.pdf` (replaced by the PNG the same day — the histogram itself is
not optional, a folder without it fails `tests/numerical/test_analyzer_masks.py`) and the second
screenshot are gone; the host pass renders one
`scene.png` and removes Tetravox's `job-result.json` trace after logging it. Optimizers keep their
`roi.tetravox.json`: it is their target confirmation, written before the search.

**Why.** Maintainer: minimalism, one logical picture per operation, scenes that point at the
operation's own outputs. The ROI-only scene repeated what the field scene showed; the field scene
drew the *whole* field volume and hid it with a threshold, which is not "the ROI's field"; a mesh
analysis had no field scene at all, and a bare `roi_overlay.msh` opened as a flat single-colour
surface because Tetravox ignores `View[n].Visible` on open. The intent now travels in the scene:
the overlay's `<field>_ROI` node data (exactly `0` outside the ROI) coloured with the zeros hidden,
over the same mesh once more at 25 % opacity, `peel` transparency, the 3D pane large.

**Cost.** The overlay mesh drops the simulation's own whole-surface view (49 MB from 55; the field is
in the simulation's own file). A mesh `hide` threshold must carry a finite `hi` — Tetravox 0.5.2
floors the ramp at 1e-6 of `hi − lo`, so an open `hi` (3.4e38) hides the whole layer; the scene
writes twice the ROI max. `tit.plotting.plot_whole_head_roi_histogram` is removed with its module; the histogram lives in
the analyzer's own visualizer.

**Revisit if** Tetravox colours 2D mesh contours by field (the mesh scene's slice panes then show
the ROI's field, not only its outline), or Tetravox grows a `stats` result that could replace the
matplotlib PNG.

Verified in the dev container on `ernie` / `L_Insula` / `lh.insula` (DK40), mesh and voxel; both
scenes rendered headless with Tetravox 0.5.2 `--job`.

## 2026-09-19 — A job's CPU and RSS are the process tree's, and a finished job keeps its peak and average (ADR row 34)

**Decision.** `JobStatus` gains `cpu_percent_peak`, `cpu_percent_avg`, `rss_peak` and `rss_avg`
(`contracts/openapi.yaml`); `cpu_percent` and `rss` stay as the latest reading. All six are
read over the job's whole process tree — the runner's root plus `children(recursive=True)` —
by one `tit.jobs.runner.ResourceSampler` per running job, created when the pid appears and
dropped at finalize. The manager's 0.25 s tick still drains events; the sampler reads once a
second (`RESOURCE_SAMPLE_INTERVAL_S`). The average is a simple mean over counted samples, which
at a fixed cadence is time-weighted to within one interval; the peak is the maximum. Both are
persisted in `status.json`, so a finished job still says what it cost after a server restart.
The Jobs table's STAGE column is removed (the run pages' terminals show progress); CPU and RSS
show peak with the average beside it.

**Why.** The previous poll built a fresh `psutil.Process(pid)` every 0.25 s and asked it for
`cpu_percent(interval=None)`, a delta against a baseline that object never had — so every job
reported 0 % CPU for its whole life, and only the runner's own pid was measured, while
SimNIBS/PARDISO/FastSurfer do their work in children. A single latest value also told nobody how
much a run had actually cost. Keeping `cpu_percent`/`rss` avoids breaking `JobDetailPane` and
the stall detector, which now reads the tree's latest CPU.

**Cost.** One `/proc` walk per running job per second; a psutil-primed first sample per process
that is not counted, so a job shorter than two samples reports no CPU average (RSS still).
Re-adoption after a restart restarts the average with the new server life; the persisted peak is
kept.

**Revisit if** the stall detector needs a per-child view, or the UI wants a time series rather
than two numbers (then the samples belong in `events.jsonl`, not in `status.json`).

## 2026-09-19 — The Artifacts tab is the folder on disk; a runner registers where, not what (ADR row 35)

**Decision.** `GET /api/jobs/{id}/artifacts` returns the job's output folder and every file in
it (bounded walk, three levels, jailed to the project, with sizes) — `tit.catalog.output_files`,
the same walk `flex_runs`/`ex_runs` use for Results. The Jobs page's Artifacts tab shows that
list and counts it; `JobStatus.artifacts` stays the runner's *registered* outputs and is used
only to say **where** the folder is (a `dir` artifact first, else the directory of the first
file) and, on the Overview, which run a job was. The simulation runner now registers the
montage's directory (`dir`) before its mesh, as the flex runner already did.

**Why.** A run's tab said "Artifacts (3)" for an ex-search whose folder held ten files and
"Artifacts (2)" for a flex run with thirty-three: each runner remembered to register a
different handful, and a list maintained by hand in six runners can only ever be a subset of
what is on disk. The Results page never had this problem because it reads the folder.

**Cost.** One directory walk per tab open (re-read when the job's state or registered count
changes). A job that registered nothing — failed before writing, or `project_init` — still
shows nothing, because the server does not guess folders. A folder deleted since the run lists
as empty, which is the truth.

**Revisit if** a runner's outputs land in more than one folder (then the registered list
should carry several `dir` entries and the route should union them).

## 2026-09-19 — TI bootstraps TetraVox; TetraVox owns updates

**Decision.** Follow ARCHITECTURE §7.1: discover locally on launch, reuse an existing native app,
otherwise bootstrap
an official verified package automatically under TI user data. Keep updates inside TetraVox. Remove
TI's updater API and controls, release pin, update suppression and executable-hash lock across launches.

**Why.** The prior September 15 rationale said the managed copy won because it had a “verified update
path TI-Toolbox controls”. The maintainer now explicitly chooses one updater owned by TetraVox to avoid
confusion. The September 13 extra setup-consent step is also superseded by the requested automatic setup.
Initial archive verification remains necessary; ownership of subsequent versions does not belong to TI.

**Alternatives rejected.** Reinstating an embed adds an unrelated renderer integration. Disabling the
native updater preserves the duplicate ownership the user rejected. Treating Linux tar notification as
in-app installation, or assuming Windows ZIP/NSIS coexistence, would make unsupported platform claims.
Killing a busy viewer or forcing an X11 display to obtain focus risks user work or adds a dependency.

**Scope and evidence.** This is a staged implementation, not release acceptance. Native handoff reports
only a launch request until upstream provides a load receipt. Upstream packaging/window changes and the
real three-platform install/update/foreground matrix remain in ROADMAP. No new numerical behavior or
scientific dependency is introduced. The preload bridge removes its two native-update entry points;
its exact remaining surface is asserted by the smoke spec. Tests and their limits belong in TESTING.


## 2026-09-19 — Save the live native scene, not the builder recipe

**Decision.** Amend ARCHITECTURE §5 and §7.1 for live native scene saving. Remove Save selection and
Recent, retaining file-list Reset. Keep Save scene in the saved-scene library,
backed by TetraVox's actual serializer and a new `saveNativeTetravoxScene` bridge entry. The bridge count
is 21 (source contract, enforced by `smoke.spec.ts`). Capability is explicit, not inferred from version;
missing support disables the action. New snapshots use the project scene directory and never overwrite.

**Why and alternatives.** Saving the previously prepared recipe loses native camera/layer edits and
falsely claims to preserve the view. A success receipt must identify the requested live session and
saved path before the library refreshes. No TI updater or version pin is reintroduced. On macOS,
explicit bundle reopen follows file delivery because opening a file alone may leave the app minimized;
this requests activation without promising OS foreground authority.

**Delivery boundary.** The upstream serializer/request implementation is a concrete draft at
`dev/upstream/tetravox-live-scene`, not an applied or installed TetraVox change. Existing native builds
remain unable to satisfy live save. Unit fixtures and mocked IPC verify TI behavior; real native
serialization, no-window recovery and foreground acceptance remain release gates in ROADMAP.

### 2026-09-19 — Native scene capability applied upstream

The earlier draft-only delivery boundary is superseded: the request adapter, native controller save,
canonical Save As default and window recreation now live in the TetraVox `fix/ti-native-scenes`
checkout. TI retains capability detection for older installed builds. No viewer update or public
release was performed. The [upstream integration record](../../dev/upstream/tetravox-live-scene/README.md)
identifies the generic API and TI adapter; TESTING owns verification and ROADMAP owns outstanding gates.

### 2026-09-19 — Consume a generic TetraVox scene API

The maintainer rejected the TI-specific upstream protocol and native Save As redirection. TI uses
TetraVox's generic open/save requests with caller-selected paths and an optional expected attached path.
Project directory policy stays here; TetraVox does not know TI's BIDS layout or require a TI session.
This supersedes the upstream-specific session/default claims above.

## 2026-09-20 — Requirements are recorded directly in canonical references

**Decision.** The repository has no `docs/requirements` store. A durable behavior change edits
ARCHITECTURE, its rationale appends here, verification belongs in TESTING, open acceptance stays in
ROADMAP, and user-visible outcomes belong in CHANGELOG or the applicable release page. The
`documentation_policy.py` guard rejects the path itself, including an empty directory, file or symlink.

**Why.** Point-in-time proposals duplicated current truth and left inbound links to scaffolding after
implementation. Keeping one current contract and one append-only rationale makes later maintenance
resolve from canonical sources rather than reconstructing which proposal won.

**Alternatives rejected.** Archiving the files under another intent directory preserves the duplicate
source of truth. Ignoring the directory hides local files but does not prevent them from being forced
into a commit. The structural guard plus its fixture-driven self-test makes the policy executable.

## 2026-09-20 — Save the currently active TetraVox scene into the active project

**Decision.** ARCHITECTURE §7.1 captures the selected running native viewer without a prior TI open
or an `expectedScenePath` constraint. The active BIDS project supplies the destination; the native
viewer supplies the current serialized view. Capability and process readiness are checked afresh,
then project identity is rechecked before dispatch.

**Why.** Requiring a previous TI launch blocked scenes imported directly in TetraVox and could reject
an attachment changed since TI last opened it. The existing generic serializer already supports this
capture. Destination confinement, create-only files and correlated success receipts remain required.
`nativeSceneBridge.test.ts` covers direct capture and canonical destinations;
`nativeSceneSave.test.ts` covers project changes during readiness.

Native snapshots also reopen from their original jailed scene path. Re-exporting them resolved their
scene-relative datasets against the wrong root and could raise "Path escapes the project jail".
Legacy server-URL scenes still use the localizing exporter. This fixes existing native snapshots
without migration or relaxed filesystem confinement.


## 2026-09-20 — Saved-scene previews and inline information

**Decision.** ARCHITECTURE §7.1 uses the existing native `--job` screenshot API in a separate,
offscreen profile to cache a PNG beside each visible saved scene. No live-view replacement or
upstream API change is needed. The preview restores the saved grid and downsizes the render;
it is neither an anatomy substitute nor a decorative placeholder. `previewNativeTetravoxScene`
is one narrow validated IPC entry, bringing the preload surface to 22 entries (smoke test).

The existing bounded scene-health read also returns dataset/layer counts. Modified time comes from
mtime; created time is nullable and only sourced from filesystem birth time. An inline information
popover shows these values without expanding the row. Missing previews and metadata remain optional.


## 2026-09-20 — FreeSurfer licensing is supplied by TI-Toolbox

**Decision.** ARCHITECTURE §1 and §9 require automatic license provisioning for FreeSurfer,
QSIPrep and QSIRecon. Restore the existing v2 license as a Python package resource, so Docker,
Apptainer and package installations can resolve it without user configuration. Remove personal
license entry and registration prompts. Retain existing environment, stored-user and system-file
overrides for compatibility. A missing packaged license is a packaging failure, not a request
for user registration. FastSurfer segmentation needs no license.

**Why.** The maintainer requires the toolbox to supply the license on behalf of its users, as in
v2. This supersedes the 2026-09-18 personal-license decision and its unsupported claim that each
user must register individually. FreeSurfer's [registration page](https://surfer.nmr.mgh.harvard.edu/registration.html)
explicitly supports multi-user installations; preserve the applicable notices from the upstream
[Software License](https://surfer.nmr.mgh.harvard.edu/fswiki/FreeSurferSoftwareLicense), Part B, with the
bundled resource.

**Alternatives rejected.** Mandatory Settings entry moves a toolbox installation responsibility
onto every user and blocks otherwise valid jobs. Optional overrides remain useful for existing
scripts but cannot be a prerequisite. Never fetch a license or contact a registration service at
runtime.

**Verification contract.** With no environment override, saved license or system license, a fresh
installation resolves the packaged resource. FreeSurfer and QSI worker mounts receive that file;
the preprocessing UI contains no personal-license input or registration prompt. See
[TESTING.md](TESTING.md) for the host and container checks; completion requires actual test output.


## 2026-09-20 — Fast daily regression, full local release verification

**Decision.** Keep both existing CircleCI check names and all host Python/desktop unit checks;
remove the scientific test-image pull, combined host/numerical process and browser/Electron E2E
from ordinary pushes. Real numerical tests and full hidden/real workflows run serially before a
release via `dev/verify_release.py`, with explicit image, copied-project and package inputs, logs
and source/image identity. Image build verification remains explicitly requested.

**Why.** The maintainer requested quick daily regression and local long-process release testing.
CircleCI #1052, #1053 and #1057 actually failed Python assertions in approximately nine minutes
[measured: CircleCI v1.1 build records, 2026-09-20], rather than a confirmed one-hour timeout.
Their combined test-image run exposed missing Docker CLI, image SSL paths, scientific/mock state
and CPU quota fixture differences. Desktop #1054/#1056/#1058 were still reported running in the
E2E step at inspection. Moving slow checks does not waive those defects: host/science isolation
restores the documented two-process test model, and remaining platform failures still block their
own gate. New hosted timing must be measured before claiming a speedup.

**Alternatives rejected.** Widening timeouts does not fix assertion failures. Running an arbitrary
small unit subset loses cheap coverage. A new CI framework or automatic publication attestation
service is unnecessary; existing runners plus a fail-fast local wrapper preserve evidence.

**Verification.** CircleCI CLI validates the configuration. `tests/test_release_gate.py` executes
commands that return success, failure, inconclusive and no-tests codes; only success is accepted.
The full local wrapper requires real fixtures and is not claimed executed by these self-tests.
Its receipt is an operator review input, not a publication interlock; platform installer acceptance
and skip review remain required by TESTING and RELEASING.


## 2026-09-20 — Runtime thread defaults are absent from portable schemas

**Decision.** Express the three QSI `omp_threads` dataclass defaults with `default_factory`.
Runtime omission retains `QSI_DEFAULT_OMP_THREADS`; explicit caller values are unchanged. Generated
JSON Schema/OpenAPI omit the host-specific `default`, and generated TypeScript correctly permits
omission. The desktop's explicit resource preferences continue to own submitted thread counts.

**Why.** CircleCI #1070 exposed three generated defaults of 3 on its four-CPU host versus 8 in the
committed schema [measured: exact guard diff]. Byte guards correctly rejected the difference.
Hardcoding a generator CPU count or dropping byte checks would hide a build-host dependency.

**Verification.** `test_qsi_runtime_cpu_defaults_do_not_change_generated_schema` first failed on
unequal schemas, then passed: fresh processes model 1, 4 and 12 host CPUs, assert runtime defaults
1, 3 and 8 respectively, preserve explicit 2, and require identical full generated schemas with
no numeric OpenMP default. Existing packages remain evidence for their original source SHA;
publication artifacts incorporating this change must be rebuilt.


## 2026-09-20 — Manual Docker publication, automated executable releases

**Decision.** Restore the v2 separation: maintainers build, test and push the application image
manually; `release-build.yml` builds and verifies executable artifacts. Remove the image archive,
image-push job, Docker Hub secrets and redundant internal mode. Public executable publication
checks the version image's registry manifest for Linux amd64, then requires verified platform
artifacts and checksums before promoting a draft. Mutable version-line Docker tags remain supported.

**Why.** Run 35537639670 completed image construction and platform validation but failed at
Docker login with `Username and password required` [measured: run logs]. The user explicitly prefers
manual image distribution. Transferring a multi-GB image between hosted jobs and provisioning a
second credential set adds coupling without improving their release workflow. Manifest availability
is deliberately narrower than a runtime test; the manual owner retains scientific/provenance checks.

**Recovery.** Optional `release_tag` dispatch reads candidate metadata and packages the immutable
existing tag SHA while using the repaired workflow's control guards. Uploads target the named draft;
an already-public release is refused. Never retag or silently package newer main source. Apple team
ID is public configuration (v2 team `3BMY24SA43`), not a required secret; actual signing credentials
remain required. Executables are verified before upload and inventory-checked before publication.

**Verification contract.** Build-plan tests reject retired `internal` mode and mismatched release
metadata. Actionlint checks workflow syntax; manifest selection must accept Linux amd64 and reject
wrong/missing platforms. Workflow rehearsal and actual signature/notarization outcomes remain
separate evidence; this decision alone does not certify release completion.

## 2026-09-22 — Windows named pipes are probed; WSL is a Windows host to the loaders

**Decision.** Docker discovery in the desktop app collapses every `npipe:` endpoint to
`//./pipe/<name>`, and on win32 it probes the context-derived pipe and then Docker Desktop's
well-known pipes (`dockerDesktopLinuxEngine`, `docker_engine`) with `GET /_ping` before failing;
`docker.exe` is also looked for in Docker Desktop's install directories, not only on PATH. A named
pipe that does not exist is classified `not-running`, never `not-installed`. Discovery remains the
only CLI use; everything else stays on the Engine API (2026-09-03). Separately, `loader.sh` and
`loader.py` treat WSL2 as a Windows host: browser UI by default, URL opened on the Windows side,
no AppImage download, `--desktop` refused with a reason naming the Windows installer. WSL is
detected from `WSL_DISTRO_NAME`/`WSL_INTEROP` only.

**Why.** On a Windows 11 / Docker Desktop 4.60 / WSL2 machine the active context was
`desktop-linux` with `npipe:////./pipe/dockerDesktopLinuxEngine`; stripping only `npipe:` left a
four-slash path that Node rejects with ENOENT, which the app reported as "Docker was not found"
[measured 2026-09-22: four-slash form ENOENT; `//./pipe/dockerDesktopLinuxEngine` and
`//./pipe/docker_engine` both answer `/_ping` 200]. v2 never hit this because it hard-coded
`//./pipe/docker_engine` and appended Docker Desktop's directories to PATH. A pipe cannot be
`existsSync`-probed, so a one-request ping is the honest liveness check. In WSL the loaders
downloaded the Linux AppImage in full and then failed on missing FUSE, and `webbrowser` handed the
URL to an `xdg-open` with no WSL support while reporting success.

**Verification contract.** `desktop/tests/unit/docker-engine-discover.test.ts` covers slash
collapse, the Windows CLI candidates, the ping fallback order and the not-running/not-installed
split; `tests/test_wsl_host.py` runs both loaders under a WSL environment. Verified live on the
machine above: packaged `TI-Toolbox.exe` attaches to a running container over the pipe, the CUDA
probe passes over npipe with `DeviceRequests` (`nvidia`), and both loaders open the URL through
PowerShell. Fresh container creation from the Windows app was not exercised in that session
because it would have replaced the user's only running container.

## 2026-09-22 — TI-Toolbox launches only the TetraVox it installed

**Decision.** Supersedes the resolution order of 2026-09-19 (located app, system locations, PATH,
then TI's copy) and its "TetraVox owns updates". The desktop app installs its own TetraVox under
`runtimes/tetravox-<platform>-<arch>` on macOS, Linux and Windows, from the official release
archives (`mac-*.zip`, `linux-x64.tar.gz`, `win-x64.zip`), verifies each download against the
SHA-256 digest GitHub publishes for the asset, and launches nothing else. The Locate picker, the
`tetravoxPath` setting, PATH and system-location discovery are removed. TI owns updates through one
**Update** action (download, verify, unpack, swap; refused while the viewer runs) and launches the
viewer with `TETRAVOX_MANAGED_BY` set. The preload budget moves from 22 to 21 entries
(`locateNativeTetravox` and `clearNativeTetravoxPath` out, `updateNativeTetravox` in).

**Why.** The maintainer's instruction: use only the embedded TetraVox, assume none is present on the
machine and ignore one if it is, keep it simple and robust. Under the previous order a stale or
foreign TetraVox anywhere on the machine silently became the viewer, and Windows had no managed
setup at all — the Settings card told a Windows user to install TetraVox themselves and point at
it. The Windows release already ships a plain `win-unpacked` zip and GitHub now publishes a digest
for every asset, which removes the earlier objection that no verifiable portable package existed.
`tar` (bsdtar on Windows 10+) unpacks all non-macOS archives, so no extraction dependency is added.

**Alternatives rejected.** Bundling TetraVox inside the TI-Toolbox installer couples two release
cadences (five TetraVox releases in the week before this decision). Keeping the picker "for experts"
keeps the failure mode. Relying on TetraVox's own updater leaves the Windows zip copy without any
update path and two owners of the installed version.

**Verification contract.** `desktop/src/main/tetravoxNative.test.ts` builds a real platform archive
from a fixture and exercises first setup, digest refusal, byte mismatch, update-and-swap, an
already-current update and rediscovery of earlier directories; `tests/unit/tetravox-card.test.tsx`
pins the card (no Locate, Update once installed); `smoke.spec.ts` pins the 21-entry bridge. Verified
live on Windows 11 the same day: fresh install of TetraVox 0.6.1 from the packaged app and a native
launch. macOS and Linux paths were exercised by the unit fixtures only in that session.

## 2026-09-22 — TI's TetraVox runs in TI's own profile, and scenes never go to the OS

**Decision.** Amends the entry above. Every launch of TI's copy passes
`--user-data-dir=<userData>/tetravox-profile` (created if missing; the directory earlier layouts
used only when it already existed), on macOS through `open -a <bundle> --args` and elsewhere on the
command line. ROI-plate `--job` captures get a throwaway profile, like scene previews already did.
`tit:openPath` refuses `*.tetravox.json`, so a scene is never handed to the OS's file association.
The scene-protocol capability check reads `app.asar` through the asar header like identity does.

**Why.** Without the flag TI's copy used Electron's default profile, `@tetravox` in the OS app-data
directory — the same one a TetraVox the user installed uses. TetraVox takes
`app.requestSingleInstanceLock()` on that profile (`packages/app/src/main/index.ts`), so while the
user's copy was open a scene sent to TI's copy was forwarded to the user's copy and TI's exited, and
the two shared settings and the extension index. Checked on macOS 15.7 the same day: `open -a
<path>` launches that bundle even while another copy with the same bundle id runs, and passes the
caller's environment (so `TETRAVOX_MANAGED_BY` reaches it; TetraVox's `updater.ts` reads exactly that
name). A real first setup and Update of TetraVox 0.6.1 into a temporary user-data directory, followed
by a launch, ran in `tetravox-profile` and left `~/Library/Application Support/@tetravox` untouched.
The asar read: Electron's patched `readFile` keeps the archive open, which on Windows blocks the
directory rename Update performs (the measurement that moved install file operations to
`original-fs`).

**Alternatives rejected.** Keeping the profile only for legacy installs leaves the lock shared on
every new install. `open -n` would start duplicate TI viewers. Routing `openPath` scenes to TI's
copy adds a second launch path for a case with no caller.

**Not changed.** Unpacking and launching the bundle registers it with LaunchServices, and TetraVox
declares `.nii`, `.nii.gz`, `.mgz` and other document types; with one bundle id, macOS may pick
either copy for a double-clicked file. Process detection still counts any TetraVox process as open
(false positives only ask for consent or refuse Update).

**Verification contract.** `tetravoxNative.test.ts` "always runs TI's copy in TI's own profile" and
the macOS `open` cases pin the argument; `roiPlates.test.ts` pins the capture profile;
`settings.test.ts` pins that a stale `tetravoxPath` is ignored and dropped.

## 2026-09-22 — TetraVox's own update popup asks TI to install; "running" means TI's viewer only

**Decision.** Amends the two entries above (§7.1). The maintainer asked that TI's TetraVox be
updatable from TI's Settings *or* from TetraVox's native popup inside TI's copy. TI now also passes
`TETRAVOX_MANAGED_UPDATE_REQUEST=<userData>/tetravox-update-request.json`. A TetraVox with the
handshake (the branch `feat/managed-update-handoff` of idossha/tetravox; first release after 0.6.1)
keeps its launch check and popup in that mode; **Update to X** asks about unsaved edits, writes a
`{protocol: 1, action: "update", id, version, current}` request, waits up to 15 s for TI's receipt
with the same id, and quits. TI polls the path (`fs.watchFile`, 1 s), answers, waits for its viewer
to quit, runs the existing verified update and relaunches with the last scene it opened. The popup is
the consent; **Skip This Version** is TetraVox's per-version skip in TI's viewer profile. Settings ▸
Viewer now shows the newest release (`tit:tetravox:checkUpdate`) and labels its button **Update to X**.
`TETRAVOX_MANAGED_BY` becomes `TI-Toolbox`, the name the popup shows. Process detection now counts only
TI's managed executable or a process in TI's viewer profile — superseding "Not changed … counts any
TetraVox process as open" in the entry above: with separate profiles a user's own TetraVox can no
longer receive TI's scenes, so it has no reason to block TI's Update.

**Why.** TetraVox's electron-updater would write into TI's runtime directory, bypassing TI's
GitHub-digest check, `ready.json` and swap; so TetraVox asks and TI installs. A file in TI's
user-data directory works the same through `open -a` (not a child process) on macOS and a detached
spawn on Linux and Windows, where a pipe, socket, URL scheme or file association would each need a
per-platform mechanism. The request carries no URL or path, only a version string TI validates and
does not trust: TI installs the newest release it verifies itself. The receipt lets TetraVox stay
open with an error instead of quitting into nothing when no TI is listening.

**Alternatives rejected.** TetraVox's in-place updater writing TI's directory (bypasses verification
and TI's identity/ready checks). TI killing the viewer on request (loses unsaved edits; TetraVox asks
first and quits itself). A URL scheme or local HTTP listener (registration per OS; an unauthenticated
listener). Updating to the version TetraVox names (TetraVox read a different feed; TI installs its
own verified newest).

**Compatibility.** TetraVox ≤ 0.6.1 ignores the new variable: updater off, Settings' Update works as
before. A TI without the handshake gives a new TetraVox no request path: its updater stays off and its
dialog says "Updates are managed by …". TI's pinned floor (`compatibleViewerVersion`, 0.4) is
unchanged: the popup appears once the installed copy is a handshake release, and TI's Settings Update
gets it there.

**Verification contract.** `tetravoxNative.test.ts`: the launch env carries both variables; an
accepted request installs the verified release, writes the receipt and relaunches; a failed update
still relaunches and reports; malformed requests install nothing; a viewer that stays open blocks the
install; the watcher answers waiting and new requests; detection ignores another executable/profile.
`tests/unit/tetravox-card.test.tsx`: **Update to X** and **Check for updates**. Real check on macOS
15 arm64, 2026-09-22, scratch user-data: a branch-built TetraVox relabelled 0.6.0 in TI's slot showed
its popup ("ti-toolbox installed this copy and installs its updates …" — the run predates the rename
to `TI-Toolbox`); clicking **Update to 0.6.1** (over CDP) led TI's watcher to install the GitHub 0.6.1
zip (digest-verified, `ready.json` written) and relaunch it in `tetravox-profile` 14 s later.

## 2026-09-22 — TI's TetraVox has its own TetraVox home, too

**Decision.** Amends "TI's TetraVox runs in TI's own profile" (§7.1). Every launch of TI's copy
also sets `TETRAVOX_HOME=<userData>/tetravox-home` (created if missing): the spawn path, both macOS
`open -a … --args` calls (`open` passes the caller's environment to a new instance) and the
`--job` captures (ROI plates and saved-scene previews), which get a `tetravox-home` inside their
throwaway directory. A `TETRAVOX_MODULE_DIR` in TI's own environment is not passed on, because
TetraVox would read extensions from it instead of `<TETRAVOX_HOME>/modules`. The preload bridge is 22 entries since the entry above added
`checkNativeTetravoxUpdate`; `smoke.spec.ts` now pins that.

**Why.** Maintainer rule: TI's managed TetraVox never shares anything with a user's own TetraVox.
`--user-data-dir` moves Electron's profile but not TetraVox's own home, `~/.tetravox`, which holds its
rc file and installed extensions; TetraVox reads `TETRAVOX_HOME` instead when set (`configHome()` in
`packages/app/src/main/module-store.ts`, released 0.6.1 included).

**Alternatives rejected.** Pointing `HOME` at a scratch directory changes every path the viewer
resolves from the user's home, not only TetraVox's own. Leaving captures on `~/.tetravox` lets a headless
render load the user's extensions.

**Not changed.** A TI viewer already running keeps the environment it started with until it is
relaunched; TI's rc and extensions start empty (nothing is copied from `~/.tetravox`).

**Verification contract.** `tetravoxNative.test.ts` (spawn env and directory, macOS `open` env on
both calls, the `--scene-request` spawn and its activation), `roiPlates.test.ts` and
`nativeScenePreview.test.ts` (capture home inside the throwaway directory, present while it runs).

## 2026-09-22 — One global CPU limit, 70 % by default, is the scheduler budget

**Decision.** TI-Toolbox's CPU use is capped by one user-wide setting, **CPU limit**, a percent of
the cores available to the container (`tit.cpu.effective_cpus()`), default **70 %**, resolved as
`max(1, floor(percent × cores / 100))` by `tit.cpu.cpu_limit()`. It is stored in
`<user config>/cpu-limit.json` (the directory every project and container restart shares), set
from Settings → Project → Execution or `PUT /api/cpu-limit` (10–100); that file is the only
source (no environment override). It replaces "all cores minus one" as the default for
every job path: the scheduler budget (`discover_budget`), `n_jobs = -1` for ex/mex/stats (plan cost
and worker count), flex's `cpus=None`, FastSurfer/FreeSurfer/CHARM/QSI automatic threads, and NIfTI
workers. Explicit values stay as API overrides but are clamped to the limit. The exhaustive-search
numba share is `job_cpus() // workers`, not `effective_cpus() // workers`. RAM is unchanged.

**Why.** Maintainer requirement (2026-09-22): "We cannot hijack their container resources by
default … by default use 70 % resources", exposed in general settings. Before this an ex-search on a
10-core container defaulted to 9 workers, and a search admitted with 2 CPUs ran 2 workers × `10 // 2
= 5` numba threads = 10 busy cores [derived: pre-change `tit/opt/ex/parallel.py`]; the scheduler
budget was the whole container, so concurrent jobs together could claim every core.

**Alternatives rejected.** A per-page thread control (Optimizer) cannot bound two concurrent
jobs. Storing the percent in project settings would make it differ per project on one machine.
Rejecting explicit `n_jobs` above the limit would break scripts; clamping keeps them running. An
environment-variable override (maintainer, 2026-09-22) was dropped: a second source would make the
Settings value silently lose to the environment and the slider snap back.

**Verification.** `tests/test_cpu.py` (resolver: default 70, floor, min 1, saved file round-trip, invalid
values), `tests/test_jobs_scheduler.py::test_discover_budget_cpus_are_the_global_limit_not_the_container`,
`tests/test_plan_accuracy.py::test_pool_kinds_claim_the_global_limit_and_clamp_explicit_n_jobs`,
`tests/test_opt_parallel.py::test_workers_times_numba_threads_never_exceed_the_admitted_cpus`,
`tests/test_jobs_manager.py::test_the_global_cpu_limit_is_read_at_admission_and_shrinks_a_larger_claim`,
`tests/test_cpu_limit_route.py`, and `desktop/tests/unit/cpu-limit-ui.test.tsx`.


## 2026-09-22 — One job per product runs at a time; "Subjects in parallel" is retired

**Decision.** The "Subjects in parallel" setting (Settings → Project → Execution, stored in the
renderer's `tit-execution-prefs` localStorage, sent as `JobGroupRequest.parallel_subjects`, mirrored
onto `JobSpec.group_cap` and enforced by the scheduler as a per-group running-job cap; also accepted
by `POST /api/plan/pre` to scale the preview) is removed from the UI, the contract, the server and
the mock. The scheduler instead runs **one job per product**: `PRODUCT_OF` maps `pre` →
preprocessing, `sim` → simulator, `flex`/`flex_adaptive`/`flex_pareto`/`ex`/`mex`/`leadfield` →
optimizer, `analyzer` → analyzer, and a job waits while another job of its product is running.
A multi-subject run is still one group of per-subject jobs (per-stage for Preprocess), run one
after another. The global CPU limit is the only resource setting. A stale `parallel_subjects` in a
request, `group_cap` in a `spec.json` or `parallelSubjects` in localStorage is ignored.

**Why.** Maintainer (2026-09-22): "it should always be 1 job per product, i.e. 1 job per
preprocessing, 1 job per simulator, 1 job per optimizer. Only parallelization that happens is
decided by the architecture of the toolbox." The cap was per group only, so two separate
submissions of one product already ran together, and a cap above 1 ran several FEM-class jobs at
once.

**Alternatives rejected.** Collapsing a multi-subject run into literally one job (one process
looping subjects) would rewrite every group runner, the Jobs table's per-subject rows, per-job ETA,
cancellation and preflight for no change in what runs concurrently; the group of queued jobs run one
at a time already gives that. Keeping `parallel_subjects` as a hidden API override contradicts
"always".

**Verification.** `tests/test_jobs_scheduler.py` (same product waits across groups, optimizer kinds
share one product, other products and non-product kinds run together, stale `group_cap` ignored),
`tests/test_jobs_manager.py::test_a_product_group_runs_one_job_at_a_time`,
`tests/test_jobs_routes.py::test_a_group_runs_one_member_at_a_time` (with and without a stale
`parallel_subjects`), `tests/test_plan_routes.py::test_plan_pre_runs_one_stage_at_a_time_and_ignores_a_stale_parallel_subjects`,
`desktop/tests/unit/job-groups.test.ts`, `desktop/tests/e2e/batch.spec.ts`.


## 2026-09-23 — Every shipped MNI atlas names one hemisphere per label; CIT168 and Harvard-Oxford cortical are lateralized

**Decision.** `CIT168_labeling_MNI152NLin2009cAsym.nii.gz` (16 labels) and
`HarvardOxford-cort-maxprob-thr25-1mm.nii.gz` (48) are no longer shipped. They are replaced by
`CIT168_labeling_lateralized_MNI152NLin2009cAsym.nii.gz` (32: the published map split at world
x = 0 of its own grid, label k -> 2k-1 Left / 2k Right, voxel plane x = 0 -> Right) and FSL's own
`HarvardOxford-cortl-maxprob-thr25-1mm.nii.gz` (96, byte-identical from NeuroDebian
`fsl-harvard-oxford-cortical-lateralized-atlas_5.0.7-2_all.deb`, sha256 `a7c63c12…be51`, odd =
Left, even = Right). `dev/build_lateralized_atlases.py` produces both from sha-pinned inputs,
byte-deterministically. Both old ids are listed under `manifest.json § not_shipped` with a sentence
naming the replacement, so a saved configuration fails instead of label k silently changing meaning.
The MNI guide was rebuilt; the ROI picker, the pane and the selection code are unchanged.

**Why.** Maintainer report (2026-09-23): in MNI mode, picking one region selected both hemispheres.
No code pairs labels: `toggleRegion`/`wireLabelsFor` (`desktop/src/renderer/pages/_shared/scene/model.ts`)
and `selection.ts` toggle one label id. The two atlases themselves gave each structure one value on
both sides of x = 0 [measured: nibabel over the shipped files, >50 voxels at x < -2 and at x > 2:
all 48 HO-cortical and all 16 CIT168 labels; 0 in Glasser and Schaefer; only midline anatomy in
HO-subcortical, MASSP and Cerebellum], so the run config targeted both sides too. Subject mode was
already unilateral (per-hemisphere `.annot` keys, Left-/Right- `labeling.nii.gz` labels).

**Alternatives rejected.** A hemisphere field on `SubcorticalROI` clipped at run time touches flex,
ex, the analyzer, `config_io`, the guide legends and the desktop types — more code than replacing
two files. Splitting labels only in the pane would draw one side and run both. Relabeling in place
under the old file names would re-mean every saved config's label k without an error.

**Verification.** `tests/test_atlas_laterality.py` (red on exactly the two old atlases before the
swap; midline allow-list by LUT name: vermis, brain stem, third/fourth ventricle, fornix),
`tests/test_atlas_manifest.py::TestNotShipped::test_a_bilateral_atlas_names_its_lateralized_replacement`,
`tests/test_atlas_manifest.py::TestGrid` (cortl on the template grid, LUT covers 1..96).

## 2026-09-23 — Job banners can play a TI-Toolbox sound; the preload budget moves from 22 to 23

**Decision.** The notification preference `sound` is one of `none`, `system` or a shipped sound
(`pulse` default, `chime`, `tick`), listed once in `TI_SOUNDS`
(`desktop/src/shared/jobNotifications.ts`); anything else normalizes to the default, and the old
boolean migrates (true → `pulse`, false → `none`); `soft-bell` and `ripple`, offered briefly the
same day and withdrawn, also read as `pulse`. `system` keeps the OS sound (`silent: false`);
a shipped sound shows the banner silent and main sends `tit:notificationSound` to the main window,
which plays the WAV with an `HTMLAudioElement` (a failure: the same file at 0.75× with pitch
following, a fourth lower). This adds one preload entry, `onNotificationSound`. The sound now
plays while the window is focused too (the old "muted while in front" rule is dropped: the user
chose the sound to hear it). An offscreen test window is muted (`setAudioMuted`) and main sends no
sound event in that mode. The WAVs are synthesized by `dev/generate_notification_sounds.py`
(stdlib only, byte-deterministic, −3 dBFS peak, ≤ 0.8 s, 64 KB for three [measured: `du`]) and
imported as Vite assets, so they ship in `out/renderer` for dev, packaged and container-served UIs.

**Alternatives rejected.** Electron's macOS `Notification.sound` only plays sounds inside the app
bundle and does nothing on Windows/Linux. Playing from main needs a shell-out (`afplay`) or a
hidden window. Separate failure files would double the assets for what a playback rate gives.

**Verification.** `desktop/tests/unit/job-notifications.test.ts` (migration, unknown ids,
`soundPlan`, WAV headers read with DataView), `desktop/tests/unit/notifications-card.test.tsx`
(selector, Preview, test banner per choice, failure pitch, unknown id ignored),
`desktop/tests/e2e/smoke.spec.ts` bridge list.

## 2026-09-23 — The run split is sized in pixels: Jobs 640–800 px, Terminal/Scene ≥ 400 px

**Decision.** The run pages' divider (Simulator, Optimizer, Analyzer, Pre-processing, the extension
panels) clamps with `runPaneLimits(bodyWidth)` in `desktop/src/renderer/ui/paneState.ts`: the
work pane stays in [640, 800] px of the split box, the right pane is at least 400 px, and the
handle is 6 px. The same constants reach the stylesheet as custom properties set by `PageLayout`,
where `min-width`/`max-width` re-clamp a stored width on load and window resize without
overwriting it. Below a 1140 px window the run shape stacks (was 1100). The run pane's old window
fractions (36 vw floor, 70 vw ceiling) and the per-page `minWidth`/`maxWidth` knobs are removed;
Results and Jobs say `kind: "preview"` for their 320 px / 70 vw range. Expand, collapse and the
non-wrapping terminal are unchanged.

**Why.** The window fractions let a 70 vw pane leave the Jobs table 162 px at 1440 × 900 and a
36 vw floor stretch it to 959 px at 1920 [measured: offscreen drag on the mock fixture]. The
floor is measured, not chosen: shrinking the work pane in 4 px steps, the first truncation is the
Simulator's SUBJECT header at 628, the Optimizer's goal select at 556 and the Analyzer's "Choose a
simulation" at 632 [measured: offscreen probe, 2026-09-23], so 640. Side by side needs a
1046 px split box, which the icon rail leaves from a 1134 px window, hence the 1139 px breakpoint.

**Alternatives rejected.** Keeping fractions with a larger floor still over-stretches the table
on wide screens. Wrapping the terminal breaks `VirtualList`'s fixed 18 px rows. A JS-only clamp
would leave a stored width drawn at an illegal size until the next drag.

**Cost.** Between 1100 and 1139 px the run pages now stack. The 800 px cap leaves the scene very
wide on 2560 px screens, which is where the scene benefits.

**Verification.** `desktop/tests/unit/pane-state.test.ts` (`runPaneLimits` sweep, CSS agreement),
`desktop/tests/unit/run-pane-controller.test.tsx` (limits from the split box),
`desktop/tests/e2e/layout.spec.ts` (drag extremes at 1140/1280/1440/1920/2560, no Jobs-table
truncation, re-clamp on resize, stacking at 1100).

## 2026-09-27 — DTI via DIPY on QSIPrep output; QSIRecon optional; exact transform chain; SDC mandatory

**Decision.** The SimNIBS tensor is fitted in `tit/pre/qsi/dti_extractor.py` with DIPY
`TensorModel` WLS on b ≤ 1500 from QSIPrep's ACPC DWI and `.b` table, mapped to the m2m T1 with the
exact QSIPrep chain `G = A_lps · inv(A_anat) · inv(X)` (`tensor_math.py`), resampled by
validity-normalised trilinear interpolation with tensor rotation, masked to the brain, and stored in
SimNIBS's `correct_FSL` frame. A QC gate decides whether the file is written. QSIRecon becomes an
optional advanced step. QSIPrep runs with mandatory susceptibility distortion correction (fieldmap
TOPUP, else SyN), data-driven unringing and resolution, explicit eddy/TOPUP/b0 flags, no MNI
normalization unless asked for or SyN needs it, and refuses arm64 hosts. `dipy>=1.12,<2` joins the
image's `simnibs_python` environment.

**Why.** The previous extractor (v2.3.0–v3.0.1) had three defects: a translation-only FFT alignment
where QSIPrep's ACPC space is the T1w rotated about 21° and shifted, no tensor rotation, and order-3
resampling without a mask; `skip_registration` also stored a mirrored tensor. On CHN this placed
tensors 18 mm off on average with a 38° median principal-axis error [measured: dti_eval
chn/chn_eval.txt]. The exact chain recovers a known map to max|G − G_true| ≈ 1e-14 and V1 median
2.3–2.5° against the synthetic truth, equal to the interpolation floor [measured: dti_eval
synth/roundtrip_results.txt]. DIPY WLS b ≤ 1500 agrees with DSI Studio's OLS b ≤ 1750 within 0.54°
median V1 and MD ratio 1.000 on CHN [measured: chn/chn_eval.txt, q1/fit_shells.txt], so QSIRecon adds
nothing to the tensor. CHN's QSIPrep run had no distortion correction because its fieldmaps lacked
`IntendedFor`, which nothing wrote; CHN is partial-Fourier 0.75, where `mrdegibbs` is wrong.

**Alternatives rejected.** NCC registration as the map: it agrees with the chain (0.04 mm on CHN) but
is an optimiser that can fail silently, so it stays a check. FSL `dtifit`/`vecreg`: FSL cannot be
bundled (licence). DSI Studio through QSIRecon: an extra 60-minute container for the same tensor.
A Mac path for QSIPrep: SynthSeg's AVX requirement has no emulated workaround (reversed on
2026-12-22 for QSIPrep 26.1 and later, whose TensorFlow needs no AVX).

**Cost.** One more Python dependency in the image. The NCC check adds about a minute. Subjects whose
m2m was built from a different T1w than QSIPrep's are refused. Published anisotropic results from
v2.3.0–v3.0.1 must be regenerated. Saved QSIPrep preferences keep an explicit `output_resolution` /
`unringing_method` the user saved earlier; only unsaved or reset preferences get the new defaults.

**Verification.** `tests/test_pre_qsi_tensor_math.py`, `tests/test_pre_qsi_sdc.py`,
`tests/test_pre_qsi_dti.py`, `tests/numerical/test_dti_roundtrip.py`, and
`TIT_DTI_REAL=<Dataset 000> tests/numerical/test_dti_real.py` (CHN QC gate passes, V1 vs the
prototype). QSIPrep with the new flags on an x86 host (ernie kit) is still outstanding.

## 2026-09-28 — Reports as QC records: one HTML layer, one rules dict, a lean DTI report

**Decision.** Reports are built from `tit/reporting/html/components.py` + `report.css` (shell, components,
SVG charts, QC-check rows; fonts and images inline, no framework). Every QC value lives in
`tit/reporting/qc_rules.py` with a role (`gate`, `internal`, `advisory`, `report`), citations and plain
text. The DTI QC report is rewritten on it, is written on a failed gate too (then the step raises),
and shows by default only the verdict, the one literature gate (WM median MD, Pierpaoli 1996; Cox 2016),
advisories that need attention, a preprocessing list, one registration flicker, one fibre-orientation
figure and FA/MD by tissue; everything else is collapsed. The QC record gains advisories, measurements
and provenance (`dti_advisories.py`, about 9 s on CHN on an Apple M-series host). `tit.plotting.static_overlay`
and the old DTI figures are removed; `tit/plotting/slices.py` replaces them with one neurological RAS
convention. The report CSP allows `font-src data:`, the Results iframe inherits the app's `color-scheme`,
and the catalog titles `dti_qc_*` reports "DTI QC report".

**Why.** The previous DTI report had no verdict, showed no thresholds, cited nothing specific, mixed
neurological and radiological panels (3 of 14 panels empty), and was never written when the gate
failed, the case that most needs it (survey of 2026-09-27). A literature review (2026-09-28) found one
published DTI cut-off (the b-table flip test has no margin) and one well-referenced range (adult WM MD);
the other five gate checks are TI-Toolbox's own invariants, so they are labelled software checks rather
than presented as quality evidence. The first prototype had ten sections and overwhelmed readers.

**Alternatives rejected.** A template engine or a front-end framework for reports: more dependency than
a few string functions. Keeping the old reportlet path beside the new one for DTI: two ways to render the
same record. Glyph, coverage and conductivity sections: dropped as default content; the `vn` clamp line
stays because it equals SimNIBS 4.6 `cond2elmdata` to 3e-14 (`tests/numerical/test_dti_advisories.py`).
A cached reference-subject analysis: only ernie's WM median FA is shown, computed when the project has
ernie's tensor.

**Cost.** The DTI step takes about 15 s longer (advisories, hashing a 2 GB DWI, report). QC records
written before this change lack advisories; the rebuild command measures them. `generate_static_overlay_images`
is gone from `tit.plotting`.

**Revisit if** a second report type adopts the layer (move its sections into `RULES`), or the published
thresholds change.

## 2026-09-28 — Five report kinds and nothing around them; the DTI verdict counts what the page shows

**Superseded 2026-09-28 (in part)** by "Preprocessing reports are SimNIBS's charm report and the DTI
report" below: the preprocessing report and its recon section are gone.

**Decision.** TI-Toolbox keeps five report kinds: the preprocessing report (home of the
FreeSurfer/FastSurfer recon report), DTI QC, flex-search, ex-search and simulator. `tit.catalog` no
longer titles `m_ex_search_report` (no generator ever wrote one). Reports have no PDF export or print
stylesheet, no metadata or sidecar files, no cross-links and no index page; the shared layer's A4 print
CSS, its print handlers and the legacy templates' `@media print` block are removed. The DTI headline
reads "Quality gate passed", "Quality gate passed · N advisories need attention", or names the failed
checks ("Quality gate failed: White-matter diffusivity — tensor not written"); the masthead shows the
tensor file's write time instead of "written". The DTI generator, its advisories and the HTML layer
lost their unused parameters, tokens and wrappers (labels now live in `RULES`).

**Why.** The maintainer's standing requirement is efficiency without bloat, and PDF export, sidecars,
cross-links and an index page were declined (2026-09-28). "Passed all 6 blocking checks" counted five
software checks the default view does not show, so the headline and the visible table disagreed.

**Alternatives rejected.** Keeping print CSS as harmless: it existed only for the declined PDF path.
Deleting the per-stage preprocessing reports of `tit.pre.structural.run_pipeline`, the unused
`SimulationReportGenerator`, the reports directory's BIDS `dataset_description.json`, and the plain-text
summaries of `tit.stats` and tissue analysis: kept, because they are the home of a needed report or an
analysis output rather than a report of their own; listed for review. Cutting shown DTI content (the
QC-record dump, the motion chart, the `vn` note, the reference-subject FA) to halve the generator: a
change to what the report shows, left to the maintainer.

**Evidence.** CHN (Dataset 000): with the same record and images, the page body is byte-identical
before the two fixes; the re-measured `DTI_coregT1_qc.json` equals the old one apart from timestamps;
every image is byte-identical. Report 1,231,100 → 1,229,144 bytes; rebuild 16.3 → 15.8 s on an Apple
M-series host, 30 → 28 s in `idossha/ti-toolbox:v3.0.1`. `pytest tests/ --ignore=tests/numerical`
5287 passed, 54 skipped; `tests/numerical/test_dti_advisories.py` and `test_dti_roundtrip.py` in the
image with dipy 1.12.1: 16 passed.

## 2026-09-28 — Preprocessing reports are SimNIBS's charm report and the DTI report

**Decision.** Preprocessing has two reports. The charm report is SimNIBS's own `charm_report.html`:
when `charm` exits 0, `tit.pre.charm.copy_charm_report` copies it (never moves it) to
`derivatives/ti-toolbox/reports/sub-<id>/charm_report.html` and records it as a `report` artifact of the
charm job; the catalog titles it "Head model (charm) report". The DTI QC report is unchanged. The
combined preprocessing report is deleted with every section it had (DICOM, atlas, tissue, QSIPrep,
QSIRecon, FreeSurfer/FastSurfer recon): `tit/reporting/generators/preprocessing.py`, `tit/pre/report.py`,
`run_pipeline`'s per-stage reports, `JobManager._attach_pre_report`, and the `report` job kind, which
leaves `JobKind` (`contracts/CHANGES.md`). Reportlets only it used (`ProcessingStepReportlet`,
`MultiViewBrainReportlet`) and the unused `DescriptionReportlet` and `CommandLogReportlet` go too;
simulation and flex-search keep the legacy layer. There is no DICOM report.

**Why.** The maintainer decided only charm and DTI reports matter for preprocessing (2026-09-28). SimNIBS
already writes a reviewed, self-contained charm QC page; re-rendering it in TI-Toolbox duplicated it.

**Alternatives rejected.** Moving the file: SimNIBS and users expect it in m2m. Copying `charm_log.html`
and assets: the report links to neither, and every image is an inline `data:` URI. A timestamped copy:
the report describes one head model, and a replaced m2m makes the old copy wrong. Keeping `report` in
`JobKind` without a runner: a submittable kind that cannot run is the failure the kind was once removed
for; legacy job records with `kind: "report"` still load, like `viewer`'s.

**Evidence.** In `idossha/ti-toolbox:v3.0.1` with this checkout on `PYTHONPATH`, against a scratch copy of
Dataset 000's `m2m_ernie`: the copy is byte-identical (13,925,412 bytes, sha256 equal), the source stays,
`catalog.reports` lists `ernie/charm_report` as "Head model (charm) report", and one `report` artifact
event is written. Rendered headless in Chromium inside `<iframe sandbox="allow-scripts">` with the served
`REPORT_CSP` and `nosniff`: all 6 images decode, the viewer script draws the T1/tissue-label panels, no
CSP violation. `tests/test_pre_charm.py` pins the copy and the catalog entry.

## 2026-09-28 — Simulator, flex-search and ex-search reports on the one report layer; the reportlet layer is gone

**Decision.** The simulator, flex-search and ex-search reports are rebuilt on `tit/reporting/html`
and written by their pipelines from the run's own outputs (ARCHITECTURE.md §14); the reportlet and
assembler layer (`tit/reporting/core`, `reportlets/`, `base_generator.py`) and its tests are deleted,
leaving one report layer. The reference registry moves to `tit/reporting/references.py` as data.
Montage figures reuse the app's EEG-cap overlay (`montage_visualizer.visualize_montage`, as WebP);
`resources/amv/10-10.csv` gains PO9/PO10 (on GSN E114/E159) because the ernie ex-search winner
AF3–PO10 could not be drawn. `RULES["sim"]` and `RULES["opt"]` are the literature review's rules
(2026-09-28): the current checks are advisories, the target field is reported against Rampersad
2019's range, and the rest are software checks.

**Why.** No pipeline called the old simulation generator, so simulations had no report; the flex
report printed "Target ROI" and a bare score and weighed 7.4 MB (a 3.7 MB skin PNG); ex-search had
none. Two report layers meant two stylesheets and two ways to cite. The maintainer asked for a lean
default view, cited thresholds only, the cap overlay the app already shows, and no PDF, sidecars,
cross-links or index (2026-09-28).

**Alternatives rejected.** A new scalp drawing for reports (the prototype's) — a second picture of
the same montage that could disagree with the app's. Porting the reportlets onto the new CSS — they
exist only for the old generators. Pass/fail on target field strength — the published range comes
from optimised montages at deep targets and is context, not a limit. Treating Cassarà 2025's kHz
limits as per channel or as total — the review could not verify which.

**Evidence.** `tests/test_reporting_runs.py` (sections, advisories against `RULES`, current
wording, budgets including a 48,000-montage search); `python -m tit.reporting.generators.<name>` on
Dataset 000 sub-ernie: simulator 0.33 MB, flex-search 0.27 MB (was 7.4 MB), ex-search 0.41 MB.


## 2026-09-28 — Optimiser reports have no checks; a page's references are only what it cites

**Decision.** Ex-search drops its only check, the electrode-current advisory, with its checks table
and section badge, and `RULES["opt"]["electrode_peak_current"]` is deleted (flex-search dropped its
use earlier the same day; the simulator keeps `RULES["sim"]["electrode_peak_current"]`). Methods
paragraphs no longer cite TI-Toolbox itself (Haber 2026) or cite Grossman 2017 for TI as a topic; the
DTI report no longer cites SimNIBS's conductivity mappings (Tuch 2001, Rullmann 2009, Opitz 2011), which
it does not apply. Grossman 2017 stays where the envelope formula behind the shown numbers is named
(simulator, ex-search), the simulator cites only the mapping of the conductivity mode it names
(`vn`/`mc` Opitz 2011, `dir` Tuch 2001 + Rullmann 2009), and Jurcak 2007 only when the named net is a
10-10/10-20 layout. `references.py` keeps only entries some report cites (20 removed).

**Why.** The maintainer asked for ex-search's only check to go, and for a reference to appear only when
a number, threshold, rule or method shown on that page cites it (2026-09-28). The simulator's current
advisories are a separate, pending decision and are unchanged.

**Alternatives rejected.** A fixed reference list per generator — it keeps a reference after its row is
removed. Keeping unused registry entries as a library — nothing reads them.

**Evidence.** `tests/test_reporting_runs.py::test_references_are_exactly_what_the_page_cites`
(all four reports, both directions, from the generators' real output).


## 2026-09-28 — Run reports have no checks; the simulator reports grey matter, not an ROI; only the simulator draws the cap

**Decision.** The simulator report drops its ROI content (newest Analyzer result, ROI mean/max/focality,
the Rampersad 2019 range bar), its electrode-current and brain-current-density advisories and its
software checks (solver, current conservation, field order); `RULES["sim"]`, `common.current_check`,
`rule_check`, `attention_callouts` and the five references only those rules cited (Rampersad 2019,
Huang 2017, Bikson 2016, Antal 2017, Cassarà 2025) are deleted. It leads with the grey-matter envelope's
99.9th percentile and median and the location of its maximum, in MNI through charm's
`Conform2MNI_nonl` read at one voxel (subject-space mm without the warp). Flex-search drops the
nearest-cap overlay and embeds the run's own `roi.png` and `valid_skin_region.png` as WebP;
ex-search drops the cap overlay. The simulator keeps the cap overlay and the dose table.

**Why.** The maintainer asked for these removals and for the grey-matter headline (2026-09-28). The
simulator never sets an ROI, so ROI numbers only appeared after a separate Analyzer run; flex electrodes
are free positions, so a nearest-cap drawing misplaced them.

**Alternatives rejected.** Naming the peak by atlas region — it needs another atlas file read and a
label table per atlas; the MNI coordinate costs one voxel of a warp charm already wrote (0.23 s on
sub-ernie). The centroid of voxels above the 99.9th percentile as the location — on sub-ernie it spreads
22 mm in x and the combined grey/white field puts it in white matter; the maximum is a grey-matter voxel.

**Evidence.** `tests/test_reporting_runs.py` (no checks on any run report, the simulator headline and
peak with and without the warp, flex-search's two embedded figures, no cap on flex/ex);
`python -m tit.reporting.generators.<name>` on Dataset 000 sub-ernie in `idossha/ti-toolbox:v3.0.1`:
simulator 0.32 MB ("0.359 V/m peak envelope in grey matter", maximum 0.485 V/m at MNI (11, 16, -25) mm),
flex-search 0.29 MB, ex-search 0.30 MB.


## 2026-09-28 — PO10 on the 10-10 cap drawing sits on GSN E168, not E159

**Decision.** `resources/amv/10-10.csv` draws PO10 at GSN-256 E168's pixel (1257, 1157), the mirror of
PO9 on E114 (595, 1158) about the midline (Oz x = 925). This supersedes the E159 placement in "Simulator,
flex-search and ex-search reports on the one report layer" above; PO9 on E114 stands.

**Why.** Geometry on the same head: in each subject of Dataset 000 with both nets in
`m2m_<id>/eeg_positions` (CHN, 101, LA; ernie and MNI152 have no GSN-HydroCel-256), SimNIBS's
EEG10-10_UI_Jurak_2007 PO10 is 3.1–3.3 mm from GSN-HydroCel-256 E168 and 22.0–23.1 mm from E159
(6th nearest); PO9 is 6.2–6.4 mm from E114, its nearest.

**Alternatives rejected.** Re-placing the neighbours by the same nearest-electrode rule — the existing
rows follow a mirror-symmetric layout, not nearest electrodes (PO7/PO8 sit on E097/E161, 16.7–20.4 mm
from their nearest E107/E160; P9/P10 on E106/E169, 25–27 mm from E105/E177), and moving them changes
every drawn montage that uses them; that is its own decision.

**Evidence.** A distance script over those `eeg_positions` CSVs (nearest GSN electrode per 10-10 name,
and the rank of the one each drawing row sits on); the ernie simulator report for AF3_PO10_and_AF4_Oz
draws PO10 at the right-hand mirror of the PO9 position.


## 2026-09-30 — Carrier-only (ΔF = 0) controls sum the carriers coherently and record the flag in the run

**Decision.** `SimulationConfig.carrier_only` (default `False`) models a 2-pair montage driven at one
frequency, in phase. `hf_peak`/`hf_sar` then take `coherent=True` (`|E1+E2|`, `|E1+E2|²`), no envelope
field is computed, and `output_fields` may only name `hf_peak`/`hf_sar`. The run writes `carrier_only`
into `documentation/config.json`; the fsaverage projection reads it from there rather than from its own
config. The Simulator exposes it as a per-job checkbox, disabled for mTI rows; the desktop sends the key
only when it is on.

**Why.** Cassarà 2025 Part II p. 8: "coherent field superposition was used for identical frequencies".
The TI worst case `max(|E1+E2|, |E1−E2|)` is reached only because two different frequencies sweep every
relative phase; without a beat it overstates the peak wherever the carriers are more than 90° apart
(|E1| = 1, |E2| = 0.8 at 120°: 1.56 vs 0.92 V/m). "In phase" is the simulation's existing sign
convention (each pair's first electrode +I). Reading the run's own record makes a post-hoc projection
agree with the simulation without the user restating how it was run.

**Alternatives rejected.** An `FsavgMapConfig.carrier_only` flag (the first draft): a post-hoc projection
from the GUI panel or a script that omitted it would silently use the TI formula on a carrier-only run.
Computing `TI_max` as zero: an envelope that does not exist is undefined, not zero, and a zero map would
pass as a result. Allowing mTI: a carrier-only control is defined here for the two-carrier case only.

**Evidence.** `tests/numerical/test_sci07_exposure_channels.py::test_carrier_only_coherent_metrics_match_a_measured_same_frequency_field`
(time-domain reference); `tests/test_fields.py::TestCoherentCarrierOnly`; `tests/test_sim_config.py`,
`tests/test_plan_routes.py::test_validate_sim_reports_carrier_only_errors`, `tests/test_source.py`;
`desktop/tests/unit/simulator-defaults.test.ts`.


## 2026-09-30 — The fsaverage projection is a viewable SimNIBS `.msh`; `.npz` is no longer read

**Decision.** `tit.source.fsaverage` writes each projection as
`<sim>/fsaverage/sub-<id>_sim-<sim>_space-fsaverage<N>_fields.msh` (`PathManager.sim_fsaverage_fields`):
SimNIBS's fsaverage central template (`mesh_io.load_fsaverage_template("central", N)`), lh joined to rh,
one node field per quantity (`TI_max`, `TI_normal`, `hf_peak`, `hf_sar`, float64), plus the Gmsh
`.msh.opt` view — the `join_and_write` layout SimNIBS uses for `fsavg_overlays/<name>_fsavg.msh`.
Provenance (`subject_id`, `simulation`, `carrier_only`, `fields`) goes to a same-stem `.json` sidecar.
`tit.stats.surface` reads the `.msh` with SimNIBS's `mesh_io.read_msh`; the `.npz` cache is neither
written nor read, and old `.npz` files are left on disk. Missing projections are refused by preflight
and by the loader with the re-projection to run. The catalog lists the file as a `fsaverage` mesh,
MNI-space Viewer scenes offer it, and the `fsavg_map` runner reports it as a mesh artifact.

**Why.** The `.npz` was a values-only cache nobody could open; a `.msh` opens in the Viewer and Gmsh
like every other simulation output, and follows SimNIBS's own convention for the same data. The template
shares its face array with the fsaverage sphere `cross_subject_map(..., subsampling_to=N)` resamples
onto, so value `i` is node `i` with no reindexing. Every reader already runs under `simnibs_python`
(`simnibs_python -m tit.stats`, the documented scripting interpreter), so SimNIBS's reader serves
without a hand-written parser.

**Cost.** Disk ~4× (measured [local, SimNIBS 4.6, 4 random float fields]: fsaverage5 2.5 MB vs 0.6 MB
`npz`; fsaverage7 40.6 MB vs 9.9 MB); read 4 ms / 69 ms, negligible beside a permutation run. Projects
with `.npz`-only projections must re-run the fsaverage projection before surface statistics.

**Alternatives rejected.** Keeping a `.npz` fallback in the readers: two formats to test and document
for a cache that re-projects in seconds. Provenance inside the `.msh`: the format has no free metadata
block; extra node fields named after strings would be abuse, and a sidecar is the BIDS idiom. A
hand-written value-only `.msh` reader for SimNIBS-less interpreters: no such reader exists today.

**Revisit if** a reader must run without SimNIBS (e.g. the host server), or projection disk use matters
at fsaverage7 scale.

**Evidence.** `tests/numerical/test_fsaverage_msh.py` (real SimNIBS: morph output index = template vertex
index; lh-then-rh layout; vendored `resources/fsaverage` = template; round trip through
`load_group_surface_data`; Gmsh's own reader sees every field; FreeSurfer's `fsaverage/surf/?h.sphere`
= SimNIBS sphere-7 with sphere-5/6 as its prefix), `tests/test_stats_surface.py::TestLoadGroupSurfaceData`,
`tests/test_jobs_preflight.py::test_stats_fsaverage_space_needs_the_projection`,
`tests/test_viewer_library.py::test_the_fsaverage_projection_is_offered_only_in_mni_scenes`,
`tests/test_catalog_metadata_boundaries.py::test_simulation_detail_lists_the_fsaverage_projection`.


## 2026-09-30 — fsaverage data is `.msh` end to end; surface-stats tables are CSV

**Decision.** A surface cluster-permutation run (`tit/stats/surface.py`) writes `surface_stats.msh`
through the projections' writer (`write_fsaverage_msh`: fsaverage central template, lh then rh) with
node fields `t`, `p`, `sig_mask`, `cluster_id` (0 = none, else the `significant_clusters.csv` id), `r`
for correlation and the mean input field (`mean_field`, or `mean_responders`/`mean_non_responders`),
plus `.msh.opt` and a `surface_stats.json` of the run's settings and subjects. Its non-map data are CSV:
`significant_clusters.csv`, `null_distribution.csv` (one row per permutation) and
`cluster_subject_values.csv` (subject × cluster mean field, long format). `surface_maps.npz` is gone,
old ones are neither read nor deleted, and `render_surface_stats_result` reads the `.msh`. The Results
catalog lists the `.msh` as a mesh and hides its `.opt`; the generic `.npz` kind is removed.

**Why.** Same reason as the projections (entry above): a map people can open beats an archive only
Python reads, and one format for every fsaverage file means one writer, one reader and one test. The
tables go to CSV because their consumers are R and spreadsheets; `cluster_subject_values.csv` is the
export follow-up analyses need, which the `.npz` never carried.

**Cost.** A surface run's map file grows like the projections' (~4×). Old surface runs must be re-run
to get the new files.

**Alternatives rejected.** A per-vertex CSV (the `.msh` is the map; a 20k–330k-row table is neither
viewable nor small). Keeping the null distribution inside the `.msh` (it is not per-vertex).

**Left as is.** `tit/blender/montage_publication.py` hands the scalp geometry to the Blender process
through a temporary `scalp.npz` read by `montage_scene.py` (`allow_pickle=False`). It is an
in-process-pair handoff inside a temp directory, never user data, and Blender's Python has numpy but
not SimNIBS, so `.msh` would need a parser there for no user benefit.

**Evidence.** `tests/numerical/test_fsaverage_msh.py::test_surface_correlation_writes_msh_and_tables_matching_the_inputs`
and `::test_surface_group_comparison_writes_msh_and_tables_matching_the_inputs` (real SimNIBS, scipy,
nilearn: `cluster_id` = CSV ids and sizes, `sig_mask` = `cluster_id > 0`, means and per-subject cluster
means recomputed from the synthetic inputs, null rows = `n_permutations`, two PDFs rendered from the
`.msh`); `tests/test_catalog_group_stats.py::test_detail_of_a_surface_run_lists_the_mesh_and_tables`;
`tests/test_plotting.py::TestRenderFsaverageMap`.

## 2026-10-07 — Users drive jobs from their own agent; jobs record `created_by: "agent"`

**Decision.** The agent plugin gains a second, write-capable MCP server, `ti-toolbox-jobs`
(`agent-plugin/mcp/jobs_server.py`), that submits jobs through the running `tit.server` exactly as
the run pages do (`/api/jobs/groups` per subject, `/api/plan` and `/api/validate` first) and
copies raw scans into `sourcedata/sub-<id>/<modality>/` on the host. Both submit routes accept an
optional `created_by`, restricted to `tit.jobs.spec.CREATED_BY_VALUES`, which gains `agent`;
absent stays `gui`. Contract: `JobSpec.created_by`, `JobGroupRequest.created_by` (additive).

**Why.** Users already have Claude Code or Codex on a subscription login; letting that agent queue
real jobs gives them a natural-language front end without TI-Toolbox handling any AI credential
or shipping an AI service. Going through the job API (not `simnibs_python` in a shell) keeps the
queue, locks, one-job-per-product rule, live job list, outputs and reports identical to app-started
runs. A separate server keeps the read-only knowledge server read-only, so a client can grant one
without the other. Staging is host-side because the raw folder is outside the bind mount.

**Cost.** The job server mirrors the run pages' default configs (Pre-processing, Simulator,
Optimizer flex) by hand; a changed page default must be copied there. Raw-scan modality guesses
are heuristics (DICOM header strings, file names) that the agent must confirm with the user.

**Alternatives rejected.** An embedded agent or server-side LLM route (needs the user's
credentials or our own API keys). Adding write tools to the read-only server (one permission for
two very different risks). A staging route on the server (it cannot see host paths outside the
project).

**Revisit if** page defaults drift from the mirror (move them server-side), or the desktop gains an
"open my agent here" terminal action.

**Evidence.** `tests/test_jobs_routes.py::test_submit_records_who_submitted_defaulting_to_gui`,
`::test_group_records_the_agent_on_every_member`, `::test_submit_rejects_an_unknown_created_by`;
`tests/test_agent_plugin_jobs.py` (fake server per verb, plus
`test_against_the_real_server_jobs_are_recorded_as_agent` over HTTP to the real app);
`agent-plugin/mcp/test_stdio.py::JobsServerStdioTests`.

## 2026-10-07 — Agent jobs need the user's approval; the server runs the approved plan

**Decision.** An agent's direct submission (`created_by: "agent"` on `POST /api/jobs` or
`/api/jobs/groups`) is refused with 403 unless the project setting `agent_auto_submit`
("Agent may submit without approval") is on; it is off by default. The agent proposes instead:
`/api/proposals` stores a plan per project (`code/ti-toolbox/proposals/<id>.json`), plans each
step server-side, and the user approves, edits or rejects it in the app. On approval the server
queues the steps itself: roots at once, dependants when every job of the steps they name has
succeeded, through the same `plan_submission` checks `/api/jobs/groups` makes. A `sim_from_flex`
step is resolved when its flex step has finished, by `resolve_flex_simulation`, which moved from
the agent plugin into `tit.sim.montage_sources` and is served as `GET /api/sim-from-flex`.
Contract (additive): `Settings.agent_auto_submit`, `JobStatus.created_by`, the proposal paths
and schemas, and a `proposal` variant of `JobsWsServerMessage`. Supersedes nothing; extends the
entry above.

**Why.** An agent that queues hours of FEM work, or replaces results, on its own reading of a
request is the failure users fear most; a plan card the user reads (outputs, overwrites, ETA,
the settings in their terms) and approves keeps the user directing the work while the agent does
the typing. The server queues approved steps so the agent need not stay connected for a
multi-hour pipeline. Dependants are deferred, not queued with job-level `after`, because
submission preflight refuses a job whose inputs a predecessor will produce (flex after `pre`)
and a flex result's montage does not exist until the run does. One resolver for flex -> sim
keeps the plugin and the server from choosing different electrodes or currents.

**Cost.** A dependent step's jobs appear in the job list only when they are queued, so the card,
not the list, shows what is still to come. Proposals are never pruned (a few KB each;
**superseded 2026-10-08**: they follow the job retention rule, entry below). The
approval is not a security boundary: the agent's MCP server holds the server token, and anything
with the token can call approve or flip the setting; it binds a cooperating agent that uses the
plugin's tools.

**Alternatives rejected.** Agent-side sequencing with `wait_for_job` then `submit_job` (the
agent must stay connected; a closed laptop lid stops the pipeline). Queuing the whole DAG up
front with `after` (refused by preflight; no montage yet). Cookie-only approval routes (an agent
with the token can mint a cookie, so it adds friction, not protection).

**Revisit if** the token ever stops being a single full-access secret (then approve can require
a user session), or proposals need retention.

**Evidence.** `tests/test_proposals_routes.py` (create/plan, reject, edit then approve, approve
with edits, refusal while a step would overwrite, deferred `sim_from_flex` queued by the server
after a fake flex job, error then `run` retry, failed prerequisite skips its dependant,
malformed proposals); `tests/test_jobs_routes.py::test_an_agent_cannot_submit_until_the_user_allows_it`;
`tests/test_flex_simulation_resolver.py`; `tests/test_agent_plugin_jobs.py` (proposal verbs, and
`test_against_the_real_server_jobs_are_recorded_as_agent`: refused submit -> propose -> approve
over HTTP -> queued as `agent`).

## 2026-10-07 — The Assistant pane: the user's own Claude Code or Codex in a host terminal

**Decision.** The desktop app gains an Assistant page (pinned above System) that runs the user's own
`claude` or `codex` CLI in a host pseudo-terminal, in the session's project folder, with the bundled
`agent-plugin/` attached for that session and `TIT_SERVER_URL`/`TIT_SERVER_TOKEN` of the connected
session in its environment (ARCHITECTURE §6). The preload bridge gains one optional namespace,
`assistant` (`detect`, `start`, `write`, `resize`, `kill`, `onEvent`, `openInTerminal`): 23 → 24
top-level entries (ADR row 14). The renderer names only `"claude" | "codex"`; main decides the
executable, arguments, cwd and environment. Two dependencies: **node-pty 1.1.0** (main, shipped
unpacked) and **@xterm/xterm 6.0.0 + @xterm/addon-fit 0.11.0** (renderer, bundled). The packaged app
carries `agent-plugin/` as an extraResource. This closes the "Users drive jobs from their own agent"
entry's "Revisit if the desktop gains an 'open my agent here' terminal action": the env pair also
replaces `docker inspect` discovery for sessions started here, so native runtimes work. A session
started here is an ordinary agent to the server: it proposes plans and the user approves them on the
Jobs page (entry above), unless the project allows direct submission.

**Flags, as verified on 2026-10-07** (Claude Code 2.1.293, codex-cli 0.155.1, this Mac):
- Claude Code: `--plugin-dir <Resources>/agent-plugin`. `claude --plugin-dir … plugin list --json`
  lists it as `ti-toolbox@inline` (scope `session`) beside an installed `ti-toolbox@ti-toolbox`, and
  `claude --plugin-dir … mcp list` registers `plugin:ti-toolbox:ti-toolbox` and
  `…:ti-toolbox-jobs` once each, both connected: no double registration, and the session gets the
  app's own plugin version (the installed marketplace copy here was 0.2.0, without the job server).
  A plugin MCP server inherits the CLI's environment (an env-dumping server saw both variables).
- Codex: `-c mcp_servers.ti-toolbox.command='python3'`, `….args=['…/mcp/server.py']`, the same two
  for `ti-toolbox-jobs`, `-c mcp_servers.ti-toolbox-jobs.env_vars=['TIT_SERVER_URL','TIT_SERVER_TOKEN']`
  and `-c developer_instructions='…read …/skills/ti-run-pipelines/SKILL.md…'`. `codex … mcp get
  ti-toolbox-jobs --json` parses them (re-run by `assistant.test.ts` when codex is installed);
  `codex … debug prompt-input` shows the instruction in the model input; an env-dumping server saw
  the two variables only with `env_vars` (Codex starts MCP servers with a minimal environment).
- Login state: `claude auth status` and `codex login status` exit 0 signed in, 1 signed out (signed
  out reproduced with an empty `CLAUDE_CONFIG_DIR` / `CODEX_HOME`). Only the exit code is read.

**Why.** The "Users drive jobs" entry let a user's agent drive jobs, but only after a manual plugin install,
a Codex config edit and Docker on the agent's PATH; most users never open a terminal. Running the
CLI on the host keeps the user's own login and our no-credentials rule; the container has neither
the CLI nor the login. Session-only flags leave `~/.claude` and `~/.codex` untouched. node-pty is
the PTY VS Code ships: N-API, so its Node-ABI binary loads in Electron 44 without `electron-rebuild`
(`npmRebuild: false` stays), and its single package carries darwin-arm64 **and** darwin-x64 plus
win32-x64 prebuilds, so the release job's one arm64 macOS runner packages both Mac arches. Linux
compiles it during `npm ci` (verified in `node:22-bookworm`, amd64: `build/Release/pty.node`, a PTY
echo). xterm.js is the standard terminal emulator for the web; the renderer had none (the existing
"Terminal" is the job-log console, §6).

**Cost.** A native module in the package: `files`/`asarUnpack` entries, ~1 MB unpacked on macOS,
2.8 MB on Windows (debug symbols and win32-arm64 excluded). node-pty 1.1.0 publishes the macOS
`spawn-helper` without its executable bit (every spawn failed with `posix_spawnp failed` under
Electron 44); `scripts/fix-node-pty.mjs` restores it at `postinstall`, and `verify-package.mjs`
checks it. The MCP servers still need the host's `python3`. The renderer bundle grows by xterm.

**Security.** A served page can already reach the host through Docker's socket in its container,
but the bridge still narrows the new capability: top-frame sender, loopback server origin, an
existing local project folder, a two-value CLI enum, sizes clamped, input capped at 1 MiB per
write. The token reaches only the CLI's environment (and, for **Open in system terminal** on macOS,
a 0700 script in user data that deletes itself on its first line); it is never an argument or a log
line.

**Alternatives rejected.** `@lydell/node-pty` (per-platform optional packages: npm installs only the
runner's arch, so the x64 Mac app would ship without a binary) and
`@homebridge/node-pty-prebuilt-multiarch` (per-ABI prebuilds tied to Electron releases). Running the
CLI in the container's terminal. Writing MCP entries into the user's CLI configuration. Inlining the
6 KB `ti-run-pipelines` skill into Codex's argv (Windows command-line limit, quoting through
`cmd.exe`); a one-line pointer to the bundled file is enough. Probing `claude plugin list --json`
to skip `--plugin-dir` when a plugin is installed (the session copy already supersedes it without
duplication, and its version matches the app).

**Revisit if** node-pty ships `spawn-helper` executable (delete `fix-node-pty.mjs`), Codex gains a
plugin-directory flag, or a Windows/Linux acceptance run disagrees with the unverified paths below.

**Not verified here.** Windows ConPTY sessions and the `.cmd` shim route through `cmd.exe`, the
Windows and Linux **Open in system terminal** routes, and signing/notarisation of the unpacked
`pty.node`/`spawn-helper` (electron-builder signs Mach-O files in `app.asar.unpacked` with the app;
only the release job has the identity). A Linux package was not built on this Mac.

**Evidence.** `desktop/src/main/assistant.test.ts` (login-shell PATH, detection, exact launch per
CLI, env holds the token and no log does, sessions, a real node-pty run, the installed Codex parsing
the overrides); `desktop/tests/unit/assistant-page.test.tsx` (states);
`desktop/tests/e2e/assistant.spec.ts` (offscreen: a stand-in `claude` started from the page in the
project folder with `--plugin-dir`, the server URL and a token in its environment, typed input
reaching it, exit shown, Codex not installed, no token in `main.log`);
`desktop/tests/e2e/packaged-launch.spec.ts` (the packaged main loads node-pty and runs a PTY);
`desktop/tests/unit/package-runtime.test.ts` and `node scripts/verify-package.mjs` against
`--dir` builds for mac-arm64, mac (x64) and win-unpacked.

## 2026-10-08 — The agent's waits run in the background; it asks before guessing

**Decision.** The job server's `wait_for_approval` is replaced by `watch_proposal`, which returns
only on a proposal's next change (decision, a step reaching a final state, all done), with the
finished steps' output folders, files and log tails. Waits default to 1500 s for Claude Code and
45 s for other clients (`initialize`'s `clientInfo.name`), send `notifications/progress` to the
client's token, and stop on `notifications/cancelled`. Each `tools/call` runs on its own thread.
The Assistant page starts Claude Code with `CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS=5000` unless the
user set it. The `ti-run-pipelines` skill makes the watch the last call of a turn and adds an
ask-first rule for a missing subject, target, run type or goal. Plugin 0.5.0.

**Why.** The frozen chat was Claude Code's automatic backgrounding, not the agent: an MCP call in
the main conversation moves to a background task only after 120 s (`te=120000`, gated by
`tengu_mcp_auto_background`, default on, in the 2.1.294 binary; documented at
code.claude.com/docs/en/mcp), or at once when the user types. `wait_for_approval` returned after
its 50 s default, so the agent re-called it in the foreground indefinitely; the agent's own
`wait_for_job(timeout_s=600)` crossed 120 s and became the "MCP task" that worked. MCP
task-augmented calls (`execution.taskSupport`) exist in the binary but behind `tengu_mcp_tasks`
(default off). A stub server under `claude -p` with `CLAUDE_AUTO_BACKGROUND_TASKS=1` and a 3 s
threshold showed the move after 3 s, a progress token on every call, the turn ending, the result
waking the agent, and the agent's next call arriving while the first still ran — which a
single-threaded server would have held up for the whole wait. codex-cli 0.155.1 ran the same
calls in sequence inside the turn (its per-tool timeout is 60 s), so Codex gets a short wait and
a "say status" turn end.

**Alternatives rejected.** MCP tasks (off behind a flag; a task store for one wait). A
`run_in_background` Bash watcher script (permission prompts, plugin path and token plumbing).
Polling with short waits (a foreground call per poll, the observed freeze). Setting
`CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS` globally (outside the app's reach; documented instead).

**Evidence.** `tests/test_agent_plugin_jobs.py` (`watch_proposal` once per change, rejection, the
per-client budget, and over the real stdio entry point: a pending watch does not block
`get_proposal`, progress carries the client's token, cancel ends it);
`desktop/src/main/assistant.test.ts` (the launch environment).

## 2026-10-08 — The Assistant terminal draws with WebGL and fits its card exactly

**Decision.** The Assistant pane loads **@xterm/addon-webgl 0.19.0** (falling back to xterm's DOM
renderer when WebGL is unavailable or its context is lost) and **@xterm/addon-web-links 0.12.0**
(printed http(s) links open through the existing `openExternal`; no bridge entry, still 24). The
terminal's host has no padding (the card has it), the page keeps a fixed height below 1140 px, and
xterm opens only after the mono font has loaded. ANSI colours are GitHub's light and dark terminal
palettes, `minimumContrastRatio` is 4.5, and the terminal follows `<html data-theme>` and the OS
scheme rather than the theme store.

**Why.** Measured on the previous page (e2e stand-in, 2026-10-08): FitAddon reads its host's
computed height, which with `box-sizing: border-box` included the host's 16 px padding, so at
1280×900 it fitted 49 rows (735 px) into 726 px of content and the last row's lower half sat under
the card's clipped edge — the cut-off status line. Below 1140 px `.page-layout { height: auto }`
let the page grow to its content: at 1024×680 the terminal was 128 rows, 2050 px tall, the shell
scrolled 1414 px and the CLI drew its status line under the jobs rail. The DOM renderer draws
block and box characters with the font; the app bundles only Plex Mono's Latin subset, so the
logo's quadrants came from a fallback font with gaps between cells (the broken "▘▘" fragments).
xterm's default white and bright white were invisible on the light theme.

**Alternatives rejected.** The DOM renderer with a font that has block glyphs (cells still do not
join at a line height above 1, and Claude Code's symbols still fall back); the canvas renderer
addon (no release for xterm 6); a link provider for file paths (`openPath` maps server paths; a
host-path open needs a new bridge entry, and the budget is frozen at 24); `screenReaderMode` to make
the text testable (an always-on live region for a full-screen TUI) instead of an e2e-only handle.

**Evidence.** `desktop/tests/e2e/assistant.spec.ts` "the terminal's rows fit the card exactly…".

\n
## 2026-10-08 — The Assistant starts at Low effort, and the user can pick effort and model

**Decision.** `assistant.start` and `assistant.openInTerminal` take an optional second payload,
`{ effort?, model? }`, enums only — a change to a frozen bridge entry, not a new one (the budget
stays 24). Effort is `low` (default, "Low (default)"), `medium`, `high` or `default` ("My CLI
default": no flag); model is `default`, `opus`, `sonnet`, `haiku`, `fable` for Claude Code and only
`default` for Codex. Main validates against an allowlist (anything else is `Untrusted assistant
request.`) and builds the argv: Claude Code `--effort <level>` and `--model <alias>`, Codex
`-c model_reasoning_effort="<level>"`; the system-terminal script gets the same flags because it
runs the same launch. The Claude Code default is `--model sonnet`, Codex keeps its own model. The page remembers the choice per CLI in `localStorage` (like the execution
preferences), applies it on the next Start/Restart and says "Applies on restart" while a running
session differs. The menus stop at High.

**Why.** The maintainer asked for a visible control with Low effort (and Sonnet for Claude Code) as the
default: proposing a job plan does not need the slowest, most plan-limit-hungry setting. Verified 2026-10-08 on
Claude Code 2.1.294 and codex-cli 0.155.1: `claude --effort bogus` only warns ("Valid values: low,
medium, high, xhigh, max") and carries on with the default, so the allowlist is ours; `--model opus|
sonnet|haiku|fable` each started a session on the latest model of that family
(`claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5`, `claude-fable-5-1`); `codex debug
models` lists `low, medium, high, xhigh, max` as supported reasoning levels (`xhigh` on every
model, `max` not on gpt-5.5) and does not reject an unknown value at parse time.

**Alternatives rejected.** Free-text model or effort (a renderer-chosen argument is exactly what
§6 forbids); a Codex model menu (its models are an account-dependent catalog with no stable
aliases); `xhigh`/`max` in the menu (not on every Codex model; `/effort` reaches them in-session);
writing the setting into `~/.claude/settings.json` or `~/.codex/config.toml` (persistent side
effects outside the app); a new bridge entry (budget).

**Evidence.** `desktop/src/main/assistant.test.ts` "session options" (argv per CLI and option,
defaults, rejected values); `desktop/tests/unit/assistant-page.test.tsx` (persistence, hint);
`desktop/tests/e2e/assistant.spec.ts` (the stand-in receives `--effort low --model sonnet` by default and then
the chosen flags; the header fits at 1024 and 1440).

## 2026-10-08 — The run pages' defaults are one server table; agents send only what they chose

**Decision.** `tit/server/app_defaults.py` `APP_DEFAULTS` holds, per job kind, what the
Pre-processing, Simulator and Optimizer pages start with where it differs from or adds to the
config class's own defaults (`pre`: DICOM conversion, FastSurfer, charm, skip existing,
FreeSurfer subregions; `sim`: `map_to_fsavg` off plus the two `default_factory` values the schema
cannot carry; `flex*`: goal, field, 1 mA, the 8×8 mm ellipse and the solver settings, focality goal
and threshold settings for `flex_adaptive`/`flex_pareto`; `ex`: 0.2 mA steps, 1.6 mA channel
limit). `dev/build_schema.py` writes it into `config.schema.json` as `x-app-defaults`, served by
`GET /api/schema`; the pages render once that document has loaded and build their forms from it.
The server fills it into any config sent with `created_by: "agent"` (validate, plan, preflight,
jobs, groups) and into every proposal step. The agent plugin's `FLEX_UI_DEFAULTS`,
`PRE_UI_DEFAULTS`, `SIM_UI_DEFAULTS` and `_with_app_defaults` are deleted. A frozen-surface change
(`contracts/`): additive, and absent `created_by` or another creator behaves as before.

**Why.** The plugin carried a hand copy of the renderer's literals ("move server-side if they start
drifting"), and the renderer its own; three copies of one fact.

**Alternatives rejected.** A `GET /api/defaults/{kind}` route (the schema document is already
served, cached and mocked, and is where a form's other defaults come from); bundling the generated
JSON into the renderer (a 145 kB import for a few values, and not what the server serves);
keeping a renderer fallback while the schema loads (a second copy); filling defaults for every
creator (a script that omits a field means the dataclass default).

**Evidence.** `desktop/tests/unit/app-defaults.test.ts` (each page's starting values equal the
literals it had at 07ee0ac0); `tests/test_jobs_routes.py::test_an_agents_config_gets_the_run_pages_defaults`;
`tests/test_agent_plugin_jobs.py` (the plugin sends only the agent's fields; against the real app
the job's spec carries the page default).

## 2026-10-08 — Region lookup and its ROIs are served; the picker keeps one shared rule

**Decision.** `GET /api/catalog/regions?subject=&q=` (`tit.catalog.find_regions`) finds the
subject's atlas regions whose names hold every word of the query (side words ignored) and returns,
per atlas, the matches and ready `FlexConfig` ROIs `rois.all|left|right` built by
`tit.catalog.region_roi`. The agent plugin's `find_regions` passes it through (it only remembers
region names for a proposal's "Target: …" note; **superseded 2026-10-08**, the server names a
step's target); its own atlas walk, side split and ROI builder are
deleted. The desktop's `roiToConfig` keeps building the picker's ROI in TypeScript, and
`tests/fixtures/region_rois.json` drives both implementations (`tests/test_region_rois.py`,
`desktop/tests/unit/roi-region-table.test.ts`). Additive contract path and schema (`RegionMatch`).

**Why.** The plugin rebuilt the renderer's ROI rule by hand. The picker cannot simply call the
server instead: it builds the ROI from an arbitrary chip selection (not a name query) on every
click for the live plan and cost, synchronously, alongside spherical and mask modes that have no
server counterpart; a request per click would make plan building async for no new truth. The rule
itself is four lines, so one table both must pass is the smaller single source.

**Alternatives rejected.** A server route that builds an ROI from a selection, called by the picker
(async plan building, a round trip per click); generating the TypeScript from Python (a code
generator for four lines).

**Evidence.** `tests/test_region_rois.py` (shared table, search, route 200/404/422);
`desktop/tests/unit/roi-region-table.test.ts`; `tests/test_agent_plugin_jobs.py` (passthrough and
the proposal note).

## 2026-10-08 — One electrode-pairing rule for a flex-search result

**Decision.** Every path that turns a finished flex-search run into a montage pairs its electrodes
with `tit.catalog.pair_by_channel` — the optimiser's `[channel, array]` per electrode
(`_save_optimized_positions` in `resources/map-electrodes/tes_flex_optimization.py`, carried into
`electrode_mapping_<net>.json` by the Hungarian mapping), consecutive only when that record is
absent or unusable — and keeps every channel. `resolve_flex_montage` (used by `/api/plan`'s flex
montage sources and `/api/catalog/flex-runs/{run}/mapping`) reads its pairs through the catalog's
readers (`flex_optimized_pairs`, `read_flex_mapping`); `resolve_flex_simulation` (the agent's
`sim_from_flex` and `GET /api/sim-from-flex`) builds its montage through `resolve_flex_montage`,
which reads a net the run is already mapped to instead of re-mapping it and rewriting the cache.
Wire shapes are unchanged.

**Why.** `resolve_flex_montage` paired the first four electrodes consecutively while the catalog
(what the Simulator page shows) paired by channel, so a record listed out of channel order gave
`/api/plan` and the agent different electrodes than the page, and an mTI run lost its third and
fourth channel there. The optimiser writes channel-major order today, so results produced by
TI-Toolbox's own flex-search do not move; only out-of-order records and mTI runs did.

**Alternatives rejected.** Consecutive pairing everywhere (ignores what the optimiser recorded);
re-mapping on every request (rewrote the cache the catalog reads and repeated the assignment).

**Evidence.** `tests/test_flex_simulation_resolver.py` (an out-of-order fixture: catalog,
`resolve_flex_montage` optimized and mapped, and `resolve_flex_simulation` agree; a cached net is
read with the mapping refused; a new net is mapped once, then read);
`tests/test_montage_sources.py`, `tests/test_montage_source_safety.py`.

## 2026-10-08 — A job may not write outside the project

**Decision.** `tit.server.routes.plan.plan` refuses (422) a plan whose job output folder resolves
outside the project, and `check_overwrite_permission` now plans every submission, `overwrite` or
not, so `/api/jobs`, `/api/jobs/groups`, reruns and approved proposal steps are refused the same
way; a proposal step shows it as a planning error and cannot be approved. Contract: documented
422s, no shape change.

**Why.** An absolute `FlexConfig.output_folder` (or `AnalyzerConfig.output_dir`, a blender
`output_dir`, or a name with `../`) let a job — an agent's in particular — write anywhere the
container can, and `overwrite: true` skipped the only planning step submission made. The plan
already resolves each job's destination for every kind, so one check there covers every field.
The desktop's run pages send only folders the server resolved under the project (the Optimizer
plans with `output_folder: null` and joins the run name to the folder it gets back).

**Alternatives rejected.** Checking each path field per kind (a new field would slip through);
rejecting every absolute folder (the Optimizer's own submissions are absolute paths inside the
project).

**Evidence.** `tests/test_output_jail.py` (plan, both submit routes with `overwrite: true`, a
climbing name, a proposal dry run and approval).

## 2026-10-08 — Region search covers the shipped MNI atlases; their names come from the manifest

**Decision.** `tit.catalog.find_regions` (`GET /api/catalog/regions`, the agent's `find_regions`)
searches the subject's own atlases and then the MNI volume atlases the Optimizer's ROI picker
offers (`atlases(..., space="mni", kind="subcortical")`); each entry carries `space`, and an MNI
entry's ROIs are the `SubcorticalROI` with `atlas_space: "mni"` the picker builds
(`tests/fixtures/region_rois.json` gains that case). `tit.atlas.segstats.resolve_lut_for_atlas`
names a shipped MNI atlas's labels from the table `resources/atlas/manifest.json` lists for it
(`manifest_lut`, the lookup `tit.opt.roi_spec._find_volume_lut` already made), and a region cache
(`<atlas>_labels.txt`) for such an atlas records that table (`# lut <name>`) so one named before is
rebuilt once. Contract: `RegionMatch.space` (additive).

**Why.** An agent could not target what the picker offers in MNI space (CIT168 nuclei, MASSP,
Harvard-Oxford). Searching them exposed a picker bug: the Glasser, Schaefer and MASSP tables are
not `{stem}_LUT.txt`, so their labels were named from FreeSurfer's table (Glasser label 1 read
"Left-Cerebral-Exterior", Schaefer label 10 "Left-Thalamus"); a name search would have handed an
agent a cortical parcel for "thalamus".

**Alternatives rejected.** MNI search behind a flag (the agent cannot know to ask);
deleting stale caches at startup (the image's resources may be read-only, and a cache that names
its table is self-checking).

**Evidence.** `tests/test_region_rois.py` (shared table incl. the MNI case; subject atlases first,
then MNI with `space`); `tests/test_atlas_segstats.py::TestManifestNamedLut` (the manifest table
names a shipped atlas; a cache named from another table is rebuilt once).

## 2026-10-08 — The kind -> config class table is served; the plugin's copy is deleted

**Decision.** `dev/build_schema.py` writes `x-kind-classes` (`SIMPLE_KIND_CLASS` plus
`AMBIGUOUS_KIND_DEFAULT` from `tit.server.routes.validate`) into `config.schema.json`, which
`GET /api/schema` serves; the agent plugin's `get_config_schema` resolves a kind through it and
its `SCHEMA_CLASS` dict is gone. Additive contract key.

**Why.** The plugin's table was a hand copy of the server's (nine of fourteen kinds), the same
drift the run-page defaults had before `x-app-defaults`.

**Alternatives rejected.** `get_config_schema` sending the kind to a new route (the schema
document is already fetched for the `$defs` and the defaults); keeping the copy with a sync test
(two tables and a test instead of one table).

**Evidence.** `tests/test_config_schema.py::TestBuildSchemaScript::test_build_schema_serves_the_servers_kind_to_class_table`;
`tests/test_agent_plugin_jobs.py::test_against_the_real_server_jobs_are_recorded_as_agent`
(`get_config_schema(kind="flex_adaptive")` -> `FlexConfig` over HTTP).

## 2026-10-08 — A proposal step's plan reports lock waits

**Decision.** `tit.server.proposals._plan_step` copies the plan route's `lock_conflicts` into the
step's plan (`ProposalStepPlan.lock_conflicts`, additive), so `propose_pipeline`'s dry run names
the running jobs a step would queue behind, as `plan_job` does. **Why.** The step already called
`plan()`, which computes them; dropping them made the dry run say less than `plan_job`.
**Alternatives rejected.** A second lock query in the proposal engine (two code paths for one
answer). **Evidence.** `tests/test_proposals_routes.py::test_a_dry_run_names_the_running_job_a_step_would_wait_for`;
`tests/test_agent_plugin_jobs.py::test_propose_pipeline_reports_the_lock_waits_its_dry_run_found`.

## 2026-10-08 — Finished proposals follow the job registry's retention rule

**Decision.** Jobs are pruned (terminal ones older than 30 days or beyond the newest 200, when the
job manager starts), so proposals are too, by the same rule: `tit.jobs.registry.expired` is the one
selector, `JobRegistry.prune` and `tit.server.proposals.prune` both call it, and the proposal
watcher prunes finished (succeeded, rejected, failed) plans when it starts; pending and running
plans are kept whatever their age. Supersedes the "Proposals are never pruned" cost line of
"Agent jobs need the user's approval; the server runs the approved plan" (2026-10-07). No
contract change.

**Why.** A deliberate parity decision: a plan's card links its jobs, so keeping the plan after
its jobs are gone leaves a card of lost steps, and dropping it earlier loses the record of what
was approved while its jobs still show.

**Alternatives rejected.** Keeping proposals forever (they outlive the jobs they describe); a
separate proposal retention setting (a second rule for one history).

**Evidence.** `tests/test_proposals_routes.py::test_finished_plans_are_pruned_by_the_job_registrys_rule`;
`tests/test_jobs_registry.py::test_registry_prune_keeps_running_and_recent_terminal`,
`::test_registry_prune_keep_count` (unchanged, through the shared selector).

## 2026-10-08 — The plugin's MCP servers run `${TIT_PYTHON:-python3}`

**Decision.** `agent-plugin/.mcp.json` starts both servers with `"command": "${TIT_PYTHON:-python3}"`.
The desktop's Assistant page resolves the interpreter in main (`findPython` in
`desktop/src/main/assistant.ts`: `python3` on macOS/Linux; `py`, then `python`, then `python3` on
Windows) on the session's PATH and passes it as `TIT_PYTHON` to Claude Code (a value the user set
wins) and as `mcp_servers.*.command` to Codex; with none found the launch keeps `python3`. A
marketplace install on Windows needs `setx TIT_PYTHON py` once (plugin README, AI Assistant wiki
page).

**Why.** Windows has no `python3` unless the Microsoft Store alias is installed (python.org gives
`py` and `python`), so the plugin's servers failed to start there. Claude Code's `.mcp.json` has no
per-platform command (plugins reference, checked 2026-10-08) but expands `${VAR:-default}` in
`command`; verified with Claude Code 2.1.295: `claude --plugin-dir agent-plugin mcp list` runs
`python3` unset, `/usr/bin/python3` with `TIT_PYTHON=/usr/bin/python3`, and reports ENOENT for a
bad value.

**Alternatives rejected.** A launcher script (a `.py` cannot be spawned directly on Windows and a
`.cmd`/`.sh` pair is two shims for one variable); `"command": "python"` (absent on macOS and most
Linux); a `userConfig` prompt (every user answers a question only Windows needs).

**Evidence.** `desktop/src/main/assistant.test.ts` ("finds the plugin's Python…", "hands the
plugin's servers the resolved Python…"); `claude plugin validate agent-plugin`.

## 2026-10-08 — Paths the Assistant's CLI prints are links, opened only inside the project folder

**Decision.** `assistant.openPath(path)` is a new method of the existing `assistant` bridge
namespace (frozen surface; the top-level budget stays 24), and `assistant.start` now also returns
`cwd`, the session's host project folder. The Assistant terminal registers an xterm link provider
(`pages/assistant/pathLinks.ts`) that underlines, on hover, absolute paths inside that folder and
relative ones starting `./`, `../`, `derivatives/`, `sourcedata/`, `code/`, `rawdata/` or
`sub-<id>/`. A click sends the printed text to main, which takes a string of at most 4096
characters with no NUL, resolves it against the project folder (`path.resolve`), resolves symlinks
on both sides (`realpath`), requires the result to exist and to lie inside the folder's real path
(`relative` neither absolute nor starting with a `..` segment), and then reveals a file in
Finder/Explorer (`shell.showItemInFolder`) or opens a folder (`shell.openPath`; a macOS `.app`
bundle, a folder `openPath` would launch, is revealed instead). The same
loopback-session rule as `start` applies; an automated run (`mayShowSystemUi` false) validates and
opens nothing. A refusal comes back as `{ ok: false, error }` and the page shows it as a toast.

**Why.** The CLI's answers name the outputs it made (`derivatives/SimNIBS/sub-CHN/flex-search/…`),
and the user's next act is to look at them. The app-wide `openPath`/`showItemInFolder` cannot take
these: they map *container* paths to host paths, and a CLI on the host prints host paths, often
relative to its cwd. Revealing rather than opening a file keeps a click from launching whatever
the OS associates with `.json` or `.nii.gz` (and keeps TetraVox scenes going through the Viewer,
decision 2026-09-22).

**Alternatives rejected.** Linking every absolute path and letting main refuse (underlines `/etc`
and `~/.claude` paths that can only fail); a second `WebLinksAddon` with a path regex (it drops
every match that is not a URL); the renderer resolving the path itself (a served page must not
decide what a host shell call touches); a new top-level bridge entry (budget); opening files with
their default application (an arbitrary associated program per click).

**Evidence.** `desktop/src/main/assistant.test.ts` "a printed path, checked against the project
folder" (absolute, relative, `./`, symlinked project folder; `..`, absolute outside, symlink
escape, prefix sibling, missing, non-strings); `desktop/tests/unit/assistant-path-links.test.ts`
(which printed paths match, Windows case and separators, link columns after wide characters on a
real xterm buffer, a path soft-wrapped over three rows linked whole from each of them); `desktop/tests/e2e/assistant.spec.ts` "a project path the CLI prints is a link
…" (hover pointer on project paths only, the missing-file toast, main's refusals).

## 2026-10-08 — Linux "Open in system terminal" tries the common terminals, not one link

**Decision.** On Linux the Assistant's system-terminal launch runs the first of `$TERMINAL`,
`x-terminal-emulator`, `gnome-terminal`, `konsole`, `xfce4-terminal`, `kitty`, `alacritty`, `xterm`
found on the login-shell `PATH` (`linuxTerminalCommand` in `desktop/src/main/assistant.ts`), with
that terminal's own flags: `--working-directory=<dir> --` (gnome-terminal), `--workdir <dir> -e`
(konsole), `--working-directory=<dir> -x` (xfce4-terminal), `--directory <dir>` (kitty),
`--working-directory <dir> -e` (alacritty), and `-e` for xterm, Debian's alternatives link and any
`$TERMINAL` not in the list (a listed one named by path gets its own flags). The CLI and its
arguments follow as argv, never a shell string; the spawn's cwd covers terminals with no directory
flag. None found is an error naming what to install.

**Why.** Only Debian-family systems have `x-terminal-emulator`; on Fedora, Arch or a KDE/Xfce
desktop the button failed silently (the spawn's error went only to the log).

**Alternatives rejected.** `xdg-terminal-exec` (not installed on most distributions yet); a
`sh -c` command string (needs quoting of every argument for no gain — each terminal takes argv);
asking the user for a terminal in Settings (a preference for what `$TERMINAL` already says).

**Evidence.** `desktop/src/main/assistant.test.ts` "Linux system terminal" (argv per terminal with
a mocked lookup, the order, `$TERMINAL` known/unknown/by path, none found). Not exercised on a
Linux desktop.

## 2026-10-08 — A plan step is edited in full on its own run page ("Open in form")

**Decision.** The plan card's inline editor keeps the few fields people change most (subjects,
run name, current or currents, replace existing output) and the config JSON, now on the run
pages' own `Field`, `NumberInput`, `Checkbox` and `Button` components with its actions in one
footer. Its **Open in form** navigates to the step's run page — Pre-processing (`pre`), Simulator
(`sim`, `sim_from_flex`), Optimizer (`flex`, `flex_adaptive`, `flex_pareto`, `ex`, `mex`) — with the
step (and anything typed in the editor) in the router state. The page sets its own draft aside,
loads the step with its config→form mapping (`preStepValues`, `simulator/planStep.ts`,
`optimizer/planStep.ts`: the inverses of `buildSimulationConfig`, `buildFlexConfig`,
`buildExConfig`/`buildMExConfig` and `roiToConfig`, an atlas found in the subject's catalog by
its path), shows an "Editing plan step" banner, and swaps Run for **Save to plan** (and ⌘⏎), which
builds the step's edit through the page's own builder over the step's config (fields the form does
not show are kept) and sends the existing `PATCH /api/proposals/{id}/steps/{step_id}`; Cancel
restores the draft. A `sim_from_flex` step whose flex step has not run is a Flex-result row naming
that run (`SelectedRow.planFlexStep`): its placement and currents can be set, "the run's own"
when left alone. The form is refused, with the reason, when it would change the step's kind (the
route edits config and subjects only) or say different settings per subject (a step is one config
for all its subjects). Pending plans also show on the Overview, one line each with Review.

**Why.** The card could change a run name and a current; everything else (a target, electrodes,
solver settings, stages) meant editing raw JSON or rejecting the plan. The run pages already are
the forms for those configs, with their validation, pickers and plan preview.

**Alternatives rejected.** A full form inside the card (a second implementation of every run page
that would drift from them); a new "draft step" server route (the step-edit route already
re-plans); changing a step's kind from the form (a different step; the agent proposes a new plan);
fanning a step out to per-subject configs (a proposal step has one config by contract).

**Evidence.** `desktop/tests/unit/plan-step-form.test.ts` (each inverse undoes its builder; a
saved step keeps unknown fields and its kind; refusals); `desktop/tests/unit/proposal-card.test.tsx`
(footer actions, Open in form's route and state); `desktop/tests/e2e/proposals.spec.ts` (Optimizer,
Simulator and Pre-processing save flows, the 1024 px editor fit, the Overview notice, and a
two-step plan run to done against the mock, which now queues dependent steps like `_advance`).

## 2026-10-08 — The server names a proposal step's target; the plugin's region memory is gone

**Decision.** `tit.server.proposals._plan_step` sets `plan.target` for flex, ex and mex steps from
`tit.opt.roi_spec.config_target(config)`: a `SubcorticalROI`/`AtlasROI`'s labels through
`region_name` (a volume label from the atlas's colour table, a shipped MNI atlas's from its
manifest table; an `.annot` label from its colortable, `lh.insula`), a `SphericalROI`'s centres
and radii, an ex/mex config's ROI CSV names and `roi_atlas` regions; the bare label when an atlas
cannot be read. The plan card's Target row shows it, falling back to the label ids. The flex/ex
reports' `roi_summary` names its regions through the same `region_name` (its `_local_atlas` and
`_annot_region` helpers are gone). The agent plugin's `_REGION_NAMES` memory and the
"Target: …" step note it wrote are deleted; `propose_pipeline`'s step summaries carry `target`.
Contract: `ProposalStepPlan.target` (additive). Supersedes the "it only remembers region names for
a proposal's 'Target: …' note" clause of "Region lookup and its ROIs are served" (2026-10-08).

**Why.** Only an ROI the plugin had seen from `find_regions` in the same session was named; an ROI
the agent wrote itself, one edited on the card or in Open in form, or one from a restarted plugin
showed label ids. The server already reads every atlas the step names when it plans it.

**Alternatives rejected.** Keeping the plugin memory and adding a server fallback (two sources of
one name); naming in the renderer (it would need every atlas's colour table client-side);
storing names in the step's config (not a `FlexConfig` field; it would drift on edit).

**Evidence.** `tests/test_roi_target.py` (authored LUT, manifest table and colortable; spheres;
ex CSVs; unreadable atlases); `tests/test_proposals_routes.py::test_a_step_plan_names_its_target_from_the_atlas`;
`tests/test_agent_plugin_jobs.py::test_propose_pipeline_reports_the_target_the_server_named`;
`tests/test_reporting_runs.py` (report names unchanged); `desktop/tests/unit/proposal-card.test.tsx`
"names the target the server resolved…".

## 2026-10-08 — Region search matches whole words of a name

**Decision.** `tit.catalog.find_regions` (`GET /api/catalog/regions`, the agent's `find_regions`)
matches a region when every query word is a whole word of its name — split on non-alphanumerics,
case-insensitive, the name's side words `left/right/lh/rh/l/r` dropped — or when the query's words
joined are one word of it (`_name_matches`). The query's own side words are ignored as before.
`tests/fixtures/region_rois.json` gains a `search` table (Hypothalamus the negative case). The
Optimizer's region list keeps the substring filter every `SelectionList` shares.

**Why.** The old rule tested each word as a substring of the name with punctuation removed, so
"thalamus" found "Hypothalamus" and an agent asked for the thalamus targeted both.

**Alternatives rejected.** Exact whole-name matching (misses "Left-Thalamus-Proper" and
"ctx-lh-precuneus"); applying the rule to the picker's filter (it filters as the user types, where
"thal" must already show the thalamus — a different purpose); a fuzzy matcher (a new dependency
and a score threshold to tune). Known cost: "frontal" alone no longer finds DK's one-word
"superiorfrontal" (the agent searches again with the full name).

**Evidence.** `tests/test_region_rois.py::test_find_regions_matches_whole_words_of_a_name` (the
table's `search` cases; red on the old rule for Hypothalamus and superiorfrontal).

## 2026-10-09 — TI-Toolbox announces its own new releases

**Amended 2026-12-24:** when GitHub is asked, how often the popup returns, and what it shows (see that entry).

**Decision.** The desktop app checks for a newer TI-Toolbox itself. Main
(`desktop/src/main/updates.ts`) GETs `https://api.github.com/repos/idossha/TI-Toolbox/releases/latest`
(a `User-Agent`, a 10 s timeout, no token), ignores drafts and prereleases, compares the tag without
its `v` to `app.getVersion()`, keeps the answer for the process lifetime, and never rejects:
`{current, latest, available, url, error, prompt}`, `url` being the release's `html_url`. One
optional bridge entry, `checkAppUpdate(force?)`, brings the preload budget to 25 (ARCHITECTURE §5);
`force` is Settings ▸ Updates' **Check again**. `prompt` is true on one answer per process, so the
load popup ("TI-Toolbox X is available (you have Y)", **Download** / **Later**) shows once per
session although the window reloads on every project switch. The nav rail's footer always shows
the version (browser sessions: the server's `tit_version`; no check) with an accent dot when an
update is out, linking to Settings ▸ Updates (on the project home, where Settings is unreachable,
to the release page). Help ▸ About shows the same card. Checks run only in packaged apps and never
with `TIT_E2E_TOKEN`/`TIT_E2E_OFFSCREEN`; `TIT_UPDATE_CHECK=1|0` forces them on or off and
`TIT_UPDATE_FEED_URL` replaces the feed. TetraVox's version comparison moved here
(`compareVersions`) instead of a second copy.

**Why.** Help ▸ About said update checks "aren't wired up yet", so users learned of releases only by
visiting GitHub. Updating is installing the new desktop installer, which then fetches its matching
image itself (`stack.ts`), so the notice only has to point at the release page.

**Alternatives rejected.** electron-updater auto-install (a new dependency, code-signed update
feeds per platform, and a silent swap of the app under a running job); a server-side check through
`tit.server` (the browser session has no installer to update, and the image is not what the user
installs); "Skip this version" in `localStorage` (each project origin, `app://launcher` and
`http://127.0.0.1:<port>`, has its own storage, so the skip would not hold — deferred until a user
asks); a `dismissed` flag via a second bridge entry (main's `prompt` already gives once per session).

**Evidence.** `desktop/src/main/updates.test.ts`; `desktop/tests/unit/app-update.test.tsx`;
`desktop/tests/e2e/app-update.spec.ts` (fixture feed, popup once, nav label, Settings ▸ Updates);
`desktop/tests/e2e/smoke.spec.ts` (bridge keys); `desktop/tests/e2e/help.spec.ts` (About card).

## 2026-10-16 — EEG caps panel: warp MNI caps onto an existing head model; inspect nets

**Superseded 2026-10-20** for the "outdated" status only (see the 2026-10-20 entry).

**Decision.** A new optional panel, `caps` (Settings ▸ Extensions ▸ EEG caps), lists the MNI caps
the image ships plus the project's own (`code/ti-toolbox/eeg_caps/`), shows which are on the
selected subject and which are older than their source, and applies chosen caps by doing what charm
does at the end of a build: crop `m2m_<id>/<id>.msh` to skin (tag 1005) and call SimNIBS
`warp_coordinates(..., "mni2subject", ..., skin_tag=1005)` into `m2m_<id>/eeg_positions/`
(`tit/caps.py`, `tit/server/routes/caps.py`, ARCHITECTURE §8). Below it, the chosen net is drawn on
the subject's scalp (the shared `ScenePane`, read-only markers) with a sortable table of
nearest-neighbour spacing and scalp distance, a warning for pairs closer than 2 mm or duplicate
labels, and an optional second net for comparison (nearest label and distance per electrode). Four
additive routes under the new `caps` tag (ADR row 7: contract first, `contracts/CHANGES.md`).

**Why.** A head model built before a cap was added or corrected (GSN-HydroCel-128 and the BioSemi
caps were moved into MNI space on 2026-10-16, 6361c2b2) keeps the old net until charm is re-run,
which rebuilds the whole head. Warping one cap measured 2.4 s plus a 0.8 s mesh read on ernie in the
container, so a synchronous request is the honest unit. The inspection exists because the broken
cap's failure was silent: re-warping the image's pre-fix GSN-HydroCel-128 onto ernie gives 171 pairs
under 2 mm among 19 electrodes [measured, `tit.caps.net_stats`, v3.1.0 image, 2026-10-16], while the
corrected file gives none (`tests/numerical/test_caps_warp_realdata.py`).

**Alternatives rejected.** A `caps` job kind (queue, lock and job record for a seconds-long write);
re-running charm (minutes, and it replaces the head model); a 10-10 equivalence table for the
comparison (EGI's table covers only the GSN nets; nearest label on the same head answers the same
question for every pair of nets); a content hash per warped cap for "outdated" (mtime is enough to
prompt a re-apply; an image rebuild marking every charm-era cap outdated is the known cost).

**Evidence.** `tests/test_caps.py` (synthetic spacing/collapse/duplicates, cap-file validation,
routes: auth, 409 then `overwrite`, unknown and traversing names refused, upload limits);
`tests/numerical/test_caps_warp_realdata.py` (re-warp equals charm's own `EEG10-10_UI_Jurak_2007`
on ernie, max shift 0.0000 mm over 76 electrodes; scalp distance ≤ 1.443 mm);
`desktop/tests/unit/caps-panel.test.ts`; `desktop/tests/e2e/caps.spec.ts`.

## 2026-10-20 — EEG caps panel: no "outdated" status

**Decision.** A cap row's status is only **on subject** / **not on subject**, with the subject
copy's mtime shown as its **Applied** date; `CapStatus` drops `source_mtime` and `outdated`. Cap names
show without `.csv`, as every other net picker shows a net. Supersedes the mtime "outdated" status of
the 2026-10-16 entry above.

**Why.** The image build touches every source file, so after any image update every cap a subject
already had read "outdated" — a warning on every row is no warning. The collapsed/duplicate
electrode warning of the inspection is what flags a cap that is actually wrong.

**Alternatives rejected.** A content hash recorded per warped cap (a sidecar per net for a
status nobody needs once the inspection flags bad caps).

**Evidence.** `desktop/tests/unit/caps-panel.test.ts`; `desktop/tests/e2e/caps.spec.ts`.

## 2026-10-20 — EEG caps panel: a cap's source says TI-Toolbox or SimNIBS; compact table and (i) help

**Decision.** `CapStatus.source` is `ti-toolbox` for the caps in the repo's
`resources/ElectrodeCaps_MNI` (a name list, `tit.caps.TIT_CAPS`, a TI-Toolbox name winning over a
SimNIBS file of the same name), `simnibs` for the rest of SimNIBS's folder, `project` for uploads;
the panel shows **TI-Toolbox**, **SimNIBS**, **uploaded**, **subject only**. The electrodes table
reads Label · Nearest electrode · Spacing to nearest (mm) · Distance to scalp (mm) with columns
sized to their values, and the Caps and Inspect cards carry the app's one help affordance (`HelpIcon`)
with a link to `wiki/eeg-caps`.

**Why.** Every cap read "simnibs" because the image copies TI-Toolbox's caps into SimNIBS's folder
(maintainer review, 2026-10-20); a full-width table put each number far from its header.

**Alternatives rejected.** Reading the repo folder at runtime (the server would need the source
tree's path in every install; a six-name list pinned by a test is the same truth); a separate
TI-Toolbox caps directory in the image (moves files charm reads).

**Evidence.** `tests/test_caps.py::test_every_cap_tit_ships_is_labelled_ti_toolbox`;
`desktop/tests/unit/caps-panel.test.ts`; `desktop/tests/e2e/caps.spec.ts`.


## 2026-10-21 — The Analyzer's Subcortical mode measures a volume-atlas mask

**Decision.** `Analyzer.analyze_subcortical(atlas, region, coordinate_space)` builds one binary
mask of the named labels (islands removed per label) in the atlas's own space and measures it
through the mask path (`analysis_type="mask"`'s code, now `_analyze_mask_file`); the runner,
`run_group_analysis` and the plan dispatch it, and `AnalyzerConfig` requires `atlas` for it. A
shipped MNI atlas is named by its manifest id. `_find_voxel_region_id` tries an exact label name
before the substring match. Supersedes the "silent no-op" note in `AnalyzerConfig`.

**Why.** The desktop offered **Subcortical** with subject atlases and the shipped MNI atlases, and
every such job exited 1 ("not implemented"). The mask path already warps MNI volumes with the
subject's nonlinear registration and samples onto either the GM surface or the field grid, so one
mask covers subject and MNI atlases in both spaces. The exact-name rule is needed for the atlases
this mode reads: in FreeSurfer's table "parasubiculum" (203) precedes "subiculum" (205), so a
substring match measured the wrong subfield.

**Alternatives rejected.** Routing subject atlases through `_cortex_voxel` and refusing MNI
atlases (two code paths for one mode, and no MNI or mesh support); warping the whole label volume
(the warp is confined to the mask's bounding box, so a whole-brain atlas is the slow case);
sending integer labels from the desktop (folder names would read `subcortical_17_…`).

**Evidence.** `tests/numerical/test_analyzer_subcortical.py` (label 205 "subiculum" selects field
voxels 42 and 58, not "parasubiculum"; the MNI branch goes through `prepare_mask`);
`tests/test_runners_deserialize.py::TestAnalyzerMainExitCodes::test_subcortical_runs_analyze_subcortical`;
`tests/test_plan_routes.py::test_analyzer_subcortical_plan_matches_runtime_output_directory`.

## 2026-10-21 — A stats config names its own class with `_type`

**Decision.** `GroupComparisonConfig` and `CorrelationConfig` join `_TYPE_DISCRIMINATED_BY_NAME`:
`serialize_config` writes `_type`, the schemas require it, the desktop's Cluster permutation
builders send it, and `tit.stats.__main__` (`MODE_FOR_TYPE`) and `tit.jobs.locks.keys_for("stats")`
derive the mode from it when no `mode` key is given (`contracts/CHANGES.md`, same date).

**Why.** The panel sent neither `_type` nor `mode`, the job manager injects `mode` only for flex
kinds, and the runner defaulted to `group_comparison`, so every Correlation job from the app ran as
a group comparison and failed on `response`. The server's validate and plan routes already chose
the class by `_type` (the `blender` precedent), so the tag is the one discriminator all three
readers can share.

**Alternatives rejected.** The manager injecting `mode` for stats (a second spelling of what the
config can say itself, and scripts calling the runner directly would still need it); a desktop-only
`mode` key (the schema is closed, so `mode` would fail validation).

**Evidence.** `tests/test_stats_main.py::TestMain::test_a_correlation_config_that_names_itself_runs_a_correlation`;
`tests/test_jobs_model.py::test_keys_for_stats_uses_analysis_name_and_the_main_entrypoints_mode_key`;
`desktop/tests/unit/cluster-permutation-defaults.test.ts`.

## 2026-10-21 — Nilearn visuals: data-driven cutoffs by default; outline atlases baked into the image

**Decision.** The Nilearn visuals panel starts with both cutoffs empty and sends an empty cutoff as
`null`, which the runner resolves to the 95th / 99.9th percentile of the averaged field's non-zero
voxels (`tit/plotting/nilearn/cutoffs.py`); the scripting helpers' `min_cutoff` defaults to the
same. The four outline atlases are fetched once at image build into `/opt/nilearn_data`
(`NILEARN_DATA`) by `tit/plotting/nilearn/atlases.py`, which also holds the one atlas table the
visualizer reads, checks each label image's sha256 and prunes the other NIfTIs the archives unpack
(46 MB → 2.65 MB [measured, 2026-10-21]). An atlas that still cannot load is skipped with a
plain-words log line and the figure is drawn without outlines. The runner reads each pair's own
field file: `TI/niftis/…TI_max` or, for an mTI run (`mTI/mesh/` exists), `mTI/niftis/…mTI_max`.

**Why.** The panel's 0.3–5 V/m default sat above every TI field (sub-LA L_Insula peaks at
0.1644 V/m, sub-101 Thalamus_example at 0.3322 V/m [measured, runner log, 2026-10-21]), so default
runs wrote blank PDFs; nilearn fetched the atlases at run time and the image had no cache, so an
offline container lost the outlines; the runner read `TI/niftis` only, so mTI runs could not be
shown.

**Alternatives rejected.** Percentile mode on by default (same range, but a number typed in one
unit then means nothing after switching; empty-means-auto works in both units); committing the
atlas files to the repository (third-party data in the source tree); pinning only the nilearn
version (does not pin the bytes upstream serves; the AAL host already fails over to OSF);
fetching after `COPY /ti-toolbox` (re-downloads on every source change).

**Evidence.** `tests/test_nilearn_visuals.py`, `tests/numerical/test_nilearn_group_average.py`,
`desktop/tests/unit/nilearn-visuals-panel.test.tsx`, `desktop/tests/unit/nilearn-visuals-defaults.test.ts`;
offline runs (`docker run --network none`) of the runner on Dataset 000 sub-LA and sub-101 with the
pruned cache, and in an image built with the Dockerfile step.

**Amended 2026-10-23: three atlases, AAL3 dropped.** The maintainer does not need it, and its host,
www.gin.cnrs.fr, refused connections often enough to fail the image build. The bundled cache is now
Harvard-Oxford cortical and subcortical and Schaefer 2018 (100 parcels), 0.35 MB [measured,
`atlases.py --prune` in idossha/ti-toolbox:v3.1.1, 2026-10-23]; `NilearnConfig` refuses any
`atlas_name` outside that table, so a config naming `"aal"` fails at validate instead of drawing a
PDF without outlines.

**Amended 2026-10-23: the outline atlases come from `resources/atlas/`; the image build fetches
nothing.** To keep the Dockerfile simple its fetch step (`ENV NILEARN_DATA`, `COPY`, `RUN
atlases.py --prune`) is gone, and `atlas_path` returns a label volume the repository already ships
for the ROI picker, found through `resources/atlas/manifest.json`, which records its source and
licence. This reverses "committing the atlas files" above without adding a file. The keys stay:
`harvard_oxford` is now the lateralized cortical map (96 regions), `harvard_oxford_sub` the
subcortical one (21) and `schaefer_2018` the 400-parcel map, all 1 mm; the contour levels run to
the largest label, so every parcel is outlined. Adding Schaefer 100 was rejected: it would be one
more manifest atlas and so join the ROI picker, and 400 parcels read clearly on the slice grid. The
cost is the PDF, whose stacked contour levels grow with the label count: 32.1 MB and 18.7 s with 400
parcels against 8.0 MB and 13.7 s with 100 [measured, synthetic field, idossha/ti-toolbox:v3.1.1,
2026-10-23]. Evidence: `tests/numerical/test_nilearn_shipped_atlases.py` and the outline check in
`tests/numerical/test_nilearn_render_realdata.py`.

## 2026-10-21 — An odd electrode-pair count is refused when a simulation config is built

**Decision.** `SimulationConfig.__post_init__` raises for a montage whose pair count
`is_valid_pair_count` rejects (1, 3, 5, …), so `POST /api/validate/sim`, plans and every job
submission refuse it. The free-hand editor saves only 4 or 8, 12, 16 … positions with unique labels,
and `PUT /api/catalog/freehand/{name}` refuses a repeated label. Supersedes the 2026-09-03 choice
(lane S1, recorded only in `tests/test_sim_config_cross_field_rules.py`) to let such a config
construct and fail inside `run_simulation`.

**Why.** The editor accepted 10 positions; the job was accepted and then failed at run time with
"Invalid number of electrode pairs: 5". The callers the old choice protected built odd counts
only in tests. A repeated label silently dropped a position, because the file keys positions by
label.

**Alternatives rejected.** A sim-only check in `tit.jobs.config_check` (`/api/validate/sim` and
`/api/jobs/groups` deserialize without it, so the form would still say the config is valid);
renaming repeated labels on save (it changes what the user typed).

**Evidence.** `tests/test_sim_config_cross_field_rules.py`;
`tests/test_catalog_v1.py::test_put_freehand_rejects_repeated_labels`;
`desktop/tests/unit/freehand-placement.test.ts`; `desktop/tests/unit/freehand-session.test.tsx`.

## 2026-10-21 — The image runs SimNIBS 4.6's own `nan_to_num(copy=None)`; the build patch is gone

**Decision.** `resources/patches/patch_nan_to_num.py` and its `Dockerfile.ti-toolbox` step are
deleted. The three `np.nan_to_num(..., copy=None)` calls in `simnibs/utils/transformations.py`
(`volumetric_nonlinear` vector rotation; `nifti_transform` for a file and for an `(array, affine)`
pair) run as SimNIBS ships them. `tests/numerical/test_simnibs_vector_warp.py` pins the path.

**Why.** The patch (6e0ec00d, 2026-03-23) rewrote `copy=None` to `copy=False` when `bpy` in the
scientific environment had pulled NumPy down to 1.26.4, where `copy=None` raises
`NoneType copy mode not allowed` [measured with Blender's bundled NumPy 1.26.4 in the v3.1.1
image]; there it was right, because NumPy 1's `copy=False` means "copy only if needed". Since
2026-09-08 (d10bd1ba, Blender isolated, `runtime-constraints.txt` pins `numpy==2.3.5`,
`verify_runtime.py` asserts it) the patch ran against NumPy 2, where `copy=False` means "never copy"
and NumPy 2's `copy=None` is exactly NumPy 1's `copy=False`. For every ndarray input the two are
identical; for anything that needs a copy the patched form raises. `np.gradient` returns a tuple, so
every vector volume warped with an inverse field (`subject2mni`/`mni2subject` of E or J or a
3-component NIfTI, `run_simnibs` with `map_to_MNI`, `mesh2nii.msh_to_mni` without a field filter)
failed with `Unable to avoid copy`, and the shipped image failed 3 of SimNIBS's own
`test_transformations.py` tests (`test_nonl_reflex`, `test_nonl_rotate`, `test_nonl_shear`).
TI-Toolbox's own jobs only warp scalar fields, so they never hit it.

**Alternatives rejected.** Correcting the patch to `copy=None` (a no-op against upstream);
`np.asarray` in its place (an edit of SimNIBS code for no behavioural gain); keeping it for a
NumPy 1 environment (the build refuses anything but NumPy 2.3.5).

**Evidence** [measured, v3.1.1 image with the shipped file vs SimNIBS's own file bind-mounted over
it, ernie from Dataset 000 in a scratch copy, 2026-10-21]. NumPy-level, 30 input kinds
(float16/32/64, complex, int, uint8/16, bool, 4-D vectors, non-contiguous, transposed, Fortran,
read-only, memmap r/r+/c, nibabel `.nii`/`.nii.gz`/scaled, empty, 0-d, scalars, lists, the
`np.gradient` tuple): every ndarray result, in-place mutation and object identity is bitwise
identical; read-only raises identically; scalars, lists and tuples raise only with `copy=False`.
Function level, 31 calls through all three sites on ernie's real warps (T1 and MNI template via
`warp_volume`, NaN/inf/scaled/uint8 NIfTIs, 12 `(array, affine)` layouts, charm's own
`final_labels_MNI` call, scalar and vector `to_deformed_grid`, `warp_volume` on a `.msh` with `E`
and `magnE`): the 20 that run with the patch are bitwise identical without it, the 9 it breaks
run without it, and the 2 read-only inputs raise identically either way. SimNIBS's `test_transformations.py` + `test_mesh_io.py`: 3 failed / 315 passed
patched, 318 passed unpatched. Pipelines, each run with both files: TI simulation with MNI NIfTIs
(72 data files bitwise identical incl. 14 MNI NIfTIs and `T1_ernie_MNI`), 4-pair mTI with MNI
NIfTIs (110 identical incl. 16 MNI NIfTIs), the rest of both differing only in timestamps;
analyzer voxel MNI sphere, voxel MNI-atlas mask and mesh MNI sphere (16/16); flex-search on an MNI
sphere with NumPy's global RNG seeded (62 FEM candidates, objectives and final electrodes
identical, goal −0.2841884712677735 both); ex-search with an MNI centre and an MNI atlas ROI
(12/12); EEG-cap warp of all 13 caps plus `mni2subject_coords`/`subject2mni_coords` (28/28). A
`nan_to_num` trace showed both simulations reaching only `nifti_transform` with float64 `(…, 1)`
ndarrays (plus the `subject2mni` T1 call), and the analyzer, ex-search, flex-search and cap warp
reaching none of the three sites. `tests/numerical` in the container: 202 passed with SimNIBS's
own file; with the patched file the new test fails on `Unable to avoid copy`.

**Revisit if.** The scientific environment ever goes back below NumPy 2 (upstream SimNIBS 4.6 would
then fail at every MNI NIfTI write, charm's `final_tissues_MNI` included), or SimNIBS changes these
calls.


## 2026-10-22 — The Apptainer recipe is the release Docker image

**Decision.** `container/blueprint/apptainer.def` bootstraps from `idossha/ti-toolbox:v<version>`
(stamped by `dev/update/update_version.py`) and installs nothing. `%post` only runs
`chmod -R a+rX /root`; `%runscript` opens a shell or runs its arguments; `%test` runs
`verify_runtime.py`. `tests/test_apptainer_license.py` pins the base image to the compose default
and refuses `pip`/`bpy` in the recipe. The SIF stays unvalidated for v3 (installation-hpc).

**Why.** The previous recipe (labelled 2.2.4) rebuilt the environment from `ubuntu:22.04` and
installed `bpy` into SimNIBS's environment, which pulls NumPy below 2; SimNIBS 4.6's
`nan_to_num(copy=None)` then fails at every MNI NIfTI warp, charm's `final_tissues_MNI` included
(see the 2026-10-21 entry). The image already isolates Blender and pins NumPy 2.3.5, so building
from it gives the SIF exactly the Docker environment. SimNIBS lives in `/root/SimNIBS-4.6`; `/root`
is 700 and its `simnibs_env` 750, so the user Apptainer runs as cannot execute `simnibs_python`
without the `chmod` [measured, v3.1.1 image, 2026-10-22: as uid 12345 `simnibs_python` exits 255;
after `chmod -R a+rX /root` the same user passes `verify_runtime.py`: SimNIBS 4.6.0, NumPy 2.3.5,
Blender 4.4.3 with its own NumPy 1.26.4].

**Alternatives rejected.** Deleting the recipe: the HPC page, the developer notes and
`apptainer_run.sh` still point at it, and building from the image costs ~20 lines. Keeping a
separate recipe in step with the Dockerfile: two environments drift, which is how this one broke.
Starting `tit.server` as the runscript, as the Docker entrypoint does: nothing on a cluster supplies
its token and port, and the desktop app cannot manage a SIF.

**Revisit if.** The image stops installing SimNIBS under `/root`, or Apptainer becomes a supported
distribution (then validate the server route and the bind-mount layout).

## 2026-10-22 — Standalone loaders download their own release, never `main`

**Decision.** `loader.py` carries `RELEASE_TAG` and, without a checkout beside it, installs its
launcher from `archive/refs/tags/<RELEASE_TAG>.zip`; `loader.sh` without an adjacent
`docker-compose.yml` fetches `refs/tags/<tag>/docker-compose.yml`. `dev/update/update_version.py`
stamps both on each stable release. `TIT_SOURCE_REF` still selects any branch, tag or commit; a
checkout's `loader.py` still runs that checkout; `--stop`/`--status`/`--logs` still run offline
from the cache. `tests/test_loader_bootstrap.py` pins both to the compose default image tag.

**Why.** Both defaulted to `main`, so every standalone start ran whatever `main` held at that
moment: an unreleased launcher or YAML can expect env keys, flags or endpoints the released desktop
app and image lack. The release image is pinned already (compose default, `BUILTIN_SPEC`); the code
that starts it now is too. ARCHITECTURE already said "the matching release branch"; the code did
not do that.

**Alternatives rejected.** A SHA-256 pin of the archive: the archive of tag `vX` contains
`loader.py` itself, so the file cannot carry its own archive's hash, and GitHub does not promise
byte-stable generated archives (a re-cut tag changes it too). Skipping the refresh when the cache
already holds the tag: a separate behaviour change nobody asked for.

**Revisit if.** Launchers are published as release assets with checksums in `SHA256SUMS`; then
install that asset and verify it like the desktop app.

## 2026-10-22 — Launchers offer and stop only labelled sessions; a flag-implied recreate stays in its project

**Decision.** Narrows *Explicit container selection and browser-first terminal launch*
(2026-09-09); its explicit Attach/Replace choice stands. (1) A running TI-Toolbox session is a
container carrying the labels launchers stamp (`tit.stack`/`tit.project`/`tit.host_project_dir`,
service `tit`): `isToolboxContainer` (desktop), `find_running_containers` (`tit/launch.py`) and
`loader.sh`'s discovery no longer match the `idossha/ti-toolbox` image or a `ti-toolbox*` name.
(2) `--existing recreate` / `TIT_LAUNCH_EXISTING=recreate` without `--container` /
`TIT_LAUNCH_CONTAINER` replaces the only running session only if it is the requested project's own
(`tit.host_project_dir`); otherwise the launch stops, names the owning project and changes nothing.
Interactive choices (the Electron dialog that names the project, the terminal prompt) are
unchanged. Tests: `stack-image-attach.test.ts`, `tests/test_launch_image.py`,
`tests/test_bash_loader_lifecycle.py`.

**Why.** An agent saw a desktop stack restart `docker stop` scratch `docker run` containers of the
same image and kill a job in one. All three launchers listed any running container whose image or
name looked like the toolbox's as a session; with one candidate it was selected without a prompt,
and `--existing recreate` (or Enter on the Recreate default) stopped and removed it. That set also
held a job's FreeSurfer sibling (`idossha/ti-toolbox:freesurfer-*`, labelled only `tit.kind`) and
the launchers' own GPU probes. The project-scoped paths were already label-scoped and safe:
`stack.stop()` stops only the container it created or adopted, `--stop` and `npm run dev:down`
filter by project label and host directory, and nothing runs `docker compose down` or
`--remove-orphans`. Separately, a flag-implied recreate auto-selected the only running session even
when it was another project's, so relaunching project B with `--existing recreate` (agents do,
non-interactively) stopped project A's session and its jobs without anyone choosing A.

**Alternatives rejected.** Matching `com.docker.compose.project`: the desktop app creates
containers through the Engine API, not Compose, and loader.sh's `compose run` carries the same tit
labels, so the tit labels are the one identity every launcher shares. Refusing every flag-implied
recreate: it would break the routine `--existing recreate` relaunch of one's own project.
Listing project paths in the terminal prompt: the interactive choice already requires an answer.

**Revisit if.** A launcher creates sessions without these labels, or launchers learn to run two
projects' sessions side by side (then Replace needs no cross-project choice at all).

## 2026-10-24 — Ex-search runs one balanced current split by default

**Decision.** `ExConfig.channel_limit=None` (the default) and `generate_current_ratios(total, step)`
mean the single split `(total/2, total/2)`, replacing the sweep up to `total - step`; the desktop
page and `APP_DEFAULTS["ex"]` start at total 2.0 mA, step 0.2 mA, limit 1.0 mA (was 1.6 mA, 7
splits). An explicit limit sweeps exactly as before. `run_config.json` now records the enumerated
limit, so reports keep reading a null as the old sweep. Tests: `tests/test_ex_logic.py`,
`tests/test_opt_ex.py`, `tests/test_ex_search_counts.py` (fixture `dev/gen_ex_counts.py`),
`desktop/tests/unit/optimizer-cost.test.ts`, `desktop/tests/unit/app-defaults.test.ts`.

**Why.** An exhaustive leadfield study (2 heads x 4 targets, all 3.85 M 10-10 montages x 21 splits;
[measured], reported by the user 2026-10-24) found the best montage best at 1:1 in 6/8 cells for the
mean goal, the largest gain 0.8 %, and 1:1 always best under a per-channel cap: the weaker channel
caps the envelope. The 1.6 mA default cost about 7x the runtime for that.

**Alternatives rejected.** None = total/2 only through the sweep (`channel_limit = total/2`): a
step above half the total would then leave no split, so changing the total alone could empty the
search. Keeping None = no limit and changing only the page: Python scripts and agent configs that
omit the limit would still pay the sweep.

**Revisit if.** A goal or constraint is found where unequal splits win by more than a few percent.


## 2026-10-26 — The K≥2 envelope maximum runs in a numba kernel when numba imports

**Superseded 2026-10-27:** numba is a hard dependency and the NumPy path is deleted; see "numba is
a hard dependency of `tit.calc`" below. The algorithm and its measurements stand.

**Decision.** `tit.calc.envelope_max` without `perpendicular_to`, at K ≥ 2, calls
`tit/_calc_kernel.py` (element-parallel numba) when `import numba` succeeds, and the NumPy code in
`tit.calc._max_sphere` otherwise. Both run one algorithm (eigen-branch tracking, Illinois root-find,
safeguards, Newton polish); the kernel's 3x3 eigensolver is warm-started Jacobi instead of LAPACK.
No environment switch: tests turn the kernel off by patching `tit.calc._sphere_kernel`. The plane
maximum and `envelope_mean` stay NumPy only — sim/mTI calls them once per simulation, and neither
ex nor mex calls them.

**Why.** mex scores every candidate with this maximum over ROI ∪ GM. The NumPy path is ~200 µs per
element (batched LAPACK `eigh` on 3x3 matrices was 52–59 % of it), ~35× the old numba sweep;
the kernel is ~24 µs single-threaded and 3.6 µs with all threads, ~4× the old sweep, which the
eigen-solves the exact method needs account for [measured: BENCHMARKS.md, 2026-10-26 section].
Kernel and NumPy agree to ≤ 1e-13 relative on random, degenerate, float32 and 4 × 10^5 real
grey-matter elements [measured]; `tests/numerical/test_calc_kernel.py` pins 1e-12.

**Alternatives rejected.** A pure-NumPy restructure (a vectorised Jacobi in place of LAPACK) ran
5.7× slower than LAPACK, not faster [measured, same process]: per-op NumPy overhead on (n, 3, 3)
arrays dominates, and the Newton polish alone stays far above the old sweep's whole cost. Keeping
the old 192-direction sweep: it undershot real grey-matter `mTI_max` by up to 15 %. A
`TIT_*` environment switch like the deleted `TIT_MTI_KERNEL`: nothing outside the tests needs it.

**Revisit if.** mex candidate throughput matters more than the ~4× over the old sweep (the grid's
34 eigen-solves per element are the floor; a closed-form 3x3 eigensolver is the next lever), or
the image drops numba.

## 2026-10-26 — One K=1 envelope implementation; tangential flex TI and hf_power_density

**Decision.** (1) `tit/sim/TI.py` writes `TI_max`/`TI_normal` and `tit/opt/ex/engine.py` scores
splits with `tit.calc.envelope_max`/`envelope`, not SimNIBS `TI_utils.get_maxTI`/`get_dirTI`; the
ex engine keeps SimNIBS only for `load_leadfield`/`get_field`. (2) Flex `dir_TI_tangential` is the
maximum envelope over directions in the surface plane, `envelope_max(fields,
perpendicular_to=normals)`, in `resources/map-electrodes/tes_flex_optimization.py` (a lazy
`tit.calc` import: tit loads that module through `tit.opt.flex.runtime`, and the image installs tit
beside SimNIBS). (3) New opt-in volume field `hf_power_density` = `(1/2) sum_c E_c^T sigma E_c`
in W/m^3, written by the TI and mTI simulators next to `hf_peak`/`hf_sar`; sigma is the solve's own
conductivity, rebuilt by SimNIBS `TDCSLIST.cond2elmdata` from the session (tissue values with
overrides, anisotropy model, DTI tensor file) on the solve's whole output mesh and cropped with it;
tensors are used in full for `dir`/`vn`/`mc`. sigma is computed once, on channel 1's output mesh,
and used for every channel: each channel's mesh differs only by its own electrodes, so after the
brain crop sigma is identical across the lists for tit's default anisotropic tissues (it would
differ only if the scalp were made anisotropic, which tit never sets). Not projected to fsaverage.
Tests:
`tests/numerical/test_calc_vs_simnibs.py`, `tests/numerical/test_flex_tangential.py`,
`tests/test_hf_power_density.py`, `tests/numerical/test_hf_power_density_simnibs.py`.

**Why.** (1) Two implementations of one quantity can drift; calc agrees with SimNIBS to 6e-16
relative on 1e6 random elements and costs the same: per 1e6 random elements, `envelope_max`
158 ms and SimNIBS `get_maxTI` 169 ms (median; per 2e5, 31.5 vs 31.7 ms) on the M2 host with
NumPy 2.4 [measured]; the review re-measured `get_maxTI` 161 ms vs `envelope_max` 155 ms per 1e6
and 32.2 vs 30.1 ms per 2e5 [measured]. (2) The old `sqrt(max_TI^2 - dir_TI^2)` treats two
envelope maxima as orthogonal components: on 4000 random elements 35 % were off by more than 10 %
against a dense in-plane sweep [measured, in image v3.1.2]. (3) `sigma * hf_power` is the absorbed
power density, `/rho` SAR (IEEE C95.1-2019 p. 35); `hf_sar` alone needed the user to supply sigma.

**Alternatives rejected.** For sigma: asking SimNIBS to write `J` on the carrier meshes (exact
`J . E` for any model) would add three doubles per element to every carrier mesh (about 100 MB per
Ernie-sized mesh) to serve an opt-in field; computing sigma on the cropped brain mesh: the `dir`
model's intensity fit runs over the mesh it is given, so it could differ from the solve; a scalar
sigma under DTI models: wrong by >10 % at median on an anisotropic test tensor. For tangential TI:
keeping the formula behind the DeprecationWarning: it is not the quantity its name states.

**Revisit if.** `hf_sar` is renamed to `hf_power` (then `hf_power_density = sigma * hf_power` reads
directly), or the fsaverage projection learns to interpolate conductivity.

## 2026-10-27 — numba is a hard dependency of `tit.calc`; no silent fallbacks

Supersedes the 2026-10-26 "when numba imports" entry.

**Decision.** `tit/calc.py` imports `tit._calc_kernel.max_sphere` unconditionally, so a missing
numba is an ImportError at `import tit.calc`. The NumPy K≥2 sphere solver (`_max_sphere_numpy`,
its `_newton_ascent`, `_match_columns`, `_keep_best`) and the `_sphere_kernel()` dispatch are
deleted. A kernel row whose Jacobi eigen-solve did not converge within 50 sweeps raises
`RuntimeError` naming the count instead of being recomputed in NumPy. The eigenvector column
matching between grid points is dropped from the kernel: columns stay in eigenvalue order. numba
(`>=0.64`, the image's version) is in the `test` extra and real in the host suite.

**Why.** The image is a closed system: numba ships with the SimNIBS environment and
`container/blueprint/verify_runtime.py` fails the build without it, so the fallback ran only on
hosts, where it was ~8.5× slower per core (an mTI simulation on ~6 M elements: 15–20 min instead
of ~25 s) [measured: BENCHMARKS.md 2026-10-26 section, and the 2026-10-27 assessment] and hid a
broken install behind slow, plausible numbers. A non-converged row has no trustworthy value; for
finite fields Jacobi on a symmetric 3x3 needed at most 5 sweeps over 10.8 × 10^6 grid and safeguard
solves of random and degenerate K = 2–4 fields [measured 2026-10-27], so the 50-sweep cap is a 10×
margin and the only observed failure is fields above ~1e150 V/m, whose squares overflow. Dropping
the column matching moved results by at most 4e-15 on random, degenerate and real data [measured
2026-10-27] and every dense-search test in `tests/test_calc.py` still passes on the kernel.

**Alternatives rejected.** Keeping the NumPy solver as a parity reference: the accuracy tests
already use independent oracles (dense direction searches, closed forms, brute force), and a second
implementation of one algorithm only proves self-consistency. A lazy kernel import inside
`_max_sphere`: it would keep `import tit.calc` working without numba, deferring the failure to the
first mTI call. Recomputing non-converged rows another way: there is no input for which it is
needed and correct.

**Revisit if.** The image stops shipping numba, or a target platform lacks numba wheels.

## 2026-10-28 — EEG electrodes are an instanced 3-D electrode model standing on the scalp, at actual size on request

**Decision.** Occluded scene markers are drawn as the exporter's electrode model
(`tit/blender/Electrode.blend`'s profile — the convex hull of its vertices about its axis, simplified
to 2 % and revolved in 24 steps, 192 triangles — plus a 72-triangle gel slab, written by
`dev/export_electrode_model.py`, Blender 5.1.0, into `desktop/src/renderer/scene/electrodeModel.ts`)
with one `drawElementsInstanced` per pass. Each instance's base is on the skin, its axis along the
outward scalp normal, and every vertex rides a least-squares quadric of the skin around it
(`desktop/src/renderer/scene/electrodePose.ts`; an 8 mm fit for the cap marker, a 32 mm fit for a
pad), all computed once per net and skin. Cap marker radius `ELECTRODE_RADIUS_MM` = 3 mm. The montage
pane's **Actual size** switch (off by default, not persisted, like **Electrode names**) shows only the
electrodes in a pair, at the job's shape, dimensions, rubber and gel thickness; a rect pad's width
runs along the horizontal tangent. A size, gel or switch change rewrites per-instance buffers only.
The marker-occlusion pre-pass starts from a cleared depth buffer (an opaque skin occludes exactly
like a translucent one) and is pushed `MARKER_OCCLUSION_BIAS_MM` = 0.5 mm, only to keep the contact
ring from z-fighting (ARCHITECTURE §7.2). Tests: `desktop/tests/unit/scene-electrode-pose.test.ts`,
`desktop/tests/e2e/scene-electrodes-opaque.spec.ts`.

**Why.** With the skin at full opacity every electrode was a crescent (maintainer, 2026-10-28): the
opaque pass's unpushed depth beat the pushed pre-pass, and a screen-facing disc centred on the
scalp has its inner half behind it. A disc lifted off the scalp cleared it but floated visibly at
the silhouette; only geometry standing on the skin touches it from every angle. The offscreen spec
found no empty pixel between scalp and electrode along the axis of 11 silhouette electrodes and
every one of 62 face-on electrodes drawn [measured, mock guide, 2026-10-28]; the lifted-dot build
fails the same check. A configured pad is up to ~50 mm across, whose flat rim would float ~4.7 mm
off a 90 mm head [derived: sagitta]; the quadric keeps a 50 x 30 mm footprint within 0.1 mm of a
sphere and 0.3 mm of an ellipsoid [measured, unit test]. On the real Ernie guide (183 electrodes,
222 k skin and GM triangles), a full frame with synchronous readback took 3.1-3.3 ms on main and
2.8-3.3 ms on this branch with Actual size off, on, or at 50 x 30 mm, draw calls unchanged at 5, and
an electrode edit reached the screen in 13-15 ms (one frame at the offscreen 100 fps cap; 28-35 ms
for the first edit after the dialog opens) [measured, offscreen Electron, 2026-10-28].

**Alternatives rejected.** Disabling the marker depth test: the far side of the net shows through
the head again. Lifting the screen-facing dot one radius: floats at the silhouette. A larger fixed
bias: cannot fix the silhouette and lets far-side electrodes through on small heads. The direction
from the head centre as the axis: tilts electrodes on the face and neck; the patch normal is the
scalp's own. Blender's collapse decimation of the full model: folded 9 of 238 triangles, which a
25x stretch turns into black creases. A fit sized to each pad: every size edit would re-search the
skin; one 32 mm fit serves every pad up to ~50 x 30 mm. Every net electrode at the configured size:
a 185-electrode net at 25 mm is a solid carpet, and the electrodes not in the montage carry no size.

**Revisit if.** A net lies far (> 5 mm) from the served skin, where the patch is empty and the pose
falls back to the nearest vertex; or a pad larger than ~60 mm is common, where the quadric
extrapolates past its fit; or rect pads need the montage's own orientation.

Names on electrodes the head hides (same day): a name label shows only while its electrode's top
faces the viewer along the electrode's own scalp normal (`glScene.electrodeAnchors`), not along the
direction from the head's bounding-box centre, which near the silhouette of a long head called
hidden electrodes facing — 5 of 94 shown names sat on electrodes the frame did not draw on the mock
guide, 0 after [measured, offscreen Electron, 2026-10-28; pinned by
`desktop/tests/e2e/scene-electrodes-opaque.spec.ts`, Actual size off and on]. The **Electrode
names** and **Actual size** switches share one wrapping row. Rejected: reading the depth buffer
under every name each frame (a synchronous readback per label, every frame of an orbit).

**Narrowed 2026-10-28** by "Channel k is electrodes Ek+ and Ek-; the New montage form picks them
on the head" below: while a montage is being written, Actual size keeps the unassigned electrodes as
cap markers instead of hiding them.

## 2026-10-28 — The toolbox's default gel (saline) layer is 1 mm

**Decision.** `SimulationConfig.gel_thickness`, `FlexConfig.ElectrodeConfig.gel_thickness`, the new
`LeadfieldConfig.gel_thickness` and `APP_DEFAULTS` `flex*` `electrode.gel_thickness` default to
1 mm (was 4 mm; a leadfield had no gel setting). Rubber stays 2 mm, shape ellipse, 8 × 8 mm.
Desktop fallbacks (`DEFAULT_ELECTRODE_PAD`, a cleared Gel thickness field) follow. Values recorded
in an existing run (`config.json`, a flex manifest) are read as written; the readers' fallbacks for
a record that lacks the field stay 4 mm, which is what such a record was made with. Tests:
`tests/test_sim_config.py::TestSimulationConfig::test_every_published_gel_default_is_one_millimetre`
(the generated schema), `desktop/tests/unit/scene-electrode-pose.test.ts` (the scene's default pad
equals the schema).

**Why.** The maintainer asked for it (2026-10-28: "make the default saline thickness 1mm"). The
4 mm default had no recorded rationale: it entered with the `SimulationConfig` field
(46eb319f, 2026-03-08, "correct naming of electrode thickness"), was copied into `FlexConfig` and
into the run pages' defaults table (03171c7f), and this log has no entry for it. 1 mm gel on 2 mm
rubber is SimNIBS 4.6's own default for a flex-search electrode (`thickness = [1, 2]`,
`simnibs/optimization/tes_flex_optimization/electrode_layout.py`) [read, SimNIBS 4.6.0]. The field
under and around an electrode depends on its gel (Saturnino, Antunes & Thielscher 2015, NeuroImage
120:25-35), so a simulation that relied on the default moves; one that set `gel_thickness` does not.

**Alternatives rejected.** Changing only the desktop's starting value: a script and an agent config
would still run 4 mm while the app showed 1 mm. Rewriting stored records' fallbacks to 1 mm: a
record without the field was made at 4 mm.

**Revisit if.** A study shows a different gel default matches the electrodes TI users actually
mount.

## 2026-10-28 — A leadfield records the electrode it was computed with

**Decision.** `LeadfieldConfig` gains `SimulationConfig`'s `electrode_shape`, `electrode_dimensions`,
`gel_thickness` and `rubber_thickness`, with its defaults. `LeadfieldGenerator.generate` sets them on
SimNIBS's `TDCSLEADFIELD.electrode` (thickness `[gel, rubber]`) and writes them, after SimNIBS has
written the HDF5, to a `<sid>_leadfield_<net>.json` sidecar (removed before the run).
`GET /api/catalog/leadfields` adds `electrode` (additive and nullable: `null` or absent is "not
recorded"). The Optimizer's **Generate leadfield** opens a step with the shared Electrodes section
and its "?" before it queues the job, and shows each leadfield's electrode in the Net / leadfield
cell and the leadfield strip. ARCHITECTURE §8. Tests: `tests/test_opt_leadfield.py` (the electrode
reaches `TDCSLEADFIELD.electrode`; the sidecar round-trips; a stale one is gone before SimNIBS runs;
a malformed one is unknown), `tests/test_plan_leadfield_runner.py` (the spec's electrode reaches
`generate`), `tests/test_catalog_v1.py`, `desktop/tests/unit/optimizer-ex.test.ts`,
`desktop/tests/e2e/optimizer.spec.ts` (the step's choice is the queued job's config).

**Why.** The maintainer asked for an electrode step before generation (2026-10-28), and a leadfield
computed with one electrode is a different leadfield from another's. Until now the generator never
set an electrode, so every toolbox leadfield used SimNIBS's `TDCSLEADFIELD` default — a 10 mm
ellipse of one 4 mm layer (`sim_struct.py`, `TDCSLEADFIELD.__init__`) [read, SimNIBS 4.6.0] — not
the Simulator's electrode, and nothing recorded it: SimNIBS writes electrode names, centres, the cap
and the tissues into the HDF5, no geometry. A leadfield without a sidecar is therefore shown as
"electrode not recorded" rather than as either default: it may also come from another SimNIBS
version or a script. A leadfield config without the new fields now computes the toolbox's
electrode, not SimNIBS's: the one place where absent does not reproduce the previous behaviour, by
request.

**Alternatives rejected.** The electrode in the file name: SimNIBS names the file, and the catalog,
the plan route, preflight and the Ex report read the net from it. Writing HDF5 attributes: the
catalog lists leadfields with no h5py, and a 2 GB file is not rewritten for metadata. Several
leadfields per net with different electrodes: one file per (subject, net) is SimNIBS's naming and
nothing asks for more yet. Copying the leadfield's electrode into an Ex candidate's simulation: not
asked for; the Simulator's defaults still apply there (§13).

**Revisit if.** Users need two electrode sizes of one net side by side, or Ex candidates should
replay with their leadfield's electrode.

## 2026-10-28 — Channel k is electrodes Ek+ and Ek-; the New montage form picks them on the head

**Decision.** Every user-facing name of a montage's electrodes follows one convention: channel k
(1-based, k = 1, 2, … for mTI too) is the k-th electrode pair, made of electrodes **Ek+** and
**Ek-** (ASCII `-`, which the free-hand labels already used and a JSON key keeps). "Channel k" names
a pair; "Pair k", "electrode A/B", "Ch 1A/1B" and "A → B" are gone from the app (montage form,
scene chips and status line, job rows, Results chips, Optimizer Count/Carriers labels, proposal
cards, run-step labels), the reports (simulation, flex, ex/mEx channel lists and tables), the
montage cap image's legend, the Viewer's per-carrier layer names, the wiki and the agent plugin's
domain skill. One helper per side writes it: `electrodeSlotName` / `channelName` /
`channelElectrodes` (`desktop/src/renderer/pages/_shared/scene/model.ts`; the free-hand editor's
`autoLabel` is the same function) and `channel_electrodes` (`tit/reporting/generators/common.py`).
Display text only: `electrode_pairs`, `symmetry_pairing` values, API fields, saved montages and
on-disk names (mTI's `TDCS_A…` and `TI_AB`) are unchanged (ARCHITECTURE §4).

The Simulator's **New montage** form now picks on the head the way Ex-search's buckets do: the
scene pane draws the net the form's EEG net names (already wired) and the form and the pane share
one slot cursor owned by the page (`ScenePane` `slot`/`onSlotChange`; `ElectrodePairsEditor`
`activeSlot`/`onActiveSlotChange`). A click fills the cursor's slot and moves to the next empty slot
in E1+, E1-, E2+, E2- order; opening a slot's picker aims the next click there; clicking a set
electrode clears it; an electrode set in one slot is listed as "Already Ek±" and not pickable in
another; every slot shows its role beside its picker. **Actual size** in that mode draws the set
electrodes at the job's size and keeps the rest of the net as cap markers
(`markersFromElectrodes(…, keepUnassigned)`); a shown montage (a job row) still hides them
(ARCHITECTURE §7.2). Tests: `desktop/tests/unit/scene-pane-model.test.ts`,
`desktop/tests/unit/scene-pane-legend.test.tsx`, `desktop/tests/e2e/simulator-new-montage.spec.ts`
(net drawn, four clicks fill E1+ … E2- in order, a second click clears, a focused slot is aimed,
switching net redraws, Cancel restores), `tests/test_overlay_colour_legend.py`,
`tests/test_report_simulation_modes.py`.

**Why.** The maintainer (2026-10-28): "Channel 1 is comprised from E1+ and E1-, channel 2 from E2+
and E2-. this is important. not, 'A' and 'B'". The app used three vocabularies at once —
"Pair 1 · A", the montage image's "Ch 1A / Ch 1B" (A/B meaning the two channels of one carrier) and
Ex-search's E1+/E1- buckets — so "1A" in a report and "Pair 1 · A" in the pane named different
things. Ex-search's labels were already right and are the pattern. The New-montage pane drew no net
when **Actual size** was on, because that view hid every electrode outside a channel and a fresh
draft has none (the likeliest cause of the reported "head + GM, no net"; the guide draws every net
it packages). The job row's channel line names both electrodes by role, so its detail cell now
spans the Source to Montage columns to keep a TI job's two channels on one line at 1280 px.

**Alternatives rejected.** A typographic minus (`−`): the same label is a free-hand position's
JSON key that SimNIBS reads back, and two spellings of one name invite a mismatch. Renaming config
keys or mTI's lettered files: frozen on-disk/API names, and nothing the user reads. Hiding the
Actual size switch while writing a montage: the user then cannot see the pads they are placing.
Keeping "E24–E124" in the job row: it names no channel; compact enough, but it was a fourth
vocabulary.

**Revisit if.** A montage needs more than 26 channels (mTI's lettered files cap there), or a reader
needs the role in a place too narrow for "Ek+ name · Ek- name".

## 2026-10-28 — The Simulator's scene draws the net the user is looking at, on a head that has it

**Superseded 2026-10-28:** "The Simulator's scene is a pure function of one focus" below replaces
the which-net rule (`MontagePreview`, the editor's last net), and "The Simulator draws the head of
the job the user is working on" replaces the head rule (the guide for named montages,
`subjectForOffGuideNet`).

**Decision.** With the New montage form open the scene draws the form's net; otherwise the selected
job row's net, whether or not the row has a montage (`MontagePreview` with `net` and `name: ""`). A
new draft starts on the selected row's net. Named montages stay on the packaged guide, except a net
the guide does not package, which is drawn on the first of the previewed row's subject, the shell
subject and the usable subjects whose `eeg_nets` lists it (`subjectForOffGuideNet`).

**Why.** Maintainer report (sub-101): two rows on EEG10-10_Cutini_2011 and EEG10-20_Okamoto_2004
both drew Okamoto, because a row without a montage sent no preview and the pane fell back to the
last net touched; and New montage on BioSemi-64-10-10 drew no electrodes, because the guide
packages 8 caps (`tit/scene/guide/manifest.json`) and a cap warped from `resources/ElectrodeCaps_MNI/`
exists only in the subject's `eeg_positions`. Pinned then by `simulator-scene-net-sync.spec.ts` and
`simulator-scene-net.test.ts`, both since replaced by `desktop/tests/e2e/simulator-scene-focus.spec.ts`
and `desktop/tests/unit/simulator-scene-focus.test.ts`.

**Alternatives rejected.** Syncing the editor's net to the active row on every selection: a row's
net select changes the editor's net without selecting the row, so the two drift again. Packaging
every warped cap into the guide: a project's own uploaded caps would still be missing. Drawing
every named montage on the subject: slower first paint for the common, guide-packaged case.

## 2026-10-28 — The Simulator's scene is a pure function of one focus

**Decision.** The Simulator page holds one focus — `{ rowId, form }` in page-session state: the row
the user last touched, and whether an open form was touched after it — and the scene pane's props
are `sceneFor(resolveFocus(…), pageData)` (`desktop/src/renderer/pages/simulator/sceneFocus.ts`).
Interaction handlers are the only writers: a row's pointer-down or focus (any control in it),
**Add job** (the new row), **Duplicate**, removing the focused row (its neighbour), keyboard ↑/↓,
the candidate handoff; opening **New montage** / **Edit** / **New placement**, and pointer-down or
focus inside the open form — but not a row's action buttons (remove and settings leave the focus
where it is; Duplicate focuses the copy). The montage draft carries its own `net`; a new draft takes
the focused row's net (if the project offers it) or none, and a net switch that answers late, or
whose electrodes cannot load, never moves the cursor of a newer draft (it is refused, with a
message). A row draws only the net its cells show, and the pane's hint says what a click does there
or what to choose. **Add job** starts like the focused row (its subject and its net). No button
discards a draft: **New montage** with a draft open shows it again; **New placement** opens over a
montage draft, which waits behind it; **Edit** with a draft open shows that draft with a note. Clicking a row while a form is open
focuses the row and leaves the form and its draft open (the form loses its accent bar, the row gains
it); touching the form, or picking an electrode on the head, focuses the form again — a pick never
replaces an open draft. Removed: `montageNet` and `MontagePreview` page state, the table's
`netChoice`/`editorNet`, the preview and active-source effects, `previewRowId`/`seenPreviewRow`,
`draftWasOpen`, `seenDraftShape` and the `switchedNet` ref (the net switch prunes the draft in its
own handler). ARCHITECTURE §7.2. Tests: `desktop/tests/unit/simulator-scene-focus.test.ts` (focus ×
data table), `desktop/tests/e2e/simulator-scene-focus.spec.ts` (fifteen user paths, a–o, k–o from an
independent exploratory review), which replaces `simulator-scene-net-sync.spec.ts`. `ui/Select`
is always controlled (`value ?? ""`): an `undefined` value made Radix keep the last label, so a
cleared net or montage cell still showed the old one.

**Why.** Maintainer (2026-10-28): a fresh Simulator drew a net no job had chosen; New montage did not
draw the job's net until the form's net was switched; after Cancel, selecting another job did not
update the scene. Three stores each held "the net": the table's last-touched `netChoice` (seeded
with the first net in the catalog), a preview the table pushed up by effect (`null` for a row with
no net, which fell back to the last net), and the open draft, which won over everything. On the
base commit the new spec failed 4 of 10 paths (a fresh row drew `EEG10-10_UI_Jurak_2007.csv`; Add job
did not select the new row; New montage from a row with no net opened on another net; a row clicked
while drafting was not drawn) [measured, offscreen Electron, mock server, 2026-10-28].

**Alternatives rejected.** Closing the form when a row is clicked: loses a half-written montage for
a glance at another job. Keeping the form focused until Cancel: the click the user just made would
not change the scene, which was the complaint. Guards on the existing effects: each guard added a
state that could disagree with the others. A new job starting with no net: a batch is assembled by
adding the next job like the selected one, and its net is shown in its own cell, not hidden page
state. Resetting a draft on New montage, or closing it on New placement: work lost to a button
that does not say so.

**Revisit if.** Two forms need to be open at once, or a page outside the Simulator needs the same
focus rule (lift `resolveFocus` to `_shared`).

## 2026-10-28 — The Simulator draws the head of the job the user is working on

**Decision.** The Simulator's scene always draws the focused row's own subject's head — for a named
montage too — the montage form's row's subject, and the placement's subject; a New placement with
nothing placed starts on the focused row's subject. While that head is unavailable (no head model,
or being built) the pane draws the packaged guide and its hint says so first ("Building 101's head
model for the preview — showing the reference head meanwhile."). A net the subject does not carry is
said to be missing ("101 has no BioSemi-64-10-10.csv electrode positions."), never drawn on another
subject's head. `subjectForOffGuideNet` is deleted. Supersedes the head rule of "The Simulator's
scene draws the net the user is looking at" above. ARCHITECTURE §3, §7.2. Pinned by
`desktop/tests/e2e/simulator-scene-focus.spec.ts` (n), `scene-pane.spec.ts`, `simulator-placement.spec.ts`.

**Why.** The maintainer asked that the scene reflect what the user is working on (2026-10-28), and a
job runs on its subject's head: a row on 101 showed F3_F4 on ernie's packaged head, and a cap only
ernie carries was drawn on ernie's head for a 101 job. The Simulator already drew the subject's own
head for free-hand and snapped placements, and the Optimizer has drawn the row's head since
2026-09-17. Cost: a subject's first scene reads its head mesh (184 MB, 1.7 s in the container) and
simplifies it — of the order of the guide's own 8.4 s build — then it is cached; a warm first paint
is 91–219 ms [BENCHMARKS, scene and catalog performance, 2026-09-04–07]. The guide covers the wait,
labelled.

**Alternatives rejected.** Named montages on the guide, off-guide nets on whichever subject has them
(the rule replaced): the head shown was not the job's, and could be another subject's. Hiding the
pane until the subject's head is ready: an empty pane on every first visit.

**Revisit if.** First builds of subject scenes become slow enough on real projects that browsing
named montages waits on them (measure with the real e2e procedure in TESTING.md).

## 2026-10-29 — Stimulation focality is reported beside modulation focality, as a ratio of focalities

**Superseded 2026-10-30 in part:** a missing `hf_peak`/`hf_sar` is now computed before the
analysis instead of leaving the metrics `None`, and the default output fields include them (see
"Field meshes by default" below); the metrics and their definitions stand.

**Decision.** An analysis of a modulation field (`TI_max`, `mTI_max`, `TI_avg`, `TI_normal`)
reports `hf_focality` = mean_ROI(hf_peak) / mean_GM(hf_peak), `rms_focality` on
E_rms = √hf_power = √(hf_sar / 2), `ti_selectivity` = `roi_focality / hf_focality` and the
hot-spot size `hf_focality_*_area` on hf_peak, over exactly the ROI and GM elements and weights of
`roi_focality` (`tit/analyzer/analyzer.py` `Analyzer._carrier_metrics`; the one hf_sar → E_rms
conversion is `rms_from_hf_sar`). The carrier values are read from the same simulation's outputs:
the central surface in mesh space (msh2cortex maps every field of the TI/mTI mesh), the NIfTI of
the same tissue in voxel space. A field the run did not write leaves its metrics `None`, with
`carrier_note` naming the missing file, and a warning is logged. Ex and mEx report the same two
ratios per candidate as `HF_Focality` and `TI_Selectivity` from `tit.calc.hf_peak` of every
channel field on the leadfield; `Composite_Index` and the ranking do not use them. `hf_peak`
tries every one of the 2^(F-1) sign patterns for 3 to 8 channels and keeps the zonotope vertices
above (both exact). Pinned by `tests/test_analyzer_carrier_focality.py`,
`tests/numerical/test_analyzer_carrier_focality_real.py`, `tests/test_ex_carrier_focality.py` and
`tests/test_calc.py`.

**Why.** The TI premise is that the modulation is more focal than the kHz fields that carry it, and
until now nothing measured it: `roi_focality` alone cannot tell a focal envelope from focal
carriers. A ratio of the two focalities, both linear field ratios over one element set, answers
that directly (> 1: the envelope adds focality). E_rms, not power: a power ratio is about the square
of a field ratio, so it would not be comparable with `roi_focality`. Reading the simulation's own
`hf_peak`/`hf_sar` keeps the carrier values on the same interpolation as the modulation field
(Ernie e2e_ti, MNI (-38, 4, 2) r 10 mm: mesh hf_focality 0.879 and voxel 0.874, ti_selectivity
1.027 and 1.032 [measured 2026-10-29, `idossha/ti-toolbox:v3.1.2`, this branch mounted]).
Ex per-candidate cost [measured 2026-10-29, M2 host native, 200,000 elements, ROI 2,000]: Ex
37 → 46 ms, mEx 0.53–0.54 → 0.55–0.60 s; with the zonotope path at 4 channels mEx would have
paid +0.4 s per candidate (hf_peak 30 ms vs 422 ms at 300,000 elements).

**Alternatives rejected.** Recomputing the carriers from the `high_Frequency/` channel meshes when
`hf_peak` was not written: the central-surface values would come from interpolating E vectors
instead of the per-element field msh2cortex maps, so the two focalities would not share one
interpolation, and voxel space would need a second mesh-to-NIfTI pass. Changing the Simulator's
default output fields to include `hf_peak`/`hf_sar`: every default simulation would write and
convert two more fields to report metrics not everyone reads; the note says how to get them.
Ranking Ex candidates on selectivity: not asked for, and it would change every run's winner.

**Revisit if.** `hf_sar` is renamed `hf_power` on disk (`rms_from_hf_sar` becomes √hf_power), or
users ask for carrier metrics on runs that did not write the carrier fields often enough to make
the default output include them.

## 2026-10-29 — Candidate metrics are `number | null` in the contract's own (3.1) syntax

**Decision.** `OptimizationCandidate.metrics.additionalProperties` is `{ type: [number, 'null'] }`
(`contracts/openapi.yaml`, `contracts/CHANGES.md` 2026-10-29), and the two known violations
`tests/test_contract_response_conformance.py` carried for it are deleted. ARCHITECTURE §5.

**Why.** The document is OpenAPI 3.1, where `nullable: true` means nothing, so the contract said
"number" while the server sent null for every metric a run does not have (ex p99.9/p95, and now
`hf_focality` / `ti_selectivity` of a flex run or an older CSV). Null is the intent; the contract
was wrong, not the server.

**Alternatives rejected.** Widening the known-violation pattern for the new keys: it keeps a
contract everyone knows is wrong and grows with every optional metric.

## 2026-10-30 — Field meshes by default: TI_max, hf_peak and hf_sar saved, NIfTIs opt-in, the rest on demand

Supersedes, in part, 2026-10-29 "Stimulation focality …" (its rejected alternatives "recompute the
carriers from the channel meshes" and "change the default output fields" are both adopted here).

**Decision.** A simulation saves `TI_max` (`mTI_max`), `hf_peak` and `hf_sar` into its one
volume mesh `<sim>/<TI|mTI>/mesh/<sim>_<TI|mTI>.msh` by default
(`tit.constants.DEFAULT_OUTPUT_FIELDS`; `SimulationConfig.output_fields=None` resolves to it, or to
its carrier fields `hf_peak`, `hf_sar` for `carrier_only`, so the one rule is "every default field
the run defines"). `TI_avg` and `hf_power_density` stay opt-in. NIfTI conversion is opt-in through
the existing `map_to_vol` (SimNIBS's own name for "write NIfTI volumes", a recorded no-op until
now): on, `mesh2nii` writes one 3-D `<mesh>_subject_<field>.nii.gz` per field of the brain, grey and
white field meshes (and `_MNI_MNI_` with `map_to_mni`, which now requires `map_to_vol`), and
`tit.volume_fields.check_niftis_match_meshes` fails the run unless the NIfTI set equals the mesh
field set name for name. A step that needs a field or NIfTI the run did not save produces it with
`tit.volume_fields` — the same `compute_volume_fields` the simulator calls, on the channel meshes
every run keeps in `high_Frequency/mesh/`, cropped by the same `BRAIN_TAGS` — persists it (field
into the volume mesh, grey/white re-cut, central surface regenerated by `msh2cortex`; NIfTI into
`<mode>/niftis/` under the simulator's name), says one sentence through the caller's logger before
doing it, and records it (`AnalysisResult.on_demand_note`). Callers: `Analyzer.__init__` (mesh and
voxel; `volume_fields_read` names what an analysis reads, carriers included), the group NIfTI
loader (`tit.stats.nifti`, so group comparison and NIfTI averaging), Nilearn visuals and the
sub-cortical Visual Exporter. No fallback: missing channel meshes or run record, an envelope of a
carrier-only run, or an unsaved `hf_power_density` (its conductivity is not kept) raise
`FieldUnavailableError` naming what is missing, and job preflight refuses the job with the same
text (`check_producible`, filesystem only, no SimNIBS import). A run whose record has `map_to_vol` also gets the produced
field's NIfTIs in every space it wrote, so the NIfTI set stays the mesh field set after on-demand
production; a run without NIfTIs keeps only what voxel steps wrote, and no empty `niftis/` folder.
The catalog's `carrier_only` lets the Analyzer offer a carrier-only run its carrier fields only.
The simulation report voxelises its
envelope into a scratch folder (not persisted); the Viewer's simulation scene shows the grey field
mesh coloured by `mesh_field` `TI_max` (windowed from its own values when no NIfTI exists).
Pinned by `tests/test_sim_fields_on_demand.py`, `tests/test_analyzer_on_demand.py`,
`tests/test_viewspec_field_mesh.py`, `tests/test_sim_config.py`, `tests/test_sim_pipeline.py`,
`tests/test_jobs_preflight.py` and `tests/numerical/test_sim_fields_on_demand_real.py`.

**Why.** Every analysis of a modulation field reads `hf_peak`/`hf_sar` for its carrier metrics,
so a default that omitted them made the default analysis incomplete; NIfTIs, converted for every
field, tissue and (optionally) space, were most of a run's post-processing time and disk while
most analyses are mesh analyses. Producing on demand from the kept channel meshes with the
simulator's own function gives bit-identical values to having selected the field
(`tests/numerical/test_sim_fields_on_demand_real.py`), and persisting into the volume mesh before
`msh2cortex` keeps carrier and modulation fields on one interpolation, which was the 2026-10-29
reason for rejecting recomputation. Ernie, `AF3_PO10_AF4_Oz` (EEG10-10_UI_Jurak_2007, 1 mA,
scalar), defaults [measured 2026-10-30, `idossha/ti-toolbox:v3.1.2` emulated amd64 on the M2 host,
this branch's `tit/` mounted]: the run took 9 min 43 s with no NIfTI written (the report
voxelised its grey/white envelope in /tmp); a voxel GM sphere (-30, 20, 30) r 10 mm then wrote
its three grey NIfTIs on demand in 38 s (roi_mean 0.1687 V/m, hf_focality 0.871, ti_selectivity
1.065); a mesh `TI_avg` sphere there produced `TI_avg` into the 442 MB volume mesh, re-cut grey
and white and regenerated the central surface in 3 min 26 s (hf_focality 0.859,
ti_selectivity 1.060).

**Alternatives rejected.** A new `write_niftis` flag: `map_to_vol` already means exactly that in
SimNIBS and every config carries it, so a second name would leave a dead one. Keeping NIfTIs on by
default with fewer fields: every consumer that reads a NIfTI would still need the on-demand path
for the fields left out. Producing on demand without persisting: every later analysis would redo
the work, and the Viewer and catalog would not see the field. Silently dropping `TI_max` from an
explicit carrier-only list: hides a mistake; the explicit list is still validated. Reconstructing
the conductivity for `hf_power_density` on demand from the run record: it depends on the tensor
file, overrides and anisotropy settings at solve time, and a guessed conductivity is a wrong
number with no marker.

**Revisit if.** Runs stop keeping `high_Frequency/mesh/` (the on-demand inputs), the conductivity
of the solve is kept (then `hf_power_density` can be produced too), or TetraVox's per-field
metadata key ships (units/labels for the field switch; not written yet).

## 2026-10-30 — On-demand persistence is staged and crash-safe; MNI implies NIfTIs; voxel reads what exists first

Amends "Field meshes by default" above, after review.

**Decision.** (1) A production writes the volume mesh, its grey/white copies, the central surface and
any NIfTIs into a hidden `<sim>/<mode>/.on-demand-*` folder and moves them into place with
`os.replace`, derived files first and the volume mesh last; `_missing` reads the volume mesh, so a
saved field implies complete derived files. A killed producer's stage is removed by the next one
under the lock. Pinned by `test_a_production_killed_midway_leaves_nothing_half_written_and_a_rerun_completes`.
(2) `map_to_mni=True` sets `map_to_vol=True` (MNI output is a NIfTI) instead of refusing the config,
so older specs and replays still run; the Simulator shows MNI as a sub-option that ticks the NIfTIs.
(3) A voxel analysis asks `select_field_file` first and produces only when it finds nothing, so an
older/renamed NIfTI or a NIfTI-only archive analyses; preflight follows the same order. Only the
analysed field must be saved or producible; carriers that cannot be produced leave the carrier
metrics `None` with the reason in `carrier_note`. (4) An unreadable field-mesh header is a
`FieldUnavailableError` naming the file, not a skip. (5) Auto on a carrier-only run is `hf_peak`
(`field_selector.default_field`). (6) fsaverage: the projection computes `TI_max`, `TI_normal`,
`hf_peak` and `hf_sar` from the overlays and channel meshes regardless of `output_fields`, so a
field produced into the mesh later is already on fsaverage when the run had `map_to_fsavg`;
`TI_avg` and `hf_power_density` are never projected, and surface statistics refuse them with that
reason. (7) The report voxelises through `tit.volume_fields.voxelise` and shows why a figure is
missing.

**Why.** A crash after the mesh rename could leave truncated derived files that `_missing` /
`_saved` then trusted forever. Refusing `map_to_mni` alone broke older job specs for no gain.
Producing before looking would refuse archives that have exactly the NIfTI needed.

**Measured.** The grey field mesh the Viewer now opens is 112 MB for Ernie
(`grey_AF3_PO10_AF4_Oz_TI.msh`, 111,879,220 bytes, 2026-10-30 run above); kept visible.

## 2026-10-30 — The Simulator's defaults for new jobs are the user's own

**Decision.** Settings ▸ Simulator holds the user's defaults for new simulation jobs, in the same
`SimulationSettings` form as a job's Job settings dialog. They are stored in `localStorage` as the
changes from `defaultJobSettings()` (the factory defaults, still `x-app-defaults.sim` over the
schema), so a factory default the user never changed keeps following the app. A new row carries no
settings and runs with them; **Reset to defaults** returns to them; **Restore factory defaults**
clears them. A new row no longer copies the settings of the row configured last (2026-09-06
behaviour, superseded): a job's own settings are that job's only. Pinned by
`desktop/tests/unit/simulator-user-defaults.test.tsx`.

**Why.** The user asked for their own defaults with per-job overrides that do not leak; copying the
last-configured row made one job's override reach the next. Duplicate still copies a row.

**Alternatives rejected.** A server-side store beside the Pre-processing preferences
(`tit.surfer_settings`), which would also reach agent jobs: a new route, contract and Python for a
preference nobody asked agents to follow; `localStorage` matches Execution and the theme. Storing
the whole form: a later factory change would never reach a user who changed one unrelated field.

## 2026-10-30 — Field renames and display labels: `hf_sar` is `hf_rms`, carrier metrics say which carrier field

**Superseded 2026-11-02 (in part):** item (4)'s exposure-limit and compliance statements; see
"Field metrics are described, never ranked for compliance" below.

**Decision.** (1) The saved field `hf_sar` (`Σ|E_c|²`, (V/m)²) is replaced by `hf_rms` =
`sqrt(hf_power)` = `sqrt(½Σ|E_c|²)` in V/m, the RMS in-situ carrier field over time; an old run's
`hf_sar` is never read, and its `hf_rms` is produced on demand from the channel meshes. (2) Every
field gets a display label in `FIELD_REGISTRY`: `TI_{max}`, `mTI_{max}`, `TI_{normal}`,
`TI_{avg}`, `HF_{peak}`, `HF_{rms}`, `p_{HF}` (maintainer's table, 2026-10-30;
`hf_power_density` keeps its saved name, label `p_{HF}`, one constant to rename). The desktop
draws them with `<sub>` through one helper; TetraVox gets them as the mesh layer's `fields` block
(0.6.3 ignores it, verified by the maintainer; 0.6.4 renders `X_{sub}`). (3) Analyzer metrics
`hf_focality`→`hf_peak_focality`, `rms_focality`→`hf_rms_focality` (now the focality of the
saved `hf_rms`; the private `rms_from_hf_sar` conversion is gone), `hf_focality_*_area`→
`hf_peak_focality_*_area`, `hf_roi_mean`/`hf_gm_mean`→`hf_peak_roi_mean`/`hf_peak_gm_mean`,
`rms_roi_mean`/`rms_gm_mean`→`hf_rms_roi_mean`/`hf_rms_gm_mean`; Ex/mEx column `HF_Focality`→
`HFpeak_Focality`; group columns `HF_Focality`/`RMS_Focality`→`HFpeak_Focality`/`HFrms_Focality`;
`ti_selectivity` / `TI_Selectivity` unchanged. (4) Docs state `hf_peak` is zero-to-peak and the
quantity to compare with ICNIRP 2010 / IEEE C95.1-2019 (RMS tables, peak limit √2 × RMS,
amplitudes summed across carriers, after the 2×2×2 mm³ cube + 99th percentile / 5 mm line
averaging; per-element values are not the compliance quantity), that `hf_rms` is not a compliance
metric (up to √N low for N carriers), and that `hf_power_density` is absorbed (Joule) power
density, never SAR (no SAR limit below 100 kHz). Pinned by `tests/test_field_registry.py`
(`TestDisplayLabels`) and `tests/test_field_rename_guard.py`.

**Why.** `hf_sar` was neither SAR nor a field strength, so every consumer converted it
(`sqrt(hf_sar/2)`), and the name invited comparison with SAR limits that do not apply at 1–10 kHz.
`hf_focality` did not say which carrier field. All of it is unreleased, so no alias is kept.

**Alternatives rejected.** Keeping `hf_sar` with a better description (the conversion stays in
every reader); `hf_power` on disk ((V/m)², not comparable with a field ratio); aliases for the old
metric names (the branch is unreleased; an alias is a second spelling to keep forever).

## 2026-10-30 — One central surface mesh per run, written in process; no overlays, no tissue meshes

**Decision.** A TI/mTI run writes `<m>/<TI|mTI>/mesh/<m>_<TI|mTI>.msh` (every volume field) and
one `<m>/<TI|mTI>/mesh/surfaces/<m>_<TI|mTI>_central.msh` (every volume field and `TI_normal` as
node data, lh then rh), made by `tit.volume_fields.central_surface` with SimNIBS's own
`ElementData.interpolate_to_surface` inside the grey-matter tetrahedra, one stacked call per
hemisphere. SimNIBS's `map_to_surf` overlays (`SimulationConfig.map_to_surf` is kept, unused, so
older configs load), `msh2cortex`, the `surface_overlays/` folder, FreeSurfer `lh|rh.*` files,
`<m>_normal.msh`, `grey_`/`white_` meshes, mTI `TI_AB`/`TI_CD` meshes and our `.opt` views are
gone. Grey/white NIfTIs keep their names and are converted from the volume mesh cropped on the
fly (`tit.tools.mesh2nii.TISSUE_TAGS`). The Viewer shows the volume mesh with every tissue but
grey matter hidden (`tagStyle`, which TetraVox 0.6.3 honours) and windows it on grey-matter
elements. Readers switched: field selector and analyzer (`TI_normal` and the normal statistics
from the central surface), ROI overlay, fsaverage (`TI_normal` from the central surface; its
other fields still from the channel meshes, so published fsaverage numbers do not move), job
preflight (mesh analyses and the fsaverage projection ask `check_surface_producible`), report
envelope voxelisation, viewspec. An old run is upgraded on demand: its central surface is rebuilt
from its volume mesh when missing or lacking a field, `TI_normal` copied from its `_normal.msh`
(same nodes) or else computed from the channel meshes, after a node-count check against the m2m
surface; nothing is deleted. Pinned by `tests/numerical/test_central_surface_real.py` (Dataset 000
ernie run of 2026-09-23: nodes identical, max |ΔTI_max| 3.05e-15 V/m against msh2cortex, max
|ΔTI_normal| 2.78e-16 V/m against the old `_normal.msh` [measured, 2026-10-30, v3.1.2 image]),
`tests/test_ti_normal_direction.py`, `tests/test_sim_fields_on_demand.py` and
`tests/test_viewspec_field_mesh.py`.

**Why.** On Ernie the overlays and `msh2cortex` took 291 s + 224 s of a 1011 s emulated run, and
most of the 36 files the old layout wrote beyond the new one were read for `TI_normal` only; the
grey/white meshes duplicated the volume mesh (132 MB) for the Viewer and NIfTIs, which a crop
gives in ~0.3 s.

**Measured** (sub-ernie, montage AF3-PO10 / AF4-Oz, 1 mA, scalar, defaults, image v3.1.2 emulated
on the maintainer's Mac, 2026-10-30, logs in the run's `documentation/`): before -- surface
overlays 291 s, `msh2cortex` 224 s, run 1011 s, 53 files, 1,519,895,618 bytes; after -- central
surface 90.6 s, run 731 s, 17 files, 1,251,545,498 bytes; the fsaverage medians are equal
(`TI_max` 0.176, `TI_normal` 0.060, `hf_peak` 0.193, `hf_rms` 0.103 V/m).

**Alternatives rejected.** Keeping `msh2cortex` for the volume fields and computing only
`TI_normal` in process (two interpolations of the same fields, and the subprocess); keeping
`grey_` meshes for the Viewer (the scene format hides tissues itself); reading old runs'
`_normal.msh` or `grey_` meshes in place (two layouts to read forever; the producer upgrades
instead).

## 2026-10-30 — An old run's `TI_normal` is copied from its `_normal.msh`, not recomputed

**Decision.** When the on-demand producer rebuilds an old run's central surface and the run has
its `<sim>_normal.msh` (`<sim>_mTI_normal.msh`), `TI_normal` is copied from it rather than
computed again from the channel meshes (coordinator's decision, 2026-10-30). **Why.** It is the
same value on the same nodes (the old overlays and the m2m central surface share them; the
recompute agrees to 2.78e-16 V/m, `tests/numerical/test_central_surface_real.py`), and copying it
lets a run whose channel meshes were deleted still be upgraded. `tit/volume_fields.py` is the one
reader of that file, allowlisted as such in `tests/test_field_rename_guard.py`.

## 2026-10-31 — `SimulationConfig` drops its no-op fields; old job specs with them are refused

**Decision.** `map_to_surf`, `tissues_in_niftis` and `open_in_gmsh` are removed from
`SimulationConfig` (supersedes the "kept, unused" clause of the 2026-10-30 central-surface
entry). The `tit.sim` runner reads leniently, so an older `config.json` carrying them still runs;
job submission stays strict (`check_job_config`, `refuse_unknown_keys`), so a stored job spec that
carries them -- a Simulator job seeded from **Results ▸ Evaluated candidates** before this
change, whose candidate `simulation_config` held all three -- is refused on rerun with the key
named. Pinned by `tests/test_runners_deserialize.py::TestSimMain::test_a_config_with_the_removed_fields_still_runs`.

**Why.** None changed an output; keeping them meant documenting, serialising and previewing three
settings that do nothing.

**Alternatives rejected.** Dropping the retired keys at submit, as `pre`'s `LEGACY_KEYS` are
translated (a permanent alias for three dead names, for a rerun that a fresh simulate from the
candidate replaces); deprecating them for a release first (there is no behaviour to deprecate).

## 2026-10-31 — `ViewSpec.freeview_args` is removed after its one release

**Decision.** The deprecated `freeview_args` field, kept for one release by the 2026-09-03 (One
Docker image and a real development loop) decision, is removed from `ViewSpec` with
`tit.viewspec.to_freeview_args` / `freeview_command`. **Why.** No route launches Freeview, and no
reader exists in the desktop, the server, the agent plugin or the wiki (searched 2026-10-31).
**Alternatives rejected.** Keeping it optional (a field nothing reads, recomputed on every view).

## 2026-10-31 — Report slice panels are never cropped

**Decision.** `tit.plotting.slices` drops `brain_box`: every panel of the simulation and DTI QC
reports is its whole slice of the volume, framed by `MARGIN` (8) black voxels in `mosaic`. The
simulation report also takes both tissues from the field mesh when the run's NIfTIs hold grey
matter only. Pinned by `tests/test_plotting_slices.py`,
`tests/numerical/test_report_simulation_figure.py` and `tests/test_report_simulation_edges.py`.

**Why.** The crop was the grey/white (simulation) or charm brain (DTI QC) mask's bounding box plus
5-6 voxels, so the T1 under it lost the scalp on every side (sub-ernie rv_mTI, 2026-10-31: grey
matter spans RAS voxels 34-169, 21-203, 94-225 of 208 x 256 x 256), and a brain touching the grid
edge would have had no margin at all.

**Alternatives rejected.** A head box from a thresholded T1 (noise and fat make the threshold
subject-dependent; the whole slice needs none); keeping the crop and adding padding (still cuts
the scalp).

## 2026-10-31 — Reports give the 99.9th percentile, never a raw maximum

**Decision.** The simulation report reports the grey-matter 99.9th percentile as the peak and
locates the hot spot (`hotspot_centre`, the voxel its figure is centred on) instead of the raw
maximum's voxel; the ex-search report drops its `TImax_ROI` tile and column (the CSV keeps it).
Pinned by `tests/test_reporting_runs.py` and `tests/numerical/test_reports_realdata.py`.

**Why.** A single voxel's or element's maximum is mesh noise; the 99.9th percentile is the robust
peak the reports already headline, and two "peaks" on one page invite the wrong one.

**Alternatives rejected.** Computing an ROI 99.9th percentile in ex-search (changes the engine and
its CSV for a display value); keeping the maximum beside the percentile.

## 2026-11-01 — Ex/mEx candidate review shows `final_output.csv` itself

**Decision.** For Ex and mEx runs, **Results ▸ Evaluated candidates** is the run's
`final_output.csv`: `tit.opt.candidate_catalog` passes each row through as `csv` (column order
kept), the table renders those columns and cells as written, a header click sorts every row on the
server (`sort` accepts any CSV column), and the plot's vertical axis lists only the CSV metric
columns with a number, against `TImean_ROI`, with 1-2-5 ticks. Flex review is unchanged (its DOM is
byte-identical before and after, checked 2026-11-01). Pinned by
`tests/test_candidate_catalog.py::test_ex_rows_carry_their_csv_row_verbatim_and_sort_by_any_column`,
`desktop/tests/unit/candidate-browser.test.tsx` and `desktop/tests/e2e/results.spec.ts`.

**Why.** The table mapped CSV columns onto flex metric slots: it renamed them (ROI mean, whole-GM
mean, ROI / whole-GM mean), showed two flex-only columns as "Unavailable" in every row, left out
`TImax_ROI` and the currents and named rows `ex-<index>`, so the CSV and the table could not be
matched column for column (user report, 2026-11-01).

**Alternatives rejected.** Parsing the CSV in the renderer (a second reader, and up to 250,000 rows
in the page); mapping more CSV columns into `metrics` (still a translation of the file, not the file).

## 2026-11-02 — Field metrics are described, never ranked for compliance

**Decision.** The toolbox presents every field metric neutrally: its registry description, the
desktop tooltip, the wiki, the API docs and the agent plugin state what the quantity is, its
formula, units and convention (`hf_peak` zero-to-peak, `hf_rms` an RMS over time), with the
citation that sources the formula (Cassarà et al. 2025 Eq. 3 for `hf_peak`; IEEE C95.1-2019 p. 35
for SAR = power density / ρ). No field is designated the one to compare with exposure limits,
none is called "not a compliance metric", and no ICNIRP 2010 / IEEE C95.1-2019 comparison advice
(√2 × RMS limits, spatial averaging, "no SAR limit below 100 kHz", the √N underestimate) is given.
No field is hidden, disabled or steered against for policy reasons; options stay disabled only
where the field cannot be produced (`TI_normal` in voxel space, an unsaved `hf_power_density`,
envelope fields of a carrier-only run). The wiki section on `hf_peak`/`hf_rms`/`hf_power_density`
is headed "Carrier fields", not "Safety metrics" (its `#safety-metrics` anchor is kept for the
released v3.0.0 notes that link it). Supersedes item (4) of the 2026-10-30 field-rename entry.
Pinned by `tests/test_field_registry.py::TestOutputFieldDefinitions` and
`desktop/tests/unit/field-descriptions.test.ts`.

**Why.** Maintainer, 2026-11-02: "remove the compliance metrics … we should not limit users
regarding metric never." Which quantity a study compares with which standard is the user's
decision; the toolbox computes and saves the fields and says what they are.

**Alternatives rejected.** Keeping the guidance in the wiki only (the wiki is what users read, so
it still steers them); removing `hf_rms` or `hf_peak` (the request keeps every metric).

## 2026-11-02 — The desktop links to the wiki for what a field is

**Decision.** The Simulator's Output fields (Job settings and Settings ▸ Simulator, one form) carry
no field tooltips: a **Field definitions** link beside the heading opens
`wiki/field-definitions/#quantities-of-interest` (on the Analyzer page until it was split on
2026-11-03), and the carrier-only control's **Read more** opens
`wiki/simulator/#carrier-only-control`, both through the app's `ReadMore` (system browser in the
app, a new tab in a browser). `pages/analyzer/fields.ts` no longer copies the registry's
descriptions. This replaces "the desktop tooltip" in the entry above; the rest of that entry
stands. Pinned by `desktop/tests/unit/field-descriptions.test.ts`, `tests/test_docs_deeplinks.py`
and `desktop/tests/e2e/simulator.spec.ts`.

**Why.** Maintainer, 2026-11-02: "instead of this dense tooltip we should just give the link to the
place in the docs that explains it." The wiki already defines every field once, with its formula.

**Alternatives rejected.** Shorter tooltips (still a second copy of the definitions to keep in
step); one link per checkbox (six links to one section).

## 2026-11-02 — mTI is limited to 12 channels

**Decision.** A montage has at most 12 channels (24 electrodes), down from the 26 that mTI's
lettered channel files (`TDCS_A` … `TDCS_Z`) allowed. The limit is one constant,
`tit.constants.MAX_MTI_CHANNELS`, read by `tit.sim.config.check_electrode_pairs` (so
`SimulationConfig`, `POST /api/validate/sim`, plans, montage and free-hand catalog writes refuse 14+
channels) and by `mTISimulation`'s own guard; the desktop mirrors it once as `MAX_MTI_CHANNELS` in
`desktop/src/renderer/pages/simulator/types.ts`, which `isValidPairCount` (montage editor, free-hand
editor, job-row problem) reads. `tit.calc` is not capped: an envelope of more fields is still
mathematics, only the product refuses it. Pinned by
`tests/test_sim_config_cross_field_rules.py`, `tests/test_catalog_write_validation.py`,
`desktop/tests/unit/simulator-defaults.test.ts` and `desktop/tests/unit/freehand-placement.test.ts`.
Replaces the 26-channel ceiling of the 2026-10-22 rule and the "more than 26 channels" revisit
condition of the 2026-10-28 channel-naming entry.

**Why.** Maintainer, 2026-11-02: limit mTI to 12 channels "for now".

**Alternatives rejected.** Folding the cap into `is_valid_pair_count` (it would also cap `tit.calc`,
which is not a product limit); per-site literals (the limit is to be raised later in one place).

**Revisit if.** A study needs more than 12 channels: raise both constants together.

## 2026-11-03 — The electrode-overlay tool's inputs are checked at submission

**Decision.** Job preflight gains a `tools` checker: for `tit.tools.electrode_overlay` it reads the
job's argument list with the tool's own parser (`build_parser()`, factored out of its `main`) and
refuses a missing simulation config, reference NIfTI or `--eeg-positions-dir` with the same HTTP
422 `{detail: "Missing inputs", missing: [...]}` every other kind uses, resolving a relative path
against the project as `check_tool_args` jails it. Other tool modules and an argument list the
parser refuses still return nothing. Replaces "`tools` returns nothing" in ARCHITECTURE's *Missing
inputs are refused at submission*. Pinned by
`tests/test_jobs_preflight.py::test_electrode_overlay_tool_needs_its_config_reference_and_net` and
`tests/test_jobs_routes.py::test_an_electrode_overlay_tool_job_with_a_missing_config_is_refused_not_queued`.

**Why.** The v3.1.3 smoke matrix (row `tools_electrode_overlay`, job 6f516be8f8194e40) showed the
one kind still accepted with a missing input: it queued, started and died with a
`FileNotFoundError` traceback, where the six other rows with missing inputs got a readable 422.

**Alternatives rejected.** A hand-written argument scan (a second reading of the tool's command line
that can disagree with argparse); checking every tool's positionals (inputs and outputs are not
distinguishable without each tool's own parser); a readable error inside the tool (it would still
queue a job that cannot run).

## 2026-11-04 — White-matter networks: DIPY tractography in m2m world, fields at the containing element

**Superseded in part 2026-11-04** (one tractography route: the tensor route, PTT and the linear
sampler are removed).

**Decision.** A new module `tit.tract` (ARCHITECTURE §15) adds tractography-defined white-matter
targets: DIPY whole-brain tracking (single-shell CSD + ACT + probabilistic for QSIPrep DWI; EuDX on
the DTI V1 when only the m2m tensor exists), endpoint-to-region association by a KD-tree of
annotation vertices and label-volume voxel centres within 3 mm, TI fields sampled at the
tetrahedron containing each streamline point, a TRX/JSON/NPZ output contract, and a tract-density
mask that runs through the existing flex/ex ROI types unchanged. No new dependency: DIPY 1.12.1 and
trx-python are already in the image. `TractConfig` gets a `_type` discriminator but stays out of
`CONFIG_CLASS_REGISTRY` until it becomes a job kind, so the generated contract schema is unchanged.

**Why.** The toolbox handled grey-matter ROIs only. The frame chain is the one the DTI extractor
already uses: the QSIPrep ACPC -> T1 map rebuilt here equals the one `DTI_coregT1_qc.json` records
to 5e-7 (the same code, so only self-consistency); the independent evidence that the map is right
is that record's own NCC of 0.984 between QSIPrep's ACPC T1 and the m2m T1 under it. The 8-flip
check makes a wrong frame fail the run: for the csd route the tangent/V1 coherence against the
tensor's separate b <= 1500 fit (CHN: unflipped 0.985 median |cos| against 0.87-0.88 for the
flips on the 48-voxel block; run 2026-11-04); for the tensor route, which follows that V1 and so
cannot be scored against it, the mean streamline length (MRtrix `dwigradcheck`'s criterion).
Synthetic volumes with a planted direction on LPS, PSR and oblique affines pin the frame code
(`tests/numerical/test_tract_frames.py`). The element lookup is exact for SimNIBS's
piecewise-constant field; SPR/linear interpolation is kept as the comparison method. Because that
field is constant per tetrahedron, the activating function is the derivative of `E . t` smoothed
over +/- 2 mm (its value otherwise grew as the step shrank: 15, 25, 40 V/m^2 at 1, 0.5, 0.25 mm on
an ernie bundle, against 11.6, 13.0, 13.1 now). Alignment is reported with its baseline: `ti_avg`
(the envelope averaged over directions) gives `ti_avg / ti_max`, what `ti_along / ti_max` is for
a random direction (0.475 on that bundle), and `ti_along / ti_avg` above 1 means more envelope along
the fibre than along a random direction.

**Alternatives rejected.** Multi-shell CSD (DIPY's needs cvxpy, absent from the image); MRtrix3 or
TractSeg inside the image (not installed; MRtrix stays the external reference, `tractogram_acpc.tck`
is written for it); STREAM-4D's code (non-commercial licence, incompatible with GPL-3; its method is
re-implemented and cited); union-of-vertices association (gives several labels per end, which a
connectome cannot use); a default stimulation threshold or a designated metric (see the 2026-11-02
"Field metrics are described" entry); RecoBundles/HCP842 named bundles (a 300 MB download and an
emulated whole-brain SLR; left for later).

**Revisit if.** cvxpy enters the image (multi-shell CSD), or the module becomes a job kind (register
the config, regenerate the contract).

## 2026-11-05 — DIPY ACT accepts the inferior brain-stem exit

**Superseded in part 2026-11-04** (one tractography route: the tensor route, PTT and the linear
sampler are removed).

**Decision.** `tit.tract`'s csd route marks brain-stem, cerebellar-WM and spinal-cord voxels
(label volume 16, 7, 46, charm 512) that have no fitted fibre orientation as a valid ACT end
(`tracking.inferior_exit`, ARCHITECTURE §15). Ending in CSF stays invalid. Pinned by
`tests/numerical/test_tract_frames.py::test_act_keeps_a_tract_leaving_the_mask_through_the_brain_stem_only`.

**Why.** The DIPY-vs-MRtrix3 comparison found almost no corticospinal streamlines in CHN's DIPY
tractogram. Read back with `return_all` (2026-11-05): the DWI brain mask, and so the FOD, stops at
z -62 mm ACPC inside charm's spinal cord, which charm calls WM; descending streamlines stopped
there with no direction, and DIPY's ACT dropped them (no kept streamline reached below -55 mm).
MRtrix ACT accepts streamlines that leave this way. With the exit, on the comparison agent's own
measures (`validation/v1_compare/scripts/12_brainstem_check.py`, re-typed): cortex to lower brain
stem 0.005 % to 0.46 % of streamlines, entering the brain stem 3.1 % to 5.0 %, and 37 % of those
end within 5 mm of its bottom (0 % before); MRtrix iFOD2 with ACT on a 5TT from the same charm
tissues gives 0.54 %, 10.2 % and 24 %.

**Alternatives rejected.** Treating every WM voxel outside the DWI mask as a valid end (accepts
streamlines cut off at susceptibility drop-outs anywhere); `return_all=True` for the tractogram
(keeps streamlines ending in CSF); particle-filtering tractography (backtracking; heavier, and the
missing streamlines were not CSF endings). Changing the tracker defaults for tortuosity: on CHN,
probabilistic max_angle 20 / pmf 0.2 raises mean |t . V1| from 0.878 to 0.905 but keeps 32 % fewer
streamlines, and PTT (now `algorithm: "ptt"`) gives 0.890 at 4.4x the run time; not enough to
change the default.

## 2026-11-04 — One tractography route; tensor-only and PTT removed per user

**Decision.** `tit.tract` offers one route: QSIPrep-preprocessed DWI -> single-shell CSD -> ACT
(charm tissues, with the deep-grey and inferior-exit rules) -> DIPY probabilistic tracking, and one
field sampler, the element containing each point (ARCHITECTURE §15). Removed:
`TrackConfig.route` and the tensor-only EuDX route with its `fa_threshold` and streamline-length
flip check (`eudx_on_tensor`, `tensor_flip_test`, `track_tensor`, `resolve_route`);
`TrackConfig.algorithm` and the PTT direction getter; `AssessConfig.method` and the `"linear"`
sampler. A subject without QSIPrep output, or without the m2m DTI tensor the frame check reads,
is refused in `tracking.csd_inputs` naming the path and the `tit.pre` step that makes it.
`tensor_peaks`/`m2m_tensor` stay: the CSD frame check's coherence reads the tensor's V1 through
them; `tit/pre/qsi` (the anisotropic-conductivity pipeline) is untouched. Pinned by
`tests/numerical/test_tract_frames.py` (CSD on LPS, PSR and oblique affines; `tensor_peaks`
against the FA closed form) and `tests/numerical/test_tract_fields.py` (the V2 comparison now
calls SimNIBS's `interpolate_scattered` directly).

**Why.** The user's rule (2026-11-04): "we do not need multiple approaches. if using the raw
diffusion data is better, this is what we offer. no need to offer secondary lesser approaches."
The tensor route cannot resolve crossing fibres; PTT was kept off by default (the 2026-11-05
entry above: 0.890 mean |t . V1| against the probabilistic tracker's 0.878 at 4.4x the run time,
CHN); the linear sampler is a smoothed reading of a field that is constant per element.

**Alternatives rejected.** Keeping them as hidden or deprecated options (still a second approach
to document and test); deleting the V2 comparison with the option (its evidence that the element
lookup agrees with SimNIBS's interpolation is kept as a test). Subjects with only an m2m tensor
(ernie) cannot be tracked; that is the intended cost.

**Supersedes** the tensor-route, `algorithm: "ptt"` and `linear`-method parts of the 2026-11-04
"White-matter networks" and 2026-11-05 "inferior brain-stem exit" entries.

## 2026-11-04 — Tract renders join the `blender` job kind as `TractVisualConfig`

**Decision.** `tit.blender.__main__` dispatches a fifth `_type`, `TractVisualConfig`, to
`tit.blender.tract_publication.run_tract`; the config is registered in `tit.config_io`, the server's
ambiguous-kind table and the plan's output-directory table, and `contracts/openapi.yaml` gains its
`x-tit-config: TractVisualConfig` placeholder and `PipelineConfig` member (additive: a client that never
sends it is unaffected). ARCHITECTURE §8 *Tract renders are a `blender` job* describes the outputs.
Pinned by `tests/test_tract_viz.py`, `tests/numerical/test_tract_viz_real.py`,
`tests/test_config_schema.py` and `tests/test_config_registry_guards.py`.

**Why.** The tract pipeline (`tit/tract/`) writes per-fibre field values that need publication
stills, videos, an interactive view and a connectome figure; every other visual export is already a
`blender` job with the same process boundary (SimNIBS-side extraction, Blender-side scene).

**Alternatives rejected.** A new job kind (the boundary, locks and costs are the montage export's);
a hand-authored HTML viewer (data must be generated per run); matplotlib-only 3-D (no tubes, glow or
transparency at publication quality); STREAM-4D's code or scene file (non-commercial licence).

**Named `TractVisualConfig`, not `TractConfig`** (renamed 2026-11-04 when `feat/tract-network` and
`feat/tract-viz` were integrated): both branches registered `"TractConfig"` in
`tit.config_io._TYPE_DISCRIMINATED_BY_NAME`, so `tit.tract`'s runner config and this render config
would have written the same `_type` and a dict literal would have kept only one entry. The render
config, the only one of the two on the wire contract, took the new name; `tit.tract.TractConfig`
keeps its name for the day it becomes a job kind. Pinned by
`tests/test_tract_viz.py::test_render_and_runner_tract_configs_carry_distinct_type_tags`.

**Measured** (2026-11-04, synthetic 8 092-streamline tractogram in sub-ernie, this machine): one
2400×1600 still at 48 EEVEE samples took 893 s in the image's Blender 4.4.3 under amd64 emulation
and 3.9 s in a host Blender 5.1; stills default to 32 samples, and the videos are opt-in.

## 2026-11-05 — Tractography's frame check fits its own tensor; the m2m DTI tensor is not needed

**Decision.** `tit.tract`'s track stage fits the frame check's reference tensor itself
(`tracking.dti_reference`: the DTI extractor's `fit_tensor`, DIPY WLS, on the tracked QSIPrep DWI
and brain mask, b0 + shells up to 1500 s/mm^2, else the lowest shell; recorded in `qc.json`
`dti_reference`) and compares tangents with its principal eigenvector in ACPC world. Tracking
needs only QSIPrep output and the charm m2m folder; `tensor_peaks`/`m2m_tensor` and the m2m-tensor
refusal are gone (ARCHITECTURE §15). Supersedes that refusal in the 2026-11-04 "One tractography
route" entry. Pinned by `tests/numerical/test_tract_frames.py::test_frame_check_reference_is_the_planted_direction_from_the_dwi_alone`.

**Why.** A 43-participant EEG study will have QSIPrep output but no m2m tensor unless it also runs
the separate DTI extraction, which the tractography does not otherwise use. The same fit on the
same data is the independent low-shell estimate the check needs (CSD runs on the high shell).

**Alternatives rejected.** Keeping the m2m tensor as an optional reference (two references, two
code paths); dropping the frame check (it is what catches a wrong gradient frame).

## 2026-11-05 — Tractography's CSD shell defaults to the one closest to b3000, not the highest

**Decision.** With no `TrackConfig.shell`, `tit.tract`'s track stage fits single-shell CSD on the
shell whose b-value is closest to 3000 s/mm^2 among shells with >= 30 directions, ties to the shell
with more directions (`tracking.pick_shell`); `qc.json` records `shell`, `shell_directions` and
`shell_rule`; an explicit `TrackConfig.shell` overrides it (ARCHITECTURE §15). Pinned by
`tests/test_tract_shell.py`.

**Why.** The highest shell is the noisiest. The 43-participant study acquires b300/1000/2000/4100
with 32/44/72/95 directions (acquisition protocol), where b4100 is noisy; the rule picks b2000
(|2000 - 3000| = 1000 < |4100 - 3000| = 1100). CHN's b1200/3000 still gives b3000, unchanged. The
30-direction floor (the maintainer's rule) keeps a sparse shell from winning on b-value alone; a scan
with no shell above it is refused with the override named.

**Alternatives rejected.** The highest shell (the old default; b4100 on the study scan); the
shell with the most directions (b4100 again); multi-shell CSD (`MultiShellDeconvModel` needs cvxpy,
which the image lacks).

## 2026-11-05 — Tract renders get a Networks tab in the Visual exporter; the thalamocortical sequence joins the config

**Decision.** The Visual exporter gains a fifth mode, **Networks**, instead of a new extension page.
`TractVisualConfig` gains `views`, `quality` and `thalamocortical_sequence`, and
`GET /api/catalog/simulations/{name}/networks` lists a simulation's `tract/*.trx` stems and rendered
PNG and MP4 files (`contracts/CHANGES.md`, additive; ARCHITECTURE §8). The sequence's region lists and
parameters move from a development script into
`tract_publication.py`, so the approved video (8db67690) is one option rather than a script.
Pinned by `tests/test_tract_viz.py`, `tests/test_catalog_metadata_boundaries.py`,
`desktop/tests/unit/visual-exporter-defaults.test.ts`, `visual-exporter-gates.test.ts` and the corpus.

**Why.** The other modes are already Blender exports, and the server already accepted the config
through the `blender` job kind. Listing stays a catalog read rather than a `SimulationDetail` field,
because every list item of `GET /api/catalog/simulations` is a detail and most simulations have no
tract directory; `/api/tract/*` belongs to the network targeting routes.

**Alternatives rejected.** A separate extension page (a second run pane and job grammar for one more
`_type`); launching the host's Blender from the desktop app (see ARCHITECTURE §8); a preview that
keeps all 864 sequence frames (see below); adding the web viewer and connectome figure to the tab, which
stay `web: false, connectome: false` there because the tab shows PNG and MP4 files.

**Measured** (2026-11-05, this machine, sub-CHN thalamus, the sequence's frame 300 at 960x540 and 6
samples, `docker run` of `idossha/ti-toolbox:v3.1.3` against the bundles in
that render): 76 s including the scene build in Blender 4.4.3 under
amd64 emulation, against about 2.3 s per frame in a host Blender 5.1, with the same picture by eye.
Through the app in the same emulated image: a 960x640 oblique still of `cst_lh` (103 streamlines) in
53 s and its 48-frame preview turntable in 8.9 min. The app's sequence bundles re-rendered as a preview
(216 frames, 36 s at 6 fps) in 87 s in the host Blender.

## 2026-11-05 — Networks are chosen in the optimizers, through a `tract` job kind

**Decision.** `tit.tract` becomes a job kind (`TractConfig` in `CONFIG_CLASS_REGISTRY`) with routes
`/api/tract/{manifest,edges,streamlines,mask,masks,rankings}`, and a network mask gets a sidecar whose
fingerprint flex and ex preflight compare with the current tractogram and network (ARCHITECTURE §15).
Requests name edges by region pairs. Answers the design's open questions as the maintainer did: the
job is a Pre-processing step (see the entry below) and is offered from the optimizer's empty state, ranking is an explicit
action, targets are WM only in subject space, and the atlas is chosen in the job form. Pinned by
`tests/test_tract_routes.py` and `tests/numerical/test_tract_mask.py`.

**Why.** The output is already a target the optimizers accept (`SubcorticalROI(label=None)`,
`roi_atlas`), so `FlexConfig`, `ExConfig` and their runners do not change. The fingerprint is the one
check the mask's existence cannot give: a mask from a replaced network still loads and optimizes.

**Measured.** `load_trx` reads CHN's 163 MB tractogram (99 955 streamlines, 13.5 M points) in 0.13 s on
this machine (2026-11-05), so the mask route answers synchronously and the pane's subsample needs one
cold build per network, not one per selection.

**Alternatives rejected.** Selection in TetraVox (a cross-process reply protocol, and no remote
projects); edge ids on the wire (they renumber on rebuild); a cache per edge list (each new selection
would rebuild); field-weighted subsampling for the pane (it would favour a metric); a streaming POST
for masks (a held request is fine for one explicit, sub-minute action).

## 2026-11-05 — The run-page pane draws streamlines as flat-coloured lines over the head

**Decision.** `renderer/scene` gains one line pass (`setLines`, `TVSL1`, pick kind 3): about two device
pixels (half-pixel offset draws, because one strip under MSAA fully covers no pixel), no depth test, one colour per edge row. A pick within 4 CSS px of a line wins. Pinned by
`desktop/tests/e2e/scene-lines.spec.ts` (midpoint pixels equal the swatches, picks return each group),
`desktop/tests/unit/tvsl.test.ts` and `desktop/tests/unit/network-target.test.ts`.

**Why.** Choosing edges needs to see them, and the pane is already where targets are chosen. Colour
by row keeps decision S1 (no colormaps and no field overlays on the panes): the swatch names a table
row, not a value.

**Alternatives rejected.** A depth-tested line (the cortex is opaque and hides almost all of them);
ribbons or tubes (TetraVox and Blender own display quality; this is a form control); an exact-pixel
line pick (a one-pixel target is not clickable); per-streamline colour from a metric (a viewer's job,
and it would favour that metric while a target is being chosen).

## 2026-11-05 — Tractography is a Pre-processing step, stage G7 of the page's one run

**Decision.** `PreprocessConfig` gains `run_tractography`, `tractography_atlas` and
`tractography_seeds`; `plan_preprocessing` plans stage `G7`, a `tract` job (track + network) after `G4`
and `G2a`. The section is **Diffusion**, ordered QSIPrep, Extract DTI tensor, Tractography, QSIRecon.
Preflight treats it like DTI extraction: QSIPrep and charm output must exist or be in the same run.
`TractConfig.skip_existing` carries the page's existing-output policy; a network is skipped only when
built with the chosen atlas. Pinned by `tests/test_preprocess_stage_parity.py`,
`tests/test_tract_routes.py` and `tests/test_runner_dispatch_replay.py`.

**Why.** The maintainer asked (2026-11-05) that it read like its neighbours, under QSIPrep because
QSIPrep is the mandatory first step. A row with its own submit path was a second way to run one page.

**Alternatives rejected.** A `tit.pre` stage running tracking inside the `pre` runner (it would need
the kind's locks and cost, which the `tract` kind already has); the separate "Build…" job button (the
maintainer's reason above). The optimizer's empty state keeps a direct `tract` job, because no
Pre-processing Run is in progress there.

## 2026-11-05 — A named network is one Selection, set up by one pure function, and outputs coexist

**Decision.** `TractVisualConfig` gains `selection`, `preset` and `overrides`, and `views` gains
`posterior`. `resolve_network_setup` decides every render setting from a Selection and its edge counts. File
names and the scene folder carry the network. Rendering a network not assessed queues a `tract` job and a
render `after` it. Ranking offers every montage of a run by default (`top_n: null`). Pinned by
`tests/test_network_setup.py`, `tests/test_tract_routes.py`, `desktop/tests/unit/network-target.test.ts`,
`desktop/tests/unit/visual-exporter-network-run.test.tsx`, `desktop/tests/e2e/visual-exporter.spec.ts` and
`desktop/tests/e2e/real/network-chain.spec.ts`.

**Why.** The maintainer asked (2026-11-05) to visualize any network with no manual tuning and to do the
proof-of-concept chain in the app. Every export from one simulation overwrote the last, and the top-20 default
ranked by composite index filtered out the direction-aware winner, about the 94.5th percentile on mask mean.

**Alternatives rejected.** A saved-network store (`pairs` in a Selection already travels through the mask
sidecar and `summary.json`); a per-network folder (the catalog's flat listing would change, and existing
outputs would need a second code path); a `dict` of region sets on the client (the server already validates
against the network, and scripts get the same presets); pruning by field in a render (it would favour a
metric, so the budget is an even sample).

## 2026-11-05 — Thalamocortical presets keep same-side connections by default

**Decision.** Frontal, posterior and temporal thalamocortical presets resolve to same-hemisphere pairs, by
atlas label, with a visible **Include opposite-hemisphere connections**. Removed counts per direction appear in
the picker, Plan, caption and manifest. Other presets, by-region, by-connection and strongest are unfiltered.
This supersedes the first brief's "no contralateral filter", on the maintainer's decision after a literature
check. The sequence keeps every thalamocortical edge: its work is closed, and it stays as it was.

**Why.** Follows common tractography practice (doi:10.1038/nn1075, doi:10.1016/j.nicl.2018.01.008,
doi:10.1016/j.neuroimage.2020.116923), because crossed streamlines are often artefactual. It is a specificity
choice: modest crossed projections exist in the macaque (doi:10.1002/cne.903440403, doi:10.1002/cne.902570211),
so it is reported and can be turned off. On sub-CHN's posterior set 191 of 1,598 streamlines are left out, a
proportion MRtrix also reports (13-14 %); the midline band in that render belonged largely to them.

**Alternatives rejected.** A new Selection kind (pairs carry it to the mask, assess, ranking and render with
nothing new downstream); a midline-plane test (the head is not aligned to it, and labels are native-space; a
plane is used only for the QC count of same-side streamlines crossing twice, which labels cannot catch); a
filter on every selection (the user picked those edges by hand).

## 2026-11-05 — A network's renders are one folder, two stills and no bundle; the scene owns the column

**Decision.** `networks/<network>/<colour>_<view>.png` plus `network.json`, replacing the flat folder of
`<sid>_<sim>_<network>_tract_<metric>_<view>.png` from earlier the same day (unreleased, so no compatibility).
Automatic setup draws two views, not four. Bundles are deleted after a successful render (`keep_bundle` keeps
them). A movie is written outside the output folder. On the Networks tab the Plan is one line, setup moved to
the form, renders are a tab; `SceneCanvas` folds its legend and sliders behind **Layers** on every page. Pinned
by `tests/test_tract_viz.py`, `tests/test_tract_routes.py` and `desktop/tests/e2e/network-scene-layout.spec.ts`.

**Why.** The maintainer's review (2026-11-05): 101 files and 133 MB for one simulation, 106 MB of it bundles, and
a 200 px scene under the Plan that could not practically be rotated. A hidden partial movie stayed behind when a
job was killed mid-render, which a `finally` cannot catch.

**Measured.** Canvas at 1440x900: 518 x 662 px, was about 518 x 180 px. A named network's render peaks at 3.93 to
4.13 GB (`tit/jobs/costs.py`).

**Alternatives rejected.** A folder per colour (a network's renders are looked at together); keeping the
bundle by default (`network.json`'s config rebuilds it in under a minute); a draggable split (the existing
expand and the taller pane were enough, and it is a second gesture to maintain).

## 2026-11-05 — Across DIPY and MRtrix3, directions, bundle summaries and dominant edges hold; edge rankings and counts do not

**Decision.** State a `tit.tract` result at bundle level or for a dominant edge that repeats across seeds. Quote a
field on a named edge to no better than about 10 %, rank only edges with at least 20 streamlines, and treat edge ranks
below about 5, edge counts and track density as tool-dependent. MRtrix3 stays an external reference
(`tractogram_acpc.tck` exists for it), not a dependency. The full write-up, `results.json` and scripts are under
`derivatives/ti-toolbox/tract_validation/v1_compare/` in Dataset 000, and earlier entries' `validation/v1_compare/...`
paths mean that folder.

**Design.** sub-CHN, two between-tool comparisons, each tool's run-to-run variation as the yardstick. Original: DIPY at
`3bde9823` against MRtrix3 3.0.8 iFOD2 on msmt-CSD with WM seeds, brain-mask termination and no ACT. ACT-matched: DIPY at
`2cbdbb43`, which has the brain-stem exit, against iFOD2 with ACT on a 5TT built from the same charm segmentation
(`-backtrack -crop_at_gmwmi`), same seeds, mask, count and lengths. What remains between the two is the tracking
algorithm and the FOD model (SSST against msmt-CSD), plus each tool's sub-cortical convention. All tractograms went
through the same network and assess stages. Density and connectome use 95,895 streamlines per run; science metrics use
the full tractograms (DIPY 95,895 / 96,031, fixed DIPY 99,955 / 99,998, MRtrix 200,000 each).

| Metric | Between, original | Between, ACT-matched | Floor: fixed DIPY | Floor: MRtrix+5TT |
|---|---|---|---|---|
| Density Spearman, WM (537,943 voxels) | 0.610 | 0.753 | 0.936 | 0.939 |
| Density Dice, TDI ≥ 1 / ≥ 10 | 0.779 / 0.737 | 0.888 / 0.827 | 0.943 / 0.902 | 0.947 / 0.919 |
| Density Spearman, WM > 5 mm deep / FA > 0.4 | 0.31 / 0.31 | 0.46 / 0.55 | 0.91 / 0.92 | 0.77 / 0.88 |
| Connectome Spearman log(1+count), 87 regions | 0.552 | 0.740 | 0.916 | 0.907 |
| Top-50 edge overlap | 0.46 | 0.70 | 0.92 | 0.90 |
| Both ends assigned | DIPY 0.967, MRtrix 0.650 | DIPY 0.968, MRtrix 0.941 | | |
| Bundle median ti_along, median (max) relative difference | 4.5 % (20.9 %) | 5.7 % (12.9 %) | 0.5 % (1.9 %) | 0.3 % (5.1 %) |
| Bundle alignment index (ti_along/ti_avg), median (max) \|Δ\| | 0.091 (0.187) | 0.059 (0.115) | 0.008 (0.018) | 0.006 (0.040) |
| Edge ti_along Spearman, insula / thalamus / LH2 | 0.84 / 0.83 / 0.93 | 0.90 / 0.89 / 0.96 | 0.97 / 0.96 / 0.99 | 0.96 / 0.96 / 0.98 |
| Edge ti_along median relative difference | 8.9–9.5 % | 7.1–7.5 % | 2.8–3.3 % | 2.7–2.9 % |
| Top-10 edge overlap, n ≥ 20 in both, mean of 3 montages | 0.53 | 0.67 | 0.90 | 0.80 |

Direction agrees: the median angle between the DIPY CSD peak and the MRtrix FOD peak is 1.25° (IQR 0.78–1.98°, 98.4 %
within 10°, WM with MRtrix FA > 0.4, 194,180 voxels); a wrong-frame control gives 46.8°.

**What it means.** Matching the tissue model closes about half of the gap, and a gap beyond the noise floor remains at
every level. It does not shrink with more streamlines: the edge-level difference stays about 7 % whatever the edge size
while run-to-run difference falls from about 6 % to 1.5 %, so more streamlines buy precision, not cross-tool accuracy.

- Three headline claims under the ACT-matched comparison. The thalamus montage's top edges are cingulum: 4 of 5 in both
  MRtrix runs, 5 and 4 of 5 in fixed DIPY, with the ti_along/ti_max range 0.7–0.93. The left_insula_mean montage's top
  edge is pars opercularis to caudate: rank 1 in all four runs, 0.345 / 0.347 V/m in DIPY against 0.296 / 0.294 in MRtrix.
  The whole tractogram is aligned at or below chance with the TI maximum direction: alignment index 0.63 / 1.01 / 0.87
  in DIPY against 0.67 / 0.95 / 0.86 in MRtrix for left_insula_mean / thalamus / LH2.
- The original comparison's failure on pars opercularis to caudate was a termination artefact: without ACT, MRtrix
  streamlines run through the caudate rather than ending there.
- Sub-cortical convention: MRtrix ACT lets a streamline enter a nucleus and stop inside it, DIPY stops on contact.
  Strict thalamocortical streamlines run a median 4.5 mm inside the left thalamus with MRtrix+5TT and 0 mm with DIPY, and
  under the thalamus montage this bundle gets +13 % ti_along with MRtrix+5TT. Edges into deep grey nuclei depend on it.
- The gap in deep, high-FA white matter (0.46–0.55 against a 0.77–0.94 floor) survives length matching and smoothing, and
  is the algorithm and the FOD model. Tortuosity is not the cause: mean |tangent·V1| 0.860 fixed DIPY, 0.865 MRtrix+5TT.
- The brain-stem exit works: cortex to lower brain stem 0.005 % to 0.458 % / 0.501 % (seeds 1 / 2) against 0.543 % /
  0.537 % for MRtrix+5TT. The remaining entry gap (5.0 % against 10.2 %) is the binary-CSF ACT difference around the brain
  stem and fourth ventricle.

**5TT.** `scripts/15_make_5tt.py` from `final_tissues` and `segmentation/labeling`, nearest neighbour through the ACPC to
T1 chain, the same maps `ActStoppingCriterion` receives. cGM 559,761 voxels, sGM 52,985 (aseg 10–13, 17, 18, 26, 49–54, 58),
WM 564,594 including brain stem and ventral DC (as the code's `DEEP_GREY` does), CSF 396,064, pathological empty. `5ttcheck`
passes.

**MRtrix gradient gotcha.** Give MRtrix QSIPrep's `.b` table (`mrconvert -grad`), not `-fslgrad`. The QSIPrep `.bvec` is
in the LPS+ voxel frame, and MRtrix's `-fslgrad` adds the FSL x-flip for positive-determinant images: `dwigradcheck` scored
that table 38.9 mm mean streamline length against 61.5 mm for its x-flip, which is QSIPrep's `.b` (max difference 5e-9).
`dwigradcheck` alone cannot exclude a z-flip (60.4 mm against 61.05 mm, within about 1 %). `tit.tract` reads the `.b`
table, never the `.bvec`, and maps its world directions to voxel axes through the affine. (Corrected 2026-11-07: this
paragraph said DIPY must read the `.bvec` in the array frame, which the code does not do; see "QSIPrep gradient and
readout-time pitfalls".)

**Checks that passed.** ACPC to T1 map against `qc.json`, to 4.8e-7; applied to DIPY's `.tck` it reproduces `tractogram.trx`
to 4.6e-5 mm, and its inverse misses by 125 mm. Own TDI against `tckmap`, Spearman 0.99985. DIPY seed-1 rerun bit-identical.

**Not compared.** `f_am` (step-dependent) and signed `e_par` (its sign follows the tracking direction). SIFT2 weights exist
for the original MRtrix run 1 only, so that row has no floor and no ACT-matched counterpart.

**Alternatives rejected.** A fixed agreement threshold (each tool's own floor is the yardstick); treating the no-ACT MRtrix
run as the reference (its 0.650 both-ends fraction and through-nucleus paths compare different fibres).

## 2026-11-05 — Proof of concept: on sub-CHN, a direction-aware montage out-scored `thalamus` along the posterior thalamocortical network

**Status: proof of concept on one subject, not a montage to use.** The montage pool was **20 electrodes, 14,535
montages**; the search over all 60 electrodes (about 1.46 million montages) was skipped. Every field value is a descriptor
along fibres, not a prediction of activation. It ran by CLI at `feat/tract` `4c73d1eb` in `idossha/ti-toolbox:v3.1.3`, and
13 of 14 criteria passed, 1e being partial. The report, `results.json`, configs and scripts are under
`derivatives/ti-toolbox/tract_validation/poc_20261105/` in Dataset 000; its outputs sit where a toolbox run would write them.
Later entries today moved the app route on; the numbers below are the run's.

**Why record it.** It is the first end-to-end evidence for this feature, and the same-side and every-montage ranking entries
above cite it.

**Result.** CPz-F7 + Pz-F8, 1 mA + 1 mA, against `thalamus` (F7-P7 + F8-P8) on the same 1,598 streamlines, FEM both sides:

| | Optimized | `thalamus` | Difference | Streamlines higher |
|---|---:|---:|---:|---:|
| ti_along (V/m) | 0.1501 | 0.0373 | +0.1128 (+302 %) | 99.4 % |
| TI_max (V/m) | 0.2371 | 0.1009 | +0.1362 (+135 %) | 100 % |
| align_index (random-direction baseline 1) | 1.553 | 0.819 | +0.734 (+90 %) | 85.7 % |

**Limits.**
- The winner's rank 1 is true by construction. The distance from the pool median (ti_along 0.045 V/m) is the informative part.
- It depends on the pool: 16 electrodes nearest the network centroid plus F7, P7, F8, P8, added so `thalamus` is a pool
  member. All of the top five along-fibre montages use F7 and F8, and those five lie within 3 %.
- The gain is not exclusive. From `thalamus` to optimized, frontal ti_along rises 56 % and TI_max 80 %, with frontal
  alignment not improving (0.794 against 0.834). Posterior beats frontal under optimized (ti_along 0.150 against 0.059 V/m)
  and not under `thalamus` (0.037 against 0.038).
- Field outside the mask rises: GM mean +75 %, whole-head p99.9 about 5.7-fold (12.67 against 2.23 V/m by element count),
  and the whole-head maximum sits in compact bone in all three montages (35.76, 80.81 and 18.28 V/m). Reported with no
  threshold applied.
- Leadfield against FEM on the mask, same 14,770 elements: -0.28 %, -0.08 % and **+5.24 %** for CP3-P8 + CP4-CP5 (the top
  `TImean_ROI` montage, 0.3375 against 0.3551 V/m). Its cause was not found, and only 3 of 14,535 montages were checked, so
  a similar error could exist in a pool whose top five sit closer than that.

**Findings that changed the code or stay open.**
- Direction changes the choice. Across the pool `TImean_ROI` tracks streamline TI_max (Spearman 0.994) better than ti_along
  (0.902). The rank-1 montage on TI_max is rank 886 on ti_along, and the winner is p94.5 on `TImean_ROI`.
- Tractography is reproducible: same seed, parameters and 8 workers gave identical streamlines and a byte-identical `.tck`;
  the `.trx` differs only in zip timestamps. Track + network took 345 s, of which 109 s is the frame check's tensor.
- Cross-tool Spearman reproduced at 0.746 and 0.740 (MRtrix run-to-run 0.908).
- Posterior midline crossing is 191/1,598 = 12.0 % (MRtrix 14.2 % / 13.3 %), frontal 2.4 %, lopsided 167 against 24. Without
  them ti_along is 0.154 against 0.037 V/m (+313 %).
- The mask (23,876 voxels, 98.87 % WM) is white matter touching its ends: only 39 of 6,815 and 84 of 6,833 thalamus voxels
  are inside it, because ACT stops streamlines at the grey boundary.
- Ranking on Dataset 000 against the reference copy: one bundle point of 233,131 falls inside the leadfield mesh in one and not
  the other, cause not established; 275 rows change `rank_by_ti_along` by up to 12 places among near-ties, top 20 unchanged.
  Two regenerations were identical, so it is systematic, not run-to-run noise.

**Not validated by this run.** The desktop app, queue, preflight and picker (later covered by
`desktop/tests/e2e/real/network-chain.spec.ts`); whether the winner survives on another tractogram; montages outside the pool;
a second subject; anisotropic conductivity; any link between these values and neural response.

## 2026-11-05 — Selection stays in the optimizer and inspection in TetraVox, as a core layer

**Decision.** This records the design note behind the `tract` job kind entry above. Choosing a network happens in the
desktop optimizer; inspecting field-coloured streamlines happens in TetraVox, as a core layer rather than an extension; both
read TRX on disk; Blender stays the publication and 4-D renderer. TetraVox's side is its own decision ("Tractogram display
enters the core; tractography stays out", TetraVox `docs/DECISIONS.md`), written generically: "other users coming with other
file organizations should be able to load data and be able to show tracts and potentially map fields on those".

**Why.** A core layer, because an extension cannot add a layer kind (`Layer` is a closed union with an exhaustive registry) and
would need its own install inside TI's copy, while a core layer arrives through updates TI already manages. Field colour on the
panes would undo decision S1. There is no field before simulation, so the only gain of selecting inside TetraVox is small.

**Budgets stated by the design (budgets, not measurements).** Pane preview at most 64 edges × 100 streamlines per edge, ~0.3 M
points, ~4 MB. The view side at full resolution was estimated at 13 M points, about 210 MB of GPU memory, against TetraVox's
limits of GPU ≤ 500 MB and renderer heap ≤ 400 MB; TetraVox's own measurements superseded this, and its vertex is 18 B.

**Not yet connected.** TI does not send a tractogram to TetraVox. The change is written down, unapplied, in
`dev/upstream/tetravox-tracts/`; it is open work in [ROADMAP.md](ROADMAP.md).

**Alternatives rejected.** Everything in TetraVox (a cross-process reply protocol, TI concepts such as edges and min-n in a generic
viewer, no remote projects, targeting tied to the viewer's release cadence); field-weighted display subsampling (it would favour
a metric, so uniform).

## 2026-11-05 — The tract development folder is retired; reference data live in Dataset 000

**Decision.** `tract_network_dev/` (19 GB) is gone. Design and results are in this log, [TESTING.md](TESTING.md) and
[ROADMAP.md](ROADMAP.md); testing and output from now on go to Dataset 000, and code and docs to this repository or TetraVox. The
reference data, originals of what was condensed here, the checksums and a manifest of what was removed with sizes are
`derivatives/ti-toolbox/tract_validation/README.md` in Dataset 000.

**Why.** The maintainer's instruction: "everything should either be under the ti-toolbox or tetravox projects. no need for this
intermediary path. any testing and output should go to the 000 dataset." The removal includes the ernie and CHN LH2 simulations,
the only copies, by that instruction.

**Kept beyond the data TetraVox's checks read.** `v1_compare/mrtrix_act`, the two iFOD2 + ACT runs. `mrtrix_ref` is the no-ACT run,
so without them the like-for-like comparison would need the MRtrix environment rebuilt and tracking rerun, which is stochastic.

**Alternatives rejected.** Images or data in git (a public repository, and the data are gigabytes); the participant inventory and full
secondary-analysis plan in git (unpublished study detail, see ROADMAP; the originals stay in Dataset 000).

## 2026-11-05 — The server keeps PETSc's signal handler out of its own process

**Decision.** `tit.server` sets `-no_signal_handler` in `PETSC_OPTIONS` at startup, as job runners already do (2026-09-03).

**Why.** A Plan's config import loads SimNIBS and PETSc into the server's worker, and PETSc's handler turns SIGPIPE, which Python ignores, into
`MPI_Abort`: when a page left a playing `<video>` in the Renders gallery the worker died, the reloader kept the port, and every request hung
(once in the real Networks spec; log `Caught signal number 13 Broken Pipe`). Read from `/proc/<worker>/status` after a Plan: `SigCgt` held SIGPIPE
before this and does not now. Forty dropped streams through Docker's port proxy did not reproduce the death, so the check is the handler's
absence, not the crash.

**Lost in exchange.** PETSc's own message on a crash of the server process, which runs no solver.

**Alternatives rejected.** Keeping SimNIBS out of the worker (every Plan's config import would need rewriting, and one later import would bring it
back); restoring `SIG_IGN` after the import (no one place knows when that happens).

## 2026-11-05 — A network's render is one figure with no text; its numbers live in network.json

**Decision.** A network's render is one image per colouring, four fixed panels on one scale (lateral, superior, anterior, posterior),
holding only the model and its fibres; a turntable holds no text either. `network.json` carries what the caption and legend carried, and
an opt-in `network.blend` holds the scene. This supersedes the automatic choice of two views and the on-image title, caption, region names
and colour key of 2026-11-05's "One network definition", and their settings are gone rather than hidden: `title`, `caption`, `views` and
`region_labels` in `overrides` and `TractVisualConfig`. The thalamocortical sequence, explicitly out of scope, and the propagation video,
which the form does not offer, keep their overlays.

**Why.** The maintainer, looking at a still with title, caption, region labels and legend burned in: "remove all the text from the figure
regarding metrics etc. just keep the model and tractography"; "instead of multipl figures just have a single figure in multiple fixed
directions. like lateral, top, etc."; "have a sidecar like a .json with metric if needed"; "an option to export also the .blend file like we
do with the other blender 3d output". A number burned into pixels cannot be read back or restyled for a journal. Fixed panels also make two
networks comparable side by side, which a view chosen per network did not.

**Layout choices.** Two to a row, lateral and superior above, anterior and posterior below, in the order the maintainer named them; no gutter,
since the panels share a black background. Lateral shows the network's side, left when each hemisphere holds a quarter of its ends or
more (`BILATERAL_MIN_SHARE`); before, a bilateral network with more ends on the right showed the right. Panels are square at the
pixels per millimetre of the old stills, so fibres keep their width on screen: preview 800 px per panel (3.2 px/mm on sub-CHN's 251 mm panel,
the old 3.2), final 2000 (8.0, the old 8.0). The frame runs from the crown to the chin, 55 mm below the brain.

**Sidecar shape.** What holds whichever colour or budget renders the network sits in `metrics`; what depends on one render (drawn, sampling,
shell, colours) in `metrics.images.<file>`, so re-rendering one colour with another budget cannot contradict the other's image. Per-region
counts cover the whole network, where the old labels counted what was drawn; the two differ only above the 8,000-streamline budget.

**.blend.** One `network.blend` per network, as asked, holding the colour just rendered, with `network.json` naming which: two colours would
need a material switch nobody asked for. It is written by `save_as_mainfile` as the montage's is, and needs no packing because the scene holds
no external file; the check opens it with the bundle gone and asserts `bpy.utils.blend_paths` is empty. Electrode objects of a montage placed by
coordinates are named by index: named by those coordinates, truncated to fit, the file made by Blender 4.4 crashed Blender 5.1 on opening
(`stoi: out of range`), which reads the digits after the last dot as a numeric suffix.

**Alternatives rejected.** Keeping per-view PNGs as well (a second form of the same output); a colour bar as a separate PNG (the sidecar has the
map and range); composing the figure in `simnibs_python` (a kept bundle must re-render in another Blender); migrating or re-rendering older
folders (the gallery reads them as they are; nothing else touches them).

## 2026-11-06 — A subject's cortex in every pane is its central surfaces, whole

**Decision.** `tit/scene/build.py` builds a subject's `gm` part from `surfaces/{lh,rh}.central.gii`, unsimplified, whenever both
exist, in place of the head mesh's tag 1002 clustered to the budget. The labels' path is unchanged: nearest central vertex, now at
distance 0, then the one-ring mode filter, then the flat `vLabel` shading of "Native pane anatomy and labels" (2026-09-06, commit
`c5c36bfe`). That earlier fix stays; it was already active here and could not reach this cause. The packaged guides are not rebuilt.

**Why.** The maintainer: "the atlas on the cortex renders broken". Measured on sub-CHN. Tag 1002 stops where grey matter meets no CSF:
361,185 triangles with 7,482 boundary edges in 392 loops, 121 of them on the lateral surface. Clustering to 147,838 triangles made it
worse: 1,090 loops, 368 lateral, 3,361 non-manifold edges, up to 3.11 mm off, with 1.95 mm mean edges against a label map defined on
0.71 mm ones, which is the teeth. The central surfaces hold 983,040 triangles, 0 boundary and 0 non-manifold edges, and every vertex's
label exactly. TetraVox (central plus annot) and Blender's glass (central) already read them, so the panes were the ones that differed.
At one camera in the Networks pane the region borders go from 123 islands and 3.19 % tooth pixels to 53 and 1.74 %, at 122 fps both.
`desktop/tests/e2e/real/atlas-borders.spec.ts` holds this and fails on the old path.

**Cost.** 17.7 MB for the part on sub-CHN, about three times the old budget, over the local connection. The panes lose the cerebellum and
brainstem, which were never labelled; the head's framing keeps their floor (`mesh_floor_z`). This supersedes the `gm` line of the plan's §S3
budget for subject scenes, and a future `guide_build` run would inherit it.

**Alternatives rejected.** Clustering the central surfaces to the budget: holes come back (2,471 boundary edges at 150,000 triangles, 969 at
500,000). Filling the holes in tag 1002: a second cortical mesh to maintain beside the one the labels are on. A pane-only path: the defect was
in the shared scene service, so every pane gets the fix from it. Blender's glass still clusters the central surfaces to 200,000 triangles
for its translucent shell, where no region border is drawn (`GLASS_TRIANGLES`); it does not show this defect and was left.

**Revisit if.** A subject without central surfaces is common enough that the fallback's look matters, or a pane over a remote connection
makes 18 MB matter; then measure a real decimator, not a grid.

## 2026-11-06 — The thalamocortical sequence is removed

**Decision.** `thalamocortical_sequence`, its form row, `render_sequence` and what only it reached (per-frame fade and prune, callouts,
`prune_keep_fraction`, `label_regions`, `sequence_caption`, DK40 region words) are gone. An old config carrying one of those keys is refused
with a plain message, by strict reading at `-m tit.blender` as at `POST /api/jobs`. A network's figure is unchanged, by 0 differing pixels
at 1600x1600 against the figure before the removal (`posterior_thalamocortical`, `TI_max`, with shell and thalamus).

**Why.** The maintainer: "remove the 'thalamocortical sequence' why do we have it there by itself?". It was one approved video promoted
into a form, needing a full tractogram, many hours on an emulated host, and its own render path beside the network form.

**Kept.** The propagation video and its overlay code, reachable by config and offered by no form (`build_overlay`, `fit_overlay`, `_legend`, `_text`,
`flat_material`, `_keyed_frame`), since the maintainer did not ask for it to go. The glass thalamus, which figures use. `network_from`, `network_to`
and `network_bundle`, for scripts. `_fade` and `_keyed`, for the turntable's crossfade.

**Cost.** An earlier `network.json` holds the removed keys, so it no longer re-renders: a network is rendered again from the form.
Silently ignoring them would have re-rendered something other than what the file asked for. The 2026-11-05 entry's "Other removed fields are
ignored" in `contracts/CHANGES.md` is corrected by the 2026-11-06 entry.

## 2026-11-06 — A network file is the user's own, checked against the head model and never transformed

**Decision.** The Networks tab's **Existing file**, a dropdown over `Simulations/<sim>/tract/`, becomes **Your own file**: a TRX, TCK or TRK upload,
stored at `tractography/own/` and assessed to `tract/own_<name>/`. Its ends are labelled by the network stage's own `assign_endpoints`; a streamline with
an end in no region is drawn, and counted. The render uses every streamline and the same automatic setup. The Optimizer does not offer it.

**Why.** The maintainer: "for the existing file option maybe we can just allow users to load their own netowrk file if they have one they created for the
head model". The dropdown only reached files the toolbox had written, which **By connection** reaches already.

**The check.** At least `MIN_IN_BRAIN` = 95 % of a file's points in `final_tissues.nii.gz` tissues 1, 2 or 3 (white matter, grey matter, CSF). Measured on sub-CHN's own tractogram: unchanged
100 %; shifted by 20 mm in x 92.2 %, 30 mm in y 88.4 %, 40 mm in z 62.5 %, 100 mm 7 %, 200 mm 0; the same streamlines in QSIPrep's ACPC space
(`tractogram_acpc.tck`) 68.5 %. A left-right flip passes at 99.87 %, and so can another subject's file in a similar space, so `NOT_PROVEN` says the checks
cannot prove the file was made for this subject, in the form and in the sidecar. **Cost.** A native file with more than 5 % of its points outside those
tissues is refused; the one native file measured has none outside.

**Alternatives rejected.** Applying a transform or guessing a space: a silently moved tractogram is worse than a refused one. Rebuilding the mask
stage for it in the Optimizer: it needs the fingerprint and sidecar logic for a tractogram outside the track stage, for a request that named rendering. Keeping the
dropdown as well: a second path to files **By connection** already reaches.

**Revisit if.** Users load files with real streamlines ending past the brain, which would move the 95 %; or ask to target their file, which is a new mask source.

## 2026-11-06 — Real-data tests read Dataset 000 as it is after sub-101's simulations were removed

**Decision.** The maintainer removed `sub-101/Simulations` on purpose, so tests that read them are repointed at runs that exist, not skipped. The TI recompute and the V2 mesh
comparison read `sub-CHN/left_insula_mean`; the no-NIfTI catalog case reads `sub-CHN/posterior_timax`. With one analysis left (ernie's voxel ROI), the results test
checks that one and that it covered every `results.csv` found on disk, in place of a floor of five. Sub-101's two ex runs now share a leadfield but no montage, so the
"same grey-matter mean" test still has nothing to compare and skips saying that. The asserts themselves are unchanged.

## 2026-11-06 — A network's render is a dated folder, and asks for no name

**Decision.** Each render writes `networks/<datetime>/`, `%Y%m%d_%H%M%S` as `tit/opt/ex/ex.py` names an ex-search run. The Visual exporter's Network
name field, its checks and the replace question for renders are gone. Supersedes "A network's renders are one folder" (2026-11-05) on names and on a colour
replacing itself, and a second colour of one network is now a second folder. Existing folders are not renamed and list under their own names.

**Why.** The maintainer: "under networks, we should name the output using datetime convention instead of something like this '2_regions_to_4_regions'".
A generated name said little, a repeat overwrote the last figure, and the name field was one more thing to fill in for a choice already made.

**Gallery.** `tit.catalog._network_label` reads the folder's `network.json`: the source filename, else the preset's label, else two region names and how many
more, then the datetime. A folder without a dated name is labelled by that name, since it says what it is.

**Kept.** The assessed bundle under `Simulations/<sim>/tract/` is a separate artifact, with the name the choice generates (`autoNetworkName`), hidden now.
`bundleName` reuses a bundle whose `summary.json` entry holds the same edges under any name, and otherwise adds `_2`, `_3` to a name taken by other edges, so a
repeat costs no assessment and no selection replaces another's bundle. The one question left is a bundle holding these edges at another streamline count, after
the network was rebuilt. Optimizer masks keep their names and field. A config naming `output_dir` still writes there, for scripts, so `network.json`'s merging of
colours stays for that path alone.

**Cost.** Two colours of one network no longer sit in one folder, and a stored config renders into a new folder, so renders accumulate; deleting old ones is the
user's. **Alternatives rejected.** A hash in the folder name: not the toolbox's convention, and it reads no better. A `<name>_<datetime>` folder: the name is what
was asked to go.

## 2026-11-06 — One network run can render both colourings into one folder

**Decision.** The form's "Colour by" is two checkboxes, fibre direction ticked by default as before. `TractVisualConfig.extra_metrics` adds colours to `metric`; `run_tract` reads
the tractogram, setup, shell and metrics once and renders each colour in turn into one dated folder with one `network.json`. The assess job is not doubled, and a colour added in a
later run gets its own folder. Amends "A network's render is a dated folder" (2026-11-06) on a second colour being a second folder. One `network.blend` holds the first colour, TI_max when both are ticked.

**Why.** The maintainer asked for both colours together in one folder. Measured: 3.54 GB and 109 s for one colour against 4.07 GB and 169 s for two (BENCHMARKS), so the 6 GB claim stands at preview.

**Alternatives rejected.** Two jobs into one folder: refused by the shared-output rule, and the tractogram would be read twice. One Blender session switching materials: less process work, but a second render path for a saving not
shown to matter. A `.blend` per colour: two large files that differ by a material; `network.json` says which colour it holds.

## 2026-11-07 — The midlayer is the cortex on every head, MNI cortical volumes are painted on it, and whole cortices got cheap

**Decision.** The maintainer: "use the midlayer surface. make sure it renders quickly and efficiently. make sure it also works for the MNI as in many cases we use MNI for visualization. for the sub-cortical regions, keep using the nifti volumes." So:

1. Both packaged guides' `gm` is the head's whole central surfaces, rebuilt by `guide_build`, which now refuses a head without them. The 2026-11-06 entry's "the packaged guides are not rebuilt" is superseded.
2. On the MNI guide, a cortical label volume (Harvard-Oxford cortical, Schaefer, Glasser) becomes per-vertex labels on that cortex (`guide_build.paint_on_cortex`, reusing `labels_from_nearest` and the mode filter, each vertex looking only on its own side of the midline), listed first so the template opens on its cortex. Its ROI is still the label volume: `kind` stays `subcortical`, and `aligned_to` is `gm`. Schaefer and Glasser can now be clicked; the 256-region limit was the marching-cubes surface's. Explode is off for these, a cortex being one sheet.
3. Every sub-cortical atlas stays a surface of its own NIfTI, byte-identical on the MNI guide. The pane draws it with the skin and not the cortex, as before; nothing here changed that.
4. Waste removed, each from a measurement: the mode filter looks only at triangles of mixed labels (15.6 s of `np.unique` on 5.9 M edges, sub-CHN, same output on real data); `gii` is written on a `format=gii` request (39 % of a whole-cortex surface build, and no pane reads it); a labels payload carries its surface's first and last vertex instead of all of them (`tvsc.encode_labels`, flags bit1: 86 % of 6.9 MB, older payloads still read); the guide's `gm` and the labels on it ship `tvsc` only (66 MB nobody read); and a pane waits for the subject's manifest before fetching the guide (a 12–18 MB head fetched and replaced at every open).

**What MNI means, case by case.**

| Case | What it draws now |
|---|---|
| Target space = MNI (Optimizer, Analyzer), cortical volume atlas | `guide-mni`: template midlayer, labels from the volume |
| Target space = MNI, sub-cortical volume atlas | `guide-mni`: that NIfTI's own surface, skin |
| `sub-MNI152` as a project subject | The subject path: its midlayer, grey until its `segmentation/*.annot` exist, as any head; `subject_atlas` then labels 93.7 % of it with DK40 |
| Subject-space sub-cortical target | The Ernie guide's surface of its own `labeling.nii.gz`, unchanged; the job uses the subject's own volume |
| Blender network render on an MNI152 head | Already `central.gii` (`tract_publication`); no DWI, so no network in practice |
| Viewer / TetraVox `_MNI_` field volumes, group NIfTI averages, target preview | No pane cortex; unchanged |

**Why not ship annotations on the template.** The MNI route targets volumes (`RoiPicker` offers no cortical atlas in MNI, and `Cortical + MNI` has no meaning to `mni2subject`). DK40 on the template would draw a region the row cannot target.

**Nothing published.** The guides are tracked files here, and the head models were already in `ti-toolbox-example-data`. Dataset 000's `m2m_ernie` has no `segmentation/`, so the Ernie rebuild used a scratch copy with `labeling.nii.gz` from `/Volumes/IDO2` (sha256 equal to the manifest's) and fresh `subject_atlas` annots; its head mesh is byte-equal there and in 000 and differs from the 184 MB one the old guide was built from, so its skin, nets and sub-cortical surface also moved (77,032 to 112,064 skin triangles), one coherent head.

**Registration, read by nibabel against charm's `final_tissues`** (`tests/numerical/test_guide_cortex_registration.py`): the midlayer lands on grey matter at 95.9 % (ernie) and 97.1 % (MNI152), and in brain tissue at 99.9 %; volume surfaces are in brain tissue at 90.4–100 %. A painted atlas agrees with the voxel holding the vertex at 96.4–98.6 %, the rest being the mode filter.

**Cost.** MNI region outlines step at the 1 mm voxel scale: 100 islands and 2.98 % tooth pixels against 53 and 1.74 % for an annotation, and more filter passes do not help (27,549 mixed triangles at 3 passes, 27,087 at 20). Glasser is in NLin2009cAsym and the head in NLin6Asym, so its outlines are up to the ~1.3 mm between templates off. 95 % of the template's vertices are labelled; the medial wall and each atlas' gaps stay grey. The first surface in a fresh profile now takes 0.4–1.7 s where the 300 ms budget in `scene-atlas-border.spec.ts` assumed a 2.6 MB cortex; that budget is 2 s and says why. The guides' cortices add 15.6 MB to the repository's history, offset by the `gii` removals in the tree: 21 and 31 MB against 21 and 25 MB.

**Alternatives rejected.** Gzip on the wire or at rest: 33 % smaller (17.7 to 11.8 MB, indices no better than positions) for a second serving path. Decimating the central surfaces: holes come back (2026-11-06). Drawing cortex translucent around a sub-cortical atlas: not asked for and a behaviour change, though `final/` has pictures of it from a temporary build. Annotations on the template: above.

## 2026-11-07 — The cortex switch belongs to the Networks tab

User: "only in the network visualizer have the cortex and it should be togglable. in other visualizer like simulator/optimizer, do not have cortex with sub-coritcal."

**Decision.** The Visual exporter's Networks pane has a **Cortex** switch in **Layers**, on by default. No other pane offers it. A sub-cortical atlas stays its own NIfTI surface with the skin and no cortex (`tests/unit/scene-cortex.test.tsx` checks both packaged manifests; `tests/e2e/scene-space.spec.ts` the drawn parts). The Optimizer's Network target keeps its cortex and has no switch, because seeds are clicked on it. Rendered figures are unchanged.

**Why opacity, not removing the part.** `framingSignature` includes every part, so a part leaving `parts` re-frames the camera and throws away the view the user orbited to, and every `parts` change uploads all surfaces again. At opacity 0 a part is already out of every pass (`glScene.ordered`), as the explode veil relies on.

**Alternatives rejected.** Unlocking the cortex's opacity slider: a translucent cortex is what was ruled out for the other panes, and the request was on or off. A separate control beside **Layers**: a second place for layer visibility.

## 2026-11-07 — A guide payload's URL names the guide's version; the Simulator has no cortex; a net is drawn one way

The maintainer reported Harvard-Oxford and Glasser on MNI as all grey on a puffy, torn cortex, with the other atlases good.

**Cause.** The renderer's own HTTP cache, not the data. `/api/guide/*` is `immutable` for a year per URL, and those URLs did not change when df955a10 replaced the cortex. The maintainer's Electron profile (`ti-toolbox-desktop/Cache`) held `surface?part=gm&format=tvsc&guide=mni` at 2 541 377 bytes from 2026-10-21: the pre-midlayer surface (2 540 768 bytes in `df955a10~1`, 66 544 vertices), with the new labels fetched beside it at 2026-11-06. `labelsAlignment` then refused them, 256 686 against 66 544, and nothing said so. Serving those old bytes to a fresh profile reproduces the report (`final/MNI_REPRODUCED_report_stale_cached_cortex.png`). The profile holds no Schaefer entry, so it was never opened there; it would have looked the same. Sub-cortical atlases have their own surfaces, unchanged, which is why they looked good. The packaged midlayer is sound: 256 686 vertices, 0 degenerate triangles, longest edge 1.72 mm. Its folds are broader than a subject's, with 1 888 cm² of surface to the Ernie guide's 2 151, as expected of a template averaged over many brains; that stays.

**Decisions.**

1. The guide manifest, which is never cached, carries `content_hash`: a hash of the manifest, which names every payload's SHA-256. The client sends it as `v` on surface, labels, regions and electrodes, so a changed package is new URLs. The payload hooks wait for the manifest. A new install's old cache entries are simply never asked for again.
2. A label failure is stated: `atlasLabelsStatus` drives one line over the stage. Loading appears after 250 ms, so a cached atlas shows nothing (measured on sub-101: 167 ms from a warm server cache, no line; about 2.3 s from a cold one, line shown). A misaligned or failed payload is a sentence. A regions failure stays in the hint, unchanged.
3. `ScenePane.cortex={false}` on the Simulator only. Other `montage` panes (results candidates, the exporter's preview, EEG caps) keep theirs: the request named the Simulator. The scalp's depth pre-pass hides far-side electrodes at every skin opacity on its own.
4. `ScenePane.placedOccluded` on EEG caps: its markers are a whole net, so they take the Simulator's route (posed on the scalp, occluded, normal scale) instead of the free-hand one, which stays unhidden (2026-09-06). Not `net=`: caps draws a second net to compare, and colours collapsed electrodes.

**Alternatives rejected.** `v=guide_version`: needs someone to remember a bump, the same defect later. Per-file hashes: three fields and a wider contract, to save one re-download after a rebuild. `no-cache` with the existing ETag: an entry already cached as `immutable` is never revalidated, so the user's would have stayed stale; URLs had to change anyway. Telling users to clear a cache: every user who updates would hit it.

Verified by `tests/e2e/scene-pane-status.spec.ts`, `tests/unit/scene-labels-status.test.ts`, `tests/test_guide_routes.py::test_content_hash_is_a_version_a_client_can_put_in_its_urls`.

## 2026-11-07 — Reading a list never imports SimNIBS

The Simulator's job table waited 16 s in the app on a first visit: `get_montages` imports `tit.sim.utils`, which ran `tit/sim/__init__.py`, which imported `tit.sim.base` and so `simnibs`. The loader needs none of it. `tit.opt.ex.roi` and `tit.opt.flex.manifest` had the same defect through their packages' `__init__.py`.

**Decision.** `tit.sim`, `tit.opt.flex` and `tit.opt.ex` expose what needs SimNIBS (`BaseSimulation`, `run_flex_search`, `ExSearchEngine`, `run_ex_search`) through a module `__getattr__`, as `tit.opt` already does. Every public name still resolves and a job imports exactly what it did, once it asks for it. Numbers are in [BENCHMARKS.md](BENCHMARKS.md#first-load-of-a-catalog-list--2026-11-07).

**Alternatives rejected.** Moving the `simnibs` import inside `tit/sim/base.py`'s methods: the host suite patches `tit.sim.base.mesh_io` and `run_simnibs` as module attributes, and a run would still pay at first use, only later. Moving the montage and ROI readers to a light module: more churn for callers to reach the same import graph. Importing SimNIBS at server start in the background: every session would hold about 330 MB it may never need.

**Left alone.** `tit/opt/mex/__init__.py` keeps its eager imports, because no list reads through it. **Superseded 2026-11-07** by "A plan never imports SimNIBS through `tit.opt.mex`". Overview's remaining 1.8 s is its scan, on every call, not an import. **Superseded 2026-11-07** by "An ex run's best row is read once per file version".

Verified by `tests/test_lazy_package_imports.py`, which asks a fresh interpreter because the host suite mocks `simnibs` in `sys.modules`.

## 2026-11-06 — `use_gpu` runs QSIPrep's eddy on the GPU through a name shim on 26.0.0

**Decision.** `QSIPrepSettings.use_gpu` (default off) adds `--gpus all`, passes `--eddy-config` with
the image's default parameters plus `use_cuda: true`, and bind-mounts a one-line shim as
`eddy_cuda10.2` that execs `eddy_cuda11.0`. Reuses `validate_dood_environment(require_gpu=)`.
Replaced by `--gpu eddy` when the pinned image moves to QSIPrep 26.1 or later. Pinned by
`tests/test_pre_qsi_docker.py::TestBuildQsiprepCmdGpu`.

**Why.** CPU eddy on about 500 volumes at 1.5 mm ran over 19 hours on 8 threads, too slow for a
64-subject study. QSIPrep 26.0.0 hardcodes `eddy_cuda10.2` while its image ships only
`eddy_cuda11.0`, so `use_cuda` alone stops with a missing-dependency error
([PennLINC/qsiprep#1067](https://github.com/PennLINC/qsiprep/issues/1067), which names this
workaround). 26.1 fixes the lookup and adds `--gpu`.

**Alternatives rejected.** Moving to 26.1 now: it removes `--use-syn-sdc`, `--hmc-model`,
`--pepolar-method`, `--output-resolution` and `--skip-anat-based-spatial-normalization`, changes
output naming, and is a separate migration that can move results. A shim to FSL's `eddy` wrapper,
or falling back to CPU when no GPU is usable: the wrapper picks `eddy_cpu` by itself, and CPU and GPU
eddy are not numerically identical, so a fallback would hide a change of method.

**Revisit if.** The pinned QSIPrep image moves past 26.0.0: delete the shim and the config, and pass
`--gpu eddy`.

**Superseded 2026-11-07** for the default image: see "QSIPrep 26.1.1 and QSIRecon 26.0.1 are the default images". The shim and config stay for a tag older than 26.1.

## 2026-11-07 — QSIPrep 26.1.1 and QSIRecon 26.0.1 are the default images, and an older tag keeps its command line

**Superseded 2026-12-22** for the default QSIPrep tag: see "QSIPrep 26.2.0 is the default, and the ACPC map follows the QSIPrep version".

**Decision.** The default image tags move from 26.0.0 to `26.1.1` (PennLINC, 2026-10-15) and `26.0.1` (2026-09-29). `build_qsiprep_cmd` branches on the tag (`qsiprep_has_26_1_cli`). From 26.1, following QSIPrep's `docs/upgrading.rst`: `--hmc-method eddy --sdc-method topup`; fieldmap-less SyN is `--sdc-fieldmapless-method syn --sdc-anat-reference invt1w`, still with MNI normalization because its atlas prior goes through that transform (`init_syn_sdc_wf`); `use_gpu` is `--gpus all --gpu eddy`, with no shim and no eddy config; no FreeSurfer license, since `--fs-license-file` is removed and upstream says none is needed. A tag older than 26.1 builds exactly what it did. The user asked for the newest releases and the GPU branch together; this is the migration the 2026-11-06 entry deferred.

**Evidence, none of it a run of the pipeline.** 72 commands from `build_qsiprep_cmd` (SyN, GPU, normalization, every denoise and unringing method) parse with 26.1.1's own `_build_parser`, from PyPI, with `hmc_method`, `sdc_method`, `sdc_anat_reference`, `sdc_fieldmapless_method` and `gpu` as asked. qsiplan 0.5.0, the grouping 26.1 runs, gives the tree DICOM conversion writes a PEPOLAR field from its `fmap/` scan through `IntendedFor`, and pairs `dir-AP`/`dir-PA` series, with no errors (`tests/numerical/test_bids_fieldmap_tools.py`). By QSIPrep's `docs/outputs.rst` and source at 26.1.1, the files `qsiprep_inputs` and `dti_advisories` read keep their names: `space-ACPC_desc-preproc_dwi` and its `.b`, `desc-brain_mask`, the anat T1w, mask and `from-ACPC_to-anat` transform, `desc-confounds_timeseries`, `desc-image_qc`, `desc-summary_dwi`. Two did change, and are read both ways: `workflow.hmc_model` became `hmc_method`, and the about page became `desc-about`. QSIRecon's `parser.py` is identical between 26.0.0 and 26.0.1, and 26.0.1 accepts QSIPrep's `desc-preproc` dwiref name.

**The image itself** (`pennlinc/qsiprep:26.1.1`, 27.5 GB, amd64, inspected under emulation): the 72 commands parse with its own parser too; it ships an unversioned `eddy_cuda` beside `eddy_cpu`, which its `_find_eddy_cuda` picks, so the 26.0.0 shim (aimed at `eddy_cuda11.0`) could not have worked there; `eddy_cuda` lacks only `libcuda.so.1`, which `--gpus all` supplies; and the default `--gpu eddy` command on a host with no GPU stops before any work with `RuntimeError: --gpu requested for eddy, but no CUDA device is visible to this process`, so there is no CPU fallback. The SyN command passes the CLI and stops only at the empty test dataset.

**Not run.** Neither version end to end, and no GPU: this Mac cannot run QSIPrep. A first x86 run, and a GPU one, are open (ROADMAP).

**What can move.** Upstream's notes for 26.1 change results as well as flags: Jacobian modulation for corrections QSIPrep resamples, zero-magnitude b-vectors written as `[1 0 0]`, grouping by qsiplan with inconsistent metadata now a named error, and a SyN series without `PhaseEncodingDirection` or `TotalReadoutTime` an error where `--use-syn-sdc warn` only warned. So a saved tag is left as it is: a cohort started on 26.0.0 can finish on it.

**Alternatives rejected.** Dropping support for older tags and deleting the shim: a saved 26.0.0 would then fail with an argparse error, and a study would have to change method midway. Rewriting saved preferences to the new tag: changes a method without asking. Staying on 26.0.0: the user asked to move, and the CLI change has a documented mapping.

## 2026-11-07 — A plan never imports SimNIBS through `tit.opt.mex`

Supersedes the "Left alone" clause of "Reading a list never imports SimNIBS" for mEx. Planning an mEx job counts its combinations with `tit.opt.mex.logic`, and importing it ran `tit/opt/mex/__init__.py`, which imported `tit.opt.mex.engine` and so `simnibs`: the first mEx plan of a session waited for SimNIBS.

**Decision.** `tit.opt.mex` exposes `MExSearchEngine` and `run_m_ex_search` through a module `__getattr__`, as `tit.opt.ex` does. Every public name still resolves to the same object, and `python -m tit.opt.mex` still loads SimNIBS when it runs. Numbers are in [BENCHMARKS.md](BENCHMARKS.md#first-load-of-a-catalog-list--2026-11-07).

**Alternatives rejected.** Moving the combination counter into `tit.opt.ex`: callers and tests change for the same import graph.

Verified by `tests/test_lazy_package_imports.py` on the host and in the image.

## 2026-11-07 — An ex run's best row is read once per file version

Supersedes the Overview clause of "Reading a list never imports SimNIBS". Overview and the ex-run list call `tit.catalog.ex_runs`, which scanned every run's whole `final_output.csv` for its best `Composite_Index` row on every call.

**Decision.** `_ex_best` keys that scan on the file's path, `st_mtime_ns` and `st_size` (`functools.lru_cache`, 256 entries), as `_report_title` already does; a failed read raises inside the cached function so it is not remembered. Every other part of a listing is read fresh, so an edited CSV, a new run and a deleted CSV show on the next call. Numbers are in [BENCHMARKS.md](BENCHMARKS.md#overview-every-call--2026-11-07).

**Alternatives rejected.** An Overview-only counter that skips the CSVs: a second copy of the run-discovery rules, which belong to `tit.catalog`, and no help to the ex-run list. A time-based cache of the whole Overview: stale for its lifetime after a job writes. Caching `subject_ids`: it is the remaining cost, but a new subject must show at once and nothing cheap says the folder changed.

Verified by `tests/test_server_overview.py::test_overview_and_ex_runs_follow_the_files_as_they_change`, which fails when the key drops the mtime.

## 2026-11-07 — A volume no head can draw is shown on the subject's own scalp

A subject-space volume that neither the subject's scene nor a guide lists (a mask under `m2m_<id>/masks/`) drew the packaged reference head without a brain, because b9643da5 chose not to build the subject's head to show nothing more. The maintainer asked for the subject's own skin instead.

**Decision.** When the subject's scene is ready, `ScenePane` draws the subject with its skin part only (the scene's existing skin), asks the subject's scene for no legend or labels, and says "`<id>`'s head is shown without a brain: `<volume>` has no surface to draw." The reference head stands in, without a brain and with its own sentence, only while the subject has no head yet. A volume target still draws no cortex; the Networks visualizer is the one exception and is not on `main`.

**Alternatives rejected.** Keeping the reference head: the user is targeting this subject, and its head is already built and cached for every other target.

Verified by `desktop/tests/e2e/scene-pane.spec.ts` ("a volume only the subject has draws the subject's skin…") against the mock, and offscreen against Dataset 000 on sub-CHN with `masks/tract-posterior_tc.nii.gz`.


## 2026-11-07 — QSIPrep gradient and readout-time pitfalls

Two upstream QSIPrep behaviours that a consumer of its files can trip on. The code is safe against both today;
the guardrails that would keep it safe are open in [ROADMAP.md](ROADMAP.md). Wiki: [diffusion processing](../wiki/diffusion-processing.md).

**1. The preprocessed `.bvec` is not FSL convention.** QSIPrep's preprocessed DWI is LPS+ (sub-CHN, 26.0.0: affine
diag(-1, -1, 1), det +1), and its final `.bvec` is written on purpose in the image-axis ("DIPY") frame:
`bvec_convention='DIPY'  # Resampled is always LPS+` (`qsiprep/workflows/dwi/finalize.py:654` at 26.0.0;
`workflows/dwi/resampling.py:495` and `finalize.py:1042` at 26.1.1). ConformDwi flips bvec signs with the axes and never
checks the determinant (`qsiprep/interfaces/images.py:459` at 26.0.0, `:592` at 26.1.1 and main). The `.b` is
diag(-1, -1, 1)·bvec exactly (`interfaces/mrtrix.py:70`); on Dataset 000 `derivatives/qsiprep/sub-CHN/dwi/` the max
difference is 0.0, and 1.97 with an extra x flip. FSL reads bvecs in radiological voxel coordinates and negates x when
det(affine) > 0 ([FSL diffusion FAQ](https://fsl.fmrib.ox.ac.uk/fsl/docs/diffusion/faq.html)), so for FSL tools (dtifit,
bedpostx) and MRtrix `-fslgrad` the QSIPrep `.bvec` is x-mirrored: `dwigradcheck` on sub-CHN scored it 38.9 mm mean
streamline length against 61.5 mm for its x flip, which equals the `.b`. DIPY with image-axis vectors, DSI Studio's
`.b_table.txt` and MRtrix `-grad <.b>` read it correctly. QSIPrep's own eddy runs in LAS (inferred from
`workflows/dwi/base.py:241`, not run), so its preprocessing is believed unaffected; QSIRecon reorients to LAS before its FSL
tools (`qsirecon/workflows/recon/converters.py:185`).

Upstream: [#592](https://github.com/PennLINC/qsiprep/issues/592) open since 2023 (a 2026-10-06 comment confirms it on
26.0.0, FSL included); [#619](https://github.com/PennLINC/qsiprep/issues/619) open, the maintainer leaning to a docs fix;
[#218](https://github.com/PennLINC/qsiprep/issues/218) closed (dtifit gave a wrong V1, fixed by an x flip). Unchanged at
26.1.1 and main, whose `docs/outputs.rst:129` says FSL reads the pair correctly, which is wrong for LPS+ output.

Open: `dwigradcheck` could not exclude a z flip (61.05 against 60.4 mm). The QSIPrep convention does not explain one (the
`.b` is derived from the `.bvec`), so a z problem would come from the input data; not investigated.

**2. A missing `TotalReadoutTime` crashes the eddy path.** `read_nifti_sidecar` returns
`metadata.get('TotalReadoutTime')`, so `None` (`qsiprep/interfaces/epi_fmap.py:79`, `:92` at 26.1.1);
`spec_line % spec['TotalReadoutTime']` at `:400` runs before the `topup_requested` guard at `:408` and raises
`TypeError: must be real number, not NoneType`; `:177` formats it the same way. `GatherEddyInputs` calls it unconditionally
(`interfaces/eddy.py:168-186`). The fallback `get_trt` (`interfaces/fmap.py:863-925`) is not wired in and ignores
`EstimatedTotalReadoutTime`. Present at 26.1.1 and main `06c51861`. Issues
[#198](https://github.com/PennLINC/qsiprep/issues/198), [#453](https://github.com/PennLINC/qsiprep/issues/453),
[#458](https://github.com/PennLINC/qsiprep/issues/458) and [#978](https://github.com/PennLINC/qsiprep/issues/978) closed
with no code fix; maintainers said `EstimatedTotalReadoutTime` "should be fine". Per the eddy FAQ the value matters almost
not at all when topup and eddy share the acqp file, but it does scale a non-topup `--field` (26.1's GRE-in-eddy path).

TI-Toolbox's workaround is `ensure_total_readout_time` (`tit/pre/qsi/utils.py:470-584`), run by `run_qsiprep` before the
container starts. For each `*_dwi.json` lacking a positive `TotalReadoutTime` it takes `EstimatedTotalReadoutTime`, else
`EffectiveEchoSpacing × (ReconMatrixPE − 1)` (`AcquisitionMatrixPE` if no recon size). Failing both, it writes the 0.05 s
placeholder (`QSI_FALLBACK_TOTAL_READOUT_TIME`) only when the subject has no image at all under any `fmap/` and one
phase-encoding direction; otherwise it refuses with the reason. It rewrites the user's raw BIDS DWI sidecar in place,
re-serialised with sorted keys; `repair=False` only reports. `plan_distortion_correction` writes a derived value into a
usable reverse-PE fieldmap's own sidecar, never a placeholder.

- **GRE fieldmaps.** `_subject_has_fieldmaps` counts every `fmap/*.nii*`, GRE phasediff and magnitude included, so the
  placeholder can never meet a GRE `--field`: that guarantee holds. A *derived* value can: with a GRE fieldmap present,
  an `EstimatedTotalReadoutTime` (dcm2niix's estimate) is written and is preferred over the echo-spacing formula when both
  exist, and on the GRE-in-eddy path it scales the field directly.
- **The placeholder case runs SyN.** No fieldmap and one PE direction is exactly when `plan_distortion_correction`
  chooses fieldmap-less SyN, so the function's docstring ("no susceptibility correction is estimated") is wrong about why
  the value is inert. Read at 26.1.1: SyN writes a standalone warp (`utils/sdc.py` `sdc_warp_source` returns `fieldwarp`)
  and no readout time enters it; the readout time reaches only eddy's single acqp row and the TOPUP / GRE-in-eddy
  rebuild (`workflows/dwi/resampling.py:434`). So it is inert at 26.1.1 by that reading; 26.0.0's SyN path was not read.
- **GRE fieldmaps are not planned.** `plan_distortion_correction` looks at `fmap/*_epi` only, so a subject whose only
  fieldmap is GRE gets the SyN command, while QSIPrep may still find the GRE through `IntendedFor`. Which correction then
  runs is not established.

**Audit, 2026-11-07.** Every reader and writer of DWI gradient files and `TotalReadoutTime` in `tit/`, `resources/`,
`dev/`, `tests/`, `agent-plugin/` and `container/`. Nothing reads a QSIPrep `.bvec`, a `b_table`, `-fslgrad` or
`dwigradcheck`; the MRtrix comparison above ran outside the repository.

| Where | Reads or writes | Frame it assumes | Safe |
|---|---|---|---|
| `tit/pre/qsi/dti_extractor.py` `qsiprep_inputs` (:322-333) | locates `*_desc-preproc_dwi.b`, the one gradient locator `tit.tract` shares | — | yes; `tests/test_pre_qsi_dti.py:50` pins the `.b` name |
| `tit/pre/qsi/dti_extractor.py` `fit_tensor` (:106-144) | QSIPrep `.b` into DIPY as is | world RAS, so a world-frame tensor; the SimNIBS frame is applied after | yes |
| `tit/tract/tracking.py` `load_shell` / `fit_csd` (:203-242) | QSIPrep `.b` | world RAS, mapped to voxel axes by `M^-1`, `M` = affine / column norms | yes |
| `tit/tract/tracking.py` `dti_reference` (:511) | QSIPrep `.b` through `fit_tensor` | world RAS | yes |
| `tit/pre/qsi/dti_advisories.py` `acquisition` (:405) | `.b` column 4 (b-values) | none | yes |
| `tit/pre/qsi/utils.py` `_validate_gradient_table` (:263-385) | raw BIDS `.bval`/`.bvec`: counts, shape, non-zero directions | none | yes |
| `tit/pre/dicom2nifti.py` (:42, :390-515, :673) | copies dcm2niix's raw `.bval`/`.bvec` verbatim | dcm2niix's own (FSL) | yes |
| `tit/pre/preflight.py:223`, `tit/reporting/generators/dti_qc.py` | a message; b-values from the QC record | none | yes |
| `tit/pre/qsi/utils.py` `ensure_total_readout_time` (:470-584), `_derive_total_readout_time` (:444-467) | writes `TotalReadoutTime` into raw DWI sidecars | — | see above |
| `tit/pre/qsi/utils.py` `plan_distortion_correction` (:662-767) | writes a derived `TotalReadoutTime` into a reverse-PE fieldmap sidecar | — | yes; never a placeholder |
| `tit/constants.py:505-509` | the 0.05 s placeholder | — | — |
| `tests/numerical/test_tract_frames.py`, `test_dti_roundtrip.py` | synthetic `.b`, LPS / PSR / oblique affines | world RAS | pins the `.b` algebra, not file choice |
| `tests/conftest.py:460-473`, `test_pre_qsi_utils.py`, `test_pre_qsi_sdc.py`, `test_pre_dicom.py`, `test_pre_preflight.py`, `test_pre_submission_preflight.py`, `test_pre_dicom_outcome.py` | raw BIDS `.bval`/`.bvec` and `TotalReadoutTime` fixtures | none | yes |

**What the existing checks cover.** The track stage's 8-flip check (`tracking.py:352`, `flip_verdict`) fails a run when a
flipped CSD frame beats the unflipped one on tangent/V1 coherence; its reference tensor is fitted from the same `.b`, so
it catches a frame error in the tracker's own conversion and, by construction, cannot see a table mirrored relative to the
anatomy. The DTI step's advisory flip test (`dti_advisories.py:180`, Jeurissen 2014 continuity over 48 permutations and
flips) can, and `tests/numerical/test_dti_advisories.py` finds a planted x flip with it, but it is advisory and never
blocks.

**Alternatives rejected.** Converting QSIPrep's `.bvec` to FSL convention now: nothing reads it. Patching QSIPrep in the
image: upstream owns it and #592 / #619 are open.

## 2026-11-17 — An XYZ montage runs on one subject only, refused wherever one config would reach two

The maintainer: "Every free-hand placement is specific to the head model. It is subject-specific always. No free-hand should be automatically available to another model." Free-hand coordinates are millimetres in one subject's head mesh, and SimNIBS projects them onto any other scalp without error, so a wrong-subject run succeeds and looks plausible. `POST /api/plan/sim` applied `config.montages` to every subject in `subject_ids`, `POST /api/jobs/groups` sent its template config to every subject without an entry (and overwrote an entry's `subject_id`), a proposal's sim step and the agent plugin's `plan_job`/`submit_job` copied one config to each subject, and the desktop plan step copied one subject's points onto every subject's rows.

**Decision.** `tit.sim.config.check_xyz_montages_one_subject(config, subject_ids)` raises when an inline `freehand` or `flex_free` montage would reach more than one subject (the config's own `subject_id` counts). The plan route and the group route answer 422 with its sentence; a proposal step carries it as a plan error, which blocks approval; the agent plugin asks the plan route with all its subjects before fanning out. The desktop plan step gives a multi-subject step's rows no points and refuses to save XYZ rows for more than one subject, with the same sentence. It covers `flex_free` as well as `freehand` because no flow sends one optimised XYZ set to several subjects: flex results, `sim_from_flex` steps and candidate replays resolve per subject.

**Alternatives rejected.** A warning: the run still succeeds on the wrong head. Comparing coordinates across per-subject entries: two subjects' own placements could coincide, and one rule over "one config, several subjects" is enough. Converting through MNI: not requested, and a free-hand placement has no source space other than its subject.

Verified by `tests/test_freehand_one_subject.py`, `tests/test_agent_plugin_plan_job.py::test_a_freehand_montage_is_refused_for_two_subjects` and `desktop/tests/unit/plan-step-form.test.ts` (Simulator free-hand cases), each red against the previous source.

## 2026-12-15 — The website's home page computes what it shows, and its pictures come from public heads

The maintainer asked for the website to look as clean and modern as TetraVox's, with its content kept.

**Decision.** The site stays Jekyll on GitHub Pages, with the same addresses and text.

- **The home page runs the model.** `docs/assets/js/home/` evaluates `TI_max` in ernie's head from the fields of real electrode pairs, in a cut through the thalamus, for the current split the reader sets, and a worker ranks 107,880 montages from one leadfield for one of three deep targets (thalamus, left hippocampus, left insula). `dev/build_site_demo.py` writes the data and `docs/assets/demo/expected.json` from `tit.calc`; the checks hold the page to that file. The opening moves the split once to one side, to the other and back to the middle, and gives way to the reader's first input. The search waits for its button, as the maintainer asked: nothing loads (`search.bin`, 1.6 MB) or moves before the press, and the waiting plot explains itself, a faint cloud under a line that names the button, beside what goes in, the target and the 32 positions. Nothing is drawn at rest. Without JavaScript or WebGL2 the page shows stills of the same scenes (`dev/build_site_stills.py`).
- **The pipeline is told twice.** A story first: one film of one head, from the scan to the target, which the reader's scrolling plays forwards and backwards and which rests on a still picture at each step; phones, reduced motion, Save-Data and a page without JavaScript get the five stills. Then a diagram to look a step up in, below Ex-search and at the top of the guide: choosing a step lights what goes in, then what comes out, in the lines and in its picture, and choosing data marks the step it comes out of and the steps it goes into, in the same two words. What is optional (a T2, a DWI with its tensors and tracts, NIfTI files) is named but lights only when it is chosen itself. Under the diagram the home page shows the step in the app beside the same step in Python, because the pipeline can be clicked or scripted. All of it comes from `docs/_data/pipeline.yml` and `pipeline_run.yml`, which the checks read too.
- **The example follows the guide's own advice.** Its target, both thalami, is deep, so the Analyzer measures it in voxels; `docs/_data/pipeline_results.csv` is that analysis as the Analyzer wrote it, and every number beside the diagram comes from it.
- **The two searches are films of real runs** (`dev/build_site_films.py`): the placements of one flex-search, and montages of an ex-search from the worst to the best, with the thalami coloured by the mean beat in them. The story's film tries montages from the same ranking and ends on the simulated one.
- **One page teaches temporal interference** (`/learn/`, "Learn TI" in the header), for readers who have never heard of it. Each lesson has one thing to move and one sentence that says what it did, computed in the browser from stored fields of two public heads by the home page's own code (`dev/build_site_learn.py` writes the data and `learn-expected.json`). A lesson moves its control once when it comes into view, so a reader sees what the control does before touching it, then waits; a screen reader hears the sentence when the lesson rests, not at every step. Each picture carries its color scale. Montages are scored over the whole head, as Ex-search does: scored on the cut it draws, the page named another best montage than the home page. It says what TI does not do, too: one ordinary pair gives the thalami a stronger field than the best TI montage gives them a beat, only less focal. It says which numbers are modelled, which are measured and which are disputed, with a link to each source, and claims no medical effect.
- **Electrodes stand on the skin.** The live head draws the 12.6 mm stimulation electrode at its real size. The pictures and films use TetraVox's electrode shapes, which came after its version 0.9.1; they can only be made again with a newer one.
- **The 3D pictures and films carry no RAD/NEU badge**, at the maintainer's request: in a 3D view it tells a reader nothing. TetraVox always draws it, so `dev/build_site_pictures.py` clears it after drawing, and only when its corner holds exactly the badge on a transparent ground; anything else there stops the build. The L and R letters and the badges of 2D slices stay. A picture or film that shows a field has its colour scale beside it or under it, never over what it shows, from the range it was drawn with (`docs/_data/scales.json`, written by the builders); `check_home.py` holds the picture under every scale, in every frame, to its ground.
- **No heading stands alone at the foot of a top-level page's first screen**: it shows two lines of its section (CSS's default `orphans`) or starts below the fold. The first part fills the window, as the home page and Learn TI already do, because CSS cannot push a heading only when it would stand alone: any cap opens a new such range just above it. The cost is empty space under a short first part in a tall window: none up to 1440 x 900, about 80 px at 1920 x 1080, 300 to 440 px at 2560 x 1440. Titles of list items (papers, people) are exempt.
- **The site is measured in WebKit too**, the engine of Safari, where it is installed: Safari sets a fieldset's legend on a line of its own (the target row names itself in a span), ignores `accent-color` on a slider (the lessons draw theirs), and runs text a little wider (the diagram's words shrink with a narrow diagram, and "Your scan" carries its mark over its name where its slot is too narrow).
- **On Linux the text is Arial, or Liberation Sans, at 103 %**, as wide as the Mac's own font (2026-12-22). The system font a Linux browser gives is often DejaVu Sans, about a fifth wider: on GitHub's runner one sentence under the pipeline diagram took a third line and its section grew by 22 px. The font stack (`docs/_sass/_tokens.scss`) asks for the fitted font before the system's; a Mac and Windows still use their own. Rejected: a served font for all text (it changes the approved look), shorter sentences (the next one wraps again), a wider tolerance in the check.
- **Pictures show the SimNIBS example heads only** (ernie, MNI152). Figures are redrawn by `dev/build_site_pictures.py` and app pictures by `dev/capture_docs_screenshots.ts`. Originals stay in the repository at full size; `docs/tests/optimize_images.py` writes WebP copies into the built site.
- **Publications opens with the work that used the toolbox**; how to cite stands beside it, or below it on a phone.
- **Users and developers have separate sidebars** (`docs/_data/nav.yml`), and `docs/tests/check_nav.py` keeps them apart.
- **Fewer requests leave the page.** The typeface is served by the site, the star and fork counts come from GitHub's API at most once an hour per visitor (the icon stands alone without them), and Google Analytics loads on the published site only; local previews used to load it too.

**Alternatives rejected.** Only the story, or only the diagram: a reader who came for one step cannot find it in five screens of scrolling, and a diagram does not tell a newcomer what the steps do to a head. A film that plays by itself: it runs past the text being read. The lessons inside the guide: their readers come before they need the toolbox. Three targets on the live head, each with its own cut: the maintainer kept the thalamus alone, and the search beneath it still scores all three. The generator TetraVox's site uses: every address and the API reference published inside this site would have to move, and a reader gains nothing. A video for the opening: it cannot answer "what if the currents change?", and it weighs more than the data. A script that pushes a heading down only when it would stand alone: no empty space in tall windows, but the page would move after it has drawn, and not at all without JavaScript. A 3D library: one mesh, one light and one colour map need about 300 lines.

Verified by `docs/tests/check_pages.py` (every page, two themes, three widths, every part of the diagram, that each film plays once and stops, and the first screens of the header's pages in windows from a phone to 2560 x 1440), `docs/tests/check_home.py` (the live scenes' values and pixels, that the story shows the frame of the step being read, every colour scale clear of its subject, and the diagram's words inside their boxes at fifteen widths), `docs/tests/check_learn.py` (the same for the lessons), `tests/test_site_demo.py`, `tests/test_site_learn.py` and `tests/test_site_pictures.py`, each driven red by planted faults.

## 2026-12-17 — Flex candidate review follows what the run recorded and the quantity its goal optimised

The maintainer's sub-101 flex run (goal `mean`, `observe_background` off, 821 valid of 2,912 evaluations) showed "Unavailable" in every non-ROI column and an empty plot: "821 of 821 recorded candidates loaded. 0 have comparable measurements". The panel hard-coded the vertical axis to the ROI / non-ROI ratio and listed every flex metric, while mean and max goals record no non-ROI field (`summarize_fields` writes those metrics as null). The selected-candidate line read "mean: -0.2477 · minimize", the bare goal name beside SimNIBS's negated objective.

**Decision.** The OpenAPI `OptimizationCandidate` gains an optional `goal` (flex only, from the manifest; absent means the previous behaviour, horizontal axis and sort `roi_mean`). The renderer shows as columns, sort options and axes only the metrics some row recorded and names the others in one line. The horizontal axis and the default sort are the ROI intensity the goal optimised (`roi_p99_9` for `max`, `roi_mean` otherwise, highest first); the default vertical axis is a recorded ROI / non-ROI comparison, else the other ROI intensity, so focality runs keep their previous default. `objective_label` reads "Optimizer objective (goal: `<goal>`; SimNIBS minimizes it)". The list puts each channel's positive electrode first, as replay does, so the preview's `+`/`-` labels follow current sign. An ex/mEx folder without `final_output.csv` lists no candidates instead of answering 404. The plot sits beside the table only from a 1,200 px preview pane.

**Not done.** A Flex form control for `observe_background`: recording the non-ROI field adds 42 % to a warm evaluation on this branch and 110 % in the 2026-09-13 run, over the 20 % wall-time bar the maintainer set ([BENCHMARKS.md](BENCHMARKS.md#2026-12-17--flex-non-roi-observation-re-measured-ernie-volume-smoke)); it stays a scripting option.

**Alternatives rejected.** Inferring the goal from `objective == -roi_mean`: true for mean only by construction of the recorder, and silent for `max`. Sorting by the objective: the sort list would read "Objective" rather than the quantity. Keeping all five flex columns with "Unavailable" cells: that was the defect.

Verified by `tests/test_candidate_catalog.py` (real sub-101 fixtures in `tests/data/`), `desktop/tests/unit/candidate-browser.test.tsx` and `desktop/tests/unit/optimizer-candidates.test.ts` against `desktop/tests/fixtures/contracts/candidate_page_*.json` (generated by `dev/make_contract_fixtures.py`), and `desktop/tests/e2e/optimizer-candidates.spec.ts`; the browser and catalog cases are red against the previous source.

## 2026-12-17 — Report slice panels are drawn to scale

The maintainer: in many QC reports "the nifti images seem to be stretched … anisotropy of the acquisition is not accounted for". `tit.plotting.slices.oriented` drew one pixel per voxel in both directions, so sub-101's 0.8 × 0.5 × 0.5 mm T1 (240 × 512 × 512, RAS) gave simulation-report axial and coronal panels 240 px wide for 192 mm and 512 px tall for 256 mm: the head squashed left-right by 0.5 / 0.8. The DTI QC report's registration mosaics and DEC stack use the same function. 1 mm isotropic subjects (ernie, LA, MNI152) were unaffected, which is why only some reports looked wrong.

**Decision.** `oriented(vol, affine, axis, i)` takes the affine, required, so no caller can skip it. Voxel sizes are the affine's column norms; each in-plane direction is resampled by separable linear interpolation (plain numpy) to square pixels of the volume's smallest voxel size, so every panel of a mosaic shares one mm per pixel; a grid that is already at that size is returned as sliced, so 1 mm isotropic output is byte-identical. `MARGIN` and the mosaic gap are pixels of that grid. An oblique grid is drawn in its closest-canonical axes at the right scale; the residual rotation is not drawn. The simulation report raises (and the page says "No envelope figure: …") when an envelope NIfTI is not on the T1's grid, by affine as well as shape; `dti_advisories.load_volumes` raises when the T1, labels or MNI warp is not on the tensor's grid. Only `tit/plotting/slices.py` turns a volume slice into pixels; `tests/test_no_raw_slice_rendering.py` fails on any other `rot90` / `imshow` / `fromarray` in `tit/` outside a six-entry allowlist with reasons.

**Measured** (synthetic envelope over the real T1s, the image's real stack, 2026-12-17): sub-101 axial and coronal panels 512 × 240 → 512 × 384 px (h × w, before the 2 px render), sagittal 512 × 512 unchanged; the composed figure stays 3184 × 1056 px because the sagittal panel already set the cell size (WebP 85 → 100 kB). sub-ernie (1 mm, PSR) renders byte-identical PNGs before and after.

**Alternatives rejected.** `aspect=` / `extent=` in `imshow`: every panel would keep its own scale, the mosaic cells and the 2 px-per-pixel size budget would no longer hold, and the contours and label geometry would need the same correction. `scipy.ndimage.zoom`: scipy is mocked in the host suite, and linear interpolation between neighbours is all an upsample needs. Resampling the whole volume up front: a 240 × 512 × 512 T1 would grow by 1.6 × in memory to draw three slices.

Verified by `tests/test_plotting_slices.py`, `tests/numerical/test_slices_anisotropic.py`, `tests/numerical/test_report_simulation_figure.py::test_an_anisotropic_grid_is_drawn_to_scale` and `tests/numerical/test_dti_advisories.py::test_registration_panels_of_an_anisotropic_grid_are_to_scale`, each red against the previous `oriented` (signature shimmed).

## 2026-12-17 — Ex-search can skip montages whose electrodes are closer than a minimum distance

The maintainer asked for a minimum distance between ex-search electrodes ("3cm, 5cm etc.") so a complete search on a dense net need not evaluate montages with neighbouring electrodes. The 2026-12-03 reply to issue #199 had pointed users to narrower bucket lists instead; a pool search cannot say "no two within 30 mm" by listing electrodes.

**Decision.** `ExConfig.min_electrode_distance` (mm, default `0.0` = off; finite and >= 0). A montage is skipped when any of its six electrode pairs is closer than the distance, centre to centre; a pair exactly at the distance is kept. The positions are the leadfield HDF5's `electrode_pos` / `electrode_names` attributes, which SimNIBS's `TDCSLEADFIELD` writes from the cap's electrode centres in subject space, reference electrode included (`tit.opt.leadfield.leadfield_electrodes`, which reads names and positions in one open; the runner's off-net check runs first and hands the positions on). The lookup of too-close pairs is built once per run (`tit.opt.ex.logic.electrodes_too_close`) and applied inside the enumeration, before current splits are expanded: a pool skips a 4-electrode set whole, a bucket product is pruned as it is walked, and the symmetric pairings are filtered. So pool, bucket and both symmetric pairings, the engine, `count_combinations` and `explain_zero_combinations` all see the same filter; the pool count stays closed-form (far 4-sets counted as 4-cliques of the far-pair graph). `POST /api/plan/ex` counts after the filter and says so in `search_space.min_electrode_distance_applied`. When the positions cannot be read it answers the unfiltered count and a warning rather than an error, and before opening anything it applies preflight's own-leadfield rule. A distance that leaves nothing counts 0, with the runner's sentence as a warning. The desktop shows the filtered count only when the plan applied it, and otherwise the unfiltered count marked as an upper bound. `run_config.json` always records `min_electrode_distance_mm` (0.0 when off), as it always records `symmetric_bucket`. mEx does not take the setting.

**Alternatives rejected.** The net's EEG-position CSV (`resolve_eeg_positions_csv`): GSN nets resolve to a 2-D template in pixel units, and the CSV readers skip the reference electrode, which ex-search accepts. A geodesic or edge-to-edge distance: needs the scalp surface and the electrode size, neither of which the enumeration has; centre-to-centre on the leadfield's positions is exact for what the leadfield was built with. Filtering after the montages are generated or in the engine's worker: the count, the plan and the zero-montage explanation would each need their own copy. A 422 from the plan when the positions cannot be read: proposals, submission (`overwrite_policy.planned_outputs`), job detail and the duplicate-folder guard all reuse the plan, so a pipeline "leadfield, then ex with a distance" could not be approved, and a leadfield being written (h5py cannot lock it) would refuse a submission. Writing `min_electrode_distance_mm` only when on: a reader could not tell an unfiltered run from one whose field was dropped.

Verified by `tests/test_ex_min_electrode_distance.py` (brute force over every channel assignment with `math.dist`, independent of the enumeration; the plan's fallback, applied flag, zero case and path rule), `tests/test_proposals_routes.py::test_an_ex_step_after_its_leadfield_step_plans_with_a_distance`, `tests/numerical/test_leadfield_electrode_names_real.py::test_leadfield_positions_are_the_net_csv_coordinates` (Dataset 000, both leadfields, in `idossha/ti-toolbox:v3.1.3`), `desktop/tests/unit/optimizer-ex-min-distance.test.tsx` and `desktop/tests/unit/optimizer-ex-min-distance-wiring.test.tsx`.

## 2026-12-17 — Tissue analysis writes one record, a table, one figure and a thickness map, and the Results page reads the record

The maintainer asked for tissue-analyzer output that is "more modern", "not redundant", "visually pleasing" and "well integrated in the job/results output". It wrote, per tissue, a folder with a text report, a thickness figure and a methodology figure each as PNG and PDF (15 files, three loads of the label volume), and nothing read them.

**Decision.** One pass (`tit.pre.tissue_analyzer.run_tissue_analysis`) loads the labels once and writes four files to `PathManager.tissue_analysis_output(sid)`:

- `tissue_analysis.json`, written last, so it is the completion marker; the record states its units.
- `tissue_analysis.csv`, the record's numbers in tidy form: one header line, one row per tissue, `subject_id` in every row so the tables of a project concatenate, floats in full `repr`. It is written just before the JSON. The maintainer asked for a table "for downstream analysis"; preflight still keys on the JSON.
- `tissue_thickness.png`: one row per tissue, slices to scale through `tit.plotting.slices`, and its histogram.
- `tissue_thickness.nii.gz`: every analysed voxel takes the thickness of its nearest medial voxel, for display only. It is written as `.nii` bytes through stdlib gzip.

The histogram has equal 0.1 mm bins (wider and equal past 200 bins) from half a bin below the minimum to the 99.5th percentile, with `beyond` counting the rest. A 1 mm grid's thickness values `2*sqrt(k)` are more than 0.1 mm apart below 20 mm, so each keeps its own bar. When the top bar is more than 2.5 times the next, the y axis is fitted to the others and that bar is cut and labelled. The IQR is a strip along the top, at least a bin wide, so CSF's q1 == q3 still shows. The method is unchanged: on Dataset 000 sub-LA and sub-101 every count and statistic equals the analyzer at fdb7edcb, and `tests/numerical/test_tissue_figure.py` holds the 2026-10-22 golden at rel 1e-12. The distance transform runs on the tissue's bounding box plus one voxel, which gives the same distances; the step takes about a third of the time. Folders of the old layout are never deleted by a run; preflight counts all three old `.txt` reports as a finished run, and the catalog lists the old PNGs until a record exists. `GET /api/catalog/tissue-analysis` serves the record through named response models (`TissueAnalysis` and children in `tit/server/schemas.py`, so the contracts-check baseline went down by one); a record that does not fit them reads as `record: null` rather than a 500, because the Results tree blanks a subject when any of its reads fails. **Results ▸ Head model ▸ Tissue analysis** shows a per-tissue table, the figure and **Open in viewer** for the map.

**Not done.** No report: the 2026-09-28 decision keeps preprocessing reports to charm's and the DTI QC report. No PDF, text report or methodology figure. `inferior_limit_z_mm` is `affine[2,2]*k + affine[2,3]` on the RAS grid, exact for the axis-aligned grids charm writes and approximate on an oblique one.

**Alternatives rejected.** Keeping a folder per tissue with a record in each: three loads and three figures to say what one table says. Bin edges halfway between distinct values (the first version of this change): uneven widths, merged levels, and an axis stretched to the maximum. A log y axis for the dominant thinnest bar: it shows the whole distribution, but a 0.01 % bin looks nearly as tall as a 1 % one and percentages can no longer be read off the axis. A plain-dict route: the contracts-check ratchet would have grown by nine warnings. Reading the record in the renderer through the generic file route: the renderer would rebuild the folder layout, and the old and new layouts would be decided in two places.

Verified by `tests/numerical/test_tissue_geometry.py` (authored concentric shells: volumes and kept counts from world z, thickness within a voxel, the map on the label grid, PSR/LPI storage invariance, one bin per grid distance, the CSV read back with the `csv` module equal to the record and two subjects' tables stacking under one header), `tests/numerical/test_tissue_figure.py` (golden regression; PNG size and dpi from its own chunks; row text equals the record; each histogram drawn bar for bar from the record on its row's colour scale), `tests/test_pre_tissue.py`, `tests/test_catalog_tissue_analysis.py` (both layouts, neither, a broken record, a link out of the project, the 404), `tests/test_pre_incomplete_outputs.py`, `tests/test_contract_response_conformance.py` and `desktop/tests/unit/results-tissue.test.tsx`.

## 2026-12-17 — The Artifacts tab lists the folder the job's folder button opens (amends ADR row 35)

The maintainer's tissue analysis on sub-LA (Dataset 000, job `ab19b05398964458`) wrote 15 files to `derivatives/ti-toolbox/tissue_analysis/sub-LA/`, and its Artifacts tab said "This job has written no outputs" while the header's folder button opened that folder. The tab's folder came from the registered artifacts alone (ADR row 35: "the server does not guess folders"); no pre-processing stage registers any, except charm's and DTI's reports in `reports/sub-<id>/`. Every conversion, FastSurfer and tissue job in that store listed nothing.

**Decision.** `GET /api/jobs/{id}/artifacts` lists the job's `output_dir`, the folder `tit.server.job_outputs.job_output_dir` already names for the header from the runner's `dir` artifact, else the plan's folder for the job's own spec, else the directory of its first registered file. Only when that names none (a simulation of several montages, a group analysis whose folder carries its start time) does the tab fall back to the registered rule as before. Each pre-processing stage job therefore lists its stage folder: conversion `sub-<id>/` (it writes `anat/`, `dwi/` and `fmap/`, so the plan's G1 folder is no longer `anat/`), charm and DTI `m2m_<id>/`, FastSurfer, FreeSurfer, tissue analysis and QSIPrep their `sub-<id>/` folders, QSIRecon its first reconstruction. The list is whatever the folder holds, so it does not depend on the tissue analyzer's file names.

**Cost.** A stage that skipped or failed lists the folder as an earlier run left it, the same folder its button opens. A pre job submitted with several stage flags in one config (only possible through `POST /api/jobs`; the desktop and the agent submit one job per stage) still names no single folder.

**Alternatives rejected.** Having each pre step register its folder as a `dir` artifact: eight runners to change for what the plan already knows, and a record written before this change would stay empty. Listing only files modified after the job started: a stage that skipped would list nothing beside the folder its button opens.

Verified by `tests/test_job_output_dir.py` (the real job record's spec and status; every stage of an all-flags group; a two-montage simulation; a time-named group analysis), the tissue and every-stage cases red against the previous source.

## 2026-12-20 — Replace for Tractography lists the files its rerun overwrites

After main's Replace dialog (PR #200) met the Tractography step in the merge, G7's list named `tractogram.trx` and `network.npz` while the `tract` job, which deletes nothing, overwrites six files in place (those two and `qc.json`, `tractogram_acpc.tck` with the default `export_acpc_tck`, `connectome_count.npz`, `network.json`) and leaves the rest of the folder (previews, loaded files, targets).

**Decision.** `tit.tract.config` names the files once (`TRACTOGRAM`, `TRACK_QC`, `ACPC_TCK`, `NETWORK`, `CONNECTOME_COUNT`, `NETWORK_RECORD`); `run_track` and `run_network` write through those names, and `stage_files(stages, track)` is what `tit.pre.preflight` lists for G7: the existing ones among the track + network files at `TrackConfig`'s defaults, which is what `tit.jobs.plans._tractography_config` builds. The step counts as existing when any of them exists, incomplete without `tractogram.trx` or `network.npz`, so a folder left without its tractogram still shows what a rerun overwrites.

**Alternatives rejected.** Deleting the folder (or the listed files) before the run, as the `pre` steps do: changes what the job does on disk and would destroy the loaded files and targets that live beside the tractogram. A second hand-typed list in preflight: the drift this replaces.

Verified by `tests/test_tract_replace_list.py` (the writers run with tracking stubbed and their output names read off disk; the plan's own G7 config read back; the plan list over a folder with survivors; the plan-side cases red against the previous preflight).

## 2026-12-21 — The website's Montage explorer draws with a pinned TetraVox engine in the browser (narrows 2026-09-13)

The maintainer asked for a page where a new user picks electrodes, sets their currents and sees the field at once on a generic head, with TetraVox's picture and without a server.

**Decision.** `/learn/montage/` ships TetraVox's engine as a pinned bundle, `docs/assets/vendor/tetravox/` (0.10.0, commit and build in its `README.txt`, 1.6 MB, GPL-3.0 as TI-Toolbox is).

- **The exception is this page alone.** The 2026-09-13 decision removed a browser viewer from the app, with its transport, installer, update service and protocol range. None of them returns: the page is static, talks to no job server, opens no project file and has no version to negotiate. The app's viewing stays native, and no other page or component may use the bundle without a decision of its own. `viewer.js` is the page's only contact with it. The bundle is replaced whole, never edited, but for the builder's home folder in its error messages, which `check_private.py` refuses.
- **What exists is imported, not copied.** `TI_max`, the units, the color scale and the packed files' reader come from the home page's `field.js`; a montage's mean from its `search-worker.js`, which now exports `pairs`; the controls from the vector lab, the plot's dress from the home page. The rules of a pick are the app's own `model.ts`, turned into `slots.js` because a page cannot import TypeScript; a unit test compares the two. The data is `tit`'s: `tit.opt.leadfield` makes the leadfield, and `tit.calc` and the ex-search engine the values the page is held to. Focality has the Analyzer's and ex-search's definition, the mean in the region over the mean in all grey matter.
- **The joined buttons and the sidebar have one shape**: a choice is rounded on every side, on Field vectors too.
- **The heads' data is not in the repository** (about 37 MB each). Where it lives is undecided; the page reads it from one setting, says so when it is missing, and its checks report "not run" instead of passing. **Settled 2026-12-22:** in ti-toolbox-heads; see the next decision.

**Cost.** The engine is a copy to renew by hand, with no promise of compatibility between versions. The page needs WebGL2, and says so where there is none. The numbers come from a 2 mm grid in 8 bits; each head's `expected.json` holds how far they are from the full mesh.

**Alternatives rejected.** NiiVue, which the atlas page has: it was kept as the fallback; TetraVox gives the picture the app's users see. An iframe on a TetraVox site: the transport that 2026-09-13 removed. A second engine written for the page: slices, cut surfaces, camera and picking exist. A second copy of the TI formulas: they would drift.

**Revisit if** a second page or the app wants the engine in a browser, or TetraVox publishes the bundle as a package.

Verified by `tests/test_site_explorer.py`, `docs/tests/check_montage.py` and `desktop/tests/unit/docs-montage-slots.test.ts`.

## 2026-12-22 — The Montage explorer's heads have a repository of their own, ti-toolbox-heads

The entry of 2026-12-21 left open where the heads' data lives, about 40 MB each.

**Decision.** The page, its code and its build script stay in this repository. Only the data is in
`idossha/ti-toolbox-heads`, served by its GitHub Pages at `https://idossha.github.io/ti-toolbox-heads/v1/`: the origin of this
site, so the page needs no permission from another host. `v1/` is the format; a new format gets a new folder, and
published pages go on. Each head's folder is complete in itself. A checkout that has the heads in `docs/assets/explorer/`
builds a page that reads those. The workflow checks the page with the data of a pinned commit, on a copy of the site, in a job of its own.

**Cost.** Two repositories to change when the format does, the data first. The heads' licences differ from this
repository's (two of them are CC BY-NC 4.0), which a repository of their own also makes plain.

**Alternatives rejected.** In this repository: every clone would carry every version for ever. A GitHub release: its
downloads allow no other site to read them (no CORS). Git LFS: GitHub Pages does not serve it.

Verified by `docs/tests/check_montage.py` and `docs/tests/check_pages.py`.

## 2026-12-22 — QSIPrep 26.2.0 is the default, and the ACPC map follows the QSIPrep version

An external user reported the DTI step failing its registration gate on QSIPrep 26.1.1 output. The cause is ours. Up to 26.0, QSIPrep straightened an oblique T1w by rewriting its header: voxels kept, anatomy moved, no transform written. `acpc_to_t1_world` undoes that. From 26.1.0 QSIPrep resamples the T1w onto a straight grid and keeps world coordinates (`deoblique_grid`; the same code at 26.2.0), so undoing it adds the error it used to remove. The 2026-11-07 move to 26.1.1 checked the command line and the outputs' names, not this geometry. Tractography uses the same map and had no registration check.

**Decision.**

1. The map is `inv(X)` from 26.1 and the previous chain up to 26.0, chosen by the version in QSIPrep's own `log/<run>/qsiprep.toml`. A version that is not recorded is taken as current. DTI and tractography share `dti_extractor.resolve_chain`.
2. The DTI gate's two registration limits are the only block on a wrong map, and tractography now refuses at the same ones. The error names the QSIPrep version. An advisory warns when the version is newer than 26.2 or not recorded.
3. The default QSIPrep tag is `26.2.0` (PennLINC, 2026-11-12). From 26.2 the output grid is `--output-spaces acpc:res-<size>mm` (`1p7` for 1.7), with `MNI152NLin2009cAsym` added only for `mni_normalization` or SyN; `--output-resolution`, `--skip-anat-based-spatial-normalization` and `--anatomical-template` no longer exist. Older tags keep their flags. QSIRecon stays at 26.0.1, its latest stable release.

**Evidence, none of it a run of the pipeline.**

- Size of the error, old chain on a synthetic oblique T1w straightened the 26.1 way, mean over a brain-sized ellipsoid: 0.25° of tilt 0.7–0.9 mm, 1° 2.7–3.5 mm, 5° 13–17 mm, and tensors rotated by the tilt. Zero without tilt.
- 720 commands from `build_qsiprep_cmd` per tag (every denoise and unringing method, SyN, normalization, GPU, resolutions including 1.7 and 1.71875) parse with the parser of 26.0.0, 26.1.1 and 26.2.0, and a versionless tag with 26.2.0's.
- 26.1.1 and 26.2.0 sources compared for every file we read. Changed: the ACPC DWI, its `.b`, `.bval`, `.bvec`, sidecar, mask and dwiref gain `res-<size>`, and `qsiprep.toml` records `output_spaces` instead of `output_resolution`. Unchanged: the T1w, its mask and `from-ACPC_to-anat`, the `.b` frame, the log path and the QC files.
- QSIRecon 26.0.1's own input collection, on a tree of empty files, finds the 26.2.0 names with and without `res-`: DWI, gradients, mask, dwiref and T1w. That is file selection, not a reconstruction.
- The reporting user made the same correction locally and reports that one subject on 26.1.1 then passed all six gate checks (NCC 0.881 to 0.927, mean disagreement 1.28 to 0.14 mm). We have not seen the data.

**Not run.** QSIPrep 26.2.0, 26.1.1 or QSIRecon 26.0.1 end to end by us: this Mac cannot run QSIPrep (ROADMAP).

**Who had it.** The v3.1.3 git tag defaults to 26.0.0, but the `idossha/ti-toolbox:v3.1.3` image was republished on 2026-11-18 from a later commit whose default is 26.1.1, and the app is served from the image.

**Alternatives rejected.** Keeping only the new map: 26.0 output on disk is still valid input and would be misplaced. Choosing the map by image fit, always or only without a recorded version, or measuring both to name the better one: a check that picks its own answer cannot report that QSIPrep changed, and the gate already stops a wrong map (20 mm off at 4.5° of tilt, 1.7 mm at 0.37°, limit 1 mm). Staying on 26.1.1: 26.2.0 has the same geometry, and its command line has to be supported either way. `res-native`, which keeps the old file names: it can be anisotropic, which QSIRecon rejects.

Verified by `tests/test_pre_qsi_sdc.py` (`TestQsiprepFlags`), `tests/test_pre_qsi_tensor_math.py`, `tests/test_pre_qsi_dti.py`, `tests/test_tract_inputs.py` and `tests/numerical/test_dti_roundtrip.py`.

## 2026-12-22 — The analyzer histogram compares two shapes; ex-search draws no distributions (amends 2026-09-18, "An analysis folder is data, one histogram and one scene")

**Decision.** `histogram.png` draws the target's and the analysed tissue's field distributions, each as a share of its own volume or area, and names the tissue. A thin line marks each mean, whose value is in the legend. The bars coloured by ROI contribution, the focality cutoffs, the counts and the statistics box are gone; `results.csv` has the cutoffs' areas and the maxima. The axis ends just above the tissue's 99.9th percentile, or at the target's maximum when that is higher. `montage_distributions.png` is no longer written. `valid_skin_region.png` is a shaded surface, painted back to front from the triangles.

**Why.** The old title said "Whole-Head" for grey-matter data, its legend covered the tallest bars, and a 1.6 cm³ target in 724 cm³ of grey matter could only be seen through a rainbow scale. The distributions showed nothing `final_output.csv` and the scatter do not.

Verified by `tests/numerical/test_histogram_figure.py`, `tests/numerical/test_skin_region_figure.py`, `tests/test_plotting.py` and `tests/test_stats_null_plot.py`.

## 2026-12-22 — The group figure draws subjects as dots; size against mass uses magnitudes

**Decision.** `group_comparison.pdf` draws one dot per subject, a line at the group mean and a band of ±1 standard deviation; its axes do not start at zero. `cluster_size_mass_correlation.pdf` draws |mass| for every permutation that formed a cluster and gives Pearson r without a p-value.

**Why.** The bars faded subjects below the mean and used four colours without a meaning. The engine keeps the winning cluster's signed mass, and the plot's `mass > 0` filter dropped every negative one. Size and mass describe the same cluster, so testing their correlation says nothing.

Verified by `tests/numerical/test_group_analysis_real.py`, `tests/numerical/test_size_mass_figure.py` and `tests/test_plotting.py`.

## 2026-12-22 — Nilearn visuals draws its own slices, placed by the field, without atlas outlines (amends 2026-10-21, "Nilearn visuals: data-driven cutoffs by default")

**Decision.** `tit/plotting/nilearn/img_slices.py` draws eight MNI slices with `tit.plotting.slices`: a panel sits where a set share of the field at or above the minimum cutoff lies below it along its axis. All panels share one scale. The atlas outlines, `atlases.py`, `atlas_name` and `selected_regions` are gone. Nilearn still supplies the MNI brain, the glass brain and the fsaverage maps.

**Why.** Fixed positions left most of 21 small panels without field, and the outlines competed with it. The maintainer chose no outlines over one thin grey line.

**Alternatives rejected.** Dropping Nilearn: it is about 24 MB in the image, and its brain projection and surfaces would have to be rebuilt and validated here. A minimum distance between slices: it pushed slices past a small field.

Verified by `tests/numerical/test_nilearn_slices.py` and `tests/test_nilearn_config_cross_field.py`.

## 2026-12-22 — The multi-threshold sweep drops the name Pareto everywhere, and its plot

**Decision.** Labels, docs, the results file and the identifiers say multi-threshold: job kind and mode `flex_multi_threshold`, config and `flex_meta.json` key `multi_threshold`, `FlexConfig.MultiThresholdConfig`, `run_multi_threshold`, `tit/opt/flex/multi_threshold.py`. `pareto_sweep_plot.png` is gone. Files written under the former names still open: `tit.jobs.spec.current_names` translates them where they are read, which is job records, proposals, `flex_meta.json` and `deserialize_config(FlexConfig, ...)` when it is not strict. Validate and submit accept only the new names; a rerun sends the translated record. There are no Python aliases. The ex-search scatter keeps its Pareto front, which is one: the montages no other beats on both strength and focality.

**Why.** The sweep computes no front. Each pair's score is measured against its own thresholds, so a line through the scores invites a comparison they do not support.

**Alternatives rejected.** Renaming only what people read: the misleading name would stay in every script, config and job record. Accepting both names on submit: new records would carry the old one.

Verified by `tests/test_flex_former_names.py`, `tests/test_opt_multi_threshold.py` and `tests/test_flex_multistep_reports.py`.

## 2026-12-23 — A volumetric non-ROI is evaluated in its own tissues

**Decision.** `tit/opt/flex/utils.py::_add_specific_non_roi` sets a volume non-ROI's tissues from its own spec, whatever the ROI is. It used the ROI's when the ROI was a volume too.

**Why.** The form offers a tissue for the non-ROI and the manifest records it, so the run contradicted its own record. A network ROI is white matter only, which turned a grey-matter non-ROI into a white-matter one. SimNIBS evaluates each region on its own elements and needs no common tissue.

**Alternatives rejected.** Hiding the non-ROI's tissue when the ROI is volumetric: a contrast between a white-matter target and grey matter is a fair question, and a cortical ROI already allowed it.

Verified by `tests/test_flex_non_roi_mixed_types.py`.

## 2026-12-23 — A subject id never carries `sub-`; it is refused, not stripped

**Decision.** `tit.paths.is_valid_subject_id` is false for an id that starts with `sub-`, and `validate_subject_id` says to leave the prefix out. The submission and proposal routes answer with that sentence. A `sub-sub-<id>` folder is not listed as a subject.

**Why.** `sub-101` was a valid id everywhere, so it became `sub-sub-101` in every path and message.

**Alternatives rejected.** Stripping it: job records, locks and outputs are keyed by the id as given, so each reader would have to strip it too, and one that forgot would treat `101` and `sub-101` as two subjects.

Verified by `tests/test_submit_refusals.py`.

## 2026-12-23 — FastSurfer segments a T1w finer than 0.7 mm at 0.7 mm

**Decision.** `tit.pre.fastsurfer.conform_voxel_size` passes `--vox_size 0.7` when the T1w's smallest voxel side is under 0.7 mm, in the container and through the Apple GPU mailbox (additive `vox_size` field). Otherwise the command is unchanged. The segmentation, not the exit code, decides success: `segmentation_complete` reads it to the end, and preflight uses the same check. A `pre` job with FastSurfer claims 16 GB instead of 8 when the T1w is present at submission and has a side below 0.8 mm.

**Why.** The default, `min`, turned a 0.8 × 0.5 × 0.5 mm scan into a 512³ volume and the process was killed. FastSurfer documents 0.7 to 1 mm as supported, with 8 GB of system memory at 0.8 mm and 16 GB at 0.7 mm (upstream README; not measured here). `run_fastsurfer.sh` 2.5.4 exits 0 when the process it starts is killed.

**Alternatives rejected.** Always 1 mm: it would change the result of every 0.7 to 0.9 mm scan. Claiming 16 GB for every FastSurfer job: 1 mm peaks at 4.84 GiB, so it would only serialise jobs. Reading the voxel size again at admission, to cover a T1w that the same plan still has to convert from DICOM: such a job keeps the 8 GB claim.

Verified by `tests/test_pre_fastsurfer.py`, `tests/test_native_fastsurfer.py` and `desktop/src/main/fastsurferWorker.test.ts`.

## 2026-12-23 — A threshold-focality winner no better than no field is reported, not rejected

**Decision.** When a `focality` run's `best_value` is at least `100 × (1 − √2) − 0.5` (about -41.92), `tit.opt.flex` logs a warning and writes the same sentence to `flex_meta.json` (`result.warning`, additive, null otherwise), `summary.txt` and the report; the app shows it in Results and on the Simulator row. Multi-threshold points carry `no_better_than_no_field`. The objective, default thresholds, winner and success state do not change.

**Why.** A field that reaches neither threshold has ROC distance 1 and scores -41.42, better than a strong montage that covers 86 % of the ROI and all of the non-ROI. In sub-101 (left insula) the 0.1/0.2 V/m, adaptive 20/80 % and multi-threshold 20/80 % searches won with -41.42, -41.42 and -41.25, and no recorded candidate of the three beat no field; the 40/80 % pair reached -88.07. The 0.5 margin equals half a percent of the ROI above its threshold with nothing outside: wider than rounding (SimNIBS's no-field score is one float step below the constant), far from a real winner.

**Alternatives rejected.** An exact comparison: it misses the rounded score and passes a winner that reaches a sliver of the ROI. Failing the job: the montage and history are valid output. New default thresholds: they change every existing workflow, and no pair suits every target.

Verified by `tests/test_flex_no_field_warning.py` and `tests/numerical/test_flex_no_field_roc.py`.

## 2026-12-23 — Adaptive focality thresholds default to 30/70 %, not 20/80 %

**Decision.** `FlexConfig.AdaptiveFocalityConfig` and the app default to a non-ROI threshold of 30 % and an ROI threshold of 70 % of the achievable ROI mean; the multi-threshold grid defaults to ROI 70 %, non-ROI 20, 30 and 40 %. This replaces "default thresholds do not change" in the entry above; its warning stays.

**Why.** 30,000 random 1 mA montages on sub-101's 75-electrode leadfield, scored with the same ROC distance for each of five left cortical targets (insula, rostral middle frontal, precentral, superior parietal, parahippocampal). Share that beats "no field" (-41.42), and the best score:

| Non-ROI / ROI | Share, range over targets | Best score, range over targets |
|---|---|---|
| 20 / 80 % | 0.0 to 0.8 % | -41.4 to -71.9 |
| 30 / 70 % | 2.2 to 6.8 % | -68.0 to -102.0 |
| 40 / 60 % | 16.0 to 28.8 % | -95.4 to -121.8 |
| 50 / 50 % | 36.2 to 61.1 % | -126.2 to -133.4 |

At 20/80 the parahippocampal optimum was "no field"; at 30/70 every target has a real optimum, with a mean ROI field 66 to 87 % of the achievable one. Scores of different pairs are not comparable with each other: a wider pair is easier to satisfy. One head; no deep target was measured.

**Alternatives rejected.** 40/60 and 50/50 are easier to search but ask for little contrast between target and rest.

## 2026-12-23 — The app asks once about usage data, and the server reports how each job ended

**Decision.** The renderer asks for telemetry consent once per user, while `telemetry.consented` is false; closing the dialog is not an answer. `PUT /api/settings` records an answer only when `enabled` changes or `consented` is true. `tit.jobs.manager` sends one `job` event per ended job, `tit.server` one `gui_launch` per start, and every public operation is wrapped in `track_operation`. The opt-in event is `telemetry_opt_in`.

**Why.** Telemetry is off by default and v3 never asked, so only users who found the switch were counted; saving any other setting recorded "no" for them. A runner that is cancelled or killed for lack of memory cannot report its own end: in the v2.3 data, 22 % of users' flex-search runs have a start and no end. `first_open` is a name GA4 reserves; its validator answers `NAME_RESERVED` and none ever arrived.

**Alternatives rejected.** On by default with an opt-out: consent stays explicit. A handler for SIGTERM in each runner: SIGKILL cannot be handled. Only `job` events: scripts and notebooks run outside a job, and the exception type is known only in the runner.

Verified by `tests/test_telemetry.py`, `tests/test_jobs_manager.py` and `desktop/tests/unit/telemetry-prompt.test.tsx`.

## 2026-12-24 — The update popup says what is new, and is neither lost nor repeated at every launch

**Decision.** The popup stays a dialog in the middle of the window and gains a summary: the first five `- **Title.** One sentence.` bullets of the first section of the release notes that has any. **Download** opens the installer for this computer; a Linux install outside an AppImage, whose package type is unknown, gets the release page. Main asks GitHub again 12 h after a good answer and 1, 5, then 30 min after failures. `prompt` stays true until the popup is answered; an answer (any button that closes it, or closing it) silences that version for 7 days, kept in the user settings through one new bridge entry, `snoozeAppUpdate()`. The popup opens on a page load's first answer or when the window regains focus, and never over another dialog; until then the nav rail's dot marks the update. This replaces "one request per process" and "`prompt` once per process" in the 2026-10-09 entry.

**Why.** `prompt` was spent on the first answer, so opening a project before GitHub answered handed it to a page being unloaded and the popup never showed. A failed first check was final until a restart, an app left open for days never heard of a release, and **Later** lasted only until quit. The old text did not say what changed, and its button led to a page with seven installers.

**Alternatives rejected.** A non-blocking corner card (prototyped; the maintainer prefers the middle of the window). A popup the moment a recheck finds a release: it would land mid-typing. Timers and a wake-from-sleep hook in main: comparing the clock on each poll covers sleep. Rendering the notes' Markdown: remote content in the app window; plain text is enough. A summary written for the popup alone: the same bullets already open the release page, so that section is the one source for the popup, the website's Releases page and GitHub, `build_plan.py` checks its format, and the changelog stays the only full record. "Skip this version": a week's silence and the dot do the same without another choice.

Verified by `desktop/src/main/updates.test.ts`, `desktop/tests/unit/app-update.test.tsx` and `desktop/tests/e2e/app-update.spec.ts`.

## 2026-12-24 — Electrode names fade when crowded; they never move off their electrode

**Decision.** A name keeps one fixed place under its electrode (over it for the upper of two close montage electrodes) and only its opacity answers to crowding and to its electrode turning away. Names claim their space in an order fixed by the electrodes' positions, montage and selected ones first, then each the farthest from those before. Reverses the 2026-12-17 nudge of up to one row.

**Why.** The nudge was solved afresh each frame, so names hopped between rows while the head turned, and a crowd it could not clear stayed in a pile when zoomed out. Opacity as a continuous function of screen position cannot jump: over a real drag of a 256-electrode cap at 60 fps, no name moved more than 0.14 px against its electrode in a frame.

**Alternatives rejected.** Smoothing the nudge over time: names would lag and still pile up. Hiding names outright on overlap: they blink.

**Cost.** A zoomed-out cap names a subset; hover or zoom in for the rest.

Verified by `desktop/tests/unit/scene-label-layout.test.ts` and `desktop/tests/e2e/scene.spec.ts`.

## 2026-12-24 — A network is one colour on a grey brain, and its rare settings are under Advanced

**Superseded 2026-12-27** for the colours and for picking regions in the pane (see that entry); the rest stands.

**Decision.** In the 3D pane the chosen network is one colour, connections on offer are dark grey behind it, and the cortex is plain except chosen regions. By connection offers the 12 largest unchosen connections, not 64; at most about 700 streamlines are drawn. The form shows the list, one count line and one button (**Use this network**); hemisphere, streamline floor, voxel threshold, name and whole-tractography totals are under **Advanced**. The app says "connection", not "edge". Replaces the per-edge swatches of the network-target entry.

**Why.** Every edge had its own colour over an atlas with its own 34, with no legend for a preset: colour carried nothing and hid the shape. Sixty-four connections were drawn before one was chosen, and the mask step asked for a name and a threshold nobody had a reason to change.

**Alternatives rejected.** Colour by direction in the pane: it means something only to a reader who knows the convention, and the render offers it. Flat lines of one colour (tried): a bundle became a solid patch, hence the shading, rim and thinning. Writing the mask as soon as a network is picked: browsing the list would leave a file per look.

**Cost.** Two connections of one network cannot be told apart by colour; pointing at a line names it.

Verified by `desktop/tests/unit/network-target.test.ts`, `desktop/tests/e2e/scene-lines.spec.ts` and `desktop/tests/e2e/network-target.spec.ts`.

## 2026-12-24 — The Analyzer measures a network; the exporter only draws it

There is no tractography page. Pre-processing builds the network, an optimizer targets it, the
Analyzer measures it in a simulation, and the 3D visual exporter renders it. "Assess connections"
leaves the exporter (amends the 2026-11-05 Networks tab entry): a button that computes numbers sat on
a page of pictures, and its numbers were shown nowhere.

- The Analyzer's **Network** target submits the `tract` job's `assess` stage with one selection, not an
  `analyzer` job: the stage already reads the fields along every streamline, and a second
  implementation could disagree with it. It needs no mask, which only the optimizers do.
- `GET /api/catalog/analyses` lists each measured network as `tract__<name>` with `network`, so Results
  shows it where analyses are. Its connections come from `/api/tract/connections`, narrowed to its pairs
  (since 2026-12-27 from the network's own table, see *A tract assess measures what it was asked for*).
- The page plans a network by `will_overwrite`, not `exists`: a simulation's networks share `tract/`, and
  a second network asked whether to replace the first. An assess job's `exists` has said the same as
  `will_overwrite` since 2026-12-27, for the Jobs list and the assistant, which read it uncorrected.
- Group analysis: see *A network is compared across subjects by its definition*, the same day.
- A render still measures a network it needs, so drawing one takes no detour.
- Each measured network also leaves `<name>.tetravox.json` (its `.trx` over the T1 in a see-through
  cortex, `ti_along` shown and `ti_max` one click away) and `<name>_histogram.png` (2026-12-27,
  `tit/tract/visuals.py`), as a region analysis does. Numbers alone did not say where along the network
  the field is high. The scene points at the measured `.trx`, so it cannot disagree with the table. The
  exporter stays the place for made-to-order pictures.
- That scene is drawn to be read (2026-12-27): `plasma` instead of `inferno`, whose low end is black; a
  10 mm slab instead of 2 mm, which left fragments; the 3D camera along the network's thinnest direction
  instead of a fixed side view, which stacked the hemispheres; slices framed on the cortex. Its photograph
  is on black without the crosshair. Other scenes' pages are unchanged. Rejected: tinting the joined
  regions, because TetraVox fills an annotation only in the atlas's own colors, which read as field values
  through the fibers. TetraVox shows no unit on a tractogram's color bar and draws the bar in every panel.
- The chooser opens on the preset list everywhere, and the first choice records which list it came from;
  without that a preset was named and drawn as a hand-picked set, with 64 edges of its seeds in the pane.

## 2026-12-24 — A network is compared across subjects by its definition

A group network analysis carries a preset, from/to regions or region pairs, and each subject resolves it
on its own network, as a cortical region is resolved on each subject's atlas.

- "Strongest here" belongs to one simulation, so it is carried as its pairs.
- The subject is the unit: its value is the median over its streamlines, and the group mean counts each
  subject once, because streamline counts depend on the tractography.
- A connection a subject lacks is empty, never zero.
- The Analyzer combines rows only when every row is complete and at least two subjects are named
  (2026-12-27). A row left out in silence is a subject missing from the group's answer.
- It is an `analyzer` group job, not a new kind: group submission, folder naming and locks exist there.

## 2026-12-24 — Flex-search scores `ti_along` at the network's own streamlines

Points lie 0.5 mm apart on every selected streamline and are passed to SimNIBS as an explicit point cloud
with one tangent each (`target_points`, scored as `dir_TI`, equal to `tit.calc.envelope` to 3e-16).

- Rejected: a mean direction per voxel, which merges crossing fibers.
- The mean is weighted by length (`pooled_mean_ti_along`); the Analyzer reports the median over
  streamlines, so the two can rank montages differently.
- At most 100,000 points. On sub-001 (189,507 points) that keeps the mean within 0.11 % and the 99.9th
  percentile within 0.9 %; 50,000 gave 2.7 % on the latter.
- Points outside brain tissue are dropped and counted, never scored as zero.
- Focality is refused: the background has no fibers.
- Checked on sub-001: the search reported 0.1528 V/m, the direct simulation gives 0.1520.

## 2026-12-27 — A network is coloured by direction in a see-through brain, and the pane picks no region

**Superseded 2026-12-28** for the key under the pane: see "The network pane explains nothing under it, and the scene's controls share the tabs' line". The rest stands.

**Decision.** In the 3D pane of a network target the chosen streamlines are coloured by local direction (red left-right, green front-back, blue up-down), with a key under the pane. The cortex is see-through and colourless, and only the regions the chosen connections join are tinted, faintly, in their atlas colours. Connections on offer stay grey and behind. A click on the brain does nothing; regions are chosen in the form, and a click on a line still toggles a connection. Supersedes the 2026-12-24 entry "A network is one colour on a grey brain" for colour and region picking.

**Why.** The maintainer asked for it. One yellow said only "chosen", which grey against colour already says; direction shows the shape of a bundle and is the convention of the renders. An opaque cortex could not show what lies inside it or behind it. The objection of 2026-12-24, that direction means nothing to a reader who does not know the convention, is answered by the key.

**Alternatives rejected.** Tinting the form's seeds: a network joins two ends, and a seed with no chosen connection joins nothing. Tinting subcortical ends: a subject's scene has no subcortical surface, and the packaged guide's is another head's; it needs server work. Keeping region clicks: through a see-through cortex a click does not say which side it meant. Painting the key into the canvas: it could not be read by a test or a screen reader.

**Cost.** Two connections of one network still cannot be told apart by colour. Pure blue is dark: an up-down fibre is told from the brain by hue and its dark rim, not by brightness. A tinted region on the far side shows through the near one.

Measured on sub-001's posterior thalamocortical preset (434 streamlines, 18 tinted regions, L and T views): median max-min of RGB is 34 and 36 on tinted cortex and 3 and 2 on the rest; line pixels have a median relative luminance of 0.40 and 0.31 against 0.047 and 0.045 for the brain. The canvas is the same pixels in the light and dark themes.

Verified by `desktop/tests/e2e/scene-lines.spec.ts` (a line along each axis is that axis's colour), `desktop/tests/e2e/network-target.spec.ts` (the unconnected cortex carries no atlas colour, a click on a region edits nothing) and `desktop/tests/unit/scene-cortex.test.tsx` (which regions are tinted).

## 2026-12-27 — A tract assess measures what it was asked for

**Decision.** An `assess` reads the fields along the union of its selections' streamlines. It reads the whole tractogram only with no selection or one of kind `all`. Only a whole-tractogram run writes `edges.json`, the connectomes, `profiles.npz` and `streamline_metrics.npz`; a network's run neither writes, changes nor deletes them. "Strongest here", the one place that needs every connection, asks for that run with a button in its empty list. Those files count only while the tractogram, the network and the carrier meshes are the ones they were measured from, the rule a group comparison already applies to a network's own files (`whole_tractogram_problem`, beside `is_current`): an older one is answered, and rendered, as absent, with the reason, and the button's run replaces it. The same rule holds for every `<name>.trx`: an outdated one is listed as not current, the exporter refuses it, and the page measures it again under its own name, so no second copy is left beside it.

This amends *The Analyzer measures a network; the exporter only draws it* (2026-12-24). Its reason for submitting the `assess` stage, that the stage already reads the fields along every streamline, no longer holds; the other does, that a second implementation could disagree with it.

**Why.** Every run measured everything, whatever was chosen. On sub-001 the chosen network was 1,363 streamlines and 189,507 points, 1.2 % of the 117,779 streamlines and 16.2 million points that were measured. Like for like, on one quiet host (load about 6), the whole tractogram took 174 s and the network 27 to 28 s; finding the tetrahedron that holds each point was 140 s and 19 to 20 s of that. An independent repeat gave 185 and 206 s at loads of 8 to 19 against 27.8 to 33.2 s at 6 to 13, and 12 to 13 s for a network of 115 streamlines. A busy host stretches the whole run: 420 s at a load of 9 to 14 (326 s of point search), and 19 min for the app's own job at 42 to 115. The same job took 239 s on 2026-12-24, at a load nobody noted. The whole run leaves 49 MB in `tract/`, 35 MB of which nothing reads; the network's leaves 6 MB. The network's run peaks at 2.8 GiB of memory (1.7 GiB for the 115 streamlines), the whole tractogram's at 6.9 GiB.

- A streamline's values do not depend on what else is measured: the network's `.trx` arrays and `.csv` are byte for byte those of the whole-tractogram run, whose own files did not change either.
- `summary.json` states each network's own points and settings in its record; the whole tractogram's stay at the top level, from the last run that measured it.
- Results reads a network's connections from the network's own table, so a later whole run cannot change what it shows.
- A `.trx` is explained by its own record: `edges` maps its edge ids to regions, for kind `all` too. The exporter read them from `edges.json`, so after a network was rebuilt it named and lit another edge's regions. Files are joined by region pair, because ids are one run's numbering.
- Cancelling a job is ordinary, so nothing it leaves may vouch for what it did not finish: the JSON and CSV files are renamed into place, `edges.json` is removed first and written last, and a record is believed only for the `.trx` it was made of. A `.trx` with no such record stays refused after other networks are measured.
- Nothing is replaced without a question. A `.trx` that cannot be confirmed, whatever the reason, is listed, not current, not in Results, and asked about like an outdated one: replacing costs somebody's measurement, asking costs a click.
- An earlier version's record has no fingerprint of its `.trx`, and its date vouched for the wrong file: with v3.2.0, a run cancelled after its `.trx` and then a run of another network leave every date in order. The file itself settles it, because it holds per streamline what the record gives the median of. On four real files, two of them v3.2.0's in shape, the counts are equal and the medians agree within 4e-8 of their value; the check allows 1e-5, for single precision.
- An earlier version's inputs have only dates, and a copy may change those. So the first run that records fingerprints writes down what the dates say while they can still be asked. A folder of an earlier version that is copied without dates before any new run can still be misread, both ways.
- Out of date means that an input is no longer the file that was measured, told by a fingerprint of its content (size and 16 sampled blocks), not by its date. Dates failed on an ordinary copy: `Simulations/` is copied before `tractography/`, so every network read as out of date, and one whose name sorts after `summary.json` (`thalamus…`) as interrupted, refused and missing from Results. A full hash would read about 0.9 GB per simulation at every listing. The carrier meshes have to be the recorded set, not only the recorded files: SimNIBS writes the same bytes for the same pair, so a simulation of four carriers run again with its first pair looked like one with two files deleted. A deleted tractogram, network file or whole set of meshes has not changed: the values were read from it while it was there, and measuring again, the only advice a refusal could give, would need it. The exporter's log names what is missing.
- `all`, in any case, names the whole tractogram and nothing else, in the form and in the config. A network of that name would have replaced the file every other network can be cut from.
- A "Strongest here" target belongs to its row's simulation. Give the row another one and it is ranked again there, or cleared with the reason when that simulation cannot be ranked; kept, it would show one simulation's top connections under another's name.
- The form offers the button only where the job would help: when the route's 404 says the connections "cannot be ordered", not for an unknown simulation or an unmeasured network.
- An automatic network name carries a fewest-streamlines value other than 5 (`_min_<N>`) when connections are chosen by region or by connection, because that value changes which connections the network holds.
- A selection with no streamline in this subject is refused by name before the meshes are read, whatever it is asked with.

**Alternative rejected.** A per-subject lookup cache on disk that keeps every run whole-tractogram. It removes only the point search, so about 34 s a run on that quiet host (174 - 140), close to the network's 27 s. But every run would still write 49 MB per simulation, the first one of each subject would still take minutes, and the cache is a file of about 65 MB per subject with an invalidation of its own.

**Alternative rejected.** A free name: a file known to be a cancelled run's would have been left out of the lists and replaced without asking. A missing or different record shows that only while `summary.json` is the latest, and nothing says that it is. After an older `summary.json` came back (a sync, a restored backup), two complete networks were missing from the lists, and the Plan said nothing of replacing them. It also needed a mark on every older `.trx`, so that one without a record could be told from a cancelled run's.

**Alternative rejected.** Letting an outdated network be drawn with a warning. The picture would show another simulation's field, and a picture is passed on without its log.

**Cost.** "Strongest here" waits for a job of minutes the first time in a simulation, and again after the simulation or the tractography changes. A render with `connectome` on has no connectome figure until then, and the log says why.

Verified by `tests/test_tract_assess.py`, `tests/numerical/test_tract_fields.py`, `tests/test_tract_routes.py`, `tests/test_tract_viz.py`, `desktop/tests/unit/network-measure-all.test.tsx` and `desktop/tests/e2e/visual-exporter.spec.ts`.

## 2026-12-28 — The network pane explains nothing under it, and the scene's controls share the tabs' line

**Decision.** The colour key under the network pane and the sentence "Your network. Point at a line to see which regions it joins." are removed. The colours stay, and pointing at a line still names its connection. What a network pane still has to say (how to pick by connection, or that the lines are loading, thinned out or not drawable) lies over the scene at the bottom right, and an empty note is not drawn. This supersedes the key in "A network is coloured by direction in a see-through brain, and the pane picks no region" (2026-12-27).

On every page with Terminal/Scene tabs, the scene's own controls sit on the tabs' line, between the tabs and the Expand and Collapse icons:

- Controls that do not fit wrap under the tabs as a group, and wrap again rather than cut one off. The icons are outside what wraps, so they stay at the right of the first line.
- The Simulator's **Showing** chip and channel chips ask for a fixed 560 px, not their content's width, and get the pane's whole width on a line of their own: the chips grow as electrodes are picked, and the scene must not move under the pointer.
- The Terminal tab shows no scene control and keeps no blank line for them.
- The name of what the pointer is on lies over the scene at the top left. On the controls' line it would have no room, or would push them onto a second one.

**Why.** The maintainer, using the app: the key and the sentence are not needed, and the controls should be on the same line as the tabs if possible. `docs/wiki/tractography-targets.md` explains the colours, which answers the objection of 2026-12-24 that the key was there to answer.

**Alternatives rejected.** Keeping a row under the pane for the note: blank most of the time, or a scene that changes height as a note comes and goes. Keeping the wrapped line's height on the Terminal tab: a blank band above the log.

**Cost.** A reader who does not know the colour convention has to open the wiki. The atlas picker is narrower on the shared line, so a long atlas name is shortened there sooner; its full name is in the list. Where the controls wrap, the content under them starts higher on Terminal than on Scene.

Measured in headless Chromium on the mock server's data, in windows of 1600x1000 and 1180x800 and with the run pane at its narrowest there (inner widths of 678, 434, 518 and 388 px). The atlas controls of a flex row share the tabs' line at 678 and 518 px and take one line of their own at 434 and 388 px; a network's do so at all four, but for **Open mask in TetraVox** at 388 px. The centres on a shared line agree within 1 px, the icons stay at the right edge of the first line, nothing overlaps, and the line is 28 px high on both tabs. A network's canvas ends at the pane's bottom edge (0 px, against 18 px where a pane keeps its hint under the scene).

Verified by `desktop/tests/unit/run-pane-tools.test.tsx`, `desktop/tests/unit/scene-hint-dialog.test.tsx` and `desktop/tests/e2e/network-scene-layout.spec.ts`.

## 2026-12-28 — The Montage explorer listens to a USB device, and never drives one

A phantom with the same cap should one day show its montage's field on the website.

**Decision.** At `/learn/montage/?usb` the page takes a montage and its currents from a WebUSB device, as one JSON object a line, and treats it as a montage set by hand. The page sends the device nothing. It takes up to 20 mA a pair, for a phantom; the sliders reach that only once a device is connected, so the page offers a visitor no more than 2 mA. The interface and message are in `docs/README.md`, "A montage from a USB device".

**Why.** The page already held its state as two pairs and two currents, so a device needs only another way to set them. Listening only keeps a public page from being able to switch a stimulator. The button is behind `?usb` because no such device exists yet for visitors.

**Cost.** WebUSB is in Chromium browsers only. Firmware that waits for a host's "connected" request, as TinyUSB's WebUSB serial example does, must send without it. The message is not versioned.

**Alternatives rejected.** A button for every visitor: it would lead nowhere. A local server between device and page: something to install, for one line of text.

**Revisit if** a phantom exists, or needs more than two pairs.

Verified by `docs/tests/check_montage.py`, with a simulated device.
