# silicon-compare

Which oscillator ran fastest? And how far off was the simulation?

This is a small Python tool for comparing a circuit simulation with readings from the bench. Give it two CSV files: the values you predicted and the values you measured. It writes a report you can open in a browser. Each chip gets its own results.

Here's one oscillator from the **synthetic demo**:

| Prediction | Two readings | Average | Error |
| ---: | ---: | ---: | ---: |
| 500 MHz | 489.92 and 489.96 MHz | 489.94 MHz | −10.06 MHz (−2.012%) |

All four oscillators in that group came out in the predicted order. Every one also ran slower than predicted. That's the distinction this tool was built to catch. The first real-chip comparison is still to come.

## Try it

You'll need Git and Python 3.10 or newer. From a terminal:

```sh
git clone https://github.com/nikodemetrashvili2010-bit/silicon-compare.git
cd silicon-compare
python -m pip install .
cd examples/oscillators
python -m silicon_compare predictions.csv measurements.csv --metadata metadata.json --out report
```

Open **`report/report.html`** inside `examples/oscillators`. In the first plot, each dot is one oscillator on `die-01`. A dot below the dashed line means it ran slower than predicted. The table below the plot shows the readings' mean and how much they varied. The frequency column uses Hz, so `4.8994e+08` means 489.94 MHz.

To run it again, choose a fresh output folder, for example `--out report-2`.

## Try your own measurements

Start with the two CSVs above. In `predictions.csv`, keep one row per item you simulated. In `measurements.csv`, keep one row per reading. Match the `metric`, `condition`, `group` and `item` labels across both files. Give each chip its own `device` ID and each reading of the same item its own `repeat` ID.

Copy `metadata.json` and fill in where the readings came from and which design you simulated. Run the same command in the folder with your files. The HTML works offline. For a spreadsheet, open `points.csv` for individual items or `summary.csv` for group averages.

- [CSV columns, units, calculations and exit codes](docs/reference.md)
- [Import a raw tt-ro-puf capture](docs/reference.md#import-a-tt-ro-puf-capture)
- [A second example using latency in ns and µs](examples/latency)

If you try it on a different circuit, [open an issue](https://github.com/nikodemetrashvili2010-bit/silicon-compare/issues) with a couple of rows you can share and what you expected to see.
