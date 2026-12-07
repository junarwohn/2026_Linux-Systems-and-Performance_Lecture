#!/usr/bin/env python3
"""Plot Level 3 timeline of the day from tvmaintd.log and period raw snapshots.

Usage:
  python3 analysis/plot_day.py logs/l3/check logs/l3/day-timeline.png [title]
"""
import os
import re
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch


def parse_tvmaintd(log_path):
    states = []
    events = []
    free_pts = []
    ota_start = None
    ota_spans = []
    trim_start = None
    trim_spans = []

    for line in open(log_path):
        m = re.match(r'\s*([0-9.]+)\s+(.*)', line)
        if not m:
            continue
        t = float(m.group(1))
        msg = m.group(2).strip()

        ms = re.match(r'state\s+(standby|active)\s+\(cycle\s+(\d+)\s+of\s+(\d+)\),\s+([0-9.]+)\s+s left', msg)
        if ms:
            states.append((t, ms.group(1), int(ms.group(2)), float(ms.group(4))))
            continue

        if msg.startswith('START_OTA'):
            ota_start = t
            mf = re.search(r'free\s+(\d+)', msg)
            if mf:
                free_pts.append((t, int(mf.group(1)), 'START_OTA'))
            events.append((t, 'START_OTA'))
        elif msg.startswith('OTA done'):
            if ota_start is not None:
                ota_spans.append((ota_start, t))
                ota_start = None
            events.append((t, 'OTA done'))
        elif msg.startswith('FSTRIM'):
            trim_start = t
            mf = re.search(r'free\s+(\d+)', msg)
            if mf:
                free_pts.append((t, int(mf.group(1)), 'FSTRIM'))
            events.append((t, 'FSTRIM'))
        elif msg.startswith('fstrim done'):
            if trim_start is not None:
                trim_spans.append((trim_start, max(t, trim_start + 0.3)))
                trim_start = None
            events.append((t, 'fstrim done'))
        elif msg.startswith('RULE'):
            events.append((t, msg))

    return states, ota_spans, trim_spans, free_pts, events


def load_period_free(out_dir, states):
    """Align snapshot free_blocks with state transitions."""
    pts = []
    for idx, (t, st, cyc, left_s) in enumerate(states):
        t_end = states[idx + 1][0] if idx + 1 < len(states) else t + left_s
        for tag, ts in (('0', t), ('1', t_end)):
            p = os.path.join(out_dir, f'c{cyc}-{st}-{tag}.raw')
            if os.path.exists(p):
                for line in open(p):
                    if line.startswith('free_blocks='):
                        pts.append((ts, int(line.split('=')[1].strip())))
                        break
    return sorted(pts, key=lambda x: x[0])


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    out_dir, out_png = sys.argv[1], sys.argv[2]
    title = sys.argv[3] if len(sys.argv) > 3 else 'Level 3 TV Maintenance Timeline'

    log_path = os.path.join(out_dir, 'tvmaintd.log')
    states, ota_spans, trim_spans, event_free, events = parse_tvmaintd(log_path)
    snap_free = load_period_free(out_dir, states)

    if not states:
        sys.exit(f'No state lines in {log_path}')

    t_max = states[-1][0] + states[-1][3]
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 5.2), sharex=True,
                                   gridspec_kw={'height_ratios': [1.0, 1.3]})

    # Shade standby vs active across both panels
    for idx, (t, st, cyc, left_s) in enumerate(states):
        t_end = states[idx + 1][0] if idx + 1 < len(states) else t_max
        col = '#eef5ff' if st == 'standby' else '#fff4e6'
        for ax in (ax1, ax2):
            ax.axvspan(t, t_end, color=col, alpha=0.85, zorder=0)
        ax1.text((t + t_end) / 2, 1.35, f'C{cyc} {st}', ha='center', va='center',
                 fontsize=8.5, color='#444444')

    # Panel 1: fstrim and OTA bars
    for a, b in trim_spans:
        ax1.barh(0.75, max(b - a, 0.8), left=a, height=0.35, color='#2ca02c', zorder=3)
    for a, b in ota_spans:
        ax1.barh(0.25, b - a, left=a, height=0.35, color='#1f77b4', zorder=3)

    for t, label in events:
        if label.startswith('RULE'):
            ax1.axvline(t, color='#d62728', linestyle='--', linewidth=1.2, zorder=4)
            ax1.text(t + 0.5, 0.5, 'RULE!', color='#d62728', fontsize=8, fontweight='bold')

    ax1.set_yticks([0.25, 0.75], ['OTA', 'fstrim'])
    ax1.set_ylim(-0.05, 1.6)
    ax1.set_title(title)
    ax1.legend(handles=[
        Patch(color='#eef5ff', label='standby'),
        Patch(color='#fff4e6', label='active'),
        Patch(color='#2ca02c', label='fstrim'),
        Patch(color='#1f77b4', label='OTA write'),
    ], loc='upper right', ncol=4, fontsize=8)

    # Panel 2: free_blocks trajectory
    all_pts = [(t, fb) for t, fb in snap_free] + [(t, fb) for t, fb, _ in event_free]
    all_pts.sort(key=lambda x: x[0])
    if all_pts:
        xs = [p[0] for p in all_pts]
        ys = [p[1] for p in all_pts]
        ax2.plot(xs, ys, marker='o', markersize=4, linewidth=1.6, color='#1f77b4', label='free_blocks')
    ax2.axhline(26, color='#2ca02c', linestyle=':', linewidth=1.1, label='gc_high (26)')
    ax2.axhline(2, color='#d62728', linestyle='--', linewidth=1.1, label='gc_low (2)')
    ax2.set_ylabel('free blocks')
    ax2.set_xlabel('elapsed time (s)')
    ax2.set_ylim(0, 30)
    ax2.set_xlim(0, t_max)
    ax2.grid(alpha=0.25)
    ax2.legend(loc='lower right', ncol=3, fontsize=8)

    fig.tight_layout()
    fig.savefig(out_png, dpi=150)


if __name__ == '__main__':
    main()
