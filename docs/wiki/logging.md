---
layout: wiki
title: Logging
permalink: /wiki/logging/
---

Where TI-Toolbox writes its logs, and how the `tit` logger behaves in your own scripts.

## Where are the logs

- **Per-run logs** — pre-processing and the optimizers write their own log files to
  `derivatives/ti-toolbox/logs/sub-<id>/` in your project.
- **Job consoles** — each job's full console is `code/ti-toolbox/jobs/<id>/stdout.log`; the job's
  **Raw log** tab shows all of it. The folder button beside a console opens the job's results
  folder (**Open output folder**), or the job's own folder when it has no results folder
  (**Open job folder**). Finished job records older than 30 days, or beyond the newest 200, are
  deleted when the server starts (see [Jobs]({{ site.baseurl }}/wiki/jobs/)).
- **The desktop app's own log** — `main.log`: on macOS `~/Library/Logs/TI-Toolbox/main.log`, on
  Windows `%APPDATA%\ti-toolbox-desktop\logs\main.log`, on Linux
  `${XDG_CONFIG_HOME:-~/.config}/ti-toolbox-desktop/logs/main.log`.
- **The container** — `--status` and `--logs` of the
  [command-line launcher]({{ site.baseurl }}/installation/bash-cli/#stop-or-check-a-session).

## Logging in your own scripts

Importing `tit` sets up the `tit` logger with a stdout handler at INFO level, so no setup is needed. These helpers of `tit.logger` change that:

| Function | Purpose |
|----------|---------|
| `setup_logging(level)` | Set the log level |
| `add_file_handler(log_file)` | Also write a named logger to a file |
| `add_stream_handler(logger_name, level)` | Attach a stdout handler |
| `get_file_only_logger(name, log_file)` | Return a standalone logger that writes only to a file |

### `setup_logging(level)`

Call it only to change the log level. It removes the handlers already attached, so add yours after it:

```python
from tit.logger import add_stream_handler, setup_logging

setup_logging("DEBUG")
add_stream_handler("tit", "DEBUG")
```

### `add_file_handler(log_file, level, logger_name)`

```python
from tit.logger import add_file_handler

fh = add_file_handler("/path/to/run.log", level="DEBUG", logger_name="tit")
```

- Creates the parent directory if needed
- Opens the file in append mode
- Returns the `FileHandler`, so you can remove it when a run is finished:

```python
import logging
logging.getLogger("tit").removeHandler(fh)
```

### `get_file_only_logger(name, log_file)`

```python
from tit.logger import get_file_only_logger

logger = get_file_only_logger("tit.analyzer.roi", "/path/to/roi.log")
```

Returns a logger with `propagate = False` that writes exclusively to the given file. Useful for per-ROI or per-subject log isolation.

## Log Format

All file handlers use the same format:

```
2025-06-05 23:10:26 | INFO | tit.analyzer | Mesh analyzer initialized successfully
```

Fields: timestamp, level, logger name, message.

### Log Levels

- **DEBUG**: Detailed diagnostic information (file handlers default to this)
- **INFO**: General progress information
- **WARNING**: Potentially problematic situations
- **ERROR**: Serious problems
- **CRITICAL**: Fatal errors
