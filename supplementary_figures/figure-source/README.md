# Supplementary figures

The plots in this directory show the common budget prefixes and the six paired TrainTicket frontier comparisons. The manuscript uses separate TikZ sources in `core/diagrams/` for Figures 1–4.

## Rendering

The two rendered PDFs are one directory above this file. Edit the vector sources in `svg/` or regenerate them from the JSON files in `inputs/`. The optional renderer requires Node.js 18 or newer, Inkscape 1.2 or newer on the search path, and IBM Plex Sans Regular and Bold. It uses no npm dependencies. Run the following command from this directory.

```sh
node draw.mjs
```

This writes the two SVGs to `svg/` and PDFs to `pdf/`. Sizes are in points. The archived PDFs may differ in font embedding and metadata across platforms.

## Inputs and units

These small inputs reproduce the plots. Some coordinates come from the supplied vector artwork. Their decimal precision preserves plotted positions. Use the experiment archive for independent analyses or timings at greater precision.

* **Timing data** uses the four pairs of batch timings encoded in the original deployment plot, recorded in deployments.json. First-pass durations are in seconds per batch. Warm durations in that file are in milliseconds per batch. Divide by the query count for per-query latency. The five selective measurements in selective.json come from the synthetic benchmark summary. Its warm durations are already milliseconds per query. The first-pass ratios in the synthetic summary use the benchmark's reported ratios, which can differ slightly from divisions of rounded times. A ratio above one favors the index. The mixed workload has only a reported range across sizes and is discussed separately in the paper.
* **Prefix plot** uses the 18 vector paths of the original nine panels. Each pair in prefix.json is a horizontal coordinate and a count summed over three runs. The renderer divides that count by three to display the mean. The horizontal coordinates are in injections, thousands of tokens, or minutes. They reproduce the plotted paths, including near-coincident vertices. They do not reconstruct individual event logs. No smoothing or extrapolation is used.
* **Frontier plot** uses the six original pairs of the finite TrainTicket task. Token and time coordinates were recovered from the vector plot and checked against the original totals and time differences. Times are in seconds. The two families are numbered within each initial coverage level. The signed difference is Full minus Ablation. Additional compact runs are separate and appear in Table 6. They do not contribute to the paired figure.
