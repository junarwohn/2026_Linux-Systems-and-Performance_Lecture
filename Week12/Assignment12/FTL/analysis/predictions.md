# Assignment 12 Pre-Experiment Predictions

Recorded before running Assignment 12 measurements (2026-12-07).

## Level 1 (GC & Wear Leveling)
- **Usable free space & Uniform OP sweep (7, 15, 28, 50%, greedy)**:
  - Exported blocks = 128 (512 MB). At `gc_low=2`, 2 blocks stay in the free pool and open write streams (`S_HOST`, `S_GC`) hold ~1–2 blocks, so effective slack among full data blocks is smaller than nominal OP (`spare - gc_low - ~0.5` blocks, e.g. ~6.5 of 9 spare blocks at OP 7%).
  - Therefore measured WAF will closely match `1 / (1 - u)` (within ~1%) while exceeding the idealized lecture table (7.3, 3.5, 2.0, 1.3): expected ~10.5 (7%), ~6.8 (10%), ~4.6 (15%), ~2.6 (28%), ~1.75 (50%).
- **Hot/Cold 90/10 at OP 10% (greedy vs cost-benefit)**:
  - Cost-benefit (`age * (1 - u) / (2u)`) avoids prematurely cleaning cooling hot blocks and prefers older blocks whose space remains free longer. Expected CB WAF <= 0.9 * greedy WAF (greedy ~5–6, CB ~3–4).
- **Condition where CB does not beat greedy (uniform random at OP 10%)**:
  - Under uniform random writes all blocks have identical invalidation rates, so age provides no hot/cold separation advantage; CB WAF will be equal to or slightly higher than greedy WAF.
- **Half-space overwrite (`zoned:100/50:0/50`, OP 10%, CB) with WL off vs on (`wl_gap=16`)**:
  - WL off: untouched 50% cold blocks remain at `erase_min = 0` while active blocks wear rapidly (`erase_max - erase_min` large, ~30–60).
  - WL on (`wl_gap=16`): dynamic WL allocates lowest-erase free blocks and static WL relocates `erase_min` cold blocks whenever spread > 16, bounding `erase_max - erase_min <= 24` (`wl_gap + 8`) with a modest WAF increase from extra cold-block copies. Reducing `wl_gap` (e.g. 8) tightens erase spread further at higher WAF cost.
- **Reversed `gc_clean` (erase before copy)**:
  - Erasing before copying loses every valid unit in the victim (`lost_units > 0`), causing affected LPNs to read back as `0xFF` and failing `ftlcheck`.
- **Check-off #1 (OP 7%, `gc_low` 2 -> 6)**:
  - Increasing `gc_low` from 2 to 6 reserves 4 more blocks in the free pool out of 9 spare blocks, shrinking effective slack from ~6.5 to ~2.5 blocks. Victim `u` will jump toward ~0.95+ and uniform WAF will roughly double or more.
- **Check-off #2 (CB without age term, `1 - u` only)**:
  - Maximizing `1 - u` is monotonically equivalent to minimizing valid units `v`, so WAF under 90/10 will match greedy.

## Level 2 (Log-Structured Cache Store)
- **In-place baseline (`cachestore_inplace`, discard)**:
  - Values are 2–6 KB (hot, 90% of updates) and 6–15 KB (cold, 10% of updates) + 8 B header, rounded up to 4 KB `O_DIRECT` writes -> `app_wa` > 1 (expected ~1.4–1.6). Random 4–8 KB overwrites inside a 128 MB file on a ~95% full ext4 drive trigger heavy eMMC GC (`device_waf` ~4–8) -> high `e2e` (~6–12).
- **Proposed store (`WBUF=4MB`, 2 streams hot/cold, discard)**:
  - Separating hot and cold segments lets hot segments become nearly empty before compaction (`app_wa` ~1.1–1.4). Writing whole 4 MB segments sequentially aligns to 4 MB eMMC erase blocks, so `unlink` + `discard` invalidates near-whole eMMC blocks (`device_waf` ~1.0–1.5) -> `e2e` far below 0.9 * baseline (~1.3–2.2).
- **`WBUF` 256 KB vs 4 MB**:
  - With 256 KB writes, hot/cold/GC stream chunks interleave inside shared 4 MB eMMC blocks, so deleting a 4 MB segment leaves mixed valid chunks behind -> higher `device_waf` than `WBUF=4MB`.
- **1 stream vs 2 streams (Check-off #3)**:
  - Merging hot and cold into 1 stream mixes long-lived thumbnails with rapidly overwritten EPG entries, raising victim live ratio -> higher `app_wa` (more compaction copies) and higher `device_waf`.
- **Without online discard (`nodiscard`)**:
  - Deleted segment files are never TRIMmed, so eMMC GC copies dead segment data -> `device_waf` and `e2e` jump substantially while `app_wa` stays unchanged.

## Level 3 (TV Storage Maintenance Policy)
- **Proposed policy (initial fstrim -> bg GC to `bkops==0` -> OTA -> post-OTA fstrim -> idle refill; standby-start fstrim each cycle)**:
  - `rules = 0`, `ota_done = 1`, `fg_gc_active = 0`, `day_waf <= 1.2`, low UI burst p90.
- **Comparison 1: No `fstrim`**:
  - Untrimmed `cache.bin`, old `ota_cur.bin`, and deleted EPG files keep victim `u` high -> `day_waf` rises sharply (~2.5–4.5+) even when bg GC runs during standby.
- **Comparison 2: OTA at the end of standby**:
  - Starting OTA with little standby time left either leaves no post-OTA trim/idle refill window (causing foreground GC in the next active period) or overruns into active (violating `RULE OTA still running in active`).
- **Check-off #4 (remove only post-OTA `fstrim`)**:
  - Old 96 MB `ota_cur.bin` remains valid on eMMC during post-OTA bg GC -> higher `day_waf` and fewer free blocks recovered before active (or longer bg GC).
- **Check-off #5 (`bg_idle_ms=300`)**:
  - Because `epgwriter` uses buffered `write()` + `fdatasync()` every 2 MB (~1 s) and `uiburst` runs every 1 s, ~0.8–0.9 s idle windows exist during active periods. Reducing `bg_idle_ms` from 1000 to 300 allows bg GC to run during active periods, keeping `free_blocks` higher at the risk of occasional read contention if bg GC overlaps a burst.

## DFTL (`cmt_kb` 0, 128, 32 at OP 10%, uniform random)
- `cmt_kb=0`: full map in SRAM, `map_writes = 0`, baseline WAF (~6.8).
- `cmt_kb=128` (16,384 entries = 12.5% of 131,072 LPNs): moderate `map_writes` and map-block GC, slightly higher WAF than `cmt_kb=0`.
- `cmt_kb=32` (4,096 entries = 3.125% of 131,072 LPNs): frequent dirty CMT evictions with very few dirty entries coalesced per translation page (~1–3), much higher `map_writes` and noticeably higher total WAF.
