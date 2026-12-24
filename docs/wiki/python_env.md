---
layout: wiki
title: Python environment
permalink: /wiki/python_env/
---

TI-Toolbox runs inside a container that wraps around SimNIBS. `simnibs_python` is SimNIBS's own
bundled interpreter, and it is where the `tit` package is installed — every simulation,
optimization and analysis runs under it.

Where you type Python — the **Notebooks** page, or `docker exec` into the container from your own
terminal — is shown on the [Scripting]({{ site.baseurl }}/wiki/notebooks/#example-workflow) page.
A run page's **Terminal** tab is a read-only job log, not a shell. Nothing is installed on your
host: the science needs SimNIBS, which is in the image.

If you want to add a package for a new feature, follow the steps below.

### Environment Management

| Task                    | Command                                   |
| ----------------------- | ----------------------------------------- |
| Check location          | `which simnibs_python`                    |
| List installed packages | `simnibs_python -m pip list`              |
| Install package         | `simnibs_python -m pip install <package>` |

### Key Points

- **Containerized Setup**: The environment is defined in
  `container/blueprint/Dockerfile.ti-toolbox`, with scientific dependency constraints in
  `container/blueprint/runtime-constraints.txt`. Scientific preparation uses SimNIBS 4.6
  with NumPy 2.3.5. Montage rendering runs pinned standalone Blender 4.4.3 in a background
  process with its own Python environment; do not install `bpy` into SimNIBS or downgrade
  scientific NumPy to satisfy Blender. See [Blender and 3D export]({{ site.baseurl }}/wiki/blender/).
  See the
  [full-net montage memory guidance]({{ site.baseurl }}/wiki/blender/)
  before allocating container resources.

- **Script executions**: Inside the container, run scripts with `simnibs_python script.py`, not `python`.

- **Installs do not survive the container**: `simnibs_python -m pip install <package>` installs into the running container only, and closing the app stops and removes that container — so the package is gone the next time you open the project, not only after an image rebuild. To keep it, add it to the Dockerfile and rebuild (`container/blueprint/build.sh`), or install it at the top of the notebook that needs it.

The `tit` imports and the `simnibs_python -m tit.<module> config.json` runners are listed on the
[Scripting page]({{ site.baseurl }}/wiki/notebooks/#example-workflow), which owns them.

## Logging inside `tit` {#logging-inside-tit}

[Logging]({{ site.baseurl }}/wiki/logging/#logging-in-your-own-scripts) lists the helpers a script uses. In the package itself:

- `tit/__init__.py` calls `setup_logging()` on import. It clears the `tit` logger's handlers, sets the level, sets `propagate = False` and silences third-party loggers (`matplotlib`, `PIL`) to `ERROR`. When the job runner sets `TIT_EVENTS_FILE`, it also attaches a JSON event handler to `tit` and `simnibs`; log records then share the job's ordered event stream with stage, progress, artifact and exit events.
- Library modules use `logging.getLogger("tit.your_module")`; the hierarchy propagates to whatever handlers are attached to `tit`.
- `__main__.py` modules (`simnibs_python -m tit.analyzer config.json`) use `print()` where output must reach the parent. The job runner captures stdout and stderr to the job log, and the desktop app streams it over the HTTP API (`tit.server`).
- Remove a file handler when a run completes, so file descriptors do not leak.

## SimNIBS 4.6 in the image {#simnibs-in-the-image}

The `atlas2subject(split_labels=True)` label misalignment is patched into the image at build time (`resources/atlas2subject/`); if you install SimNIBS 4.6 outside the container you get it unpatched. SimNIBS 4.6's own `np.nan_to_num(..., copy=None)` needs NumPy 2: the image ships NumPy 2.3.5 and runs it unmodified. In a SimNIBS environment whose NumPy was pulled below 2 (for example by `pip install bpy`), every MNI-space NIfTI warp fails with `ValueError: NoneType copy mode not allowed`.
