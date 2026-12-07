/*
 * Comparison policy 1 (Level 3): no fstrim at all.
 * Identical to proposed policy except M_FSTRIM is never returned.
 */
#include "maintpolicy.h"

int maint_decide(const struct maint_view *v)
{
    if (!v->standby)
        return M_NONE;
    if (v->fstrim_running || v->ota == OTA_RUNNING)
        return M_NONE;

    if (v->ota == OTA_WAITING) {
        if (v->left_s >= 10.0 && v->bkops == 0)
            return M_START_OTA;
        if (v->cycle == v->ncycles && v->left_s <= 14.0 && v->left_s >= 6.0)
            return M_START_OTA;
    }
    return M_NONE;
}
