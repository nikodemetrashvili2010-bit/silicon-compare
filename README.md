# silicon-compare

Compare circuit predictions with repeated measurements from individual devices.
The report shows frequency spread, signed error, repeat scatter and whether the
predicted ordering survived. Input hashes and declared design revisions stay
with the results.

I started this around a ring-oscillator experiment on Tiny Tapeout. A simulation
can get the fast and slow oscillators in the right order while missing their
absolute frequencies. Those are different results, so the report keeps both.

## Try it

Python 3.10 or newer. The comparison code has no third-party dependencies.

```sh
git clone https://github.com/nikodemetrashvili2010-bit/silicon-compare.git
cd silicon-compare
python -m pip install .
silicon-compare examples/oscillators/predictions.csv examples/oscillators/measurements.csv --metadata examples/oscillators/metadata.json --out report
```

Open `report/report.html`. The directory also contains `comparison.json`,
`points.csv` and `summary.csv`. The HTML is self-contained and can be opened
offline. Every bundled measurement example is synthetic and labeled in the
report. No silicon results are included yet.

For another metric, try the `examples/latency` inputs with the same command.
That example predicts in nanoseconds and measures in microseconds.

## Inputs

Predictions:

```csv
metric,condition,group,item,value,unit
frequency,room-1v8,A,0,550,MHz
frequency,room-1v8,A,1,545,MHz
```

Measurements:

```csv
metric,condition,group,item,device,repeat,value,unit,resolution,status
frequency,room-1v8,A,0,chip01,run1-1,540.1,MHz,0.025,ok
frequency,room-1v8,A,0,chip01,run1-2,540.2,MHz,0.025,ok
frequency,room-1v8,A,1,chip01,run1-1,535.1,MHz,0.025,ok
frequency,room-1v8,A,1,chip01,run1-2,535.2,MHz,0.025,ok
```

`metric`, `condition`, `group` and `item` identify a prediction. An item can be
an oscillator, channel or test case. A device should identify one physical
unit, with the same ID across its repeats. Make repeat IDs unique across
sessions, for example `run1-3` and `run2-3`.

Every device is expected to cover the entire prediction grid. Use separate
input pairs for devices tested under different plans. Missing items remain in
the report, and their group has no aggregate statistics. Extra measurement
items and duplicate predictions or repeats are errors.

`resolution` and `status` are optional columns. Resolution is the smallest
reported step in the row's unit. It is kept separate from sample standard
deviation. `overflow` and `invalid` rows are excluded and counted. Their value
may be blank. A missing status means `ok`.

Supported units are `Hz`, `kHz`, `MHz`, `GHz`; `s`, `ms`, `us`, `ns`, `ps`;
`V`, `mV`, `uV`; `A`, `mA`, `uA`; `W`, `mW`, `uW`; `ohm`, `kohm`; and `1`
for dimensionless values. Units are case-sensitive. Outputs use the base unit.

Conditions match by their exact labels. Put supply, temperature, clock and
other relevant settings into those labels. Verify the actual settings in your
experiment. The software cannot establish that two rows labeled `room-1v8`
were measured under equivalent conditions.

## Import a tt-ro-puf capture

The acquisition script in the related hardware repository prints a metadata
header and raw counter readings. Convert its output with:

```sh
python -m silicon_compare.tt_puf chip01.csv --out measurements.csv
```

This uses the measured reference clock in the capture metadata and the recorded
window. Frequency is `count * measured_clock / window`. A missing measured clock
is an error; `--clock-hz` can provide an explicitly measured override. Clock sweeps
are refused because each setting needs its own calibration. Overflow, timeout
and zero-count readings remain marked in the output. A sidecar JSON keeps the
original metadata and capture hash. Keep it with the raw capture.

The converter understands the current `measure_puf.py` format. Hardware capture
has not been exercised by this package on a physical board yet.

## Revisions and data origin

Pass a small JSON file with `--metadata`:

```json
{
  "design": "my oscillator array",
  "source": "silicon",
  "prediction_revision": "full design commit used for simulation",
  "submitted_revision": "full design commit selected by the shuttle",
  "firmware_revision": "capture script commit",
  "notes": "50 MHz reference checked with the bench counter"
}
```

Allowed sources are `silicon`, `fpga`, `bench`, `synthetic` and `unspecified`.
These are declarations from the input, not certifications. Unspecified fields
produce warnings. Different design revisions produce a warning too; proving
their physical equivalence requires a separate layout check. SHA256 hashes
cover the exact prediction, measurement and metadata files read by the tool.

## Statistics

- Each item's value is the mean of its valid repeats. Device IDs are never pooled.
- SD is sample standard deviation across those readings. A single reading has
  no sample SD. Drift and measurement error can contribute to the scatter.
- Signed error is `measured mean - predicted`. Percentage error divides by
  `abs(predicted)`. A zero prediction has no defined percentage error.
- Mean absolute percentage error includes only items with a defined percentage;
  the report gives their count. Absolute error remains available at zero.
- Frequency spread is `100 * (max - min) / mean`, using the item means in a
  complete group. Its prediction error is reported in percentage points.
- Pearson correlation describes the centered pattern. Spearman correlation
  compares ordering and uses average ranks for ties. Constant vectors and
  groups with one item have no correlation coefficient.

These are descriptive statistics. The report does not infer PUF entropy,
security, manufacturing yield or a cause for disagreement. More devices and
a suitable experimental design are needed for population conclusions.

## Checks in a script

```sh
silicon-compare predictions.csv measurements.csv --metadata run.json --out report-02 --max-error-percent 5 --fail-on-warning
```

The percentage limit applies to each item's mean. Exit codes:

- `0`: comparison completed and the requested checks passed.
- `1`: missing points, excluded readings or a failed error limit. Warnings also
  return 1 when `--fail-on-warning` is set. The report is still written.
- `2`: invalid input, invalid arguments or an output error.

A zero-reference item fails an explicit percentage limit because that limit
cannot be evaluated. Existing output directories are refused. CSV exports
prefix formula-like text with an apostrophe for spreadsheet use; JSON retains
the original IDs.

## Development

```sh
python -m unittest discover -s tests -v
```

`examples/generate.py` regenerates both synthetic datasets. The tests exercise
the command line as well as the statistics and input checks.

The related hardware project is [tt-ro-puf](https://github.com/nikodemetrashvili2010-bit/tt-ro-puf).
[microcotb](https://github.com/psychogenic/microcotb) handles running testbenches
on hardware. [PyMeasure](https://github.com/pymeasure/pymeasure) and
[OpenHTF](https://github.com/google/openhtf) cover measurement and test execution.
This package accepts the resulting scalar measurements for comparison.

If you try it on another circuit, an issue with a small input pair and the
command you ran is useful. Remove private identifiers before sharing data.
