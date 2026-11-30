#!/usr/bin/env python3
"""Build report tables from the raw measurement files."""

import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path
import re
from statistics import mean, median


LOGS = Path(__file__).resolve().parents[1] / "logs"


def rows(path):
    with path.open() as source:
        return list(csv.DictReader(source, skipinitialspace=True))


def stats(path):
    return {key: int(value) for line in path.read_text().splitlines()
            for key, value in [line.split("=", 1)] if key != "time_scale"}


def table(headers, data):
    print("| " + " | ".join(headers) + " |")
    print("| " + " | ".join("---" for _ in headers) + " |")
    for row in data:
        print("| " + " | ".join(str(cell) for cell in row) + " |")


def level1():
    measured = defaultdict(list)
    for row in rows(LOGS / "l1/results.csv"):
        tag, setting = row["name"].split("-", 1)
        if tag in ("run1", "run2"):
            measured[setting].append(row)
    data = []
    for pred in rows(LOGS / "l1-predictions.csv"):
        name = pred["setting"]
        group = measured[name]
        values = lambda key: "/".join(row[key] for row in group)
        sources = ", ".join(row["name"] for row in group)
        data.append((name, pred["qd1_device_us"], values("qd1_iops"),
                     values("qd1_dev_p50_us"), values("qd1_fio_p50_us"),
                     pred["qd32_ceiling_iops"], values("qd32_iops"),
                     values("qd32_die_busy_pct"), values("qd32_bus_busy_pct"),
                     pred["write_ceiling_mbps"], values("write_mbps"), sources))
    table(("설정", "예상 QD1 µs", "QD1 IOPS", "장치 µs", "fio µs",
           "QD32 상한", "QD32 IOPS", "die0 %", "bus %", "쓰기 상한 MB/s",
           "쓰기 MB/s", "logs/l1/ 접두사"), data)


def level2():
    folder = LOGS / "l2"
    data, fit = [], defaultdict(list)
    for setting in ("line", "mine", "mine-fdatasync", "k1", "k4", "k16", "k64", "k256"):
        for tag in ("run1", "run2"):
            name = f"{tag}-{setting}"
            text = (folder / f"{name}-blkio.txt").read_text()
            match = re.search(r"^mode=.* lines=(\d+) .* syncs=(\d+)", text, re.M)
            n, syncs = map(int, match.groups())
            raw = stats(folder / f"{name}-stat.raw")
            per_line = [f"{raw[key] / n:.1f}" for key in ("bytes_written", "nand_bytes", "pad_bytes")]
            data.append((name, *per_line, syncs, raw["host_flushes"], raw["host_fua"], name))
            if setting.startswith("k"):
                fit[int(setting[1:])].append(raw["nand_bytes"] / syncs)
    table(("실험", "host B/줄", "NAND B/줄", "padding B/줄", "sync",
           "FLUSH", "FUA", "logs/l2/ 접두사"), data)
    points = [(k, mean(values)) for k, values in fit.items()]
    xbar = mean(x for x, _ in points)
    ybar = mean(y for _, y in points)
    per_line = (sum((x - xbar) * (y - ybar) for x, y in points)
                / sum((x - xbar)**2 for x, _ in points))
    fixed = ybar - per_line * xbar
    print(f"\nOLS NAND B per sync = {fixed:.2f} + {per_line:.2f} * k\n")
    lifetime = []
    for delay in (1, 10, 60, 300):
        timer_syncs = 99 // delay
        traffic = fixed * (timer_syncs + 1) / 100 + per_line
        lifetime.append((delay, timer_syncs, 1, f"{traffic:.1f}",
                         f"{16e12 / traffic / (365.25 * 86400):.1f}"))
    table(("delay s", "timer sync/100줄", "error sync/100줄",
           "NAND B/s", "수명 년"), lifetime)


def level3():
    folder = LOGS / "l3"
    data = []
    for setting in ("base", "rate", "quiet", "ips", "ipc", "buffered",
                    "quiet-64-10", "quiet-256-40"):
        for tag in ("run1", "run2"):
            name = f"{tag}-{setting}"
            ota = (folder / f"{name}-ota.txt").read_text()
            ui = (folder / f"{name}-ui.txt").read_text()
            raw = stats(folder / f"{name}-stat.raw")
            duration = re.search(r"\bMB in ([\d.]+) s", ota)[1]
            burst = re.search(r"burst p50 ([\d.]+) ms  p90 ([\d.]+) ms  max ([\d.]+)", ui)
            pause = re.search(r"waited for the UI ([\d.]+) s", ota)
            susp = sum(raw[key] for key in raw if key.endswith("_susp"))
            redo = sum(raw[key] for key in raw if key.endswith("_redo_ns")) / 1e6
            worst = median(int(row["max_read_us"]) for row in rows(folder / f"{name}-bursts.csv"))
            data.append((name, duration, "/".join(burst.groups()), raw["read_lat_p99_us"],
                         susp, f"{redo:.1f}", pause[1] if pause else "0",
                         f"{worst:.0f}", name))
    table(("실험", "OTA s", "burst p50/p90/max ms", "dev p99 µs", "suspend",
           "redo ms", "UI 대기 s", "burst별 최대 read의 중앙값 µs", "logs/l3/ 접두사"), data)
    print()
    first = []
    for setting in ("64-10", "128-10", "128-20", "256-40"):
        log = f"l3-first-{setting}.txt"
        values = sorted(int(value) for value in re.findall(
            r"^first_read \d+ (\d+) 4096$", (LOGS / log).read_text(), re.M))
        if values:
            first.append((setting, len(values), f"{median(values):.0f}",
                          values[round(.9 * (len(values) - 1))], max(values), log))
    table(("chunk KiB/quiet ms", "burst 수", "첫 read p50 µs", "p90 µs", "최대 µs", "logs/"), first)


def reliability():
    data = []
    for tag in ("run1", "run2"):
        for age in ("old", "new"):
            name = f"rel-{tag}-{age}"
            raw = stats(LOGS / f"{name}.raw")
            lat = Counter(round(float(row["end_us"]) - float(row["start_us"]), 1)
                          for row in rows(LOGS / f"{name}-trace.csv") if row["kind"] == "host_read")
            modes = ", ".join(f"{us:.1f} ({n})" for us, n in lat.most_common(2))
            data.append((name, raw["host_reads"], raw["retries"], raw["read_lat_p50_us"],
                         raw["read_lat_p99_us"], modes, name))
    table(("실험", "read", "retry", "p50 µs", "p99 µs",
           "장치 trace 최빈값 µs (횟수)", "logs/ 접두사"), data)


if __name__ == "__main__":
    commands = {"l1": level1, "l2": level2, "l3": level3, "reliability": reliability}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("section", choices=commands)
    commands[parser.parse_args().section]()
