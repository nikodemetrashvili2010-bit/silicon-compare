# File formats and calculations

## CSV inputs

Each prediction names a quantity (`metric`), a test setting (`condition`), a set of related items (`group`) and one member of that set (`item`). For example, the first row here predicts oscillator 0 in bank A at room temperature and 1.8 V.

```csv
metric,condition,group,item,value,unit
frequency,room-1v8,A,0,550,MHz
frequency,room-1v8,A,1,545,MHz
```

Measurements use the same four labels and add the device ID and repeat ID.

```csv
metric,condition,group,item,device,repeat,value,unit,resolution,status
frequency,room-1v8,A,0,chip01,run1-1,540.1,MHz,0.025,ok
frequency,room-1v8,A,0,chip01,run1-2,540.2,MHz,0.025,ok
frequency,room-1v8,A,1,chip01,run1-1,535.1,MHz,0.025,ok
frequency,room-1v8,A,1,chip01,run1-2,535.2,MHz,0.025,ok
```

Use matching condition labels for matching bench settings. If you change supply, temperature or clock, give that condition a new label. Within a device and item, use distinct repeat IDs across sessions (for example `run1-3` and `run2-3`).

Each device should cover the prediction grid. If devices used different test plans, run a comparison for each plan. A missing item appears in the output and leaves its group summary blank. Duplicate predictions, duplicate readings and readings with no matching prediction stop the comparison.

Both `resolution` and `status` are optional. Resolution is the smallest reported step in the reading's unit. A blank status means `ok`. Use `overflow` or `invalid` for failed readings. Those rows count as excluded and can have a blank value.

| Quantity | Accepted units (case-sensitive) | Output |
| --- | --- | --- |
| Frequency | Hz, kHz, MHz, GHz | Hz |
| Time | s, ms, us, ns, ps | s |
| Voltage | V, mV, uV | V |
| Current | A, mA, uA | A |
| Power | W, mW, uW | W |
| Resistance | ohm, kohm | ohm |
| Dimensionless | 1 | 1 |

## What the report measures

| Field | How to read it |
| --- | --- |
| Mean | Average of the valid repeats for one item on one device. |
| Sample SD | Scatter across those repeats. It takes at least two readings to calculate. |
| Error | Measured mean minus prediction. A negative value means the measured mean was lower. |
| Error (%) | 100 × error / absolute prediction. Undefined for a zero prediction (empty in CSV, `null` in JSON). |
| Mean absolute percentage error | Average of the absolute percentage errors across items with nonzero predictions. The report gives the item count. |
| Frequency spread (%) | 100 × (fastest − slowest) / mean across items in a complete frequency group. The difference between measured and predicted spread is in percentage points. |
| Pearson r | How closely the predicted and measured values follow a straight line. An offset can coexist with perfect correlation. |
| Spearman r | How closely the item order matches. Ties get average ranks. Both correlations need at least two items and variation in both sets of values. |

Use the repeat scatter to see how much readings vary on the same device. Estimating manufacturing yield or PUF entropy takes a separate experiment.

## Record the design and the data source

Pass a JSON file with `--metadata`. Copy [the demo file](../examples/oscillators/metadata.json) and replace its values. Use `prediction_revision` for the design you simulated, `submitted_revision` for the design sent to the shuttle, and `firmware_revision` for the capture software. Set `source` to `silicon`, `fpga`, `bench`, `synthetic` or `unspecified`.

Missing revision information and differing design revisions produce warnings. The report includes SHA256 hashes of the input files, so you can identify exactly which files produced it. Checking physical layout equivalence is a separate step.

## Import a tt-ro-puf capture

Install the tool as described in the [README](../README.md#use-your-own-data). Save the console output of `measure_puf.py` from [tt-ro-puf](https://github.com/nikodemetrashvili2010-bit/tt-ro-puf) as `chip01.csv`, including the `# META` line. From the folder containing that file, run:

```sh
python -m silicon_compare.tt_puf chip01.csv --out measurements.csv
```

The importer calculates frequency as `count × measured reference clock / window`. It needs a measured clock in the capture header or an explicit measured value in Hz via `--clock-hz`. Clock sweeps need a calibration for each setting, so the importer rejects them. It marks overflows, timeouts and zero counts and saves the original header and capture hash in `measurements.csv.provenance.json`. Keep that file with the raw capture. Use `measurements.csv` as the second argument to the comparison command and pass your run metadata JSON to `--metadata`. The `.provenance.json` file is a record of the import and has a different format.

## Use it in a script

```sh
python -m silicon_compare predictions.csv measurements.csv --metadata run.json --out report-02 --max-error-percent 5 --fail-on-warning
```

| Exit code | Meaning |
| ---: | --- |
| 0 | Comparison finished and the requested checks passed. |
| 1 | The report was written. Look for missing items, excluded readings or items outside your percentage limit. Warnings also return 1 with `--fail-on-warning`. |
| 2 | Check the error message for a file, argument or output problem. |

The percentage limit applies to each item's mean. An item with a zero prediction fails an explicit percentage limit. Choose a new directory for each report. The CSV exports prefix formula-like text with an apostrophe for spreadsheets. Use `comparison.json` for the original IDs.

## Development

From the repository root after installation:

```sh
python -m unittest discover -s tests -v
```

`examples/generate.py` regenerates both synthetic datasets. Related projects for running tests and taking readings include [microcotb](https://github.com/psychogenic/microcotb), [PyMeasure](https://github.com/pymeasure/pymeasure) and [OpenHTF](https://github.com/google/openhtf).
