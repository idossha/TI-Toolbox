"""``GET``/``PUT /api/settings`` (v1).

Two files, read-modify-write with an atomic replace on every write:

- ``telemetry.json`` (user-level config dir, unchanged schema/location --
  ``tit.telemetry.load_config``/``save_config``) for ``telemetry.{consented,
  enabled}``. ``consented`` maps to the existing ``consent_shown`` field
  (has the user been asked, regardless of answer); ``enabled`` is the
  existing field of that name.
- ``code/ti-toolbox/config/settings.json`` (project-level, new in v1 --
  no prior file covered this shape) for ``panels`` (replaces
  ``extensions.json``'s ``{"extensions": {name: bool}}`` with a plain enabled
  list), ``theme`` and ``agent_auto_submit``. A retired key an older file still
  carries (``image_tag``, ``allow_unsafe_overrides``) is never read back.
"""

from __future__ import annotations

import json
import os
import time
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from tit import telemetry
from tit.paths import get_path_manager

router = APIRouter()

_SETTINGS_FILENAME = "settings.json"
_DEFAULTS: dict[str, Any] = {
    "panels": [],
    "theme": "system",
}

_VALID_THEMES: frozenset[str] = frozenset({"system", "light", "dark"})

# Every `PanelId` in `desktop/src/renderer/pages/panels/_shared.ts` -- kept in
# sync manually since panels are a renderer-only concept the server has no
# other source of truth for. An unknown id here would silently never appear
# in the nav (`app/registry.ts`), so it is rejected rather than persisted.
_VALID_PANELS: frozenset[str] = frozenset(
    {
        "source",
        "cluster-permutation",
        "nifti-group-average",
        "nilearn-visuals",
        "visual-exporter",
        "caps",
    }
)


def _project_settings_path() -> str:
    return os.path.join(get_path_manager().config_dir(), _SETTINGS_FILENAME)


def _load_project_settings() -> dict[str, Any]:
    path = _project_settings_path()
    if not os.path.isfile(path):
        return dict(_DEFAULTS)
    try:
        with open(path) as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return dict(_DEFAULTS)
    return {**_DEFAULTS, **data}


def _save_project_settings(data: dict[str, Any]) -> None:
    path = _project_settings_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    # Unique per call (pid + monotonic ns), not a fixed ".tmp" name -- two
    # concurrent PUTs no longer race each other's os.replace (ra_14 finding 14).
    tmp = f"{path}.tmp-{os.getpid()}-{time.monotonic_ns()}"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


class Telemetry(BaseModel):
    """``contracts/openapi.yaml``'s ``Telemetry``."""

    consented: bool = Field(
        description="has the user been asked, whatever they answered"
    )
    enabled: bool


class Settings(BaseModel):
    """``contracts/openapi.yaml``'s ``Settings`` -- the whole document GET returns and PUT takes."""

    telemetry: Telemetry
    panels: list[str] = Field(
        description=(
            "enabled optional panels (Source, Cluster Permutation, NIfTI Group Average, "
            "Nilearn Visuals, 3D Visual Exporter, EEG Caps)"
        )
    )
    theme: Literal["system", "light", "dark"]
    agent_auto_submit: bool = Field(
        default=False,
        description=(
            "let an AI agent (created_by agent) queue jobs without the user's approval; off "
            "means it must propose them (/api/proposals)"
        ),
    )


def agent_auto_submit() -> bool:
    """Project setting: may an agent submit jobs directly? Off (the default) means it proposes."""
    return _load_project_settings().get("agent_auto_submit") is True


def _read_settings() -> dict[str, Any]:
    tconf = telemetry.load_config()
    project = _load_project_settings()
    return {
        "telemetry": {
            # The host's TIT_NO_TELEMETRY already answers the question the app would ask.
            "consented": tconf.consent_shown or telemetry.opted_out_by_env(),
            "enabled": tconf.enabled,
        },
        # Panel ids no longer known are dropped rather than handed out. `subject-info` was a
        # panel until it was deleted on 2026-09-05, and any project whose settings.json still
        # names it got a document back that `PUT` then refused with 422 -- so the Settings page,
        # which is a read-modify-write of exactly this document, could not save at all. `GET`
        # must never return something `PUT` would reject. `quick-notes` was retired the same way
        # on 2026-10-21: its toggle gated nothing, and the drawer is always available.
        "panels": [p for p in project.get("panels", []) if p in _VALID_PANELS],
        "theme": project.get("theme", "system"),
        "agent_auto_submit": project.get("agent_auto_submit") is True,
    }


@router.get(
    "/api/settings", summary="Server/project settings and app-level preferences"
)
def get_settings() -> Settings:
    return Settings.model_validate(_read_settings())


def _validate_theme(theme: Any) -> str:
    if theme not in _VALID_THEMES:
        raise HTTPException(
            status_code=422,
            detail=f"theme must be one of {sorted(_VALID_THEMES)}, got {theme!r}",
        )
    return theme


def _validate_panels(panels: Any) -> list[str]:
    if not isinstance(panels, list) or not all(isinstance(p, str) for p in panels):
        raise HTTPException(status_code=422, detail="panels must be a list of strings")
    unknown = sorted(set(panels) - _VALID_PANELS)
    if unknown:
        raise HTTPException(
            status_code=422,
            detail=f"unknown panel id(s) {unknown}; known panels: {sorted(_VALID_PANELS)}",
        )
    return panels


def _validate_telemetry(telemetry_body: Any) -> dict[str, Any]:
    """The ``telemetry`` object of a PUT: only JSON booleans, so ``"false"`` never means on."""
    if telemetry_body is None:
        return {}
    if not isinstance(telemetry_body, dict):
        raise HTTPException(status_code=422, detail="telemetry must be an object")
    for key in ("enabled", "consented"):
        if key in telemetry_body and not isinstance(telemetry_body[key], bool):
            raise HTTPException(
                status_code=422,
                detail=f"telemetry.{key} must be true or false, got {telemetry_body[key]!r}",
            )
    return telemetry_body


@router.put("/api/settings", summary="Replace server/project settings")
def put_settings(body: dict[str, Any]) -> Settings:
    # Validate everything before changing anything: a 422 leaves telemetry as it was.
    telemetry_body = _validate_telemetry(body.get("telemetry"))
    project_settings = {
        "panels": _validate_panels(body.get("panels", [])),
        "theme": _validate_theme(body.get("theme", "system")),
        # Absent (an older client) is off: the safe direction for a permission.
        "agent_auto_submit": body.get("agent_auto_submit") is True,
    }
    # The app sends the whole document back for any change, so an unanswered question must
    # survive a theme change: only a new value or an explicit "consented" is an answer.
    # set_enabled marks the question answered and sends the one-time opt-in event.
    now = _read_settings()["telemetry"]
    enabled = telemetry_body.get("enabled", now["enabled"])
    if enabled != now["enabled"] or (
        telemetry_body.get("consented") and not now["consented"]
    ):
        telemetry.set_enabled(enabled)

    _save_project_settings(project_settings)
    return Settings.model_validate(_read_settings())
