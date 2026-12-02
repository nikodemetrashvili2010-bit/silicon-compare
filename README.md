# silicon-compare

Compare the values you simulated with the readings you took at the bench. Give it a prediction CSV and a measurement CSV and it writes an HTML report for each run, with the chips shown separately.

Here's one oscillator from the **synthetic demo**:

| Prediction | Two readings | Average | Error |
| ---: | ---: | ---: | ---: |
| 500 MHz | 489.92 and 489.96 MHz | 489.94 MHz | −10.06 MHz (−2.012%) |

The simulation got the order of all four oscillators in this group right. It also put every one of them about 2% too high.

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

## Has it run on tt-ro-puf?

The importer has been checked against the output of [the chip's capture firmware](https://github.com/nikodemetrashvili2010-bit/tt-ro-puf/blob/main/firmware/measure_puf.py) running on its simulated board. That run covered all 48 oscillator selections, 60 times each. The frequencies agreed with the board model for all 2,880 readings. A comparison against a fabricated chip is still pending.

## Try your own measurements

Start with the two CSVs above. In `predictions.csv`, keep one row per item you simulated. In `measurements.csv`, keep one row per reading. Match the `metric`, `condition`, `group` and `item` labels across both files. Give each chip its own `device` ID and each reading of the same item its own `repeat` ID.

Copy `metadata.json` and fill in where the readings came from and which design you simulated. Run the same command in the folder with your files. The HTML works offline. For a spreadsheet, open `points.csv` for individual items or `summary.csv` for group averages.

- [CSV columns, units, calculations and exit codes](docs/reference.md)
- [Import a raw tt-ro-puf capture](docs/reference.md#import-a-tt-ro-puf-capture)
- [A second example using latency in ns and µs](examples/latency)

If you try it on a different circuit, [open an issue](https://github.com/nikodemetrashvili2010-bit/silicon-compare/issues) with a couple of rows you can share and what you expected to see.
