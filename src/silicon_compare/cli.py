import argparse
import math
import sys

from . import __version__
from .analysis import compare
from .inputs import InputError
from .report import write_report


def nonnegative(value):
    try:
        number = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected a nonnegative percentage") from exc
    if not math.isfinite(number) or number < 0:
        raise argparse.ArgumentTypeError("expected a finite, nonnegative percentage")
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(description="Compare circuit predictions with repeated hardware measurements.")
    parser.add_argument("predictions", help="prediction CSV")
    parser.add_argument("measurements", help="measurement CSV")
    parser.add_argument("--metadata", help="JSON describing the design, revisions and measurement origin")
    parser.add_argument("--out", required=True, help="new directory for the report")
    parser.add_argument("--max-error-percent", type=nonnegative, help="fail when a point's mean relative error exceeds this limit")
    parser.add_argument("--fail-on-warning", action="store_true", help="also fail on provenance and data warnings")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    try:
        result = compare(args.predictions, args.measurements, args.metadata, args.max_error_percent)
        output = write_report(result, args.out)
    except (InputError, OSError, ValueError, OverflowError) as exc:
        print(f"silicon-compare: {exc}", file=sys.stderr)
        return 2
    checks = result["checks"]
    print(f"Report: {output / 'report.html'}")
    print(f"Devices: {len(result['devices'])}; missing points: {checks['missing_points']}; excluded readings: {checks['excluded_readings']}")
    print(f"Data warnings: {len(result['warnings'])}; limit failures: {len(checks['threshold_failures'])}")
    return int(not checks["passed"] or (args.fail_on_warning and bool(result["warnings"])))
