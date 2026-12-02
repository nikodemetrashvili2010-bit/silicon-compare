# silicon-compare

Compare a circuit simulation with bench readings. Give the tool two CSVs and it plots predicted against measured values, one chip at a time.

## Run the oscillator example

You'll need Python 3.10 or newer. Clone the repo (or download and unzip it), then run the example from the `src` folder. There's nothing to install for this demo.

```sh
git clone https://github.com/nikodemetrashvili2010-bit/silicon-compare.git
cd silicon-compare/src
python -m silicon_compare ../examples/oscillators/predictions.csv ../examples/oscillators/measurements.csv --metadata ../examples/oscillators/metadata.json --out report
```

If your Python command is `python3` or `py`, use that in place of `python`. If you downloaded the ZIP, skip the clone and open a terminal in the extracted `src` folder.

Open `report/report.html` in your browser. The first plot shows four oscillators on `die-01`. All four dots fall below the diagonal: the model got their order right but put their frequencies about 2% too high.

You can check the first dot by hand. The prediction was 500 MHz. The two readings were 489.92 and 489.96 MHz, so their mean was 489.94 MHz and the error was −10.06 MHz. The report uses Hz (`4.8994e+08` for that mean). **All readings in this example are synthetic.**

## Use your own data

Copy [the three example files](examples/oscillators) into a folder. Keep one row per simulated item in `predictions.csv` and one row per reading in `measurements.csv`. The `metric`, `condition`, `group` and `item` columns must match. Use `device` to tell chips apart and `repeat` to tell readings of the same item apart.

In `metadata.json`, replace the demo's design, source, revisions and notes with your own. Leave unknown revisions blank. If you don't have metadata yet, omit `--metadata` and the report will flag what's missing.

To run the command from your data folder, first install the tool in your Python environment. From the **repository root** run:

```sh
python -m pip install .
```

Then open a terminal in your data folder using the same Python environment and run:

```sh
python -m silicon_compare predictions.csv measurements.csv --metadata metadata.json --out report
```

Pick a new output folder for each run, such as `--out report-2`. Alongside the HTML you'll find `points.csv` (one row per item and device), `summary.csv` (one row per group and device) and `comparison.json` (the full result).

## tt-ro-puf captures

If your file came straight from [the tt-ro-puf firmware](https://github.com/nikodemetrashvili2010-bit/tt-ro-puf/blob/main/firmware/measure_puf.py), [convert the raw counts first](docs/reference.md#import-a-tt-ro-puf-capture). The importer has been tested with the capture firmware running on a simulated board: 48 oscillator selections, 60 readings each. Comparison with a fabricated chip is still pending.

[CSV columns, units, calculations and exit codes](docs/reference.md) · [Latency example](examples/latency)
