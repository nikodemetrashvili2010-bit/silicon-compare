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
    parser = argparse.ArgumentParser(
        description="Compare simulated values with bench readings and write an HTML report.",
        epilog="Example: python -m silicon_compare predictions.csv measurements.csv --out report",
    )
    parser.add_argument("predictions", help="CSV with one predicted value per item")
    parser.add_argument("measurements", help="CSV with one row per reading")
    parser.add_argument("--metadata", help="JSON file with the design revisions and where the readings came from")
    parser.add_argument("--out", required=True, help="write the report to a new folder with this name")
    parser.add_argument("--max-error-percent", type=nonnegative, help="flag items whose average reading misses the prediction by more than this percentage")
    parser.add_argument("--fail-on-warning", action="store_true", help="return exit code 1 if the report contains a warning")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    try:
        result = compare(args.predictions, args.measurements, args.metadata, args.max_error_percent)
        output = write_report(result, args.out)
    except (InputError, OSError, ValueError, OverflowError) as exc:
        print(f"silicon-compare: {exc}", file=sys.stderr)
        return 2
    checks = result["checks"]
    print(f"Open {output / 'report.html'}")
    print(f"Devices: {len(result['devices'])} | Missing items: {checks['missing_points']} | Excluded readings: {checks['excluded_readings']}")
    if result["warnings"]:
        print(f"Warnings: {len(result['warnings'])}. See Data checks in the report.")
    if args.max_error_percent is not None:
        print(f"Items failing the {args.max_error_percent:g}% limit: {len(checks['threshold_failures'])}")
    return int(not checks["passed"] or (args.fail_on_warning and bool(result["warnings"])))
