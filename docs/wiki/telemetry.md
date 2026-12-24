---
layout: wiki
title: Telemetry and privacy
permalink: /wiki/telemetry/
---

TI-Toolbox can send opt-in usage telemetry to help maintainers understand feature adoption and
failures. This page lists the current payload and controls; [Troubleshooting]({{ site.baseurl }}/wiki/troubleshooting/)
explains what to include when you deliberately send a diagnostic report.

## Consent and controls

Telemetry is **off by default**. Events are sent only when the user-level `enabled` preference is
true; the adjacent `consent_shown` value records whether the choice has been presented. The
supported controls update both values together.

- The application asks once, the first time a project opens: **Share usage data** or **No thanks**.
  Closing the question is not an answer; nothing is sent and it asks again at the next start.
- Change the answer at any time in **Settings ▸ Project ▸ Telemetry ▸ Send anonymous usage data**. The
  choice applies to every project opened by that user, from the next job or notebook kernel that
  starts: each process reads the setting once, so a job already running may still send its
  completion event.
- From the scientific Python environment, consent can be recorded explicitly with
  `from tit.telemetry import set_enabled; set_enabled(True)`. The `consent_prompt_cli()` helper
  asks once only when a caller invokes it in an interactive terminal; non-interactive input does
  not opt in. Use `set_enabled(False)` to withdraw consent.
- Set `TIT_NO_TELEMETRY=1` (also `true` or `yes`, case-insensitive) to suppress sending
  regardless of the saved preference. It takes effect when it is set in the environment that
  starts TI-Toolbox — for example the shell you run the command-line launcher from — which passes
  it into the container. A desktop app opened from the Dock, Start menu or a file manager does not
  see shell variables, so desktop users should use the Settings toggle instead. On macOS you can
  also run `launchctl setenv TIT_NO_TELEMETRY 1` in Terminal (it lasts until the Mac restarts),
  then quit and reopen TI-Toolbox. A container that is already running keeps the environment it
  was created with: quitting the app stops and removes it, so the next launch creates one with the
  variable; when a launch offers to attach to a running container, choose **Recreate**.

The preference and a random per-install client UUID live in `telemetry.json`:

| Environment | Location |
|---|---|
| macOS | `~/.config/ti-toolbox/telemetry.json` |
| Linux | `${XDG_CONFIG_HOME:-~/.config}/ti-toolbox/telemetry.json` |
| Windows | `%APPDATA%\ti-toolbox\telemetry.json` |
| Running container | `/root/.config/ti-toolbox/telemetry.json`, mounted from the host |

The file is written with owner read/write permissions (`0600`). It persists across projects and
container restarts. Deleting it creates a new random client UUID and returns telemetry to its
disabled, not-yet-answered state.

## Data sent

Every event contains:

| Field | Meaning |
|---|---|
| `client_id` | Random 32-character UUID generated for this installation; it is not derived from an account or device identifier |
| event name | Operation category such as `sim_ti`, `flex_search`, `analysis`, `pre_fastsurfer`, `stats_comparison`, or a Blender export |
| `tit_version` | Installed TI-Toolbox version |
| `os_name` | Host OS normalized to `darwin`, `linux`, `windows`, or `unknown` |
| `os_version` | Host OS release |
| `platform` | Host CPU architecture normalized to values such as `x86_64` or `arm64` |
| `interface` | Where the work came from: `gui` (a job started in the app), `agent` (a job an AI assistant submitted or proposed), `api` (a job submitted through the Python job API) or `cli` (anything run outside a job, such as a script or notebook) |
| `channel` | `release`, or `development` when TI-Toolbox runs from a source checkout or on a CI machine |

Tracked operations send a `start` event and then a `success`, `error` or `cancelled` event. Their
event-specific fields are:

| Field | When present | Meaning |
|---|---|---|
| `status` | Every operation event | `start`, `success`, `error`, or `cancelled` |
| `run_id` | Every operation event | Random UUID joining one start event to its completion event |
| `duration_s` | Every completion event | Rounded wall-clock duration in seconds |
| `error_type` | Error | Exception class name |
| `error_detail` | Error | Exception message trimmed to 80 characters after slash-prefixed path text is replaced with `<path>` and subject identifiers (`sub-<id>`, "subject <id>"), data-file names, email and network addresses, and montage, simulation and participant names are removed |
| `error_fingerprint` | Error | First 16 hexadecimal characters of a hash over the exception type, final traceback location (file basename, function, line), and sanitized detail |

When a job in the application ends, the server also sends one `job` event. It is the only record of
a job that was cancelled or stopped by the system, for example for lack of memory:

| Field | Meaning |
|---|---|
| `job_kind` | Kind of job, such as `sim`, `flex`, `pre` or `analyzer` |
| `status` | `success`, `error`, `cancelled`, or `lost` |
| `error_type` | On error: `exit_<code>`, `signal_<number>`, `interrupted`, or an internal error category |
| `run_id`, `interface`, `duration_s` | As above; `run_id` is the job's random id |

Starting the application sends one `gui_launch` event, and the first opt-in sends one
`telemetry_opt_in` event; both carry only the fields every event has. Current operation categories
cover TI/mTI simulation; flex, exhaustive and multipolar optimization and leadfields; individual and
group analysis; preprocessing and its CHARM, FastSurfer, FreeSurfer, DICOM, QSIPrep, QSIRecon and
tissue-analysis stages; tractography and network targets; EEG forward models and fsaverage
projection; statistics; and montage, region, vector, subcortical and network exports.

The payload contains no dedicated field for a project path or name, subject identifier, directory
tree, scientific result, montage, electrode position, ROI, stimulation parameter, hostname,
username, Python version, or full traceback. Error events do include the short detail described
above; it is not the full message or traceback, but free-form exception text can contain context,
and the sanitizer specifically replaces slash-prefixed path text and subject identifiers of the
forms `sub-<id>` and "subject <id>", data-file names, email and network addresses, and montage,
simulation and participant names. A name in any other form is not detected.

Events are posted to Google Analytics 4. No IP-address field is included in the JSON payload;
Google necessarily receives the network connection and may derive approximate geographic
location under its GA4 processing. See Google's
[Measurement Protocol documentation](https://developers.google.com/analytics/devguides/collection/protocol/ga4)
for that service's processing terms.

GA4 keeps event data for 14 months. Events are also exported to a BigQuery dataset located in the US
and to private backup copies of it, which are kept without an expiry date.

## Delivery behavior

Ordinary sends run in a background daemon thread with a five-second network timeout. Completion
and error events wait briefly for that sender so they are less likely to disappear when a worker
exits. Network, DNS, TLS, or service failures are dropped and never turn a scientific operation
into a failure.

The implementation and tests are the final authority for the payload:
[`tit/telemetry.py`](https://github.com/idossha/TI-toolbox/blob/main/tit/telemetry.py) and
[`tests/test_telemetry.py`](https://github.com/idossha/TI-toolbox/blob/main/tests/test_telemetry.py).

## Network calls that are not telemetry

These happen whether or not telemetry is on:

- **TI-Toolbox update check** — the installed desktop app asks GitHub for the latest TI-Toolbox
  release at start and every 12 hours while it is open (sooner after a failed check). Setting `TIT_UPDATE_CHECK=0` in the environment that starts the app turns
  it off.
- **TetraVox** — the desktop app asks GitHub for the latest TetraVox release and downloads it when
  it installs or updates the viewer (first launch, **Settings ▸ Viewer**).
- **The Docker image** — pulled from Docker Hub when the matching image is not on your machine.
- **The AI assistant** — only if you use it: your assistant talks to its own provider, and the
  plugin fetches documentation and source from GitHub when there is no local checkout.
