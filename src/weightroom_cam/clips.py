"""Video clip of each Set, for re-analysis and as future test footage."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np


class ClipRecorder:
    """Writes one clip per Set into `folder` (MPEG-4, named by start time)."""

    def __init__(self, folder: Path, fps: float) -> None:
        self.folder = folder
        self.fps = fps
        self._writer: cv2.VideoWriter | None = None
        self._path: Path | None = None

    @property
    def recording(self) -> bool:
        return self._writer is not None

    def start(self, preroll: Iterable[np.ndarray], started_at: datetime | None = None) -> None:
        preroll = list(preroll)
        if not preroll:
            return
        self.folder.mkdir(parents=True, exist_ok=True)
        stamp = (started_at or datetime.now()).strftime("%Y%m%d-%H%M%S")
        self._path = self.folder / f"set-{stamp}.mp4"
        n = 1
        while self._path.exists():
            n += 1
            self._path = self.folder / f"set-{stamp}-{n}.mp4"
        h, w = preroll[0].shape[:2]
        self._writer = cv2.VideoWriter(str(self._path), cv2.VideoWriter_fourcc(*"mp4v"), self.fps, (w, h))
        for image in preroll:
            self._writer.write(image)

    def write(self, image: np.ndarray) -> None:
        if self._writer is not None:
            self._writer.write(image)

    def stop(self) -> Path | None:
        if self._writer is None:
            return None
        self._writer.release()
        self._writer = None
        return self._path
