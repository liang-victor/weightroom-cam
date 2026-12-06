"""Settings from an optional `weightroom-cam.toml`; command-line flags win."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, fields, replace
from pathlib import Path

from weightroom_cam.depth import DEFAULT_DEPTH_THRESHOLD
from weightroom_cam.scale import STANDARD_PLATE_MM

CONFIG_FILE = "weightroom-cam.toml"


@dataclass(frozen=True)
class Config:
    threshold: float = DEFAULT_DEPTH_THRESHOLD
    mm_per_px: float | None = None  # set to skip measuring scale from the plate
    plate_diameter_mm: float = STANDARD_PLATE_MM
    camera: int = 0
    exposure: float | None = None
    clips: bool = True
    data_dir: str = "data"


def load_config(path: Path = Path(CONFIG_FILE)) -> Config:
    """Read `path` if it exists; unknown keys are an error, to catch typos."""
    if not path.exists():
        return Config()
    values = tomllib.loads(path.read_text())
    known = {f.name for f in fields(Config)}
    unknown = set(values) - known
    if unknown:
        raise ValueError(f"Unknown setting(s) in {path}: {', '.join(sorted(unknown))}")
    return replace(Config(), **values)


def with_overrides(config: Config, **flags) -> Config:
    """Apply command-line flags that were actually given (not None)."""
    return replace(config, **{k: v for k, v in flags.items() if v is not None})
