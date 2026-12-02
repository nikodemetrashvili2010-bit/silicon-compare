import csv
import hashlib
import io
import json
import math
from dataclasses import dataclass
from pathlib import Path


class InputError(ValueError):
    pass


# The first four CSV fields identify a point, independently of its units.
KEY_FIELDS = ("metric", "condition", "group", "item")
UNITS = {
    "Hz": ("Hz", 1), "kHz": ("Hz", 1e3),
    "MHz": ("Hz", 1e6), "GHz": ("Hz", 1e9),
    "s": ("s", 1), "ms": ("s", 1e-3), "us": ("s", 1e-6),
    "ns": ("s", 1e-9), "ps": ("s", 1e-12),
    "V": ("V", 1), "mV": ("V", 1e-3), "uV": ("V", 1e-6),
    "A": ("A", 1), "mA": ("A", 1e-3), "uA": ("A", 1e-6),
    "W": ("W", 1), "mW": ("W", 1e-3), "uW": ("W", 1e-6),
    "ohm": ("ohm", 1), "kohm": ("ohm", 1e3),
    "1": ("1", 1),
}
Key = tuple[str, str, str, str]


@dataclass(frozen=True)
class Prediction:
    value: float
    unit: str


@dataclass(frozen=True)
class Reading:
    key: Key
    device: str
    repeat: str
    value: float | None
    resolution: float | None
    status: str


def read_csv(path, required, optional=()):
    path = Path(path)
    blob = path.read_bytes()
    try:
        reader = csv.DictReader(io.StringIO(blob.decode("utf-8-sig")), strict=True)
        headers = reader.fieldnames or []
        if len(headers) != len(set(headers)):
            raise InputError(f"{path.name}: duplicate column names")
        missing = set(required) - set(headers)
        extra = set(headers) - set(required) - set(optional)
        if missing:
            raise InputError(f"{path.name}: missing columns {', '.join(sorted(missing))}")
        if extra:
            raise InputError(f"{path.name}: unknown columns {', '.join(sorted(extra))}")
        rows = []
        for row in reader:
            label = f"{path.name}, line {reader.line_num}"
            if None in row or any(value is None for value in row.values()):
                raise InputError(f"{label}: wrong number of fields")
            row = {key: value.strip() for key, value in row.items()}
            rows.append((label, row))
    except (UnicodeError, csv.Error) as exc:
        raise InputError(f"{path.name}: invalid UTF-8 CSV: {exc}") from exc
    if not rows:
        raise InputError(f"{path.name}: no data rows")
    return rows, {"name": path.name, "sha256": hashlib.sha256(blob).hexdigest()}


def number(value, label):
    try:
        result = float(value)
    except ValueError as exc:
        raise InputError(f"{label}: expected a number, got {value!r}") from exc
    if not math.isfinite(result):
        raise InputError(f"{label}: numbers must be finite")
    return result


def key_for(row, label):
    for name in KEY_FIELDS:
        if not row[name]:
            raise InputError(f"{label}: {name} is empty")
    return tuple(row[name] for name in KEY_FIELDS)


def unit_for(row, label):
    try:
        return UNITS[row["unit"]]
    except KeyError as exc:
        raise InputError(f"{label}: unsupported unit {row['unit']!r}") from exc


def scaled(value, scale, label):
    result = number(value, label) * scale
    if not math.isfinite(result):
        raise InputError(f"{label}: value overflows after unit conversion")
    return result


def load_predictions(path):
    rows, provenance = read_csv(path, (*KEY_FIELDS, "value", "unit"))
    predictions = {}
    for label, row in rows:
        key = key_for(row, label)
        if key in predictions:
            raise InputError(f"{label}: duplicate prediction {key}")
        unit, scale = unit_for(row, label)
        value = scaled(row["value"], scale, label)
        if unit == "Hz" and value <= 0:
            raise InputError(f"{label}: frequency must be positive")
        predictions[key] = Prediction(value, unit)
    # A group comparison needs a common dimension.
    dimensions = {}
    for key, point in predictions.items():
        group = key[:3]
        if group in dimensions and dimensions[group] != point.unit:
            raise InputError(f"{group}: prediction group mixes incompatible units")
        dimensions[group] = point.unit
    return predictions, provenance


def load_measurements(path, predictions):
    required = (*KEY_FIELDS, "device", "repeat", "value", "unit")
    rows, provenance = read_csv(path, required, ("resolution", "status"))
    readings, seen = [], set()
    for label, row in rows:
        key = key_for(row, label)
        if key not in predictions:
            raise InputError(f"{label}: no prediction for {key}")
        if not row["device"] or not row["repeat"]:
            raise InputError(f"{label}: device and repeat must be present")
        identity = (row["device"], row["repeat"], key)
        if identity in seen:
            raise InputError(f"{label}: duplicate reading {identity}")
        seen.add(identity)
        unit, scale = unit_for(row, label)
        if predictions[key].unit != unit:
            raise InputError(f"{label}: measurement and prediction units are incompatible")
        status = row.get("status") or "ok"
        if status not in ("ok", "overflow", "invalid"):
            raise InputError(f"{label}: unknown status {status!r}")
        resolution = None
        if row.get("resolution"):
            resolution = scaled(row["resolution"], scale, label)
            if resolution < 0:
                raise InputError(f"{label}: resolution must be nonnegative")
        value = None
        if status == "ok":
            value = scaled(row["value"], scale, label)
            if unit == "Hz" and value <= 0:
                raise InputError(f"{label}: frequency must be positive")
        readings.append(Reading(key, row["device"], row["repeat"], value, resolution, status))
    return readings, provenance


def load_metadata(path):
    if path is None:
        return {"source": "unspecified"}, None
    path = Path(path)
    blob = path.read_bytes()
    try:
        data = json.loads(blob.decode("utf-8-sig"))
    except (UnicodeError, ValueError) as exc:
        raise InputError(f"{path.name}: invalid metadata JSON") from exc
    if not isinstance(data, dict):
        raise InputError("metadata must be a JSON object")
    allowed = {"design", "source", "prediction_revision", "submitted_revision", "firmware_revision", "notes"}
    if set(data) - allowed:
        raise InputError(f"unknown metadata fields: {', '.join(sorted(set(data) - allowed))}")
    if any(not isinstance(value, str) for value in data.values()):
        raise InputError("metadata values must be strings")
    if data.get("source", "unspecified") not in ("synthetic", "silicon", "fpga", "bench", "unspecified"):
        raise InputError("source must be synthetic, silicon, fpga, bench, or unspecified")
    data.setdefault("source", "unspecified")
    return data, {"name": path.name, "sha256": hashlib.sha256(blob).hexdigest()}
