/*
 * Comparison policy 2 (Level 3): start OTA near the end of standby.
 * Runs initial fstrim and EPG fstrim normally, but delays OTA until
 * left_s <= 3.0 s so there is no post-OTA fstrim/idle refill before active.
 */
#include "maintpolicy.h"

int maint_decide(const struct maint_view *v)
{
    if (!v->standby)
        return M_NONE;
    if (v->fstrim_running || v->ota == OTA_RUNNING)
        return M_NONE;

    if (v->left_s >= 2.0 && (v->since_fstrim_s > 1e8 || v->deleted_mb >= 4.0))
        return M_FSTRIM;

    if (v->ota == OTA_WAITING && v->left_s <= 3.0 && v->left_s >= 0.5)
        return M_START_OTA;

    return M_NONE;
}
