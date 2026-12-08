"""Bundle the repository's shared files into the package at build time.

The mazes and licence files live at the repository root, outside this
Python project. When building from the source tree, copy them into the
package (glomph/mazes, glomph/LICENSE). A source archive already holds
them inside the package, so building a wheel from it needs nothing more.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

SHARED = {
    "../assets/mazes": "glomph/mazes",
    "../assets/LICENSE": "glomph/mazes/LICENSE",
    "../LICENSE": "glomph/LICENSE",
}


class CustomBuildHook(BuildHookInterface):  # type: ignore[type-arg]
    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        root = Path(self.root)
        for source, target in SHARED.items():
            path = (root / source).resolve()
            if path.exists():
                build_data["force_include"][str(path)] = target
