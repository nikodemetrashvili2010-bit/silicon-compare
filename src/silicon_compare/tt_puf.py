"""Convert a tt-ro-puf capture to measurement CSV without discarding failed reads."""

import argparse
import csv
import hashlib
import io
import json
import math
import sys
from pathlib import Path

from .inputs import InputError, number
from .report import csv_text


def convert_capture(path, clock_hz=None):
    path = Path(path)
    blob = path.read_bytes()
    lines = blob.decode("utf-8-sig").splitlines()
    headers = [i for i, line in enumerate(lines) if line.startswith("# META ")]
    if len(headers) != 1:
        raise InputError("capture must contain exactly one # META JSON header")
    try:
        metadata = json.loads(lines[headers[0]][7:])
    except ValueError as exc:
        raise InputError("invalid capture metadata JSON") from exc
    if not isinstance(metadata, dict):
        raise InputError("capture metadata must be a JSON object")
    clock = number(str(clock_hz if clock_hz is not None else metadata.get("clk_hz_measured", "")), "reference clock")
    if clock <= 0:
        raise InputError("a measured reference clock is required; set clk_hz_measured or pass --clock-hz")
    window = metadata.get("window")
    if type(window) is not int or window not in (256, 512, 2048, 16384):
        raise InputError("unsupported or missing measurement window")
    if metadata.get("clk_sweep_hz"):
        raise InputError("clock sweep detected; split and calibrate each clock setting separately")
    # The SDK can print startup messages before measure_puf writes its header.
    body = lines[headers[0] + 1:]
    table = "\n".join(line for line in body if line.strip() and not line.startswith("#"))
    reader = csv.DictReader(io.StringIO(table), strict=True)
    required = {"run_id", "chip_id", "condition", "round", "arm", "idx", "count", "overflow", "clk_hz"}
    if not required.issubset(reader.fieldnames or []):
        raise InputError("capture is missing required columns")
    # Firmware rows carry the clock the SDK set, falling back to the request.
    row_clock = metadata.get("clk_hz_sdk") or metadata.get("clk_hz_requested")
    rows = []
    for row in reader:
        label = f"capture row {reader.line_num}"
        if None in row or any(value is None for value in row.values()):
            raise InputError(f"{label}: malformed CSV row")
        row = {key: value.strip() for key, value in row.items()}
        for field in ("run_id", "chip_id", "condition", "round"):
            if not row[field]:
                raise InputError(f"{label}: missing {field}")
        try:
            arm, item = int(row["arm"]), int(row["idx"])
            count, overflow = int(row["count"]), int(row["overflow"])
        except ValueError as exc:
            raise InputError(f"{label}: arm, idx, count and overflow must be integers") from exc
        if arm not in (0, 1, 2) or not 0 <= item < 16 or overflow not in (0, 1):
            raise InputError(f"{label}: invalid arm, index or overflow flag")
        if row_clock is None or number(row["clk_hz"], label) != row_clock:
            raise InputError(f"{label}: clock setting missing or clock sweep detected; check the capture header and calibrate each setting separately")
        status = "ok"
        if overflow or count >= 65536:
            status = "overflow"
        elif count <= 0:
            status = "invalid"
        frequency = count * clock / window
        if status == "ok" and not math.isfinite(frequency):
            raise InputError(f"{label}: frequency overflows")
        rows.append({
            "metric": "frequency", "condition": row["condition"],
            "group": "ABC"[arm], "item": str(item), "device": row["chip_id"],
            "repeat": row["run_id"] + ":" + row["round"],
            "value": frequency if status == "ok" else "", "unit": "Hz",
            "resolution": clock / window, "status": status,
        })
    if not rows:
        raise InputError("capture contains no readings")
    provenance = {"capture_name": path.name, "capture_sha256": hashlib.sha256(blob).hexdigest(),
                  "reference_clock_hz": clock, "clock_override": clock_hz is not None,
                  "capture_metadata": metadata}
    return rows, provenance


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture")
    parser.add_argument("--out", required=True, help="new measurement CSV path")
    parser.add_argument("--clock-hz", type=float, help="explicit measured reference clock override")
    args = parser.parse_args(argv)
    try:
        output = Path(args.out)
        sidecar = output.with_suffix(output.suffix + ".provenance.json")
        if output.exists() or sidecar.exists():
            raise InputError("output CSV or provenance sidecar already exists")
        rows, provenance = convert_capture(args.capture, args.clock_hz)
        output.parent.mkdir(parents=True, exist_ok=True)
        sidecar_text = json.dumps(provenance, indent=2, allow_nan=False) + "\n"
        created_output = False
        created_sidecar = False
        try:
            with sidecar.open("x", encoding="utf-8") as stream:
                created_sidecar = True
                stream.write(sidecar_text)
            with output.open("x", encoding="utf-8", newline="") as stream:
                created_output = True
                stream.write(csv_text(rows))
        except BaseException:
            if created_output:
                output.unlink()
            if created_sidecar:
                sidecar.unlink()
            raise
    except (InputError, OSError, UnicodeError, csv.Error, ValueError, OverflowError) as exc:
        print(f"tt-puf import: {exc}", file=sys.stderr)
        return 2
    print(f"Wrote {len(rows)} readings to {output}; original capture metadata saved in {sidecar}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
