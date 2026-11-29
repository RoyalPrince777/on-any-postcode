"""Read-only local GTFS stop discovery for the existing OAP Map Intelligence.

The operator supplies a licensed, unpacked regional feed. No network lookup,
private location storage, timetable routing or fare guarantee is provided here.
"""
from __future__ import annotations

import csv
import math
import os
from datetime import UTC, datetime
from pathlib import Path

_REQUIRED = ("stops.txt", "routes.txt", "trips.txt", "stop_times.txt")
_MAX_STOP_BYTES = 8 * 1024 * 1024
_MAX_STOPS = 100_000


def _root() -> Path | None:
    raw = os.environ.get("OAP_TRANSIT_GTFS_ROOT", "").strip()
    if not raw:
        return None
    root = Path(raw).expanduser()
    return root if root.is_absolute() and root.is_dir() else None


def _file(root: Path, name: str) -> Path:
    path = root / name
    if path.is_symlink() or not path.is_file() or path.stat().st_size <= 0:
        raise ValueError("transit_file_unavailable")
    return path


def status() -> dict[str, object]:
    """Report package presence only, never certify source or timetable validity."""
    root = _root()
    found = []
    if root is not None:
        for name in _REQUIRED:
            try:
                _file(root, name)
            except (OSError, ValueError):
                continue
            found.append(name)
    return {
        "component": "OAP Map Intelligence · local GTFS",
        "configured": root is not None,
        "required_files": len(_REQUIRED),
        "present_files": len(found),
        "package_present": len(found) == len(_REQUIRED),
        "source_authenticity_verified": False,
        "timetable_verified": False,
        "fare_verified": False,
        "live_departures_verified": False,
        "routing_ready": False,
    }


def stops(query: str, *, limit: int = 12) -> dict[str, object]:
    term = " ".join(query.split()).casefold()
    if not 2 <= len(term) <= 100 or not 1 <= limit <= 20:
        raise ValueError("invalid_transit_stop_query")
    root = _root()
    if root is None:
        raise RuntimeError("local_transit_dataset_unavailable")
    try:
        path = _file(root, "stops.txt")
        if path.stat().st_size > _MAX_STOP_BYTES:
            raise ValueError("regional_stop_file_too_large")
        matches = []
        scanned = 0
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if not {"stop_id", "stop_name", "stop_lat", "stop_lon"}.issubset(
                reader.fieldnames or ()
            ):
                raise ValueError("invalid_gtfs_stop_columns")
            for row in reader:
                scanned += 1
                if scanned > _MAX_STOPS:
                    raise ValueError("regional_stop_count_exceeded")
                name = (row.get("stop_name") or "").strip()
                stop_id = (row.get("stop_id") or "").strip()
                if not name or not stop_id or term not in name.casefold():
                    continue
                if row.get("location_type") not in (None, "", "0", "1"):
                    continue
                try:
                    lat, lon = float(row["stop_lat"]), float(row["stop_lon"])
                except (TypeError, ValueError):
                    continue
                if not (math.isfinite(lat) and math.isfinite(lon)
                        and -90 <= lat <= 90 and -180 <= lon <= 180):
                    continue
                if len(matches) < limit:
                    matches.append({
                        "stop_id": stop_id[:120], "name": name[:160],
                        "latitude": lat, "longitude": lon,
                    })
    except (OSError, UnicodeError, csv.Error, ValueError) as exc:
        raise RuntimeError("local_transit_dataset_invalid_or_unavailable") from exc
    return {
        "source": "operator_supplied_local_gtfs", "stops": matches,
        "count": len(matches), "rows_scanned": scanned,
        "read_at": datetime.now(UTC).isoformat(),
        "source_authenticity_verified": False,
        "timetable_verified": False, "fare_verified": False,
        "live_departures_verified": False, "routing_ready": False,
        "stores_user_location": False,
    }
