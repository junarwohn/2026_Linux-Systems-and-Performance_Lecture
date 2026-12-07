/*
 * gc.c: garbage collection and wear leveling policy (lecture p.23, p.27, p.30).
 * Assignment 12, Level 1: fill in the four functions marked TODO.
 *
 * ftl.c calls these functions; they only decide and use the ftl_* calls below.
 *
 *   gc_pick_victim()    which full block to clean (greedy or cost-benefit, p.27)
 *   gc_clean(b)         copy the valid units of b, then erase b (p.23)
 *   wl_pick_free()      which free block to open next (dynamic WL, p.30)
 *   wl_static_victim()  a cold block whose data should move (static WL, p.30)
 *
 * Read-only view of the FTL:
 *   ftl_nblk(), ftl_blk_units()            number of blocks, 4 KB units per block
 *   ftl_blk_state(b)                       B_FREE, B_OPEN, B_FULL
 *   ftl_blk_can_clean(b)                   1 if b may be a victim (full data block)
 *   ftl_blk_valid(b), ftl_unit_valid(b,i)  valid units of b, is unit i valid
 *   ftl_blk_erases(b)                      erase count of b
 *   ftl_blk_mtime(b), ftl_now()            logical time (host units written) of the
 *                                          last write or invalidation in b, and now
 * Actions:
 *   ftl_copy_unit(b, i)                    move valid unit i of b to the GC stream
 *   ftl_erase(b)                           erase b; it joins the free pool
 * Settings: cfg.gc_policy (GC_GREEDY or GC_CB), cfg.wl_gap.
 *
 * emmcsim checks what you do: a wrong block or an erase that loses valid data
 * is counted in "emmcctl stat" (BUG line, bad_picks and lost_units), and an
 * lpn whose data was erased reads back as 0xFF.
 */
#include "emmc.h"

/* Return the block GC should clean next, or -1 if there is none.
 * Only blocks with ftl_blk_can_clean(b) == 1 may be returned.
 *   GC_GREEDY  the block with the fewest valid units
 *   GC_CB      the block with the largest age * (1 - u) / (2u), u = valid / units,
 *              age = ftl_now() - ftl_blk_mtime(b) (lecture p.27)            */
int gc_pick_victim(void)
{
    uint32_t nblk = ftl_nblk();
    uint32_t units = ftl_blk_units();
    uint64_t now = ftl_now();
    int best = -1;
    uint32_t best_valid = UINT32_MAX;
    double best_score = -1.0;

    for (uint32_t b = 0; b < nblk; b++) {
        if (!ftl_blk_can_clean(b))
            continue;
        uint32_t v = ftl_blk_valid(b);
        if (v == units)
            continue; /* 100% valid block frees no space */
        if (cfg.gc_policy == GC_GREEDY) {
            if (best < 0 || v < best_valid) {
                best = (int)b;
                best_valid = v;
            }
        } else { /* GC_CB: maximize age * (1 - u) / (2 * u) */
            if (v == 0)
                return (int)b; /* zero copy cost: infinite benefit/cost */
            double u = (double)v / (double)units;
            uint64_t mt = ftl_blk_mtime(b);
            double age = now > mt ? (double)(now - mt) : 0.0;
            double score = age * (1.0 - u) / (2.0 * u);
            if (best < 0 || score > best_score || (score == best_score && v < best_valid)) {
                best = (int)b;
                best_score = score;
                best_valid = v;
            }
        }
    }
    return best;
}

/* Clean block b: move every valid unit to the GC stream, then erase b.
 * The order matters: what is erased before it was copied is gone (p.23, p.26). */
void gc_clean(uint32_t b)
{
    uint32_t units = ftl_blk_units();
    for (uint32_t i = 0; i < units; i++) {
        if (ftl_unit_valid(b, i))
            ftl_copy_unit(b, i);
    }
    ftl_erase(b);
}

/* Dynamic wear leveling (only called when wl=1): which free block should the
 * FTL open next? Return a block with ftl_blk_state(b) == B_FREE, or -1 to take
 * the oldest free block (p.30).                                             */
int wl_pick_free(void)
{
    uint32_t nblk = ftl_nblk();
    int best = -1;
    uint32_t best_erases = UINT32_MAX;

    for (uint32_t b = 0; b < nblk; b++) {
        if (ftl_blk_state(b) != B_FREE)
            continue;
        uint32_t e = ftl_blk_erases(b);
        if (best < 0 || e < best_erases) {
            best = (int)b;
            best_erases = e;
        }
    }
    return best;
}

/* Static wear leveling (only called when wl=1, after GC): if the erase counts
 * of the blocks differ by more than cfg.wl_gap, return a cleanable block whose
 * data has not moved for a long time, so that GC moves it and the worn-little
 * block joins the free pool. Otherwise return -1 (p.30).                    */
int wl_static_victim(void)
{
    uint32_t nblk = ftl_nblk();
    uint32_t min_e = UINT32_MAX, max_e = 0;
    int best = -1;
    uint32_t best_e = UINT32_MAX;
    uint64_t best_mtime = UINT64_MAX;

    for (uint32_t b = 0; b < nblk; b++) {
        uint32_t e = ftl_blk_erases(b);
        if (e < min_e) min_e = e;
        if (e > max_e) max_e = e;
        if (!ftl_blk_can_clean(b))
            continue;
        uint64_t mt = ftl_blk_mtime(b);
        if (best < 0 || e < best_e || (e == best_e && mt < best_mtime)) {
            best = (int)b;
            best_e = e;
            best_mtime = mt;
        }
    }
    if (best < 0 || max_e <= min_e || (max_e - min_e) <= cfg.wl_gap)
        return -1;
    if (best_e >= max_e || (max_e - best_e) <= cfg.wl_gap)
        return -1;
    return best;
}
