/*
 * maintpolicy.c: when should the TV trim, run the OTA, and leave the eMMC
 * alone? (Assignment 12, Level 3). Read maintpolicy.h first.
 *
 * tvmaintd calls maint_decide() every 200 ms. Return M_NONE, M_START_OTA or
 * M_FSTRIM. Things to think about (lecture p.29, p.31, p.46, p.68-69):
 *   - what the eMMC still thinks is valid after files were deleted
 *   - what background GC needs from the host, and how long it takes
 *   - when the OTA can run without breaking a product rule
 */
#include "maintpolicy.h"

int maint_decide(const struct maint_view *v)
{
    /* Product rule: never run OTA or fstrim during active periods. */
    if (!v->standby)
        return M_NONE;

    /* Do not overlap maintenance operations; leave eMMC idle while one runs. */
    if (v->fstrim_running || v->ota == OTA_RUNNING)
        return M_NONE;

    /* 1. Trim at the start of standby:
     *    - On first standby (since_fstrim_s very large), trim untrimmed deletions
     *      accumulated before boot/startup (e.g., deleted cache.bin).
     *    - After OTA finishes (old image deleted) or after active EPG deletions,
     *      trim deleted space before letting background GC refill free blocks.
     *    Keep a 2 s safety margin so fstrim completes well before active starts. */
    if (v->left_s >= 2.0 && (v->since_fstrim_s > 1e8 || v->deleted_mb >= 4.0))
        return M_FSTRIM;

    /* 2. Run today's OTA once during standby after initial trim and background GC
     *    have refilled the free pool (bkops == 0), with ample remaining standby time
     *    for OTA + post-OTA fstrim + background GC refill.
     *    On the final standby, allow a fallback start if free blocks are still
     *    below gc_high so today's OTA always finishes within the day. */
    if (v->ota == OTA_WAITING) {
        double min_ota_window = 10.0;
        if (v->left_s >= min_ota_window && v->bkops == 0)
            return M_START_OTA;
        if (v->cycle == v->ncycles && v->left_s <= 14.0 && v->left_s >= 6.0)
            return M_START_OTA;
    }

    /* 3. Otherwise stay idle so eMMC auto BKOPS refills free_blocks to gc_high. */
    return M_NONE;
}
