/*
 * Check-off #4 comparison policy (Level 3): remove only the post-OTA fstrim
 * in Cycle 1 standby; keep initial standby fstrim and Cycle 2/3 EPG fstrim.
 */
#include "maintpolicy.h"

int maint_decide(const struct maint_view *v)
{
    if (!v->standby)
        return M_NONE;
    if (v->fstrim_running || v->ota == OTA_RUNNING)
        return M_NONE;

    /* Skip only the fstrim immediately after OTA completes in Cycle 1. */
    if (!(v->ota == OTA_DONE && v->cycle == 1)) {
        if (v->left_s >= 2.0 && (v->since_fstrim_s > 1e8 || v->deleted_mb >= 4.0))
            return M_FSTRIM;
    }

    if (v->ota == OTA_WAITING) {
        if (v->left_s >= 10.0 && v->bkops == 0)
            return M_START_OTA;
        if (v->cycle == v->ncycles && v->left_s <= 14.0 && v->left_s >= 6.0)
            return M_START_OTA;
    }
    return M_NONE;
}
