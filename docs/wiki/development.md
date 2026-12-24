---
layout: wiki
title: Development and testing
permalink: /wiki/development/
---

This page is for people who change TI-Toolbox or build on it: what the pieces are, where each
kind of change goes, how to run the toolbox from a source checkout, and how to test what you
changed. To use the toolbox, follow the [quick start]({{ site.baseurl }}/installation/) instead.

In the checkout, `CONTRIBUTING.md` owns contributor setup and pull requests,
`docs/dev/ARCHITECTURE.md` the system's rules, and `docs/dev/TESTING.md` the test strategy and
the release gate. This page is the map; those files have the detail.

## What the pieces are {#pieces}

Docker runs the science; the host runs the interface. One repository holds all of it:

| Piece | Where | What it is |
| --- | --- | --- |
| Desktop app | `desktop/` | Electron. The main process (`desktop/src/main/`) finds Docker, starts the container, opens the native viewer and checks for updates. The renderer (`desktop/src/renderer/`, React and TypeScript) is the interface; the container serves a built copy of it. |
| Server | `tit/server/` | FastAPI, inside the container. HTTP routes in `tit/server/routes/`, job and system events over WebSockets. |
| Wire contract | `contracts/` | `openapi.yaml` and `events.schema.json` describe every request, response and event. The renderer's TypeScript types are generated from them. |
| Science core | `tit/` | The `tit` Python package: pre-processing (`tit/pre`), simulation (`tit/sim`), optimisation (`tit/opt`), analysis (`tit/analyzer`), statistics (`tit/stats`) and jobs (`tit/jobs`). The server, scripts and notebooks all call it. |
| Image | `container/blueprint/` | The Docker recipe: SimNIBS 4.6, FastSurfer with its checkpoints, the built interface, and `tit`. |
| Launchers | `loader.sh`, `loader.py`, `docker-compose.yml` | Two spellings of one command-line launcher; both read the same Compose file the app uses. |
| Documentation | `docs/` | This website (Jekyll; the guide is `docs/wiki/*.md`), the Python API pages (`docs/api_mkdocs/`) and the developer documents (`docs/dev/`). |
| Agent plugin | `agent-plugin/` | Skills and MCP servers for AI coding assistants; see [Agent plugin]({{ site.baseurl }}/wiki/agent-plugin/). |

[How the app is built]({{ site.baseurl }}/wiki/desktop-app/) follows one launch from the Overview
to a running container, and [Python environment]({{ site.baseurl }}/wiki/python_env/) explains
`simnibs_python`, where `tit` runs.

## Where to change what {#where-to-change-what}

| To change | Edit | Then check with |
| --- | --- | --- |
| A screen of the app | `desktop/src/renderer/pages/<page>/` | `npm run dev`, then `npm run typecheck`, `npm run lint` and `npx vitest run` in `desktop/` |
| Docker control, windows, updates, the native viewer | `desktop/src/main/` | The same, plus the hidden Electron tests |
| A route, a request or a response | `tit/server/routes/` and `contracts/openapi.yaml` | `npm run gen` in `desktop/` regenerates `contracts/generated/` and the TypeScript types; commit them with the change. `dev/contracts_check.py` checks that nothing generated drifted and that the live server covers the contract |
| A simulation, optimisation or analysis | `tit/sim/`, `tit/opt/`, `tit/analyzer/`, `tit/pre/`, `tit/stats/` | Host pytest, then the numerical tests in the container |
| What is installed in the image | `container/blueprint/Dockerfile.ti-toolbox` | [Build a development image](#build-a-development-image) |
| A launcher flag | `loader.sh` and `loader.py` together: they take the same flags | `--print-config` from both |
| The guide or this website | `docs/wiki/*.md` | `bash docs/serve.sh`, then open `http://127.0.0.1:4000/` |

Python edits under `tit/` reload in a development container; changes to Python dependencies,
system packages or the entrypoint need a new image.

## Source setup {#source-setup}

Install git and Docker. Python loaders need Python 3.11+; desktop/frontend development
needs Node.js 22.12+. Keep the source revision and Docker image paired.

### Select a source revision

Choose the release tag paired with your image, or `main` once the change you need is merged:

```bash
TIT_SOURCE_REF=v3.2.0
git clone --branch "$TIT_SOURCE_REF" git@github.com:idossha/TI-toolbox.git TI-Toolbox
cd TI-Toolbox
git rev-parse HEAD
```

Record the printed commit for reproducibility. Run the following commands inside this checkout;
its root `loader.py` uses the selected source without installing a different package revision.

### Load the matching image

Set the image reference supplied with your selected source revision. For the current pairing:

```bash
TIT_IMAGE=idossha/ti-toolbox:v3.2.0
docker pull "$TIT_IMAGE"
docker image inspect "$TIT_IMAGE" --format {% raw %}'{{json .RepoTags}}'{% endraw %}
```

For offline testing, load a supplied archive with
`docker load --input /path/to/supplied-image.tar`. Keep the checkout paired with its designated
image; similar version numbers do not guarantee matching code.

## Develop from source

Use the [source setup](#source-setup) to pair your checkout and image. In `desktop/`, run:

```bash
npm ci
npm run dev
```

This builds and opens the Electron welcome Overview, with the full sidebar visible and
project tools disabled until you open a project. Type a project path or use **Browse**, then
open it. No `.env.dev` file or running container is needed to see the welcome screen; Docker
is needed when opening the project. Use **Switch project** in Overview to choose another
directory. The current project is retained if you cancel or the destination fails validation;
a confirmed switch stops its container and jobs, then loads the new project's data.

Rerun `npm run dev` after UI changes. It tests the desktop experience without packaging an
installer. `npm run dev:launcher` remains an alias; no separate launcher command is needed.
New desktop development sessions mount this checkout and enable server reload. Attach retains
the existing container's configuration.

Optional defaults can go in `desktop/.env.dev` (copy `.env.dev.example`) or your shell:

| Variable              | Default                                                                         | Meaning                                                                                                                                                            |
| --------------------- | ------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `TIT_DEV_PROJECT_DIR` | Last project in desktop; required for web mode unless supplied with `--project` | Prefills the desktop project field; selects the browser development project.                                                                                       |
| `TIT_DEV_IMAGE_TAG`   | Root Compose image tag                                                          | Which `idossha/ti-toolbox:<tag>` to run.                                                                                                                           |
| `TIT_DEV_PORT`        | `8765`                                                                          | Preferred host port.                                                                                                                                               |
| `TIT_DEV_MOUNT_REPO`  | `1`                                                                             | **Web mode only:** mount the checkout and reload Python changes. Set `0` to test the image's baked Python package. Desktop development always mounts the checkout. |

For live renderer reload in a browser:

```bash
npm run dev:web -- --project /path/to/project  # open http://127.0.0.1:5173/
npm run dev:down -- --project /path/to/project # stop and remove that project's dev container
```

Closing Electron stops/removes its adopted container and exits the app. Browser-only
`dev:web` retains the container after the tab closes or Ctrl-C stops Vite; use `dev:down` to
stop it. The next browser launch asks Recreate or Attach again.

### Developer CLI and checkout location

There is one launcher for users and developers. `--dev [DIR]` changes only the *source* of the
server and renderer: your checkout is mounted over the image's `/ti-toolbox`, the server reloads
on Python edits, and the checkout's built renderer is served. Flags, port selection, container
naming, attach/recreate and stop semantics are identical with and without it, so `loader.sh`,
`loader.py`, Electron and the dev shims all address the same container.

```bash
bash loader.sh --dev --project /absolute/path/to/dataset       # this checkout
python3 loader.py --dev /absolute/path/to/TI-Toolbox --project /absolute/path/to/dataset
```

**The launcher files do not have to live inside the checkout.** Keep `loader.sh`/`loader.py` and
`docker-compose.yml` together in any convenient folder and name the checkout explicitly, either
with `--dev DIR` or with `TIT_DEV_REPO_DIR`. `TIT_DEV=1` (a bare `--dev`) means the launcher's own
checkout for `loader.py`; for `loader.sh`, `TIT_DEV=1` means the current directory and a bare
`--dev` the script's own directory. A `loader.py` outside the checkout runs the launcher of the
release it belongs to while the container runs the checkout's code; `TIT_SOURCE_REF=main` (or any
branch, tag or commit) selects another launcher revision.
There is no second, developer-only script: `--dev` is the whole difference.

`--dev` selects **source code**; `--project` selects **project data**. They are separate mounts.
Without `--project`, the launcher asks for the data directory. An explicit invalid checkout path
fails instead of silently using another source tree.

`--dev` builds the checkout's renderer itself when `desktop/out` is missing or older than
`desktop/src` (running `npm ci` first if `desktop/node_modules` is absent), printing one line
before it does; `TIT_DEV_NO_BUILD=1` skips that when another `npm run dev` owns the directory.
`--dev --web` gives Vite hot reload instead. **Attach** retains the existing container's mounts; choose
**Recreate** to apply a different checkout.

`--dev --build` builds the image and exits; `--dev --web` runs the selected checkout's
`npm run dev:web`. Pass `--no-mount-repo` to test the image's own code and interface, and
`--print-config` to print the resolved project, port, image, container name and URL without
touching Docker. Direct CLI starts use the adjacent YAML; `TIT_COMPOSE_FILE` can explicitly select
a different YAML file. The `--web`/npm development flow uses the YAML inside the selected checkout.

### Build a development image

The build recipe produces a local Docker image from the selected checkout:

```bash
container/blueprint/build.sh --tag idossha/ti-toolbox:dev
```

Run this command from the repository root; `container/blueprint/build.sh --help` lists its
options. The [release guide](https://github.com/idossha/TI-toolbox/blob/v3.2.0/docs/dev/RELEASING.md)
explains the image-build requirements.

Image builds are substantial and take longer under amd64 emulation on Apple Silicon. The
recipe installs SimNIBS 4.6, builds the UI in its own Node stage, and vendors FastSurfer with
its checkpoints. Build once for the source revision you intend to test, then reuse that image.

## Test your change {#choose-checks-that-prove-the-change}

| Check                                 | What it covers                                                                    |
| ------------------------------------- | --------------------------------------------------------------------------------- |
| Desktop types, lint and unit tests    | UI logic, types and code conventions                                              |
| Host Python tests                     | Server, jobs, configuration and path logic with heavy scientific libraries mocked |
| Container numerical tests             | Numerical behavior against real libraries                                         |
| Hidden Electron tests                 | Actual UI interactions against controlled mock services                           |
| Real workflow and packaged acceptance | Scientific outputs and the distributed app/image pairing                          |

From the repository root, after installing the contributor Python environment:

```bash
.venv/bin/python -m pytest tests/ -q --ignore=tests/numerical
python3 dev/documentation_policy.py
python3 dev/route_import_guard.py
.venv/bin/python dev/contracts_check.py   # builds the live app, which imports tit.calc: needs numba
```

`dev/documentation_policy.py` fails if a `docs/requirements` store appears (current behaviour
belongs in `docs/dev/`); `tests/test_documentation_policy.py` is its self-test.

From `desktop/`:

```bash
npm run typecheck
npm run lint
npx vitest run
```

For real numerical checks, use an existing development/test container with the checkout
mounted at `/ti-toolbox` (replace `<container>` with its actual name):

```bash
docker exec -w /ti-toolbox <container> simnibs_python -m pytest tests/numerical -q
```

Host pytest success does not establish scientific correctness: it mocks SimNIBS and several
other libraries. The host command excludes `tests/numerical` because that suite restores the real
libraries and is a separate container leg. Numerical test success also does not substitute for a
completed end-to-end simulation on representative data.

## Hidden UI tests and final build

Coordinate exclusive use of `/tmp/tit-e2e.lock` before running Playwright: tests share a mock
server and build output. From `desktop/`, run `TIT_E2E_OFFSCREEN=1 npm run e2e:quiet` under that
lock. The detailed testing guide in the checkout describes real-server credentials, scene
hooks and quiet-monitor limitations. An inconclusive visibility monitor is not a pass.

After tests, run `npm run build` from `desktop/` to restore the normal UI bundle. Release
acceptance additionally checks the actual packaged executable and matching scientific image;
a source build alone does not validate a release artifact.

## Run the server without Docker {#advanced-native-without-docker}

If you already have SimNIBS 4.6 installed on the host and `tit` installed into _its_
interpreter, you can run the server directly:

```bash
simnibs_python -m tit.server --project ~/datasets/000 --port 8765
```

It prints a `TIT_SERVER_TOKEN=` line; open `http://127.0.0.1:8765/auth/session?token=<that>`.

Use this for server development, not a first installation. What you lose,
because it comes from the image rather than from `tit`:

- **FastSurfer** segmentation — not installed by SimNIBS, and the pre-processing pipeline will
  say so rather than run it.
- **Blender / `bpy`** rendering for the montage visualiser.
- **The UI bundle and the viewer** — pass `--static-dir desktop/out/renderer` for a renderer build you produced
  yourself, or the server serves a "no UI bundle" page.
- **QSIPrep/QSIRecon** for diffusion, which are spawned as sibling containers and therefore
  need Docker anyway.

Use it for server development and for hosts where Docker is not available at all; for
everything else the container is the supported path.

## Automation and container configuration

The regular loaders accept `--existing attach|recreate` and `--container NAME` for an
explicit scripted choice. Without one, noninteractive launches refuse to reuse an existing
container. Use `--interactive` to prompt even when arguments are supplied. Attach retains
the selected container's image, project and mounts; Recreate uses the requested Compose
configuration and interrupts that container's jobs.

Each project gets a container named `ti-toolbox-<directory hash>-tit-1`, labelled
`tit.project` / `tit.host_project_dir`. The desktop and CLI derive the same identity;
`--status` and `--stop` locate the project through it. Use `--port` for a preferred host port;
the launcher selects the next free port when necessary. See `python3 loader.py --help`
for the complete option reference.

The CLI opens the desktop app by default. In a checkout, `--dev` uses the Electron in
`desktop/node_modules` (`npm ci` and `npm run build` in `desktop/`); without `--dev` the loader
resolves `TIT_ELECTRON_EXECUTABLE`, then a managed install under the user data directory, then
downloads and checksum-verifies the release build. A failure prints one line and falls back to
the browser; `--desktop` turns that fallback into an error and `--browser` skips it entirely.

For a Docker-free local API and frontend, run `npm run dev:host -- --project /path/to/project`
from `desktop/` after the host setup in `CONTRIBUTING.md`. Scientific tools must be installed
on the host.

### Windows development

Run Electron development from a Windows checkout with Node.js 22.12+, git and native Windows
project paths. Run browser developer loaders inside WSL2 with Docker integration enabled;
use WSL paths there. Do not mix WSL paths into native Electron configuration.

## Shared-host Docker access

Docker access grants control of the host and exposes container session tokens. On a shared
machine, other Docker users can inspect a TI-Toolbox token and access its local HTTP session
and project data. Do not give mutually untrusted accounts access to the same Docker engine.

## Apptainer and clusters

`container/blueprint/apptainer.def` builds a SIF from the release Docker image
(`idossha/ti-toolbox:v<version>`, stamped on each release), so the SIF has the image's software
unchanged; `apptainer_run.sh` runs it interactively, runs one command, or prints a Slurm template.
The runscript opens a shell instead of starting the HTTP job server, Electron's Docker controls
cannot launch a SIF, and viewing is the separate TetraVox app on the host. Workload validation is
required before offering this route for v3; confirm the cluster's container policy first. See
[the blueprint notes](https://github.com/idossha/TI-Toolbox/blob/main/container/blueprint/README.md#apptainer-recipe).
