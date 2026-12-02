import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from silicon_compare.inputs import InputError
from silicon_compare.tt_puf import convert_capture


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "capture.csv"
        self.metadata = {"clk_hz_measured": 50_000_000, "clk_hz_requested": 50_000_000, "window": 2048}
        self.rows = ["run1,chip1,room,0,0,2,23000,0,50000000"]
        self.save()

    def save(self):
        text = "# META " + json.dumps(self.metadata) + "\n# capture notes\n"
        text += "run_id,chip_id,condition,round,arm,idx,count,overflow,clk_hz\n"
        text += "\n".join(self.rows) + "\n# finished\n"
        self.path.write_text(text, encoding="utf-8")

    def test_count_to_frequency(self):
        rows, provenance = convert_capture(self.path)
        self.assertAlmostEqual(rows[0]["value"], 561_523_437.5)
        self.assertAlmostEqual(rows[0]["resolution"], 24_414.0625)
        self.assertEqual(rows[0]["repeat"], "run1:0")
        self.assertEqual(len(provenance["capture_sha256"]), 64)

    def test_unmeasured_clock_is_rejected(self):
        self.metadata["clk_hz_measured"] = 0
        self.save()
        with self.assertRaisesRegex(InputError, "measured reference"):
            convert_capture(self.path)
        self.assertAlmostEqual(convert_capture(self.path, 49_000_000)[0][0]["value"], 23000 * 49_000_000 / 2048)

    def test_sdk_startup_line_before_metadata(self):
        capture = self.path.read_text()
        self.path.write_text("ttboard.project_mux: Enable design ro_puf\n" + capture)
        rows, _ = convert_capture(self.path)
        self.assertEqual(len(rows), 1)

    def test_sdk_setting_identifies_rows_but_measured_clock_scales_counts(self):
        self.metadata.update(clk_hz_sdk=49_999_744, clk_hz_measured=49_999_700)
        self.rows = ["run1,chip1,room,0,0,2,23000,0,49999744"]
        self.save()
        rows, _ = convert_capture(self.path)
        self.assertEqual(rows[0]["value"], 23000 * 49_999_700 / 2048)

    def test_declared_clock_sweep_needs_per_setting_calibration(self):
        self.metadata["clk_sweep_hz"] = [50_000_000]
        self.save()
        with self.assertRaisesRegex(InputError, "clock sweep"):
            convert_capture(self.path)

    def test_sweep_requires_separate_calibration(self):
        self.rows = ["run1,chip1,room,0,0,2,23000,0,25000000"]
        self.save()
        with self.assertRaisesRegex(InputError, "clock sweep"):
            convert_capture(self.path)

    def test_bad_counts_are_preserved_as_failed_readings(self):
        self.rows = ["run1,chip1,room,0,0,2,-1,0,50000000", "run1,chip1,room,0,1,2,0,1,50000000"]
        self.save()
        rows, _ = convert_capture(self.path)
        self.assertEqual([row["status"] for row in rows], ["invalid", "overflow"])
        self.assertEqual([row["value"] for row in rows], ["", ""])

    def test_cli_writes_provenance_and_refuses_overwrite(self):
        output = self.root / "measurements.csv"
        args = [sys.executable, "-m", "silicon_compare.tt_puf", str(self.path), "--out", str(output)]
        result = subprocess.run(args, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(output.with_suffix(".csv.provenance.json").is_file())
        second = subprocess.run(args, capture_output=True, text=True)
        self.assertEqual(second.returncode, 2)


if __name__ == "__main__":
    unittest.main()
