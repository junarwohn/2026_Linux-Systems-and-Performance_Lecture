#!/usr/bin/env python3
"""Plot the selected time window of an emmcsim die trace."""

import argparse
from collections import defaultdict
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch


COLORS = {"program": "#1f77b4", "erase": "#ff7f0e", "read": "#d62728"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("start_ms", type=float)
    parser.add_argument("end_ms", type=float)
    parser.add_argument("--first-read-ms", type=float)
    args = parser.parse_args()
    if args.start_ms >= args.end_ms:
        parser.error("end_ms must follow start_ms")

    operations = defaultdict(list)
    with args.trace.open() as trace:
        for row in csv.DictReader(trace):
            start = float(row["start_us"]) / 1000
            end = float(row["end_us"]) / 1000
            if row["kind"] in COLORS and end > args.start_ms and start < args.end_ms:
                operations[int(row["die"]), row["kind"]].append((start, end - start))
    if not operations:
        parser.error("no die operations in the selected window")

    dies = sorted({die for die, _ in operations})
    fig, ax = plt.subplots(figsize=(10, 2.85))
    legend = []
    for kind, color in COLORS.items():
        height = 0.32 if kind == "read" else 0.64
        for die in dies:
            spans = operations.get((die, kind))
            if spans:
                ax.broken_barh(spans, (die - height / 2, height), facecolors=color)
        if any((die, kind) in operations for die in dies):
            legend.append(Patch(color=color, label=kind))
    if args.first_read_ms is not None:
        marker = ax.axvline(args.first_read_ms, color="#333333", linestyle="--",
                           linewidth=1.2, label="first host read submitted")
        legend.append(marker)
    ax.set_xlim(args.start_ms, args.end_ms)
    ax.set_yticks(dies, [f"die {die}" for die in dies])
    ax.set_xlabel("Time since emmcsim stats reset (ms)")
    ax.legend(handles=legend, loc="upper right", ncol=len(legend), frameon=False)
    ax.set_ylim(min(dies) - 0.55, max(dies) + 0.85)
    fig.tight_layout()
    fig.savefig(args.output, dpi=160)


if __name__ == "__main__":
    main()
