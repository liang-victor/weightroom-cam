"""The Training Log: every Session, Set and Rep, kept in a local SQLite file."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from pathlib import Path

import numpy as np

from weightroom_cam.depth import DepthCalibration
from weightroom_cam.report import RepMetrics, SetReport
from weightroom_cam.reps import Rep

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY,
    started_at TEXT NOT NULL,
    standing_height REAL NOT NULL,
    depth_line REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS sets (
    id INTEGER PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES sessions(id),
    started_at TEXT NOT NULL,
    weight_kg REAL,
    rack_height REAL NOT NULL,
    threshold REAL NOT NULL,
    units TEXT NOT NULL,
    mm_per_px REAL,
    clip TEXT,
    bar_paths TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reps (
    set_id INTEGER NOT NULL REFERENCES sets(id),
    number INTEGER NOT NULL,
    eccentric_start INTEGER, eccentric_end INTEGER,
    concentric_start INTEGER, concentric_end INTEGER, bottom INTEGER,
    max_fraction REAL, reached_depth INTEGER, time_at_depth_s REAL,
    eccentric_s REAL, concentric_s REAL,
    mean_concentric_velocity REAL, peak_concentric_velocity REAL,
    peak_concentric_acceleration REAL, peak_force_n REAL,
    PRIMARY KEY (set_id, number)
);
"""

# Store numpy numbers as plain SQL numbers, not as raw bytes.
sqlite3.register_adapter(np.int64, int)
sqlite3.register_adapter(np.int32, int)
sqlite3.register_adapter(np.float64, float)
sqlite3.register_adapter(np.float32, float)
sqlite3.register_adapter(np.bool_, bool)

_REP_FIELDS = [f.name for f in fields(Rep)]
_METRIC_FIELDS = [f.name for f in fields(RepMetrics) if f.name != "rep"]


@dataclass(frozen=True)
class LoggedSession:
    id: int
    started_at: datetime
    calibration: DepthCalibration


@dataclass(frozen=True)
class LoggedSet:
    id: int
    session_id: int
    started_at: datetime
    weight_kg: float | None
    clip: Path | None
    report: SetReport


class TrainingLog:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.executescript(_SCHEMA)

    def start_session(self, calibration: DepthCalibration, started_at: datetime | None = None) -> int:
        with self._db:
            cursor = self._db.execute(
                "INSERT INTO sessions (started_at, standing_height, depth_line) VALUES (?, ?, ?)",
                (
                    (started_at or datetime.now()).isoformat(),
                    calibration.standing_height,
                    calibration.depth_line,
                ),
            )
        return cursor.lastrowid

    def save_set(
        self,
        session_id: int,
        report: SetReport,
        *,
        started_at: datetime | None = None,
        clip: Path | None = None,
    ) -> int:
        with self._db:
            cursor = self._db.execute(
                "INSERT INTO sets (session_id, started_at, weight_kg, rack_height, threshold, units,"
                " mm_per_px, clip, bar_paths) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    session_id,
                    (started_at or datetime.now()).isoformat(),
                    report.weight_kg,
                    report.rack_height,
                    report.threshold,
                    report.units,
                    report.mm_per_px,
                    str(clip) if clip else None,
                    json.dumps(report.bar_paths),
                ),
            )
            set_id = cursor.lastrowid
            columns = ["set_id", "number", *_REP_FIELDS, *_METRIC_FIELDS]
            for number, metrics in enumerate(report.reps, 1):
                values = [set_id, number, *asdict(metrics.rep).values()]
                values += [getattr(metrics, name) for name in _METRIC_FIELDS]
                self._db.execute(
                    f"INSERT INTO reps ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})",
                    values,
                )
        return set_id

    def sessions(self) -> list[LoggedSession]:
        rows = self._db.execute(
            "SELECT id, started_at, standing_height, depth_line FROM sessions ORDER BY started_at DESC"
        )
        return [
            LoggedSession(id_, datetime.fromisoformat(at), DepthCalibration(standing, line))
            for id_, at, standing, line in rows
        ]

    def sets(self, session_id: int) -> list[LoggedSet]:
        rows = self._db.execute(
            "SELECT id, started_at, weight_kg, rack_height, threshold, units, mm_per_px, clip, bar_paths"
            " FROM sets WHERE session_id = ? ORDER BY started_at",
            (session_id,),
        ).fetchall()
        return [self._set_from_row(session_id, row) for row in rows]

    def _set_from_row(self, session_id: int, row: tuple) -> LoggedSet:
        set_id, at, weight, rack, threshold, units, mm_per_px, clip, paths = row
        rep_rows = self._db.execute(
            f"SELECT {', '.join(_REP_FIELDS + _METRIC_FIELDS)} FROM reps WHERE set_id = ? ORDER BY number",
            (set_id,),
        )
        reps = []
        for values in rep_rows:
            rep = Rep(*values[: len(_REP_FIELDS)])
            metrics = dict(zip(_METRIC_FIELDS, values[len(_REP_FIELDS) :]))
            metrics["reached_depth"] = bool(metrics["reached_depth"])
            reps.append(RepMetrics(rep=rep, **metrics))
        report = SetReport(
            rack_height=rack,
            threshold=threshold,
            units=units,
            mm_per_px=mm_per_px,
            weight_kg=weight,
            reps=reps,
            bar_paths=[[tuple(p) for p in path] for path in json.loads(paths)],
        )
        return LoggedSet(
            set_id, session_id, datetime.fromisoformat(at), weight, Path(clip) if clip else None, report
        )
