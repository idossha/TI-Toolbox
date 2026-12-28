# Schema changes

## Native Tetravox viewing

Removed embedded bundle installation/update routes, `/ws/tetravox`, and the server `tetravox_embed` capability. Native viewer availability is determined on the host. `POST /api/view/export` writes an explicit ViewSpec with host-addressed file references and returns `scene_path`; existing scene construction and saved-scene storage remain available.

Dated log of changes to the config dataclasses registered in
`tit.config_io.CONFIG_CLASS_REGISTRY`, and the resulting regeneration of
`contracts/generated/config.schema.json` / `contracts/generated/openapi.json` /
`desktop/src/renderer/api/schema.d.ts`. Append one entry per change; do not
edit past entries — earlier entries name files by the paths they had at the
time (`schema.json`, `openapi.v1.yaml`, `openapi.v0.yaml`), which the
2026-09-07 restructure below renamed.

What each contract file is, which command generates it and the freeze rule:
[`contracts/README.md`](README.md).

## Before v3 — the 2026-08-27 contract build-out (folded summary)

Seven entries dated 2026-08-27 recorded the week the v1 contract was first built out, while the
server routes, the config dataclasses and the contract YAML were being written by parallel lanes.
Everything they describe is already true of `contracts/openapi.v1.yaml` and
`contracts/schema.json` as shipped, so they are summarised here rather than restated at length;
the full text is in git history (`git log -p -- contracts/SCHEMA-CHANGES.md`).

- **fix:backend-catalog** — `tit.catalog.atlas_regions` returns the real FreeSurfer `.annot`
  label index as an integer `id` with the region's own `hemi` (the integer `FlexConfig.AtlasROI.label`
  needs), subcortical regions always carry `hemi: null`; `FlexRun`/`ExRun.artifacts` are populated
  by a bounded-depth walk of the run directory; `ViewLayer.percentile` resolves to concrete
  `cal_min`/`cal_max`; new path `GET /api/catalog/electrode-overlays`.
- **B4 — `QSIPrepSettings` / `QSIReconSettings`** — the diffusion settings dataclasses enter the
  registry and therefore `schema.json`.
- **fix:contract** — reconciles the contract with what the first server stages actually built:
  `Region`, `ViewLayer`, run artifacts and the job shapes.
- **fix:backend-runners** — `NiftiAverageConfig` / `NilearnConfig` land; the events schema is
  aligned with what the runners emit.
- **fix:contract (round 2)** — the `ra_13` finding-3 gate fixes (path-parameter aliases, `/ws/*`
  exemption, implied 401/403/404, untyped-response warnings — all now documented in
  `dev/contracts_check.py`), plus electrode overlays and `log_path`.
- **B2 (catalog-security)** — `Capabilities.jupyter`, `POST /api/project/init`,
  `POST /api/system/terminate`, `GET /api/view/args`; the `ra_14` path- and name-hardening pass.
- **B4 (runners + config, round 2)** — flex driver dispatch, `tissue_conductivities` reaching the
  solver through the config instead of `TISSUE_COND_<n>` env vars, and strict `deserialize_config`.

Every entry from 2026-09-02 on is kept verbatim below.

## 2026-09-02 — F2 (server, v3 in-app viewer) — `/api/files/raw/{path}`, `ViewSpec.scene`, `TitScene`

No dataclass changes, so `contracts/schema.json` is untouched by this entry.
Everything here comes from `docs/dev/DECISIONS.md § 2026-09-02 (Workflow-first navigation and Tetravox)` §4.1/§4.2 (the
in-app viewer replaces the Freeview/Gmsh round trip for *viewing*; both
launchers stay).

1. **New path `GET|HEAD /api/files/raw/{path}`** (`tit/server/routes/files.py`).
   Streams one project file to the viewer as opaque bytes -- the file types
   `/api/files/artifact` refuses (`.nii.gz`, `.msh`, `.msh.opt`, `.gii`,
   `*_LUT.txt`, `.lut`, `.annot`, `.mgz`), with the opposite response policy:
   `application/octet-stream` + `nosniff` + `attachment`, never a
   `Content-Encoding`, and a 403 for the extensions a browser could execute as
   a document (`.html .htm .xhtml .svg .xml .xsl .mhtml`). Range/206, `If-Range`
   and `ETag`/304 are implemented in the route (Starlette's `FileResponse` does
   Range but not 304, and FastAPI does not add HEAD to a GET route). The URL
   path *is* the absolute container path minus its leading slash, so the last
   segment stays the real file name -- the viewer's loader takes the name, the
   gzip decision and its volume-vs-mesh routing from it, all of which a
   `?path=` URL would mangle. `head` is declared for documentation only
   (`dev/contracts_check.py`'s `METHODS` and the desktop contract self-test
   both enumerate get/post/put/patch/delete).
2. **Jail narrowed for this route only.** `tit.viewspec.raw_jail_roots()` =
   project dir + `resources/atlas`, versus `jail_roots()`'s project dir +
   the whole `resources/` tree. Handing a launcher any bundled reference file
   is fine; handing the *browser* `resources/patches/*.py` from the app's own
   origin is not. Verified in-container: `resources/atlas/MNI152_T1_1mm.nii.gz`
   → 200, `resources/patches/patch_nan_to_num.py` → 403.
3. **`ViewSpec.scene`** (optional) plus six new `components.schemas`:
   `TitScene`, `SceneDataset`, `SceneSidecar`, `SceneLayer`, `SceneWindow`
   (and `SceneSidecars`/`SceneThreshold`/`ViewPercentile` in the dump only).
   Built by the pure `tit.viewspec.to_tetravox_scene(spec)` from the resolved
   layers, attached in `finish_spec` so `GET /api/view/{kind}` and
   `POST /api/view/args` cannot diverge. `POST /api/view/args`'s response
   gains `scene` (that route is not in the contract).
4. **`ViewSpec`/`ViewLayer` are now Pydantic models** (`tit/server/schemas.py`)
   with `response_model=ViewSpec` on `GET /api/view/{kind}`, so both -- and the
   scene schemas -- appear in the dump by name instead of as an anonymous
   `dict[str, Any]`. `build_view` now normalises `space` to `subject`/`mni`
   (the two values the contract has always declared).
5. **CSP**: `script-src 'self' 'wasm-unsafe-eval'` added to
   `tit/server/app.py::CSP_HEADER`; without it Chromium blocks
   `WebAssembly.instantiate` (scripts were falling back to `default-src
   'self'`) and the viewer cannot start, in a browser tab as well as in
   Electron. `mimetypes.add_type("application/wasm", ".wasm")` in
   `tit/server/static.py` so the bundled module streams with the type
   `instantiateStreaming` requires.
6. **`tit/tools/electrode_overlay.py`** writes alpha `255` in the channel LUT
   instead of `0`: a FreeSurfer LUT's fourth colour column is read as opacity
   by every consumer except Freeview (which reads it as transparency and
   treats 255 as opaque), so every electrode marker was invisible in the
   in-app viewer.

Regenerated: `python3 dev/build_contract.py` → `contracts/openapi.v1.json`;
`cd desktop && npm run gen:api` → `desktop/src/renderer/api/schema.d.ts`
(now names `components["schemas"]["TitScene"]`).

### Verified

- `python3 -m pytest -q` (host, full suite): **3024 passed, 17 skipped, 0
  failed** — including the new `tests/test_files_raw.py` (20 cases) and
  `tests/test_viewspec_scene.py` (26 cases).
- `docker restart tit-v3-spike` → `docker exec … --dump-openapi /tmp/o.json`
  → `python3 dev/contracts_check.py contracts/openapi.v1.json <dump>` →
  **133 warnings, 49 problems**, down from the 51 this branch already had;
  none of the 49 mentions the raw route, `ViewSpec`, `ViewLayer` or any
  `Scene*` schema (the remaining ones are the pre-existing backlog other
  lanes own).
- Real data through the running container (`sub-ernie`, Dataset 000):
  `HEAD T1.nii.gz` → 200, 13,109,495 bytes, `etag
  "c6e5d6930ead4ce6bb282f95129c2b07"`, no `content-encoding`;
  `Range: bytes=0-1023` → 206 `bytes 0-1023/13109495` with the gzip magic
  `1f 8b 08 00` intact; full GET → 200 in 0.068 s; `If-None-Match` → 304;
  `grey_Thalamus_TI.msh` HEAD → 200, 63,926,663 bytes; `/etc/passwd` → 403;
  `…/../../etc/passwd` → 403; a symlink to `/etc/passwd` planted inside the
  project (and removed again) → 403; an existing project `report.html` → 403
  on the raw route and still 200 on `/api/files/artifact`.
- `GET /api/view/simulation?subject=ernie&simulation=Thalamus&space=subject`
  → 5 datasets with real byte counts (13.1 MB T1, 17.2 MB and 2.6 MB hidden
  overlays marked `lazy`), electrode LUT as a sidecar, `layout "2x2"`;
  `GET /api/view/custom?path=<Thalamus_TI.msh>` → a mesh dataset with its
  `.msh.opt` sidecar, `field "TI_max"`, `clip "cursor"`, `layout "3d+1"`.
- `cd desktop && npx vitest run tests/mock-server` → **17 passed** (the
  contract self-test's exact path coverage now includes the raw route).

## 2026-09-03 — W3a (server, Docker streamline) — real Tetravox ViewSpec v2 replaces `TitScene`; `/tetravox/` embed route; `Capabilities` drops X11/Freeview/Gmsh/FreeSurfer, adds `tetravox_embed`/`fastsurfer`

`docs/dev/DECISIONS.md § 2026-09-03 (One Docker image and a real development loop)` D1/D3: Freeview/Gmsh/X11/FreeSurfer removed from the
runtime entirely; viewing is the Tetravox embed served client-side from this same server.

1. **`ViewSpec.scene` is now a real Tetravox `ViewSpec` v2 document** (the frozen
   `@tetravox/engine` `scene/types.ts` shape, `SCENE_VERSION = 2`), built by
   `tit.viewspec.to_tetravox_viewspec(spec)` -- replacing the F2-era `TitScene`
   approximation. `TitScene`/`SceneDataset`/`SceneSidecar`/`SceneLayer`/`SceneWindow` are
   **deleted** from both `tit/server/schemas.py` and this contract; `ViewSpec.scene` is now
   `dict[str, Any] | None` server-side (`type: [object, "null"]` in the contract) because the
   full engine scene model is Tetravox-owned and far larger than a Pydantic model is worth
   mirroring here. The subset this server actually emits is hand-schema'd, host-facing, in
   `contracts/tetravox-viewspec-v2.schema.json` and asserted against every scene
   `tests/test_viewspec_scene.py` builds (`jsonschema.Draft202012Validator`).
   `DatasetRef.path`/`.absPath` are both the *same* origin-relative `/api/files/raw/...` URL
   string (never a container filesystem path) -- see `tit/viewspec.py`'s module-level docstring
   on why an absolute-path URL needs no client-side rewriting from inside the same-origin
   `/tetravox/` iframe, and why both fields carry it rather than picking one. `fingerprint` is
   always `""`. Volume layers get a concrete `Scale` (`{kind:'linear',lo,hi}` or
   `{kind:'heat',min,mid,max,...}`) resolved from one `numpy`/`nibabel` read per file
   (`tit.viewspec._volume_stats`, cached by `(mtime, size)`) -- a real `ViewSpec` has no
   percentile-window escape hatch the client resolves after load, unlike the retired
   `TitScene.SceneWindow`. A new grey-matter TI mesh layer (`_grey_mesh_layer`, hidden by
   default) is now built for `kind=simulation`'s default field, with `field: {source:'elm',
   name:'TI_max', component:'mag'}`, a cursor-following clip plane and 2D contours.
   `slices`/`view3d`/`annotations`/`background`/`lighting`/`transparency` are one fixed,
   documented default rig (no per-file camera fit -- documented as a known v1 limitation in the
   module docstring).
2. **`GET|POST /api/viewers/{freeview,gmsh}` and `_require_x11` are deleted**
   (`tit/server/routes/viewers.py`, ~110 lines removed) along with their contract paths; no route
   submits a `"viewer"` job any more (`tit/jobs/kinds.py`'s `"viewer"` kind and
   `VIEWER_PROGRAMS` are now dead code -- **not removed here**, out of this lane's owned paths;
   flagged for whichever lane owns `tit/jobs/kinds.py`). `GET /api/view/{kind}` and
   `POST /api/view/args` (still not declared in the contract, per this file's existing practice)
   are unaffected and need no X11/capability check any more -- the ViewSpec/scene is built
   unconditionally. `ViewSpec.freeview_args` is kept for one release, marked deprecated in both
   the Pydantic field description and this contract.
3. **`Capabilities` drops `freesurfer`/`x11_display`/`gmsh`/`freeview`**, adds
   `tetravox_embed: {available, version, protocol}` (read from
   `<tetravox_embed_dir>/manifest.json`, `available=False` on any failure -- no directory, no
   manifest, malformed JSON) and `fastsurfer: bool` (`FASTSURFER_HOME` or `/opt/fastsurfer` has
   `run_fastsurfer.sh`). Changed identically in `contracts/openapi.v0.yaml` (not just v1) since
   the live runtime genuinely no longer has the fields the walking-skeleton contract used to
   require -- v0's own header commits to tracking "the real server's `--dump-openapi` output",
   not a frozen Phase-0 shape.
4. **New static route `/tetravox/{path}`** (`tit/server/static.py`, not itself in the
   OpenAPI contract, same as `/`): serves `ServerSettings.tetravox_embed_dir` (env
   `TIT_TETRAVOX_EMBED_DIR`, CLI `--tetravox-dir`, default `/opt/tetravox/embed`) with its own
   CSP (`TETRAVOX_CSP`: `script-src 'self' 'wasm-unsafe-eval'; worker-src 'self' blob:; ...`) on
   every response under the prefix, correct MIME per extension (`.wasm` already registered
   `application/wasm`), `index.html` for `/tetravox` and `/tetravox/`, a path jail, and a 404
   (not a SPA fallback) for both a missing embed directory and an unknown asset inside an
   installed one. `"tetravox"` added to `RESERVED_PREFIXES` so the path can never fall through to
   the main UI bundle's SPA route even when both are installed. The app's own `CSP_HEADER` in
   `tit/server/app.py` **drops** `'wasm-unsafe-eval'` now that the embed carries its own -- no
   code in the app's own origin needs it any more.
5. **Contract-check status (`dev/contracts_check.py`)**: `openapi.v0.yaml` — clean (10
   operations, 9 schemas). `openapi.v1.yaml` — 49 pre-existing problems against a live
   `--dump-openapi`, **none of which touch anything this lane owns** (verified by grepping the
   output for `capabilit|viewspec|viewer|scene|tetravox`: only 6 hits, all `JobKind` enum
   members inherited from `PlanJob`/`LockConflict`/`PlanResult` schemas that are themselves
   entirely absent from the dump -- a pre-existing gap this repo has flagged before, e.g. this
   file's 2026-08-27 B2 entry). Same 88-schema, same-count dump whether generated in-process
   (`create_app(settings).openapi()`) or via a real `simnibs_python -m tit.server
   --dump-openapi` subprocess -- ruling out an artifact of how the dump was produced.
- **Real data through `sub-ernie`, Dataset 000** (host pytest against real fixtures, not the
  container -- the container run mirrors it): `GET /api/view/simulation?subject=ernie&
  simulation=L_Insula` produces a schema-valid `scene.datasets[].path` of
  `/api/files/raw/<abs path>` for every layer, a hidden grey-matter TI mesh layer with
  `field.name == "TI_max"` and `clip.planes[0].followCursor == true`.
- `python3 -m pytest -q tests/` (host, py3.14): **3140 passed, 18 skipped**; the only 2 failures
  (`test_process_filter_matches_qt_list`, `test_plan_pre_builds_full_dag_for_two_subjects`) are
  pre-existing drift from concurrent lanes' in-progress edits to files this lane does not own
  (`tit/server/routes/system.py`'s `RELEVANT_KEYWORDS` lagging `tit/gui/system_monitor_tab.py`'s
  freesurfer→fastsurfer rename; `tit/jobs/plans.py`'s new `G2b` FastSurfer DAG stage) --
  reproduced identically inside `tit-v3-spike` (212 passed / 1 failed on the narrower file set).
- `python3 -m black --check` on every touched Python file: clean.
- `cd desktop && npx vitest run tests/mock-server`: **21 passed** (4 new: `/tetravox/*`
  index/CSP/manifest/404-not-SPA-fallback, against the new deterministic fake-embed fixture at
  `desktop/tests/e2e/fixtures/fake-embed/`). `npm run gen:api` regenerated
  `src/renderer/api/schema.d.ts` from the rebuilt `contracts/openapi.v1.json`.
  `npm run typecheck`'s `tsconfig.node.json` half is clean; its `tsconfig.web.json` half now
  fails in 5 files this lane does not own
  (`src/renderer/pages/{analyzer,optimizer-flex,results,viewer}/api.ts`,
  `src/renderer/pages/viewer/index.tsx`) that still reference the removed
  `/api/viewers/{freeview,gmsh}` paths and `capabilities.{freeview,gmsh,x11_display}` --
  expected fallout of this contract change, reported to whichever lane owns
  `desktop/src/renderer/**` for Phase C integration rather than fixed here.
- `python3 -m black` on every touched Python file: clean.

## 2026-09-03 — Lane R (reconciliation) — `PreprocessConfig` field rename lands in the contract; `has_fastsurfer`; `JobKind` drops `viewer`

Closes the Phase-A cross-lane needs lists (W3a/W3b/W4 notes) that touch `contracts/**`: the
dataclass side of each of these changes had already landed in `tit/pre/config.py` (W3b) and
`tit/jobs/spec.py`/`kinds.py` (this lane); this entry is the contract catching up.

1. **`PreprocessConfig`** (`contracts/schema.json`, regenerated inside `tit-v3-spike` via
   `dev/build_schema.py`, 62 `$defs`): `run_recon`/`parallel_recon`/`parallel_cores` are gone,
   replaced by `run_fastsurfer: bool` (default `false`) and `fastsurfer_threads: int | null`;
   `run_subcortical_segmentations` is gone with no replacement (D2 -- the MATLAB-runtime
   thalamic/hippocampal subfield stages are not coming back). `openapi.v1.json` picks this up
   automatically through the existing `x-tit-config: PreprocessConfig` merge in
   `dev/build_contract.py` -- no manual edit to `openapi.v1.yaml`'s placeholder entry was needed.
2. **`Subject.has_fastsurfer: boolean`** (required) added to both `openapi.v0.yaml` and
   `openapi.v1.yaml`, and to the Pydantic `Subject` model in `tit/server/schemas.py`. This closes
   a real (not just contract-drift) bug: `tit.catalog.list_subjects()`/`subject_detail()` had
   already started returning a `has_fastsurfer` key (W3b), but `GET /api/catalog/subjects`
   (`tit/server/routes/catalog.py`) builds its response through the `SubjectList`/`Subject`
   Pydantic models, which silently dropped any key the model didn't declare -- so the field
   was present in `subject_detail` (a plain-dict v1 route) but invisible on the v0
   `SubjectList` endpoint until this fix. `SubjectDetail` (`allOf: [Subject, ...]`) inherits the
   field automatically, no separate edit needed there.
3. **`JobKind` drops `"viewer"`** (`PlanJob.kind`/`LockConflict.kind` inherit it via `$ref`, so
   one enum edit covers all three) -- nothing has submitted a `"viewer"` job since W3a deleted
   the `/api/viewers/{freeview,gmsh}` launch routes; `tit/jobs/kinds.py`'s `"viewer"` branch and
   `VIEWER_PROGRAMS` constant, and the matching branch in `tit/server/routes/jobs.py` (a
   403 pointing at those now-deleted routes) are deleted; `tit/jobs/spec.py`'s
   `JOB_KINDS`/`CONTRACT_JOB_KINDS` and `tit/jobs/costs.py`'s `DEFAULT_COSTS` lose the entry.
   `tit/jobs/scheduler.py`'s `job.kind != "viewer"` budget bypass and `tit/jobs/locks.py`'s
   fall-through are both left as-is (unowned by this lane, and already correctly tolerant): a
   `spec.json`/`status.json` written before this change with `kind: "viewer"` still loads and
   costs without raising (`JobSpec.kind`/`JobStatus.kind` are plain, unvalidated `str` fields on
   read) -- exercised directly by
   `tests/test_jobs_registry.py::test_registry_reads_legacy_viewer_kind_job_without_crashing`.
4. `contracts/openapi.v0.yaml`'s `Subject` schema also gained `has_fastsurfer` even though
   nothing in W3a's entry above touched v0's job/viewer schemas -- consistent with this file's
   existing practice (see the 2026-09-03 W3a entry) that v0 tracks the live runtime's actual
   surface rather than a frozen Phase-0 shape.

**Gates**: host `python3 -m pytest -q` -- 3149 passed, 18 skipped, 0 failed. Container
(`tit-v3-spike`) full suite -- 3160 passed, 7 skipped, 0 failed (7 more collected than host: 5
GUI-import tests real PyQt5 makes runnable instead of skipped, `test_docker_engine.py`'s root-only
skip, `test_pre_fastsurfer.py`'s `FASTSURFER_HOME` skip). `dev/contracts_check.py`: v0.yaml clean
(10 operations, 9 schemas); v1.yaml -- 49 problems, byte-identical count to the pre-existing
structural gap the 2026-09-03 W3a entry already documented (most route modules return
`dict[str, Any]` rather than a typed `response_model`), reverified by grepping this run's own
output for `capabilit|viewspec|viewer|scene|tetravox|fastsurfer`: zero hits. `black --check` on
every file this lane touched: clean. `cd desktop && npm run gen:api` regenerated
`schema.d.ts`; `tsconfig.node.json` half of typecheck clean, `tsconfig.web.json` half has 4
pre-existing errors in 2 files this lane does not own (`src/renderer/app/jobs-rail/api.ts:47`
still literals `kind: "viewer"`; `src/renderer/pages/preprocess/index.tsx` still reads/writes
`run_recon`/`parallel_recon`/`parallel_cores`/`run_subcortical_segmentations`) plus their 2 test
files (`tests/unit/preprocess-defaults.test.ts`, `tests/unit/shell-subject.test.tsx`) -- the same
kind of expected, reported-not-fixed fallout the W3a entry above already established the pattern
for. `npx vitest run` -- 465 passed, 4 failed, all four in the same two unowned preprocess-fallout
files. `npm run build` -- clean.


## 2026-09-04 — lane U (dynamic embed delivery, `docs/dev/DECISIONS.md § 2026-09-05/06 (Independent Tetravox delivery)` E1-E4)

Additive only: every change below is a new path or a new optional-in-practice property, and a
client that ignores all of it behaves exactly as before.

1. **`Capabilities.tetravox_embed` gains `source`, `features`, `compatible` and `supported`.**
   It now describes the **active** bundle, resolved the way `/tetravox/` resolves it (dev
   override → pinned/newest installed → baked into the image) rather than always the baked
   directory. This is E1's core: a host asks whether the embed has a *named feature*
   (`markers`, `pick`, `camera`) instead of comparing versions, so an additive Tetravox release
   needs no TI-Toolbox change. `supported` is always present — it is a property of the build, not
   of whatever happens to be installed — and `source` is `null` only when no bundle is available.
2. **Five new paths under `/api/tetravox`** (tag `tetravox`): `GET /api/tetravox` (active +
   installed + baked + supported range), `GET /api/tetravox/updates` (release index; answers 200
   with `available: false` and a sentence when it cannot be reached, because an air-gapped
   install is a supported state), `POST /api/tetravox/install` (`{url, sha256}` or `{version}`),
   `POST /api/tetravox/activate` (`{version}`, or `"baked"` to roll back) and
   `DELETE /api/tetravox/{version}`. Every one answers with the same `TetravoxState`, so a client
   never re-reads to learn what happened.
3. **New schemas**: `ProtocolRange`, `TetravoxRelease`, `TetravoxState`, `TetravoxUpdate`,
   `TetravoxUpdates`. The two request bodies are declared inline rather than as named components,
   because the routes take `dict[str, Any]` like every other body-taking route here and there is
   no server-side model for the dump to name.

**Gates**: host `python3 -m pytest -q` — 3587 passed, 32 skipped, 0 failed (68 new tests:
`tests/test_tetravox_{protocol,store,install,routes}.py`). `dev/contracts_check.py
contracts/openapi.v1.json <dump>` — 187 problems, **byte-identical to the count with the
tetravox paths and properties stripped out of the contract** (measured both ways this session),
i.e. this lane adds zero drift; grepping this run's output for `tetravox` gives zero hits.
`desktop`: `npm run typecheck` clean, `npm run lint` 0 errors (3 pre-existing warnings),
`npx vitest run` — the mock-server contract test drives all five new operations end to end.

## 2026-09-05 — OV (overview) — one bounded `GET /api/catalog/overview` replaces the Subjects fan-out

Additive only: one new path and seven new schemas. Every existing path, schema and property is
unchanged, so a client that ignores all of it behaves exactly as before.

1. **New path `GET /api/catalog/overview`** (tag `catalog`), answering `Overview`. It is the
   project Overview page's *single* read (`docs/dev/DECISIONS.md § 2026-09-05 (Overview, batch execution and explicit viewing)` R1): the page it serves
   replaced Subjects, and with it a request fan-out of one `/api/catalog/subjects/{id}` per subject
   plus five output lists per subject plus one `/api/catalog/analyses` per simulation. That
   fan-out was capped in the renderer at 25 subjects, so a larger project silently rendered **no**
   output counts at all. This response owns the display facts instead, and its request count does
   not grow with subjects, simulations or outputs. Detailed output discovery stays lazy and stays
   in Results — the overview carries counts, never trees or previews.
2. **New schemas**: `PresenceState`, `OverviewCounts`, `OverviewReadiness`, `OverviewSubject`,
   `OverviewCoverage`, `OverviewTotals`, `Overview`. `PresenceState` is the point of the change:
   `present` / `absent` / `partial` / `pending` / `failed` are five distinguishable answers where
   the `Subject` booleans had two. `partial` is real (raw staged under `sourcedata/` but never
   converted; some but not all of a subject's EEG nets have a leadfield); `pending` and `failed`
   come from the job scheduler's own records for the job kind that would produce that artefact,
   and only ever apply to an artefact that is still absent — what is on disk always wins.
3. **`GET /api/catalog/subject-info` is untouched** and stays in the contract. The Subject Info
   *page* is deleted in the desktop app, but removing the endpoint is a breaking change and is
   left to the API's next versioned cleanup.

**Gates**: `python3 -m pytest tests/test_server_overview.py -q` — 10 passed.
`python3 dev/route_import_guard.py` — 19 route modules clean, `tit.server.routes.overview` at
18.6 ms against the 400 ms budget. `python3 dev/build_contract.py` regenerated
`contracts/openapi.v1.json` from the YAML; `pnpm run gen:api` regenerated
`desktop/src/renderer/api/schema.d.ts`.

## 2026-09-05 — BX (batch) — `JobGroupRequest` generalized beyond preprocessing

Additive only, in one schema. No dataclass changed, so `contracts/schema.json` is untouched. A
client that keeps sending exactly what it sent before (`kind: "pre"`, `config`, `subject_ids`,
`parallel_subjects`) behaves identically.

1. **`JobGroupRequest.kind`** widens from `enum: [pre]` to
   `[pre, sim, flex, flex_adaptive, flex_pareto, ex, mex]` — every kind that runs one independent
   job per subject (`docs/dev/DECISIONS.md § 2026-09-05 (Overview, batch execution and explicit viewing)` R3). `pre` still expands into
   `tit.jobs.plans.plan_preprocessing`'s per-subject G1–G6/report DAG; the new kinds expand into
   one job per `(subject, config)` entry via the new `tit.jobs.plans.plan_per_subject`. Cohort
   kinds are deliberately *not* in the enum: a grouped `analyzer` run is one job over the whole
   selection and has no per-subject concurrency, so it stays on `POST /api/jobs` (the route
   answers 422 for `analyzer`, and a test pins that).
2. **New optional `JobGroupRequest.subject_configs`**: `[{subject_id, config}]`. A workflow whose
   config depends on the subject (an ROI resolved against that subject's own atlas, a
   subject-specific leadfield path) or that runs several jobs for one subject (the Simulator's one
   job per `(subject, montage)`) sends one entry per job instead of one template. Entries are
   matched to `subject_ids` by `subject_id`; a subject with no entry uses `config`; an entry
   naming a subject outside `subject_ids` is a 422. Whatever the caller sends, the server forces
   each generated config's `subject_id` to its own subject, so a generated config can never carry
   another subject's id.
3. **New optional `JobGroupRequest.tags` and `JobGroupRequest.overwrite`**: the two remaining
   fields the pages' previous per-job `POST /api/jobs` loops passed, so a group submission is a
   drop-in replacement for the loop. `overwrite` is ignored for `kind: "pre"`, which carries the
   same policy inside its config's `skip_existing_outputs` / `replace_existing_outputs`.
4. **`parallel_subjects` is unchanged in shape and meaning** and is now the *only* concurrency
   mechanism for these kinds: the whole group is created queued in one request and
   `tit.jobs.scheduler.evaluate` releases it `parallel_subjects`-at-a-time. The renderer no longer
   spaces out POSTs to imitate sequential or parallel execution.

**Gates**: `python3 -m pytest tests/test_jobs_routes.py tests/test_jobs_model.py -q` — 24 + 56
passed, including a cap-1 run that never has two members `running` and a cap-2 run that reaches
two. `python3 dev/build_contract.py` regenerated `contracts/openapi.v1.json` from the YAML;
`pnpm run gen:api` regenerated `desktop/src/renderer/api/schema.d.ts`.

## 2026-09-05 — `/api/guide/*`, the fixed guide scene (additive; lane GD, plan R4)

Five new read-only paths under a new `guide` tag. Nothing existing changed: `/api/scene/*` keeps
its subject parameter, its cache states and its 202s, and is still what a *subject's* pane would
use.

1. **`GET /api/guide/manifest`** — every part, net and atlas of the packaged guide, in the same
   shape `/api/scene/manifest` uses (`parts[]`, `nets[]`, `atlases[]`, `bbox`, `focus_bbox`), so
   one desktop component consumes either. It takes no `subject`, answers with no project bound,
   and never answers 202: the assets ship with the installation.
2. **`GET /api/guide/surface?part=&format=`**, **`GET /api/guide/labels?atlas=&format=`** — the
   packaged TVSC1/GIfTI bytes. `ETag` is the file's SHA-256 and `Cache-Control` is
   `max-age=31536000, immutable`, because these bytes cannot change without the installation
   changing (a subject's surface legitimately changes after a charm re-run, which is why that one
   is `must-revalidate`).
3. **`GET /api/guide/regions?atlas=`**, **`GET /api/guide/electrodes?net=`** — the atlas legend and
   one net's electrode names/positions, the same rows the scene routes answer with.
4. **`space` is `guide-ras`, and it is a frozen enum** — deliberately *not* `subject-ras`. The
   millimetres belong to the guide head; a client that wrote one into a research subject's config
   would produce a coordinate no downstream validation could catch (plan R4). The desktop pane
   keys "click-to-config is disabled here" off this value rather than off a comment.
5. **`volumes` is always empty.** The guide packages no label volume: region picking happens on
   the atlas payloads, on the surface the pane already draws.

**Gates**: `python3 dev/build_contract.py` regenerated `contracts/openapi.v1.json`; `pnpm run
gen:api` regenerated `desktop/src/renderer/api/schema.d.ts`; `python3 dev/route_import_guard.py`
clean on all 20 route modules; `python3 -m pytest tests/test_scene_guide.py tests/test_guide_routes.py -q`.

## 2026-09-05 — VW (viewer) — optional `atlas` on `GET /api/view/{kind}` (plan R5)

One new optional query parameter, on one existing path. Nothing else in the document moves, no
schema gains or loses a property, and a client that never sends it gets byte-for-byte the response
it got before.

1. **`GET /api/view/{kind}` gains `atlas` (query, optional, string).** It names which atlas overlay
   the scene should carry: an id from `GET /api/catalog/atlases` for the same subject and space
   (a display name such as `DK40` or `aparc.DKTatlas+aseg` in subject space), or a bundled MNI
   atlas's basename in MNI/group mode. `tit.viewspec.build_view` honours it in the `subject` and
   `group` branches, which are the two that build an atlas layer at all.

   **Absent preserves the current behaviour exactly** — that is the compatibility claim and it is
   asserted directly (`tests/test_viewspec.py::test_atlas_absent_keeps_the_servers_own_choice`
   compares the whole spec built with `atlas=None` against the spec built without the argument).
   The server's own choice is unchanged: `segmentation/labeling.nii.gz` when the head model has
   one, else the first atlas `VoxelAtlasManager` lists; `DEFAULT_MNI_ATLAS` in MNI.

   **An unknown id falls back to that same server choice rather than 404.** A view request is a
   request for a picture of an anatomy, and an atlas a subject no longer has is a stale bookmark,
   not a reason to answer with no picture at all. The alternative — refusing the whole scene
   because one overlay could not be resolved — turns a project moved between images into a viewer
   that will not open.

**Gates**: `python3 -m pytest tests/test_viewspec.py -q` — 36 passed (5 new).
`python3 -m pytest tests/ -q -k "viewspec or view or catalog_v1"` — 147 passed.
`python3 dev/build_contract.py` + `pnpm run gen:api` regenerated `contracts/openapi.v1.json` and
`desktop/src/renderer/api/schema.d.ts`; the parameter appears in both.

## 2026-09-05 — lane AU — automatic Tetravox embed updates (additive)

No dataclass changes, so `contracts/schema.json` is untouched. Plan of record:
`docs/dev/DECISIONS.md § 2026-09-05/06 (Independent Tetravox delivery)` §1-A (A2–A5).

1. **New path `POST /api/tetravox/policy`** — `{auto_update: boolean}` → the same
   `TetravoxState` every other tetravox write answers with. This is the only switch for
   A3's background check; the policy is persisted in `<install root>/policy.json`, not in
   `code/ti-toolbox/config/settings.json`, because it is a property of the *install root*
   (which may be a shared user-config mount) rather than of the project the server is bound to.
2. **New query parameter `refresh` on `GET /api/tetravox/updates`** (default `false`).
   Reading the route now answers from the cache the background check writes; `refresh=true`
   is what "Check now" sends. GitHub allows 60 unauthenticated requests per hour per IP, so
   a page that re-rendered on every mount would spend the budget on nothing.
3. **`TetravoxState.auto_update`** (required, boolean) and **`TetravoxUpdates.auto_update`,
   `.checked_at`, `.from_cache`, `.last_outcome`** (all optional) — what Settings needs to say
   *when* it last looked, *what* happened, and whether the answer is cached.
4. **New component `TetravoxUpdateOutcome`** — `{action, message, version?, protocol?, at?}` with
   `action ∈ {installed, available, current, unsupported, failed}`. `unsupported` is the one
   A1 exists for: a release whose embed protocol is past this build's supported range is
   *reported* as needing a TI-Toolbox update and is never installed.
5. **New WebSocket path `/ws/tetravox`** (hand-added to the dump in `tit/server/app.py`, as
   `/ws/system` and `/ws/jobs` already are): one message type, `{"type": "tetravox.updated",
   version, protocol, message}`, published after the policy has installed and activated a
   bundle. **`contracts/events.schema.json` is deliberately unchanged** — that file describes
   one line of a job's `events.jsonl`, and adding an app-level type to it would have made every
   job-event reader accept a type no job can emit.

Also in this entry, not a contract change: the release index moved from a `releases.json`
committed to the Tetravox repo (which never existed — it answered 404 for the whole of lane U's
live run) to the GitHub Releases API, so `index_url` now reports
`https://api.github.com/repos/idossha/tetravox/releases` unless `TIT_TETRAVOX_RELEASE_INDEX`
overrides it. That env override now accepts either that JSON shape or the flat index.

Regenerated: `contracts/openapi.v1.json` (`python3 dev/build_contract.py`),
`desktop/src/renderer/api/schema.d.ts` (`pnpm run gen:api`).

## 2026-09-05 — feat:pipeline-canvas — `/api/pipelines*` and the pipeline document (lane PC)

No dataclass changes, so `contracts/schema.json` is untouched by this entry. All of it is
**additive**: six new paths and eleven new component schemas; no existing path, schema or enum
was edited, so every v1 client keeps working unchanged.

1. **New standalone schema `contracts/pipeline.schema.json`** (JSON Schema 2020-12,
   `version: 1`) — the pipeline canvas document: `nodes[{id, kind, config, label?, position?}]`
   and `edges[{from, to, port}]`. It is the file saved under
   `<project>/code/ti-toolbox/pipelines/<name>.json` and the object carried in an exported
   notebook's `metadata.ti_toolbox.pipeline`. `kind` is an existing `tit.jobs.spec.JOB_KINDS`
   value (`pre`, `leadfield`, `flex`, `ex`, `mex`, `sim`, `analyzer`, `source`, `stats`) — the
   pipeline introduces **no new job kind**, asserted by
   `tests/test_pipeline_graph.py::test_every_node_kind_is_a_real_job_kind`. `port` is one of
   `subjects | montages | simulation | roi | leadfield`. Implemented by
   `tit/pipeline/document.py`; the same shapes are mirrored into `openapi.v1.yaml` as
   `Pipeline`/`PipelineNode`/`PipelineEdge` (item 3) so the generated TypeScript has them.

2. **New paths** (`openapi.v1.yaml`, tag `pipelines`):
   `GET /api/pipelines` (saved documents), `GET /api/pipelines/kinds` (the palette: each kind's
   typed ports, so the canvas never keeps its own copy), `POST /api/pipelines/validate`,
   `POST /api/pipelines/run`, `POST /api/pipelines/export?format=ipynb`, and
   `GET|PUT|DELETE /api/pipelines/{name}`.

   `POST /api/pipelines/run` returns a `PipelineRunResult` — **one** `group_id` for the whole
   canvas, because running a pipeline is exactly one `tit.jobs.manager.JobManager.submit_plan`
   call with `after_labels` taken from the document's edges (the same mechanism the `pre` G1–G6
   DAG already uses). There is no pipeline executor: the scheduler stays the only one.

3. **New component schemas**: `Pipeline`, `PipelineNode`, `PipelineEdge`, `PipelineRequest`,
   `PipelineRunRequest`, `PipelineRunResult`, `PipelineValidation`, `PipelineIssue`,
   `PipelineJobPreview`, `PipelineListEntry`, `PipelineKinds`. `PipelineNode.config` reuses the
   existing `PipelineConfig` placeholder, so a node's config is validated by exactly the same
   `tit.config_io` machinery `POST /api/jobs` uses (`tit/pipeline/plan.py::_round_trip`).

   `PipelineValidation` is deliberately a 200 with `ok: false` plus one `PipelineIssue` per
   problem (a cycle, an incompatible port, an unbound required input), each a sentence the canvas
   shows next to the node or wire. A 422 means the body is not a pipeline document at all.

4. **Regenerated** `contracts/openapi.v1.json` (`python3 dev/build_contract.py`) and
   `desktop/src/renderer/api/schema.d.ts` (`pnpm run gen:api`).

## 2026-09-06 — feat:external-viewer — `POST /api/view/open` lands; the whole `tetravox` section goes

Plan of record: `docs/dev/DECISIONS.md § 2026-09-06 (Native panes, job rows and notebooks)`, decisions V1-V4.
No dataclass changes, so `contracts/schema.json` is untouched; `openapi.v1.yaml` was
edited and `openapi.v1.json` / `desktop/src/renderer/api/schema.d.ts` regenerated with
`python3 dev/build_contract.py` and `pnpm run gen:api`.

**This entry is a removal, and a breaking one.** The in-app Tetravox *embed* is retired.
Viewing is now the Tetravox **desktop app**, installed on the host, which signs, notarises
and updates itself. A container with no display could never have run it; an embed baked into
an image tied a viewer release to a toolbox release, which is exactly what the previous
entry's dynamic-delivery machinery existed to undo — by adding five routes, four schemas,
a WebSocket and an installer instead of removing the coupling's cause.

1. **Added: `POST /api/view/open`** → `ViewerOpen` (`{name, path, host_path, scene}`).
   Builds exactly the ViewSpec `GET /api/view/{kind}` would build for the same selection,
   rewrites every dataset and sidecar `path`/`absPath` from an `/api/files/raw/…` URL to the
   **host's** own absolute path, and writes it to
   `<project>/code/ti-toolbox/viewer/<kind>.tetravox.json`. `host_path` is `null` when this
   server cannot know its project's host root (`tit/server/host_path.py`), which the client
   renders as "download the file" rather than "launch". One file per view kind, overwritten,
   so the directory does not grow inside the user's project.
2. **Removed: the whole `tetravox` tag** — `GET /api/tetravox`, `GET /api/tetravox/updates`,
   `POST /api/tetravox/{policy,install,activate}`, `DELETE /api/tetravox/{version}` — and the
   schemas `TetravoxRelease`, `TetravoxState`, `TetravoxUpdate`, `TetravoxUpdates`,
   `TetravoxUpdateOutcome`, `ProtocolRange`.
3. **Removed: `/ws/tetravox`** and its one `tetravox.updated` event.
4. **Breaking: `Capabilities.tetravox_embed` is gone**, and with it that key from
   `required`. A capability is what *this runtime* can do; whether a desktop application is
   installed on the user's machine is a fact about the host, answered by the Electron shell
   (`window.tit.viewer.probe`), not by an HTTP route. `contracts/openapi.v0.yaml`'s own
   `Capabilities` was updated in the same commit, since `test_openapi_covers_v0_contract`
   checks the live dump against it.
5. **Relaxed: `contracts/tetravox-viewspec-v2.schema.json`'s `DatasetRef.path`/`absPath`**
   no longer require the `^/api/files/raw/` prefix. That pattern was our own addition, not
   the engine's: a ViewSpec dataset path is a path, and the desktop app opens files rather
   than fetching URLs. The pattern now accepts the URL form, a POSIX absolute path or a
   Windows drive path, and still rejects a bare relative name — the app would resolve one
   beside the scene file, which is not where the data is.

## 2026-09-06 — feat:pipeline-canvas — `PipelineIssue.code` / `.port`

No dataclass changes, so `contracts/schema.json` is untouched.
`contracts/openapi.v1.yaml` / `.json` and `desktop/src/renderer/api/schema.d.ts`
gain two **optional** properties on `PipelineIssue`; every existing reader keeps
working, because `level` and `message` are unchanged and still the only required
fields.

1. **`PipelineIssue.code`** — the stable machine-readable name of the finding,
   one of `empty · duplicate_id · edge_unknown_node · self_edge · bad_output ·
   bad_input · double_bound · cycle · missing_input · unconfigured ·
   unconnected`, defined once in `tit.pipeline.validate.ISSUE_CODES`. The
   Pipeline canvas needs it to tell findings apart *without matching on English*.
   Before it existed the receipt printed every issue as an undifferentiated list,
   so an `unconnected` note ("… is not connected to anything; it will run on its
   own" — which is a legitimate graph, not a fault) read exactly like a blocker,
   and the maintainer's screenshot of the page is a pane of them. With the code,
   the canvas states the independent steps **once** ("3 steps run independently")
   and shows only real errors as errors.
2. **`PipelineIssue.port`** — for the port-shaped findings (`missing_input`,
   `bad_input`, `bad_output`, `double_bound`), which of the five port types the
   finding is about. This is what lets the canvas draw an unbound required input
   as a chip on the node's own card ("needs: subjects") and open that node's
   editor at that field, rather than re-deriving the same fact client-side from
   the config and risking a disagreement with the server that decides Run.

Mirrored in `desktop/tests/mock-server/server.mjs` (its planner is a deliberate
mirror of `tit/pipeline/*`), asserted in `tests/test_pipeline_validate.py` and
`desktop/tests/unit/pipeline-graph.test.ts`.

## 2026-09-06 — feat:viewer-composition — `POST /api/view/open` gains `extras`, `overrides`, `dry_run`; `ViewerOpen` gains `files`, `dry_run`

The Viewer page became a composition panel (VM,
`docs/dev/DECISIONS.md § 2026-09-06 (Native panes, job rows and notebooks)`), so the request that writes
the scene had to be able to carry what the panel composes. All three request
fields are **optional and additive**, and `tests/test_viewspec_overrides.py`
pins the guarantee that matters: with none of them given, the document this
endpoint returns and writes is *byte-identical* to what it produced before they
existed.

1. **`overrides`** — per-layer `{visible, opacity, colormap, showIn3D,
   showColorbar, contoursIn2D, threshold:{lo,hi}, colorMode, clip}` keyed by
   layer id, plus `layout` (`1x1 · 1+3 · 2x2 · 3d-only`), `camera`
   (`A·P·L·R·S·I`), `radiological` and `background`. Every knob is one the
   engine's own `ViewSpec` v2 type already has — the page exposes exactly what
   the server can write, because a control whose value does not reach the file
   is a lie. Values the type would not accept (an unknown layout, an opacity of
   4, a colour name we do not define) are dropped or clamped rather than
   written: a stale saved preset must not produce a scene the app refuses to
   open. `tit/viewspec.py::apply_scene_overrides`.
2. **`extras`** — `t1 · atlas · electrodes · gm_mesh`, the "Also open"
   checkboxes. Each reuses the layer builder the server already trusted for
   that file, and one the view already opens is a no-op rather than a second,
   differently-configured description of the same volume. There is deliberately
   **no electrode-*points* extra**: ViewSpec v2 has no points layer, so the
   page offers the electrode overlay *volume*, which exists.
3. **`dry_run`** — resolve and answer, write nothing. The preview strip needs
   to say what a selection resolves to without leaving a file behind, and
   reusing the real endpoint means the preview and the Open cannot disagree.
4. **`ViewerOpen.files`** (`ViewerSceneFile[]`) — one row per dataset the scene
   references, with its host-facing path and its size on disk. `bytes: null`
   where the file could not be stat'ed: "unknown" and "empty" are different
   answers and only one is a problem.

`contracts/tetravox-viewspec-v2.schema.json` is **unchanged** — nothing here
emits a field it did not already allow.

## 2026-09-06 — feat:pipeline-subjects-source — the cohort is a node, and a wire is gated on readiness

No dataclass changes, so `contracts/schema.json` is untouched. Three additions to
`contracts/openapi.v1.yaml` / `.json` (and `desktop/src/renderer/api/schema.d.ts`), plus
`contracts/pipeline.schema.json`.

1. **`PipelineNode.kind` gains `subjects`**, and it leads the enum. A `subjects` node names the
   cohort in `config.subject_ids`, runs nothing, and is the graph's only source. What it replaces:
   every processing node used to carry its own copy of the subject list *and* be auto-configured
   from the node upstream of it — so one cohort was typed once per node, two nodes in one graph
   could silently disagree about who was in the study, and an edge meant "and also copy that
   node's settings" rather than one named binding. An edge now carries the named port and nothing
   else.
2. **`PipelineKinds` gains `capabilities` and, per kind, `requires`/`produces`** — the readiness
   table from `tit.pipeline.validate.KIND_READINESS`. A wire is legal when the port types match
   **and** every subject reaching the target already has what that kind requires
   (`raw · m2m · leadfield · simulation`). `produces` is what makes a chain work:
   `pre` produces `m2m`, so `Subjects(raw) → Pre → Simulator` is legal while
   `Subjects(raw) → Simulator` is refused with "102, test have no head model".
   Served from the existing `GET /api/pipelines/kinds` rather than a second `/ports` route,
   because it is the same table and two endpoints for one fact is how they drift. The canvas needs
   it client-side to refuse a *drag* — there is no graph to ask the server about yet — while
   `POST /api/pipelines/validate` applies the same table server-side, so the drag-time refusal and
   the receipt are the same sentence.
3. **`PipelineIssue.code` gains `not_ready`** — the subjects reaching a node lack something it
   requires. Its `message` names them.

`POST /api/pipelines/validate` and `/run` now read subject readiness from the same aggregate the
Overview page shows (`GET /api/catalog/overview`), so the canvas and the board a user just looked
at cannot disagree. A project that cannot be read at all falls back to shape-only checking rather
than refusing every wire.

## 2026-09-06 — NB lane — notebooks and kernels: eleven paths, five schemas, one socket

No dataclass changes, so `contracts/schema.json` is untouched by this entry.
`contracts/openapi.v1.yaml` was hand-edited and `contracts/openapi.v1.json` /
`desktop/src/renderer/api/schema.d.ts` regenerated from it.

1. **`/api/notebooks` (GET, POST) and `/api/notebooks/{name}` (GET, PUT, DELETE)** —
   the `.ipynb` files under `<project>/code/ti-toolbox/notebooks`. New schemas
   `NotebookEntry`, `NotebookList`, `Notebook`. `Notebook.content` is a bare
   `object` with `additionalProperties: true` and stays that way: the `.ipynb`
   *is* the document, and typing its keys here would be this server deciding
   which parts of a format it does not own may survive a save. `POST` doubles as
   the import path — "Import .ipynb" in the UI and the pipeline canvas saving its
   export are the same call, a name and a document — so it declares a `409` for a
   name already taken.
2. **`/api/kernels` (GET, POST), `/api/kernels/{kernel_id}` (DELETE) and
   `/api/kernels/{kernel_id}/{interrupt,restart}` (POST)** — notebook execution
   lifecycle. New schemas `Kernel`, `KernelList`. `KernelList` carries `max` and
   `idleTimeoutSeconds` rather than leaving the client to hard-code them: the
   limits are the server's, and a page that renders "1 of 2 kernels" must be
   reading the server's number. `POST /api/kernels` declares `429`
   (`too-many-kernels`) and `501` (`no-jupyter-client` / `no-kernelspec`) because
   both are states a correctly-built container can be in.
3. **`WS /ws/kernels/{kernel_id}`** — one kernel's traffic; `execute` /
   `interrupt` / `restart` down, `ready` / `status` / `input` / `output` /
   `clear` / `reply` / `fatal` up. Declared in `app.py`'s `_custom_openapi`
   alongside `/ws/system` and `/ws/jobs` (FastAPI cannot describe a WS route) and
   exempt from `contracts_check` like the others. The message shape is SUNA's
   kernel-bridge protocol verbatim, and an `output` payload is an nbformat output
   verbatim — which is precisely why nothing translates between the live kernel
   and the file the `notebooks` paths above read and write.

## 2026-09-07 — merge of `origin/main` @ `b5eb63c3` (v2.5.0) — `channels` leaves two configs, four fields arrive

Generated-schema change only: `contracts/openapi.v1.yaml` is untouched, and every affected
property is under an `x-tit-config` placeholder, so `schema.json` / `openapi.v1.json` /
`schema.d.ts` were regenerated from the dataclasses (`dev/build_schema.py`,
`dev/build_contract.py`, `npm run gen:api`) rather than hand-edited.

**Removed**

1. **`Montage.channels`** and **`MExConfig.channels`** (`list[tuple[list[int], list[int]]] | None`)
   — the Lee-2022 shared-carrier grouping. `main` removed it from the science core in `7a5ee2dd`
   ("Remove Lee-2022 carrier wiring: mTI is always positional (channels->carriers)"), `d4706e5a`
   and `b19a1c26`: mTI is always positional, `electrode_pairs` two at a time, so one FEM field is
   one carrier and the grouping could only ever be the identity. Both were optional and defaulted
   to `null`, so an old config that still carries the key is now rejected by
   `deserialize_config` as an unknown field rather than silently ignored — deliberate, because a
   config that *set* it meant a montage the toolbox will not simulate. The desktop app's
   "Carrier wiring" select is removed in the same series (`f03f9363`).

**Added** (all with server-side defaults, from main's ex/mex work)

2. **`ExConfig.n_jobs`**, **`MExConfig.n_jobs`** (`int`, default `-1`) — worker processes
   evaluating candidates in parallel (`b66a5389`). Results and CSV ordering do not depend on it.
3. **`ExConfig.symmetric_bucket`** (`bool`, default `false`),
   **`ExConfig.symmetry_eeg_csv`** (`str | null`, default `null`),
   **`ExConfig.symmetry_pairing`** (`str`, default `"within_pairs"`) — left/right mirrored bucket
   search for the two-pair Ex path (`230aa10a`); `MExConfig` already declared its equivalents.
   The Optimizer page has no control for the Ex ones yet and sends the defaults —
   `docs/dev/RELEASE.md` §B.

`dev/contracts_check.py`: OK — 10 operations and 9 schemas of `openapi.v0.yaml` present in the
server dump.

## 2026-09-07 — chore:contracts — one hand-written contract, `generated/` outputs, live drift check

No schema changed. This is a **file-layout and gate change**; every path, method and property is
byte-identical to the previous entry's state apart from the `openapi.yaml` `info.description`
rewrite noted below.

### Renamed

| Was | Is |
|---|---|
| `contracts/openapi.v1.yaml` | `contracts/openapi.yaml` |
| `contracts/schema.json` | `contracts/generated/config.schema.json` |
| `contracts/openapi.v1.json` | `contracts/generated/openapi.json` |
| `contracts/SCHEMA-CHANGES.md` | `contracts/CHANGES.md` |

### Deleted

- **`contracts/openapi.json`** — the committed dump of the running server. `dev/contracts_check.py`
  now builds the FastAPI app in-process and takes its OpenAPI document directly, so there is no
  checked-in copy to go stale. Nothing referenced the file except the checker's own default.
- **`contracts/openapi.v0.yaml`** — the Phase-0 walking-skeleton contract, every path of which was
  already carried unchanged into the v1 document. It was the checker's default first argument, so
  the gate had been verifying only the 10-operation skeleton subset; it now verifies the whole
  contract (see below). Its three references were repointed:
  `desktop/src/renderer/api/client.ts`, `dev/contracts_check.py`, `tit/server/schemas.py`.

`contracts/tetravox-viewspec-v2.schema.json` **keeps its name**: it is host-facing and its filename
is its public `$id`.

### The contract's own `info.description`

Rewritten to drop the "every path from `openapi.v0.yaml` is carried unchanged" framing, which no
longer names a file that exists. No behavioural claim changed. Contract `info.version` stays
`1.0.0` — the shape did not change, and the version now lives only there, never in a filename.

### One regeneration command

`npm run gen` (in `desktop/`) = `python3 dev/build_contracts.py` + `openapi-typescript`. The new
`dev/build_contracts.py` runs `build_schema.py` then `build_contract.py` in order, and installs the
test suite's own dependency mocks when SimNIBS/`bpy`/`trimesh` are absent, so it works on a plain
host as well as in the container. `dev/build_contract.py` gained `--check`; its default output is
now `contracts/generated/openapi.json` rather than the input's suffix swapped to `.json`.

### The gate now checks more

`dev/contracts_check.py` regenerates into a temp dir and diffs `contracts/generated/*` and
`desktop/src/renderer/api/schema.d.ts` before it checks anything else, then checks live coverage.

Pointing it at the full contract raised coverage from **10 operations / 9 schemas** to
**104 operations / 115 schemas**, which surfaced pre-existing contract-vs-code differences that
the v0 subset never reached. They are recorded in `_KNOWN_FINDINGS` in `dev/contracts_check.py`,
printed on every run, and the gate fails if one of them stops occurring (so the list cannot rot):

1. **`Overview*.reason`** — the contract declares `string` required; the server returns
   `str | None`. A client trusting the contract can be handed `null`. (4 findings)
2. **`PlanJob.kind`, `LockConflict.kind`** — the contract declares the 17-value `JobKind` enum;
   the server types the field as a bare `str`, so the live document carries no enum there.
   (6 findings)
3. **`POST /api/system/terminate` 204** and **`POST /api/pipelines/export` 501** — declared in the
   contract, not described by the route. (2 findings)

Separately, 232 warnings (not failures) record routes the server types as bare `dict`/`list`, for
which FastAPI registers no model and there is nothing to compare the contract's shape against.
This was already tolerated for inline response schemas; the same tolerance now applies to the
by-name component check, so the 56 named models in that category are warnings rather than
unfixable failures.

### Also

- `tests/conftest.py` gained `scipy.ndimage` and `scipy.stats` to `_MOCK_PACKAGES`. Three test
  modules each carried a private `sys.modules.setdefault` fallback for exactly these two; the
  shared list is now sufficient on its own (the local fallbacks are harmless no-ops).
- `tit/config_io.py` docstrings cited `Montage.channels` and `MExConfig.channels`, both removed in
  the v2.5.0 merge; they now cite `Montage.electrode_pairs` and `ExConfig.roi_names`.

## 2026-09-07 — the twelve known findings, fixed at the cause

`_KNOWN_FINDINGS` in `dev/contracts_check.py` is now **empty**, and the gate's
`contracts_check: 0 known open finding(s)` is a fact rather than a budget. Each of the three
groups the entry above opened turned out to be wrong on a different side:

1. **`Overview*.reason` — the contract was wrong, in a way that said nothing.** It spelled
   nullability as OpenAPI **3.0**'s `nullable: true`, inside a document whose first line is
   `openapi: 3.1.0`. `nullable` is not a keyword in 3.1 — it was replaced by a type union — so the
   contract was silently claiming a non-null `string` while the server correctly returned
   `str | None`. Now `type: [string, "null"]`. No server change; nothing on the wire moved.
   (4 findings)

2. **`PlanJob.kind`, `LockConflict.kind` — the server was wrong.** Both were bare `str`, which
   dumps no enum. `tit/jobs/spec.py` gained `JobKind`, a `Literal` of the contract's 17 values,
   asserted at import to equal `CONTRACT_JOB_KINDS` so the two spellings of one enum cannot drift;
   `tit/server/routes/plan.py` types both fields with it. (6 findings)

3. **`POST /api/system/terminate` — the contract was wrong; `POST /api/pipelines/export` — the
   route was.** Terminate has always answered `200` with `{pid, terminated}` (the desktop's Host
   tab reads only `response.ok`); the contract claimed a bodiless `204`, and now describes the
   body that ships. Export really does raise `501` when `nbformat` is absent, and the route now
   declares that response instead of leaving it undocumented. (2 findings)

**Warnings: 232 → 222.** `GET`/`PUT /api/settings` and `POST /api/system/terminate` — three routes
the desktop calls — now return named Pydantic models (`Settings`, `Telemetry`, `Terminated`)
instead of bare `dict[str, Any]`, so the contract's shape for them is checked rather than assumed.
The rest remain warnings: they are routes whose response is genuinely a pass-through document.

## 2026-09-07 — fix(jobs) — a report is an attachment of its job, never a job of its own

No schema changed. This is a **behaviour change plus one description**, recorded here because it
changes what `POST /api/plan/pre` and `POST /api/jobs/groups` return for the same request.

Maintainer, on a Pre-processing plan with only "Convert DICOM to NIfTI" ticked for one subject
(the card read `JOBS 2 · CPUS 2 · MEM 6 GB`, the grid `DICOM | REPORT`, the footer
"2 jobs in this plan"): *"the report itself should not be counted as a job. A report is attached
to a job, it's not itself a job."*

**Root cause: the server.** `tit.jobs.plans.plan_preprocessing` appended a trailing
`kind="report"` `PlannedJob` per subject, so `POST /api/plan/pre` returned it as a real `PlanJob`
row **and** as a `resolved.stages` entry, and `POST /api/jobs/groups` submitted it as a real job
with its own cost, locks, ETA line and plan column. No other kind ever did this.

### Changed

| Was | Is |
| --- | --- |
| `plan_preprocessing` plans `G1..G6` + one `report` job per subject | plans `G1..G6` only |
| `PlanResult.jobs` for a DICOM-only config: 2 rows (`pre`, `report`) | 1 row (`pre`) |
| `PlanCost` for that config: `cpus 2 · mem_gb 6` (two jobs) | one `pre` job's cost |
| `eta.PRE_STAGE_MIN["report"]`, a per-stage ETA line | `eta.PRE_REPORT_MIN`, folded once per subject into the plan's estimate |
| the consolidated report ran as a scheduled `report` job | `JobManager._attach_pre_report` builds it in-process after the subject's last `pre` job succeeds, and records it as a `report` artifact on that job |
| a report-build failure failed a job | logged as a warning; a `report_failed` artifact on the parent job, which stays `succeeded` |

### Also

- `JobGroupRequest.kind`'s description no longer says "G1-G6/report DAG" (`contracts/openapi.yaml`).
- **`JobKind` still carries `report`.** It is in the frozen v1 enum, so it stays, and
  `tit.jobs.kinds.MODULE_FOR_KIND` still maps it to `tit.pre.report` — nothing *plans or submits*
  one any more. A client may still submit one by hand.
- `tit.pre.report.build_report(config, subject_id)` is the extracted, in-process report builder
  `main()` and the manager hook both call.
- The mock server mirrors all of the above (`desktop/tests/mock-server/server.mjs`): no report
  plan row, no report job, and a `pre` job's artifacts now carry its `report.html`.

## 2026-09-07 — feat:viewer — the composition tree, saved compositions and saved scenes

Maintainer, on the Viewer Menu's `Type / Subject / Simulation / Field / Space` card: *"please
change the menu such that there is subject and then it kind of like shows two little branches with
the anatomy and then there is a simulation section ... At the end they could choose to save it as a
JSON for future reproducibility. Also we should be integrating scene saving ... and we should be
very opinionated about that and save it in the Tetravox [scene format]."*

Seven new paths, all under the existing `viewers` tag and all served by
`tit/server/routes/viewer_library.py`:

- `GET /api/viewer/tree` — anatomy, simulations and analyses for one subject, as the Menu draws
  them. `simulations` repeats and says which are expanded, so analyses are listed only for those.
  Every node carries its size and an `available`/`reason` pair; the id is the **container path**,
  because a composition saved today has to resolve against a project that has since gained or lost
  files. Reads no voxels — `listdir` and `stat`, because it is redrawn as a person clicks.
- `GET`/`PUT`/`DELETE /api/viewer/compositions[/{name}]` — *what a person chose*. Unknown keys are
  kept, deliberately: the tree's vocabulary will grow and a server that rejected new keys would
  make every Menu change a two-repository change.
- `GET`/`PUT`/`DELETE /api/viewer/scenes[/{name}]` and `GET /api/viewer/scenes/suggest/name` —
  *what a person was looking at*: the embed's own `serialize` reply, written **verbatim** as
  `scenes/<slug>.tetravox.json` with a PNG thumbnail and a metadata file under the same stem. The
  suffix is not negotiable — the Tetravox app routes any other suffix as a *dataset* and tries to
  read the JSON as a volume, silently (the same trap `_SCENE_SUFFIX` documents).

New schemas: `ViewerTree`, `ViewerTreeNode`, `ViewerTreeSimulation`, `ViewerTreeAnalysis`,
`ViewerComposition`, `SavedScene`. Nothing existing changed shape, so no client migration.

The `413` on `PUT /api/viewer/scenes/{name}` is declared on the route rather than only raised:
`dev/contracts_check.py` holds the server's OpenAPI to being a superset of the hand-written
contract, and a status a client is told to expect but the document never mentions is exactly the
drift that gate exists to catch.

## 2026-09-07 — `SystemSnapshot` becomes the System page's payload (additive)

The bottom rail's **Host** tab stays as the quick glance; the new `system` page
(pinned above Settings) is the full-height monitor — btop/htop-shaped resource
gauges, a Docker-health panel, and a process table. Rather than a second
endpoint, the one snapshot `GET /api/system` and `/ws/system` already carry
grows the fields, so both surfaces read the same numbers and cannot disagree.

`MemoryInfo`, `DiskInfo`, `ProcessInfo` and `ContainerInfo` are now **named
component schemas** instead of inline copies; their shapes are unchanged except
for the optional additions below.

Added, all **optional with a default**, so a client written against the earlier
payload parses this one unchanged:

- `cpu_per_core`, `load_avg` (1/5/15), `uptime_s`
- `swap` `{total, used, free, percent}`
- `mem.free` / `mem.cached` / `mem.buffers` — the reclaimable-cache band of the
  memory bar. Linux only; 0 elsewhere, which is honest: the bar then draws
  used/free with no cache band rather than a fabricated one.
- `disk_docker` (the Docker root filesystem) and `DiskInfo.path`, so a figure
  can be labelled with the filesystem it belongs to
- `own` `{pid, cpu_percent, rss}` — the server's own process, which is still
  never listed in `processes`
- `kernels`, `net` `{bytes_sent, bytes_recv}`
- `containers` — Docker *sibling* containers (QSIPrep/QSIRecon)
- `docker` — `DockerHealth`: daemon reachability + latency + version,
  `docker system df` totals, our own container's inspect summary (image, status,
  restarts, CPU/memory limits, mounts), the largest images, and a `warnings`
  list of conditions a person can act on. Read on a **5 s** TTL with a 3 s socket
  timeout, separately from the 1–2 s cadence of the CPU figures: `/system/df`
  walks the image graph, and a wedged daemon must never be able to stall a
  monitor. `reachable: false` with an `error` is a first-class answer.
- `process_total`, and on `ProcessInfo`: `ppid`, `status`, `mem_percent`,
  `threads`, `relevant`, `owner_kind`/`owner_id`/`owner_label`.

**One behaviour change inside an existing field.** `processes` used to hold
*only* keyword-matched toolbox processes; it now holds the busiest processes,
capped server-side, with the keyword match preserved as `relevant`. A process
table that hides whatever is currently using the CPU because its name is not on
a keyword list is not a process table. The keyword allowlist still gates
`POST /api/system/terminate`, which is unchanged.

`tit/jobs/docker_engine.py` gains two read-only methods for this:
`system_df()` and `list_images()`.

## 2026-09-07 — a mesh, a surface and a volume are three kinds, not two

`ViewerTreeNode.kind` was `volume | mesh`. It is now
`volume | label-volume | surface | mesh | annotation | morph | surface-data`, decided in one place
(`tit.catalog.classify_view_file`) and read by everything that offers a file.

The word that was missing is **surface**. A `.msh` is SimNIBS's tetrahedral FEM domain — the
solved volume, 24–420 MB. A `.gii` or a FreeSurfer binary is a triangulated 2-D sheet, ~8 MB,
carrying nothing on its own. The rule behind the old chip was
`path.endswith((".msh", ".gii"))`, so the Menu's Anatomy branch chipped `lh.central`, `lh.pial`
and `lh.white` as MESH beside the real `Head mesh (ernie)` — telling a reader that ticking a
cortical sheet cost the same and answered the same question as ticking the head model. It also
left nowhere to put a surface's attachments, so the `.annot` parcellations SimNIBS writes for
those very surfaces were never offered anywhere in the app.

`ViewerTreeNode` therefore also gains **`attachments`**, present only on a `surface` node: the
`.annot`, morphometry and data-GIfTI files that share its hemisphere, drawn as sub-checkboxes.
`annotation`, `morph` and `surface-data` are the kinds that appear there and nowhere else.

`ViewerTreeSimulation` gains **`surfaces`**, alongside `fields`, `meshes` and `electrodes`, and it
is now required. A projected fsaverage sheet filed under "Meshes" beside a 64 MB `.msh` said the
two were the same sort of wait.

`ViewerCandidate.kind` follows the same classifier, so the "+ Add…" picker and the tree cannot
disagree about what a file is.

**Two refusals, both 422 on `POST /api/view/open`, and both replacing a silent wrong picture:**

- *A scene may not span two subjects.* One person's field over another's anatomy renders as two
  brains, head-shaped and roughly aligned, with no artefact to notice. The real `viewer-open`
  spec passed for a while while measuring the wrong subject entirely. Files outside
  `derivatives/SimNIBS/sub-<id>/` — the MNI template, the bundled atlases — belong to nobody and
  are exempt, because an MNI scene is supposed to mix them in.
- *A surface may not be sent to an embed that cannot draw one.* Degrading to `kind: "mesh"` would
  load, which is exactly the problem: the sheet comes back with a mesh's defaults and no way to
  attach the parcellation, and nothing says so.

**Embed protocol range 1–2 → 1–3** (`Capabilities.tetravox_embed.supported.max`), with the new
named feature `surfaces` at protocol 3 — Tetravox 0.4.0. Additive, like 2 over 1: a protocol-3
embed answers every protocol-2 message unchanged, and a protocol-2 embed silently skips a layer
kind it does not know. Hosts ask for the *name*, never the number.

**The scene document** (`ViewSpec.scene`, Tetravox's own schema) gains the `surface` layer kind:
`kind: "surface"` with `colorMode: solid | overlay | annotation`, `solidColor`, `contourColor`,
`contoursIn2D`, and no `tagStyle`, `fillIn2D` or clip `caps` — a sheet has no interior to cap.
`DatasetRef.kind` accepts `"surface"` (the engine's alias for a mesh dataset with no tetrahedra).
Attachments ride on the dataset as `sidecars.fields: [{path}]`, **relative to the surface's own
directory** — the only path in a scene that is not absolute, and so the only one neither
addressing has to re-root.

## 2026-09-07 — `GET /api/system/storage`: what the project costs, by kind

The System page shows the machine's disk limit; this is the other half —
*what of that is us*, broken down the way a person thinks about their project
("the flex searches are 180 GB") rather than by directory. New path, new
schemas `ProjectStorage` / `StorageKind` / `StorageItem`; nothing existing
changed shape.

It is a **different kind of read** from the snapshot, which is why it is not a
field on it: `/api/system` is a cheap sample taken every second, this is a full
walk of the project that takes minutes on a large volume. So the route never
blocks on the walk — it answers from an on-disk cache
(`code/ti-toolbox/cache/storage.json`) immediately, starts a background refresh
when that cache is older than ten minutes (or `refresh=true`), and sets
`scanning` while one is running. A project that has never been scanned answers
with zeros and `scanning: true`, so the page can say "scanning…" rather than
"0 bytes" — a missing number, not a wrong one.

`tit/storage.py` does the walk, and three details in it are what make the
figures trustworthy:

- **`st_blocks * 512`, not `st_size`** — what the filesystem actually charges.
  `st_size` over-counts sparse files and under-counts the tail block of every
  small one.
- **Hardlinks counted once**, via a `(st_dev, st_ino)` set held for the whole
  walk. QSIPrep and several of our own steps hardlink rather than copy, and
  summing per-file sizes produced a total larger than the volume.
- **Classification asks `PathManager` for each kind's root** rather than
  matching globs written in the scanner, and takes the longest matching prefix —
  which is what separates `Simulations/<sim>/Analyses/` from the simulation
  that produced it.

Verified against `du -sk` on a real project: total 20.02 GB both ways, head
models 4.64 GB both ways, leadfields 3.72 GB both ways, and `du`'s
Simulations 7.02 GB = our Simulations 6.66 + Analyses 0.36.

## 2026-09-09 — Project overwrite permission enforcement

Existing-output replacement through single/group jobs, pipeline runs and reruns now enforces
`Settings.allow_unsafe_overrides` (project-specific, default false). Disabled replacements
return 403 before creating jobs. Existing simulation output also requires explicit
`overwrite: true`; enabled permission alone returns 409 without that confirmation.
Request and response fields are unchanged.


## 2026-09-13 — remove the graph Canvas contract

Removed the `/api/pipelines*` graph editing, validation, execution, persistence and notebook-export
endpoints, their Canvas-specific OpenAPI schemas, and `pipeline.schema.json`. The Canvas backend
and its dynamic binding resolver are no longer shipped. Existing job groups, dependency plans,
`PipelineConfig` (the scientific config union), and notebook APIs remain supported. Previously saved
project files are left on disk; this change performs no project-data migration or deletion.

## 2026-09-13 — Saved-scene reference health

`SavedScene` gains optional `health` (`valid`, `missing`, `invalid`, `unchecked`),
`missing_count`, and `health_message`. Existing clients may ignore them; absent fields
must not be interpreted as verified paths. Scene deletion now reports filesystem
failures instead of claiming success while the scene remains present.

## 2026-09-15 — remove `Settings.allow_unsafe_overrides`

Removed `allow_unsafe_overrides` from `Settings` (`required` no longer lists it). Existing-output
replacement is now controlled solely by explicit `overwrite: true`/`replace_existing_outputs` on
the request; `check_overwrite_permission` no longer 403s, only 409s pending confirmation. Non-critical
`/api/validate` findings never blocked queuing server-side, so no behavior changed there. A stale
`allow_unsafe_overrides` key in a project's `settings.json` is ignored on read, not rejected.

## 2026-09-28 — remove the `report` job kind

Removed `report` from `JobKind`. It ran `tit.pre.report`, the combined preprocessing report, which
is deleted (`docs/dev/DECISIONS.md`, 2026-09-28); nothing had planned or submitted one since
2026-09-07. `GET /api/jobs?kind=report` and a submitted `report` job now return 422. A job record
already on disk with `kind: "report"` still reads back unchanged (`kind` is not validated on load),
like the `viewer` kind removed before it. Preprocessing reports are now SimNIBS's
`charm_report.html` (recorded as a `report` artifact on the charm stage job and listed by
`GET /api/catalog/reports` as kind `charm_report`) and the DTI QC report; `Artifact.kind` values
are unchanged.

## 2026-09-30 — `carrier_only` on `SimulationConfig`

`SimulationConfig` gains optional `carrier_only: bool` (default `false`). It marks a ΔF = 0
carrier-only control: `hf_peak`/`hf_sar` add the carriers coherently and no envelope field is
computed, so `output_fields` may only hold `hf_peak`/`hf_sar` and every montage must be 2-pair TI
(422 otherwise; `POST /api/validate/sim` reports it against `output_fields` / `carrier_only`).
The run records the flag in `documentation/config.json`, and the fsaverage projection
(`FsavgMapConfig`, unchanged) reads it from there. Existing clients that omit it get the previous
behaviour.

## 2026-09-30 — the fsaverage projection is a `.msh`

No schema shape changes. `FsavgMapConfig.overwrite`'s description now names the `.msh` the
projection writes (`<sim>/fsaverage/sub-<id>_sim-<sim>_space-fsaverage<N>_fields.msh`) instead of
a `.npz` cache; regenerated `config.schema.json`, `openapi.json` and `schema.d.ts` differ only in
that string. `SimulationDetail.meshes` may now include `MeshRef` entries with `kind: "fsaverage"`
(the projection; `kind` was already a free string), and a `source` job in `fsavg_map` mode reports
each written projection as an `artifact` event with `kind: "mesh"`. Clients that ignore unknown
mesh kinds behave as before.

## 2026-10-08 — dismissing a finished agent plan

New path `POST /api/proposals/{id}/dismiss` hides a finished proposal (status `succeeded`,
`rejected` or `failed`; 409 while it is `pending` or `running`). `Proposal` gains optional
`dismissed_at`; `GET /api/proposals` gains optional `include_dismissed` (default `false`) and omits
dismissed plans unless it is true. `GET /api/proposals/{id}` still returns them. A retried step
clears the dismissal. Additive: clients that ignore both behave as before, except that a dismissed
plan no longer appears in the default list.

## 2026-10-08 — run-page defaults in `/api/schema`; agent configs get them

`config.schema.json` (and so `GET /api/schema`) gains a top-level `x-app-defaults`: per job kind
(`pre`, `sim`, `flex`, `flex_adaptive`, `flex_pareto`, `ex`), the values the desktop run pages
start with where they differ from or add to the class's own `default`s, from
`tit/server/app_defaults.py`; the run pages now initialise their forms from it. `POST
/api/validate/{kind}` and `POST /api/plan/{kind}` take an optional `created_by`; with `"agent"`
(there, on `POST /api/jobs/preflight`, `/api/jobs` and `/api/jobs/groups`, including every
`subject_configs` entry) the server fills that kind's entry into the fields the config omits, and
every proposal step gets it too. Additive: a client that sends no `created_by`, or another creator,
gets exactly the previous behaviour, and `$defs` are unchanged.

## 2026-10-08 — `GET /api/catalog/regions`

New path `GET /api/catalog/regions?subject=&q=` and schema `RegionMatch`: a subject's atlas
regions matching a structure name, per atlas, with ready `FlexConfig` ROIs (`rois.all`, `.left`,
`.right`) built by `tit.catalog.region_roi`, the rule the desktop's ROI picker follows. 404 for an
unknown subject, 422 for a query of side words only. Additive; the agent plugin's `find_regions`
now calls it instead of building ROIs itself.

## 2026-10-08 — outputs outside the project are refused

`POST /api/plan/{kind}`, `POST /api/jobs` and `POST /api/jobs/groups` answer 422 ("Outputs must
stay inside the project folder …") when a job would write outside the project: an absolute
`FlexConfig.output_folder`, `AnalyzerConfig.output_dir` or blender `output_dir` elsewhere on disk,
or a run/montage/analysis/output name that climbs out. The jobs routes do so whatever `overwrite`
says, and a proposal step carries the same sentence in `plan.errors`, so it cannot be approved.
No schema shape changes; documented 422s only. The desktop run pages already send folders the
server resolved under the project.

## 2026-10-08 — `GET /api/catalog/regions` searches the shipped MNI atlases too

After the subject's own atlases, the route searches the MNI volume atlases the Optimizer's ROI
picker offers (`GET /api/catalog/atlases?space=mni&kind=subcortical`); their ROIs are
`SubcorticalROI` with `atlas_space: "mni"`. `RegionMatch` gains `space` (`subject` | `mni`,
always present). Additive: a client that ignores `space` sees extra entries after the
subject-space ones, each with a ready ROI. Region names of the Glasser, Schaefer and MASSP MNI
atlases (here and in `GET /api/catalog/atlases/regions`) now come from the colour table
`resources/atlas/manifest.json` names, not FreeSurfer's.

## 2026-10-08 — `x-kind-classes` in `/api/schema`

`config.schema.json` (and so `GET /api/schema`) gains a top-level `x-kind-classes`: job kind ->
the config class name `POST /api/validate/{kind}` and `/api/plan/{kind}` use
(`tit.server.routes.validate.SIMPLE_KIND_CLASS`, plus `AMBIGUOUS_KIND_DEFAULT` for `stats` and
`blender`). The agent plugin's `get_config_schema` reads it and no longer carries its own copy.
Additive: `$defs` and the other keys are unchanged.

## 2026-10-08 — a proposal step's plan names its lock waits

`ProposalStepPlan` gains optional `lock_conflicts` (`LockConflict[]`): the running jobs holding a
lock the step needs, from the same `POST /api/plan` check `plan_job` reports, on a dry run and a
stored proposal alike. Additive: absent on records planned before, and clients that ignore it
behave as before.

## 2026-10-08 — a proposal step's plan names its target

`ProposalStepPlan` gains optional `target` (`string | null`): what a flex/ex/mex step targets, by
name, resolved by the server from the step's config (`tit.opt.roi_spec.config_target`) — atlas
label ids named from the atlas's own colour table (a shipped MNI atlas's from its manifest
table) or `.annot` colortable, spheres by centre and radius, ex-search ROI CSV names. The plan
card shows it as the step's Target; the agent plugin no longer writes a "Target: …" step note.
Additive: `null` for steps without an ROI, absent on records planned before, and clients that
ignore it behave as before.

## 2026-10-08 — `GET /api/catalog/regions` matches whole words of a region name

`q`'s words must now be whole words of a region name (split on non-alphanumerics, ignoring case
and the name's side words left/right/lh/rh/l/r), or the words joined must be one ("superior
frontal" still finds DK's "superiorfrontal"). "thalamus" finds "Left-Thalamus" and
"Thalamus-left" but no longer "Hypothalamus"; "frontal" no longer finds "superiorfrontal". No
shape change; a narrower match set.

## 2026-10-16 — `/api/caps/*`: EEG caps on an existing head model

New tag `caps` with four paths: `GET /api/caps/available` (MNI caps from SimNIBS's
`ElectrodeCaps_MNI` and the project's `code/ti-toolbox/eeg_caps/`, and the nets on a subject, as
`CapStatus` rows), `POST /api/caps/warp` (`WarpRequest`; 409 when a named cap is already on the
subject without `overwrite`), `POST /api/caps/upload` (a `text/csv` MNI cap, 256 KiB at most) and
`GET /api/caps/inspect` (`CapInspection`: spacing, scalp distance, collapsed pairs, optional
`compare` net). New schemas `WarpRequest`, `CapStatus`, `CapElectrode`, `CapInspection`.
Additive: no existing path or schema changes.

## 2026-10-20 — `CapStatus.source` names TI-Toolbox's own caps

`CapStatus.source` gains the value `ti-toolbox`: a cap TI-Toolbox ships in
`resources/ElectrodeCaps_MNI` (the image copies them into SimNIBS's folder, where only the file
name tells them apart; `tit.caps.TIT_CAPS`, pinned to the folder by `tests/test_caps.py`). Those
caps used to read `simnibs`. `POST /api/caps/upload` refuses their names with 409 as before.
Clients that only switch on `simnibs`/`project`/`null` see the new value where they saw `simnibs`.


## 2026-10-21 — `GroupComparisonConfig` and `CorrelationConfig` carry `_type`

`tit.config_io.serialize_config` writes `_type` on both `stats` configs, and their generated
schemas require it (`{"const": "GroupComparisonConfig"}` / `{"const": "CorrelationConfig"}`), as
the `blender` configs already do: the one `stats` job kind runs either class, and the stats
runner, `/api/plan/stats` and the job locks read the tag. Before, the desktop sent neither `_type`
nor `mode`, so a correlation ran as a group comparison and failed. A config without `_type` still
runs as before: a `mode` key (`"correlation"`/`"group_comparison"`) wins when present, else group
comparison; `/api/validate/stats` still defaults to `GroupComparisonConfig`.

## 2026-10-22 — `Analysis`: a unique name, its analysis space, its figures and its scene

`Analysis.name` is unique within its simulation: when two analyses share a folder name (the same
ROI under `Analyses/Mesh/` and `Analyses/Voxel/`), each is named by its path relative to the
simulation joined by `__` (`Analyses__Mesh__<X>`, `Analyses__Voxel__<X>`), the rule custom
`output_dir` runs already followed; `GET /api/catalog/analyses/<X>/summary` answers 404 for such
a shared bare name instead of returning the Mesh table for both. A name used once is unchanged.
`Analysis` gains optional `analysis_space` (`mesh` | `voxel` | null), `figures` (`Artifact[]`:
every PNG as `image` and PDF as `pdf` in the folder) and `scene` (the folder's
`scene.tetravox.json`, or null). Additive: `pdf` stays.

## 2026-10-22 — `GroupCatalog.nifti_average`: NIfTI group averages are listed

`GET /api/catalog/group` gains `nifti_average`: one row per
`derivatives/ti-toolbox/nifti_average/<output_name>/` (the directory `tit.stats.nifti_average`
writes and `POST /api/plan/nifti_average` names), `{name, path, created, artifacts}` with the
run's files as `Artifact`s (`average_<group>.nii.gz` and `difference_<a>_minus_<b>.nii.gz` as
`nifti`, `config.json` as `json`). Before, these runs were never listed and Results showed
nothing after a NIfTI Group Averaging job. Optional in the schema (the server always sends it,
`[]` when there are none); the other three keys are unchanged.

## 2026-10-22 — descriptions only: notebooks, freehand writer, percentile resolution, `ViewSpec.scene`

No shape changes. `/api/notebooks` (GET, POST) no longer say the pipeline canvas exports notebooks
there (the canvas was removed on 2026-09-13). `FreehandConfig.type` names its writer as
`tit/catalog.py::put_freehand_config` (`PUT /api/catalog/freehand/{name}`) instead of the deleted
PyQt `tit/gui/extensions/electrode_placement.py`. `ViewLayer.percentile` is resolved by
`GET /api/view/{kind}` or `POST /api/view/args`, not by the removed `POST /api/viewers/freeview`.
`ViewSpec.scene` no longer calls its reader the embedded viewer's `Engine.load()` (the embed was
retired); `POST /api/view/open` re-roots its paths for the native TetraVox.

## 2026-10-22 — `JobDetail.output_dir`: the one folder a job's results live in

`GET /api/jobs/{id}` gains `output_dir` (string or null): the folder the desktop's folder buttons
open. The `dir` artifact the runner registered, else the folder `POST /api/plan/{kind}` names for
the job's own spec (so a queued or running job is answered too; a flex or ex/mEx search whose run
name the runner picks has none until it reports), else the directory of the job's first registered
file. null when there is no single folder, when it does not exist yet, or when it is outside the
project. Resolved by `tit/server/job_outputs.py` over the plan route's own resolver
(`tit.server.routes.plan.plan_jobs`). Additive and optional: `JobDetail.required` is unchanged, and
the list route and `/ws/jobs` statuses do not carry it.

## 2026-10-26 — routes and fields no client reads are removed

Breaking for a caller of the removed routes; the desktop, the agent plugin and `tit` itself call
none of them (the desktop reruns a job with `POST /api/jobs`). Removed paths:
`GET /api/catalog/electrode-overlays`, `GET /api/catalog/ex-runs/{run}/results`,
`GET /api/catalog/subject-info`, `GET /api/schema/{name}` (`GET /api/schema` stays),
`POST /api/jobs/{id}/rerun`, `GET`/`PUT`/`DELETE /api/viewer/compositions[/{name}]`,
`GET`/`PUT`/`DELETE /api/viewer/presets[/{name}]`, `GET /api/files/csv` and
`GET /api/scene/volume-legend`; the undeclared `POST /api/view/args` is gone too. Removed schemas:
`ElectrodeOverlay`, `ViewerComposition`, `ViewerPreset`. `GET /api/scene/manifest`'s `volumes[]`
loses its required `legend_url` (it named the removed volume-legend route). Config schema: `RegionConfig`
loses `surface`, `msh2cortex_path` and `gm_mesh`, and the `Surface` enum `$def` goes with them —
the region exporter never read them, so a config without them runs exactly as before; a submitted
config that still carries one is refused as an unknown key.

## 2026-10-26 — config descriptions follow the tit.calc envelope API

Description text only; no field, type, default, enum value or route changes. Regenerated
`contracts/generated/config.schema.json` and `contracts/generated/openapi.json`: the `FieldPostproc`
docstring now says `DIR_TI_TANGENTIAL` is the maximum envelope over the directions in the surface
plane (it was the component "tangential to the surface", computed as `sqrt(TI_max^2 - TI_normal^2)`);
`MExConfig` names `tit.calc.envelope_max` as its scorer (it named `tit.calc.get_TI_vectors`, now
removed); `SimulationConfig`'s docstring lists `hf_power_density` among the optional field outputs
(W/m^3, from the run's own conductivities). `hf_power_density` is a new value in the free-text
`fields` list, not a schema enum.

## 2026-10-29 — `OptimizationCandidate.metrics` values are `number | null` in 3.1 syntax

`metrics.additionalProperties` was `{ type: number, nullable: true }`; `nullable` is an OpenAPI 3.0
keyword this 3.1 document ignores, so every null the server has always sent (an ex row's
`roi_p99_9` / `background_p95`) broke the contract. It is now `{ type: [number, 'null'] }`, which
is what the server sends and the desktop already reads (`schema.d.ts` is unchanged). Ex and mEx
candidates also carry two more metrics keys, `hf_focality` and `ti_selectivity` (null for flex
and for a `final_output.csv` without the columns); `metrics` is an open map, so no schema changes
for them. Regenerated `contracts/generated/openapi.json`.

## 2026-10-30 — field meshes by default; NIfTIs opt-in; `ViewLayer.mesh_field` declared

Config schema, regenerated from the dataclasses: `SimulationConfig.output_fields` is
`array | null` with default `null`, which the dataclass resolves to `["TI_max", "hf_peak",
"hf_sar"]` (`["hf_peak", "hf_sar"]` for `carrier_only`); `x-app-defaults.sim.output_fields`
is that list for the Simulator page (an agent config with `carrier_only` and no `output_fields`
is left to the dataclass). `map_to_vol`'s and `map_to_mni`'s descriptions now say what they do:
write one NIfTI per field, and its MNI copies (which need `map_to_vol`; a config with
`map_to_mni` and without `map_to_vol` is refused). A config without these keys still loads.
`openapi.yaml`: `SimulationDetail.fields` is described (mesh fields plus NIfTI fields) and
`ViewLayer.mesh_field` — already sent for analysis overlays — is declared, optional, for the
simulation field mesh too. Regenerated `contracts/generated/config.schema.json`,
`contracts/generated/openapi.json` and `desktop/src/renderer/api/schema.d.ts`. `SimulationDetail` gains `carrier_only` (boolean, the run record's; absent reads as false), which
the Analyzer uses to offer a carrier-only control its carrier fields only.


## 2026-10-30 — `hf_sar` is `hf_rms`; carrier metrics name their carrier field; mesh layers carry field labels

The saved field `hf_sar` is replaced by `hf_rms` (`sqrt(hf_power)`, V/m) wherever a field name is a
value: `SimulationConfig.output_fields` (default `["TI_max", "hf_peak", "hf_rms"]`,
`["hf_peak", "hf_rms"]` for `carrier_only`), `x-app-defaults.sim.output_fields`,
`SimulationDetail.fields`, `FsavgMapConfig.fields` and the analyzer/stats `field` strings. The
`OptimizationCandidate.metrics` key `hf_focality` is `hf_peak_focality` (still an open map, so no
schema change). The TetraVox scene's mesh layers gain `fields: {<name>: {label, units}}` for the
registered fields the mesh carries (`TI_{max}`, `HF_{rms}`, ...), which TetraVox's own `MeshLayer`
type defines; a TetraVox that does not know the block ignores it. Regenerated
`contracts/generated/config.schema.json`, `contracts/generated/openapi.json` and
`desktop/src/renderer/api/schema.d.ts`.

## 2026-10-30 — one central surface per run; `ViewLayer.visible_tags`

`ViewLayer` gains optional `visible_tags` (integer array): the tissue tags a `.msh` layer shows.
A simulation's scene now shows its field mesh `<TI|mTI>/mesh/<sim>_<TI|mTI>.msh` with
`visible_tags: [2, 1002]` (grey matter) instead of the `grey_<sim>_<TI|mTI>.msh` copy, which runs no
longer write; the TetraVox scene hides every other tissue with `tagStyle`. Absent shows every
tissue, as before. Config schema, regenerated: `SimulationConfig.map_to_surf` is described as
unused (the run always writes its central surface; still accepted so older configs load).
Regenerated `contracts/generated/config.schema.json`, `contracts/generated/openapi.json` and
`desktop/src/renderer/api/schema.d.ts`.

## 2026-10-31 — `SimulationConfig` loses `map_to_surf`, `tissues_in_niftis` and `open_in_gmsh`

The three fields changed nothing a run writes and are removed from the dataclass, so the
`SimulationConfig` schema (`additionalProperties: false`) no longer lists them and
`OptimizationCandidate` detail's `simulation_config` no longer carries them. A job config with
any of them is refused at submit as an unknown key; the `tit.sim` runner still ignores them in an
older `config.json`. Regenerated `contracts/generated/config.schema.json`,
`contracts/generated/openapi.json` and `desktop/src/renderer/api/schema.d.ts`.

## 2026-10-31 — `ViewSpec.freeview_args` removed

`ViewSpec` no longer has the deprecated `freeview_args` (required until now), kept for one release
after the 2026-09-03 removal of the Freeview launch routes; no client read it. `GET
/api/view/{kind}` returns `space`, `layers`, `scene` and the optional `cursor`.
`tit.viewspec.to_freeview_args` and `freeview_command` are deleted with it. Regenerated
`contracts/generated/openapi.json` and `desktop/src/renderer/api/schema.d.ts`.

## 2026-11-04 — `TractVisualConfig`, a fifth `blender` config

`PipelineConfig` gains `TractVisualConfig` (placeholder `x-tit-config: TractVisualConfig`): a
`blender` job with `_type: "TractVisualConfig"` renders a simulation's tractography outputs (stills,
web viewer, connectome figure; turntable and propagation videos opt-in). Additive: the other four
`blender` configs and every other kind are unchanged. The name is not `TractConfig` because that
`_type` belongs to `tit.tract`'s runner config. Regenerated `contracts/generated/config.schema.json`,
`contracts/generated/openapi.json` and `desktop/src/renderer/api/schema.d.ts`.

## 2026-11-05 — `TractVisualConfig` gains `views`, `quality` and `thalamocortical_sequence`; `GET /api/catalog/simulations/{name}/networks`

Additive. `views` (empty: all three stills), `quality` (`final`, the previous behaviour, or `preview`)
and `thalamocortical_sequence` (false) reproduce the previous renders when absent. The new read lists a
simulation's `tract/*.trx` stems and rendered PNG and MP4 files for the Visual exporter's Networks tab.
Regenerated `contracts/generated/config.schema.json`, `contracts/generated/openapi.json` and
`desktop/src/renderer/api/schema.d.ts`.

## 2026-11-05 — `tract` job kind and `/api/tract/*`

`JobKind`, `PipelineKind` and `JobGroupRequest.kind` gain `tract`; `PipelineConfig` gains `TractConfig` (registered in
`CONFIG_CLASS_REGISTRY`, placeholder `x-tit-config: TractConfig`); `Selection.kind` gains `edges`
with a `pairs` field. New paths `GET /api/tract/{manifest,edges,streamlines,masks,rankings}` and
`POST /api/tract/mask`, new schemas `TractManifest`, `TractRegion`, `TractEdge(s)`,
`TractMaskRequest`, `TractMask(s)`, `TractRanking(s)` and `TractRankingMontage`, and the `TVSL1`
binary format (`tit/scene/tvsl.py`). Additive: every other kind and route is unchanged, a client that
ignores `tract` sees nothing new. Regenerated `contracts/generated/config.schema.json`,
`contracts/generated/openapi.json` and `desktop/src/renderer/api/schema.d.ts`.

## 2026-11-05 — `PreprocessConfig` plans tractography

`PreprocessConfig` gains `run_tractography`, `tractography_atlas` and `tractography_seeds`;
`TractConfig` gains `skip_existing`. A `pre` group with the flag gains a `tract` job tagged `G7`.
Additive: absent means no such stage. Regenerated `contracts/generated/config.schema.json`,
`contracts/generated/openapi.json` and `desktop/src/renderer/api/schema.d.ts`.

## 2026-11-05 — One network definition in the render, presets, connections

`TractVisualConfig` gains `selection` (a `Selection` of kind `edges`), `preset` and `overrides`; `views` accepts
`posterior`. `TargetConfig.top_n` may be `null`, every montage of the run. New `GET /api/tract/presets` and
`GET /api/tract/connections`, with `TractPreset(s)` and `TractConnection(s)`. `SimulationNetworks` gains
`assessed` and `has_edges`. `POST /api/plan/blender` returns `resolved.network_setup` for a selection. Additive:
absent fields reproduce the previous render. Behaviour that moves: a render's `will_overwrite` and an assess's
`will_overwrite` now name their own files rather than the folder. Regenerated
`contracts/generated/config.schema.json`, `contracts/generated/openapi.json` and
`desktop/src/renderer/api/schema.d.ts`.

## 2026-11-06 — One network run can render several colours

`TractVisualConfig` gains `extra_metrics` (default empty, so a config without it renders `metric` alone, as before); a repeat of a
colour is refused. `resolved.planned_outputs` names each colour's files. `network.json` gets one `colours` entry per colour, each with a config
that renders that colour alone. Regenerated `contracts/generated/config.schema.json`, `contracts/generated/openapi.json` and
`desktop/src/renderer/api/schema.d.ts`.

## 2026-11-06 — A network's render is a dated folder of its own

A tract render's `output_dir` is `networks/<datetime>/`, so its plan never overwrites; `POST /api/plan/blender` loses
`resolved.replaced_outputs`. `SimulationNetworks.renders[]` gains required `label`, what to call the folder; `network`
stays the folder's name. `network.json`, `TractVisualConfig` and `Selection` are unchanged. A stored config now renders
in a new folder unless it names `output_dir`. Regenerated `contracts/generated/openapi.json` and
`desktop/src/renderer/api/schema.d.ts`.

## 2026-11-06 — A network from the user's own file; the thalamocortical sequence is gone

`TractVisualConfig` loses `thalamocortical_sequence`, `prune_keep_fraction` and `label_regions`, and gains
`own_network`; `AssessConfig` gains `own_network`. New `GET` and `POST /api/tract/own` (a file body, refused with
a 422 and the reason) with `TractOwnNetworks`, `TractOwnNetwork` and `TractOwnChecks`. `SimulationNetworks` gains
`own_assessed`. A `TractVisualConfig` with a key it does not have is now refused at `-m tit.blender` as at
`POST /api/jobs`, which corrects the entry below: a `network.json` written earlier carries the removed fields, so
it no longer re-renders and its network is rendered again from the form. Regenerated
`contracts/generated/config.schema.json`, `contracts/generated/openapi.json` and
`desktop/src/renderer/api/schema.d.ts`.

## 2026-11-05 — A network's render is one figure, and its numbers are in network.json

`TractVisualConfig` loses `views` and `region_labels` and gains `export_blend`; `width` and `height` are the
figure's and default to 3200. `overrides` no longer takes `title`, `caption`, `views` or `region_labels`, and
`resolved.network_setup.values` no longer holds them: an old `overrides` with one of these keys is refused. Other
removed fields in a stored config are ignored, as any unknown key is, and an older folder's `network.json` renders
the new form. `POST /api/plan/blender` gains `resolved.planned_outputs` and, with `export_blend`,
`resolved.blend_size_mb`. `SimulationNetworks.renders[]`: `kind` gains `scene`, for `network.blend`; `view` is
empty for a colour's figure and a scene, and `colour` empty for a scene. Regenerated
`contracts/generated/config.schema.json`, `contracts/generated/openapi.json` and
`desktop/src/renderer/api/schema.d.ts`.

## 2026-11-05 — A network's outputs are one folder

`TractVisualConfig` gains `keep_bundle`. `POST /api/plan/blender` names `networks/<network>` and returns
`resolved.replaced_outputs`. `SimulationNetworks.renders[]` gains `network`, `colour` and `view`, read from
`visual_exports/sub-<id>/<sim>/networks/`. The flat layout of the earlier entry today never shipped.

## 2026-11-07 — Guide labels default to `tvsc`; a guide's cortex and the labels on it have no `gii`

`GET /api/guide/labels` documents `format` as `tvsc` or `gii`, default `tvsc`, where it claimed `gii` only. A packaged
`gm` part and a labels payload aligned to it are `tvsc` only, and `format=gii` on them is a 404 naming what is packaged; the
scene routes keep both formats and write `gii` on request. Labels on a whole cortex use `TVSC1` flags bit1
(`tit/scene/tvsc.py`): the surface's first and last vertex in place of its positions; a bit-clear payload reads as before.
On the MNI guide `atlases[].aligned_to` is `gm` for a cortical label volume, whose `kind` stays `subcortical`. Regenerated
`contracts/generated/openapi.json` and `desktop/src/renderer/api/schema.d.ts`.

## 2026-11-06 — `use_gpu` on QSIPrep settings and preferences

`QSIPrepSettings`, `QSIPrepConfig` and `QSIPrepPreferences` gain optional `use_gpu` (default
`false`), which runs eddy on the GPU; `GET /api/surfer-settings` always returns it, as it does for
QSIRecon. Regenerated `contracts/generated/config.schema.json`, `contracts/generated/openapi.json`
and `desktop/src/renderer/api/schema.d.ts`.

## 2026-11-07 — QSIPrep 26.1.1 and QSIRecon 26.0.1 are the default image tags

`QSIPrepSettings.image_tag` and `QSIPrepConfig.image_tag` default to `26.1.1`, and `QSIReconSettings.image_tag` and `QSIReconConfig.image_tag` to `26.0.1`. No field is added or removed, and a saved or explicit tag still applies. Regenerated `contracts/generated/config.schema.json`, `contracts/generated/openapi.json` and `desktop/src/renderer/api/schema.d.ts`.

## 2026-12-17 — `ExConfig.min_electrode_distance`

`ExConfig` gains optional `min_electrode_distance` (mm, default `0.0` = off; finite and >= 0, else
422 at validation). `POST /api/plan/ex` adds `resolved.search_space.min_electrode_distance_applied`
(bool; `PlanResolved.search_space` is an open object, so the schema does not change). When it is
`true`, `n_combinations` counts after the filter, from the electrode positions in the leadfield.
When the distance is set and the positions cannot be read (no file yet, being written, not in the
subject's own `leadfields/`, no positions recorded), the plan answers 200 with the unfiltered count,
`false` and a warning, so a pipeline whose leadfield step runs first still plans. A distance that
leaves no montage answers 200 with `n_combinations: 0` and the runner's refusal as a warning. The
ex runner's `run_config.json` always records `min_electrode_distance_mm` (`0.0` when off).
Regenerated `contracts/generated/config.schema.json`, `contracts/generated/openapi.json` and
`desktop/src/renderer/api/schema.d.ts`.

## 2026-12-17 — `GET /api/catalog/tissue-analysis`

New path `GET /api/catalog/tissue-analysis?subject=<id>` (`tit/catalog.py::tissue_analysis`):
`TissueAnalysis` with the subject's tissue-analysis folder, `record` (`tissue_analysis.json` as
`tit/pre/tissue_analyzer.py` writes it, `TissueRecord`; `null` when absent or unreadable),
`figure`, `thickness_map`, `table` (`tissue_analysis.csv`; absolute paths or `null`) and
`legacy_figures` (`Artifact[]`, the PNGs of the earlier one-folder-per-tissue layout). Each tissue's
`histogram` has equal bins up to the 99.5th percentile and `beyond`, the count above the last edge.
404 for an unknown subject. New schemas
`TissueAnalysis`, `TissueRecord`, `TissueResult`, `TissueThickness`. Additive; no existing path
changes. Regenerated `contracts/generated/openapi.json` and `desktop/src/renderer/api/schema.d.ts`.

## 2026-12-17 — `GET /api/jobs/{id}/artifacts` lists the job's `output_dir`

`JobOutputs.folder` is the job's `output_dir` (the folder `GET /api/jobs/{id}` names) when there is
one, else the folder of the registered artifacts as before. A pre-processing stage registers no
artifact, so its Artifacts tab listed nothing; it now lists its stage folder, and DICOM conversion's
stage folder (`PlanJob.output_dir`, G1) is `sub-<id>/`, which holds the `anat/`, `dwi/` and `fmap/`
it writes. Hidden files (`.DS_Store`, `._*`) are no longer listed. No schema changes; the operation description in `contracts/generated/openapi.json` and
`desktop/src/renderer/api/schema.d.ts` was regenerated.

## 2026-12-17 — Listing routes leave out hidden names

Every route that lists files or folders from disk leaves out names starting with `.` (Finder's
`.DS_Store`, `._*` AppleDouble files, dot-folders; `tit.paths.is_hidden`): `/api/catalog/subjects`
(a `sourcedata/sub-<id>/` holding only hidden files no longer makes a sourcedata-only subject),
`/api/catalog/subjects/{id}`, `rois`, `leadfields`, `reports`, `freehand`, `analyses`, `group`,
`group/stats/{name}`, `atlases`, `/api/viewer/candidates`, `/api/viewer/tree`, `/api/viewer/scenes`,
and the artifact events `tit.jobs.events.emit_new_artifacts` registers (analyzer, group statistics,
Blender). Simulations, EEG nets, notebooks, flex/ex run artifacts and job artifacts already did. No
schema changes; nothing regenerated.

## 2026-12-22 — QSIPrep 26.2.0 is the default image tag

`QSIPrepSettings.image_tag` and `QSIPrepConfig.image_tag` default to `26.2.0` (was `26.1.1`). No field is added or removed, and a saved or explicit tag still applies. Regenerated `contracts/generated/config.schema.json`, `contracts/generated/openapi.json` and `desktop/src/renderer/api/schema.d.ts`.

## 2026-12-22 — `NilearnConfig` loses `atlas_name` and `selected_regions`

The Nilearn slice PDF draws no atlas outlines, so both fields are removed and a config that still names one is refused as an unknown key. Regenerated `contracts/generated/config.schema.json`, `contracts/generated/openapi.json` and `desktop/src/renderer/api/schema.d.ts`.

## 2026-12-22 — `flex_pareto` is `flex_multi_threshold`

The `JobKind` value, `FlexConfig.mode` value and group kind `flex_pareto` become `flex_multi_threshold`; `FlexConfig.pareto` becomes `multi_threshold`, its `$defs` entry `ParetoSweepConfig` becomes `MultiThresholdConfig`, and `x-app-defaults` follows. A request with a former name is refused with a 422. Stored job records, proposals and `flex_meta.json` files with the former names are read and served under the new ones. Regenerated `contracts/generated/config.schema.json`, `contracts/generated/openapi.json` and `desktop/src/renderer/api/schema.d.ts`.

## 2026-12-23 — Descriptions say what the configs accept

No field changes. An EEG net name is accepted with or without `.csv` (`Montage.eeg_net`, `LeadfieldConfig.eeg_net`, `ForwardConfig.eeg_net`), `FlexConfig.anisotropy_type` and `AnalyzerConfig.tissue_type` list the values the runner takes, and other values are refused with a 422. `POST /api/plan/{kind}` answers a name no folder can have with a 422 (was a 500), and a relative `FlexConfig.output_folder` is a run under the subject's `flex-search/`. Regenerated `contracts/generated/config.schema.json`, `contracts/generated/openapi.json` and `desktop/src/renderer/api/schema.d.ts`.

## 2026-12-24 — A measured network is an analysis

`GET /api/catalog/analyses` also lists the white-matter networks the `tract` job's assess stage measured in a simulation, named `tract__<network>`, with a new optional `Analysis.network` (`name`, `pairs`, `n_streamlines`, `metrics`). `csv` is empty for one assessed before the per-connection table existed. Additive. Regenerated `contracts/generated/openapi.json` and `desktop/src/renderer/api/schema.d.ts`.

## 2026-12-27 — `GET /api/tract/connections` takes a `network`

A network's tract run measures only that network, so it no longer leaves the every-edge table this route read. The new optional query parameter `network` answers with that network's connections from its own table; without it the route needs a whole-tractogram run made after the simulation and the tractography last changed, and its 404 says whether it is missing or out of date. `SimulationNetworks.has_edges` says whether there is such a run, and the `AssessConfig` and `TractVisualConfig` descriptions say what measures what. Additive. Regenerated `contracts/generated/config.schema.json`, `contracts/generated/openapi.json` and `desktop/src/renderer/api/schema.d.ts`.

One added response field, the same day: each `SimulationNetworks.assessed` entry has `current`, a boolean, false when the simulation or the tractography changed since the network was measured.

Text only, the same day: `networks` leaves out an outdated `all`, a `network` measured before it had a table answers with its own pairs or 404, the `Selection` description reserves the name `all`, and `TractVisualConfig` says top edges are drawn from `all.trx`.
