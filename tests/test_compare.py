import csv
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from silicon_compare.analysis import compare
from silicon_compare.inputs import InputError
from silicon_compare.report import render_html, write_report


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.predictions = self.root / "predictions.csv"
        self.measurements = self.root / "measurements.csv"
        self.metadata = self.root / "metadata.json"
        self.metadata.write_text(json.dumps({
            "design": "test fixture", "source": "synthetic",
            "prediction_revision": "rev1", "submitted_revision": "rev1",
            "firmware_revision": "capture1",
        }), encoding="utf-8")
        self.predicted = [self.prediction("0", 100), self.prediction("1", 200)]
        self.measured = [self.reading("0", 110), self.reading("1", 220)]
        self.save()

    def prediction(self, item, value, **updates):
        return {"metric": "frequency", "condition": "nominal", "group": "A", "item": item,
                "value": value, "unit": "Hz", **updates}

    def reading(self, item, value, **updates):
        return {**self.prediction(item, value), "device": "die1", "repeat": "1", **updates}

    def write_csv(self, path, rows):
        fields = dict.fromkeys(key for row in rows for key in row)
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(fields))
            writer.writeheader()
            writer.writerows(rows)

    def save(self):
        self.write_csv(self.predictions, self.predicted)
        self.write_csv(self.measurements, self.measured)

    def run_compare(self, limit=None):
        return compare(self.predictions, self.measurements, self.metadata, limit)

    def codes(self, result):
        return [warning["code"] for warning in result["warnings"]]

    def test_error_and_frequency_spread(self):
        result = self.run_compare()
        summary = result["groups"][0]["summary"]
        self.assertAlmostEqual(summary["mean_absolute_error_percent"], 10)
        self.assertAlmostEqual(summary["mean_absolute_error"], 15)
        self.assertAlmostEqual(summary["predicted_spread_percent"], 200 / 3)
        self.assertAlmostEqual(summary["spread_error_percentage_points"], 0)
        self.assertAlmostEqual(summary["spearman_r"], 1)
        self.assertTrue(result["checks"]["passed"])

    def test_convert_compatible_units(self):
        self.measured = [self.reading("0", 0.110, unit="kHz"), self.reading("1", 0.220, unit="kHz")]
        self.save()
        self.assertAlmostEqual(self.run_compare()["points"][0]["mean"], 110)

    def test_keep_devices_separate(self):
        self.measured += [self.reading("0", 90, device="die2"), self.reading("1", 180, device="die2")]
        self.save()
        result = self.run_compare()
        self.assertEqual(len(result["groups"]), 2)
        self.assertEqual([p["mean"] for p in result["points"]], [110, 220, 90, 180])

    def test_repeats_have_sample_sd(self):
        self.measured.append(self.reading("0", 130, repeat="2"))
        self.save()
        point = self.run_compare()["points"][0]
        self.assertEqual(point["mean"], 120)
        self.assertAlmostEqual(point["sd"], 2 ** 0.5 * 10)
        self.assertEqual(point["n"], 2)

    def test_single_reading_sd_is_undefined(self):
        self.assertIsNone(self.run_compare()["points"][0]["sd"])

    def test_missing_item_suppresses_group_summary(self):
        self.measured.pop()
        self.save()
        result = self.run_compare()
        self.assertEqual(result["checks"]["missing_points"], 1)
        self.assertIsNone(result["groups"][0]["summary"])
        self.assertFalse(result["checks"]["passed"])

    def test_missing_whole_group_is_visible(self):
        self.predicted.append(self.prediction("0", 90, group="B"))
        self.save()
        result = self.run_compare()
        self.assertEqual(result["groups"][1]["matched"], 0)
        self.assertFalse(result["checks"]["passed"])

    def test_overflow_is_excluded_and_fails_check(self):
        self.measured.append(self.reading("0", "", repeat="2", status="overflow"))
        self.save()
        result = self.run_compare()
        self.assertEqual(result["points"][0]["mean"], 110)
        self.assertEqual(result["checks"]["excluded_readings"], 1)
        self.assertFalse(result["checks"]["passed"])

    def test_duplicates_rejected(self):
        self.measured.append(dict(self.measured[0]))
        self.save()
        with self.assertRaisesRegex(InputError, "duplicate reading"):
            self.run_compare()

    def test_duplicate_predictions_rejected(self):
        self.predicted.append(dict(self.predicted[0]))
        self.save()
        with self.assertRaisesRegex(InputError, "duplicate prediction"):
            self.run_compare()

    def test_unknown_item_rejected(self):
        self.measured.append(self.reading("other", 5))
        self.save()
        with self.assertRaisesRegex(InputError, "no prediction"):
            self.run_compare()

    def test_incompatible_unit_rejected(self):
        self.measured[0]["unit"] = "ns"
        self.save()
        with self.assertRaisesRegex(InputError, "incompatible"):
            self.run_compare()

    def test_nan_infinity_and_negative_frequency_rejected(self):
        for value in ("NaN", "inf", "-inf", "-1", "0", "1e309"):
            with self.subTest(value=value):
                self.measured[0]["value"] = value
                self.save()
                with self.assertRaises(InputError):
                    self.run_compare()

    def test_unknown_column_rejected(self):
        self.measured[0]["resoluton"] = 1
        self.save()
        with self.assertRaisesRegex(InputError, "unknown columns"):
            self.run_compare()

    def test_duplicate_header_rejected(self):
        self.predictions.write_text("metric,metric\nfrequency,frequency\n", encoding="utf-8")
        with self.assertRaisesRegex(InputError, "duplicate column"):
            self.run_compare()

    def test_condition_must_match(self):
        self.measured[0]["condition"] = "hot"
        self.save()
        with self.assertRaisesRegex(InputError, "no prediction"):
            self.run_compare()

    def test_zero_voltage_has_no_percentage(self):
        self.predicted = [self.prediction("0", 0, metric="offset", unit="V")]
        self.measured = [self.reading("0", 1, metric="offset", unit="mV")]
        self.save()
        result = self.run_compare(5)
        self.assertIsNone(result["points"][0]["error_percent"])
        self.assertAlmostEqual(result["points"][0]["error"], 0.001)
        self.assertFalse(result["checks"]["passed"])

    def test_constant_vector_has_no_correlation(self):
        self.predicted[1]["value"] = 100
        self.save()
        summary = self.run_compare()["groups"][0]["summary"]
        self.assertIsNone(summary["pearson_r"])
        self.assertIsNone(summary["spearman_r"])

    def test_spearman_uses_average_ranks_for_ties(self):
        self.predicted = [self.prediction(str(i), value) for i, value in enumerate([1, 1, 3])]
        self.measured = [self.reading(str(i), value) for i, value in enumerate([2, 3, 4])]
        self.save()
        self.assertAlmostEqual(self.run_compare()["groups"][0]["summary"]["spearman_r"], 3 ** 0.5 / 2)

    def test_percent_error_uses_absolute_reference(self):
        self.predicted = [self.prediction("0", -2, metric="offset", unit="V")]
        self.measured = [self.reading("0", -1, metric="offset", unit="V")]
        self.save()
        self.assertEqual(self.run_compare()["points"][0]["error_percent"], 50)

    def test_revision_difference_is_warning(self):
        data = json.loads(self.metadata.read_text())
        data["submitted_revision"] = "rev2"
        self.metadata.write_text(json.dumps(data))
        self.assertIn("revision_mismatch", self.codes(self.run_compare()))

    def test_resolution_warning(self):
        self.measured[0]["resolution"] = 20
        self.save()
        self.assertIn("below_resolution", self.codes(self.run_compare()))

    def test_incomplete_resolution_is_not_reported_as_known(self):
        self.measured[0]["resolution"] = 20
        self.measured.append(self.reading("0", 111, repeat="2"))
        self.save()
        self.assertIsNone(self.run_compare()["points"][0]["resolution"])

    def test_hashes_cover_original_bytes(self):
        result = self.run_compare()
        self.assertEqual(result["files"]["measurements"]["sha256"], hashlib.sha256(self.measurements.read_bytes()).hexdigest())

    def test_report_escapes_input_and_marks_synthetic(self):
        self.measured[0]["device"] = "<script>alert(1)</script>"
        self.save()
        page = render_html(self.run_compare())
        self.assertIn("Synthetic example", page)
        self.assertNotIn("<script>", page)
        self.assertIn("&lt;script&gt;", page)

    def test_report_does_not_overwrite(self):
        target = self.root / "report"
        write_report(self.run_compare(), target)
        with self.assertRaisesRegex(ValueError, "already exists"):
            write_report(self.run_compare(), target)
        self.assertTrue((target / "report.html").is_file())

    def test_cli_outputs_and_exit_codes(self):
        args = [sys.executable, "-m", "silicon_compare", str(self.predictions), str(self.measurements), "--metadata", str(self.metadata)]
        for limit, code in [(11, 0), (9, 1)]:
            target = self.root / f"report-{limit}"
            run = subprocess.run([*args, "--out", str(target), "--max-error-percent", str(limit)], capture_output=True, text=True)
            self.assertEqual(run.returncode, code, run.stderr)
            self.assertEqual(sorted(p.name for p in target.iterdir()), ["comparison.json", "points.csv", "report.html", "summary.csv"])
            json.loads((target / "comparison.json").read_text())
        bad = subprocess.run([*args, "--out", str(self.root / "bad"), "--max-error-percent", "nan"], capture_output=True, text=True)
        self.assertEqual(bad.returncode, 2)
        self.assertFalse((self.root / "bad").exists())

    def test_csv_export_neutralizes_formula_text(self):
        self.measured[0]["device"] = "=1+1"
        self.save()
        output = write_report(self.run_compare(), self.root / "report")
        with (output / "points.csv").open(newline="") as stream:
            devices = {row["device"] for row in csv.DictReader(stream)}
        self.assertIn("'=1+1", devices)


if __name__ == "__main__":
    unittest.main()
