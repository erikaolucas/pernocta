"""Builds the web app into wheels (ADR 0024 §8): `npm ci` and `npm run build` in `web/`,
and the bundle goes into the package at `pernocta/server/static/app/`. Building a wheel
needs Node.js; installing one doesn't. Editable installs (`uv sync`) skip it: a checkout
serves `web/dist` when it has been built."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class WebAppBuildHook(BuildHookInterface):  # type: ignore[type-arg]
    PLUGIN_NAME = "custom"

    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        if self.target_name != "wheel" or version == "editable":
            return
        web = Path(self.root) / "web"
        npm = shutil.which("npm")
        if npm is None:
            raise RuntimeError("building a wheel needs Node.js and npm, for the web app (web/)")
        for command in (["ci", "--ignore-scripts"], ["run", "build"]):
            subprocess.run([npm, *command], cwd=web, check=True)
        build_data["force_include"][str(web / "dist")] = "pernocta/server/static/app"
