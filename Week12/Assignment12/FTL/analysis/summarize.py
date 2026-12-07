#!/usr/bin/env python3
"""Summarize Assignment 12 raw logs for Levels 1, 2, 3 and DFTL."""
import glob
import os
import sys


def load_kv(path):
    d = {}
    for line in open(path):
        if '=' in line:
            k, v = line.strip().split('=', 1)
            try:
                d[k] = float(v)
            except ValueError:
                d[k] = v
    return d


def summarize_l1():
    print("=== LEVEL 1 ===")
    names = [
        'op7-greedy', 'op7-greedy-r2',
        'op15-greedy', 'op15-greedy-r2',
        'op28-greedy', 'op28-greedy-r2',
        'op50-greedy', 'op50-greedy-r2',
        'uniform-op10-greedy', 'uniform-op10-greedy-r2',
        'uniform-op10-cb', 'uniform-op10-cb-r2',
        'zoned-greedy', 'zoned-greedy-r2',
        'zoned-cb', 'zoned-cb-r2',
        'checkoff-cb-noage',
        'half-nowl', 'half-nowl-r2',
        'half-wl', 'half-wl-r2',
        'half-wl-gap8', 'half-wl-gap32',
        'checkoff-gclow2', 'checkoff-gclow6',
    ]
    for n in names:
        p = f'logs/l1/{n}.raw'
        if not os.path.exists(p):
            continue
        d = load_kv(p)
        u = d['gc_victim_u']
        inv = 1 / (1 - u) if u < 1 else 0
        print(f"{n:24s} waf={d['waf']:6.3f} u={u:.4f} 1/(1-u)={inv:6.2f} "
              f"fg={d['gc_fg']:5.0f} wl={d['gc_wl']:4.0f} "
              f"emin={d['erase_min']:3.0f} emax={d['erase_max']:3.0f} spread={d['erase_max']-d['erase_min']:3.0f} "
              f"bugs={d['lost_units']:.0f}/{d['bad_picks']:.0f}")

    print("\n=== DFTL ===")
    for n in ('dftl0', 'dftl0-r2', 'dftl128', 'dftl128-r2', 'dftl32', 'dftl32-r2'):
        p = f'logs/l1/{n}.raw'
        if not os.path.exists(p):
            continue
        d = load_kv(p)
        lk = d['cmt_lookups']
        hit = 100 * d['cmt_hits'] / lk if lk else 0
        print(f"{n:12s} cmt={d['cmt_kb']:3.0f}KB waf={d['waf']:6.3f} waf_gc={d['waf_gc']:6.3f} u={d['gc_victim_u']:.4f} "
              f"u_host={d['units_host']:.0f} u_gc={d['units_gc']:.0f} u_map={d['units_map']:.0f} "
              f"map_r={d['map_reads']:.0f} map_w={d['map_writes']:.0f} dirty_ev={d['cmt_dirty_evict']:.0f} "
              f"hit={hit:.2f}% map_blk={d['map_blocks']:.0f} bugs={d['lost_units']:.0f}/{d['bad_picks']:.0f}")


def summarize_l2():
    print("\n=== LEVEL 2 ===")
    names = [
        'base', 'base-r2',
        'mine', 'mine-r2',
        'mine-nodiscard', 'mine-nodiscard-r2',
        'wbuf4m-s1', 'wbuf4m-s1-r2',
        'wbuf256k-s2', 'wbuf256k-s2-r2',
        'wbuf256k-s1', 'wbuf256k-s1-r2',
    ]
    for n in names:
        outp = f'logs/l2/{n}.out'
        rawp = f'logs/l2/{n}.raw'
        txtp = f'logs/l2/{n}.txt'
        if not (os.path.exists(outp) and os.path.exists(rawp)):
            continue
        o = load_kv(outp)
        r = load_kv(rawp)
        comp = ''
        if os.path.exists(txtp):
            for l in open(txtp):
                if l.startswith('update:'):
                    comp = l.strip().split('(')[1].split(')')[0] if '(' in l else ''
        print(f"{n:18s} app_wa={o['app_wa']:.3f} dev_waf={o['device_waf']:.3f} e2e={o['e2e']:.3f} "
              f"max={o['max_disk_mb']:.1f}/{o['budget_mb']:.0f}MB err={o['errors']:.0f} "
              f"fg={r['gc_fg']:.0f} u={r['gc_victim_u']:.3f} trimmed={r['units_trimmed']:.0f} | {comp}")


def summarize_l3():
    print("\n=== LEVEL 3 ===")
    for n in ('check', 'mine', 'notrim', 'ota_late', 'checkoff_no_post_ota_trim', 'checkoff_bg300'):
        sp = f'logs/l3/{n}/summary.txt'
        if not os.path.exists(sp):
            continue
        d = load_kv(sp)
        print(f"{n:28s} day_waf={d['day_waf']:.3f} fg_act={d['fg_gc_active']:.0f} "
              f"p90={d['burst_p90_ms']:.1f}ms max={d['burst_max_ms']:.1f}ms "
              f"rules={d['rules']:.0f} ota={d['ota_done']:.0f}")


if __name__ == '__main__':
    os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    summarize_l1()
    summarize_l2()
    summarize_l3()
