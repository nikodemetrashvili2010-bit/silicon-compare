from collections import defaultdict
from statistics import correlation, mean, stdev

from . import __version__
from .inputs import KEY_FIELDS, load_measurements, load_metadata, load_predictions


def ranks(values):
    ordered = sorted(range(len(values)), key=values.__getitem__)
    result = [0.0] * len(values)
    start = 0
    while start < len(ordered):
        stop = start + 1
        while stop < len(ordered) and values[ordered[stop]] == values[ordered[start]]:
            stop += 1
        rank = (start + stop - 1) / 2 + 1
        for index in ordered[start:stop]:
            result[index] = rank
        start = stop
    return result


def correlate(left, right):
    if len(left) < 2 or len(set(left)) < 2 or len(set(right)) < 2:
        return None
    return correlation(left, right)


def spread(values):
    return 100 * (max(values) - min(values)) / mean(values)


def summarize(points):
    predicted = [point["predicted"] for point in points]
    measured = [point["mean"] for point in points]
    errors = [point["error"] for point in points]
    relative = [abs(point["error_percent"]) for point in points if point["error_percent"] is not None]
    result = {
        "mean_absolute_error": mean(abs(value) for value in errors),
        "mean_absolute_error_percent": mean(relative) if relative else None,
        "relative_error_points": len(relative),
        "pearson_r": correlate(predicted, measured),
        "spearman_r": correlate(ranks(predicted), ranks(measured)),
        "predicted_spread_percent": None,
        "measured_spread_percent": None,
        "spread_error_percentage_points": None,
    }
    if points[0]["unit"] == "Hz":
        result["predicted_spread_percent"] = spread(predicted)
        result["measured_spread_percent"] = spread(measured)
        result["spread_error_percentage_points"] = spread(measured) - spread(predicted)
    return result


def compare(prediction_path, measurement_path, metadata_path=None, max_error_percent=None):
    predictions, prediction_file = load_predictions(prediction_path)
    readings, measurement_file = load_measurements(measurement_path, predictions)
    metadata, metadata_file = load_metadata(metadata_path)
    warnings = []

    def warn(code, message):
        warnings.append({"code": code, "message": message})

    for field in ("design", "prediction_revision", "submitted_revision", "firmware_revision"):
        if not metadata.get(field, "").strip():
            warn("missing_provenance", f"Metadata field {field} was not provided.")
    if metadata["source"] == "unspecified":
        warn("unspecified_source", "The origin of the measurements was not declared.")
    before = metadata.get("prediction_revision")
    submitted = metadata.get("submitted_revision")
    if before and submitted and before != submitted:
        warn("revision_mismatch", "Prediction and submitted revisions differ. Layout equivalence needs a separate check.")

    batches = defaultdict(list)
    for reading in readings:
        batches[(reading.device, reading.key)].append(reading)
    devices = sorted({reading.device for reading in readings})
    points = []
    for device in devices:
        for key, prediction in sorted(predictions.items()):
            batch = batches[(device, key)]
            valid = [reading for reading in batch if reading.status == "ok"]
            excluded = len(batch) - len(valid)
            point = dict(zip(KEY_FIELDS, key))
            point.update({
                "device": device, "unit": prediction.unit, "predicted": prediction.value,
                "n": len(valid), "excluded": excluded, "mean": None, "sd": None,
                "error": None, "error_percent": None, "resolution": None,
            })
            label = f"{device} / {' / '.join(key)}"
            if excluded:
                statuses = sorted({reading.status for reading in batch if reading.status != "ok"})
                warn("excluded_readings", f"{label}: excluded {excluded} reading(s), status {', '.join(statuses)}.")
            if not valid:
                warn("missing_point", f"{label}: no valid measurement.")
                points.append(point)
                continue
            values = [reading.value for reading in valid]
            observed = mean(values)
            error = observed - prediction.value
            resolution_known = all(reading.resolution is not None for reading in valid)
            resolution = max(reading.resolution for reading in valid) if resolution_known else None
            point.update({
                "mean": observed, "sd": stdev(values) if len(values) > 1 else None,
                "error": error,
                "error_percent": 100 * error / abs(prediction.value) if prediction.value else None,
                "resolution": resolution,
            })
            if prediction.value == 0:
                warn("zero_reference", f"{label}: percentage error is undefined for a zero prediction.")
            if resolution and 0 < abs(error) < resolution:
                warn("below_resolution", f"{label}: mean error is smaller than the supplied single-reading resolution ({resolution:g} {prediction.unit}).")
            points.append(point)

    grouped = defaultdict(list)
    for point in points:
        grouped[(point["device"], point["metric"], point["condition"], point["group"])].append(point)
    groups = []
    for identity, members in sorted(grouped.items()):
        complete = all(point["n"] for point in members)
        group = dict(zip(("device", "metric", "condition", "group"), identity))
        group.update({
            "unit": members[0]["unit"], "expected": len(members),
            "matched": sum(point["n"] > 0 for point in members),
            "complete": complete, "summary": summarize(members) if complete else None,
        })
        groups.append(group)

    threshold_failures = []
    if max_error_percent is not None:
        for point in points:
            error = point["error_percent"]
            if point["n"] and (error is None or abs(error) > max_error_percent):
                threshold_failures.append({field: point[field] for field in ("device", *KEY_FIELDS, "error_percent")})
    missing = sum(point["n"] == 0 for point in points)
    excluded = sum(point["excluded"] for point in points)
    return {
        "schema_version": 1, "tool_version": __version__, "metadata": metadata,
        "files": {"predictions": prediction_file, "measurements": measurement_file, "metadata": metadata_file},
        "devices": devices, "points": points, "groups": groups, "warnings": warnings,
        "checks": {"missing_points": missing, "excluded_readings": excluded,
                   "max_error_percent": max_error_percent, "threshold_failures": threshold_failures,
                   "passed": missing == 0 and excluded == 0 and not threshold_failures},
    }
