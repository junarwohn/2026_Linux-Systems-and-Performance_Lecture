/*
 * otapolicy.c: when the OTA writer may send its next chunk (Assignment 11, Level 3).
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>
#include "otapolicy.h"

#define NS_PER_MS 1000000ull
#define NS_PER_SEC 1000000000ull

struct ota_policy {
    int stat_fd;
    double rate_mbps;
    uint64_t quiet_ns, quiet_until, last_reads, last_grant;
    uint64_t paused_ns;
};

static uint64_t now_ns(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * NS_PER_SEC + (uint64_t)ts.tv_nsec;
}

static void sleep_until(uint64_t deadline)
{
    struct timespec ts = {
        (time_t)(deadline / NS_PER_SEC), (long)(deadline % NS_PER_SEC),
    };
    while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &ts, NULL) == EINTR) {
    }
}

/* Snapshot field 1 of /sys/block/<dev>/stat at offset zero on each poll. */
static int reads_completed(int fd, uint64_t *reads)
{
    char text[64];
    ssize_t n;
    do {
        n = pread(fd, text, sizeof text - 1, 0);
    } while (n < 0 && errno == EINTR);
    if (n < 0) {
        return -1;
    }
    text[n] = '\0';
    char *end;
    errno = 0;
    unsigned long long count = strtoull(text, &end, 10);
    if (errno || end == text || (*end != ' ' && *end != '\t' && *end != '\n')) {
        errno = EIO;
        return -1;
    }
    *reads = count;
    return 0;
}

struct ota_policy *op_open(const struct op_params *p)
{
    if (!isfinite(p->rate_mbps) || p->rate_mbps < 0.0) {
        errno = EINVAL;
        return NULL;
    }
    struct ota_policy *op = calloc(1, sizeof *op);
    if (!op) {
        return NULL;
    }
    op->stat_fd = -1;
    op->rate_mbps = p->rate_mbps;
    op->quiet_ns = (uint64_t)p->quiet_ms * NS_PER_MS;
    if (op->quiet_ns) {
        op->stat_fd = open(p->stat_path, O_RDONLY | O_CLOEXEC);
        if (op->stat_fd < 0 || reads_completed(op->stat_fd, &op->last_reads) < 0) {
            int error = errno;
            op_close(op);
            errno = error;
            return NULL;
        }
    }
    op->last_grant = now_ns();
    return op;
}

static uint64_t rate_deadline(const struct ota_policy *op, uint64_t bytes)
{
    if (!op->rate_mbps) {
        return 0;
    }
    /* Match otawriter's MiB/s units. Idle time does not accrue burst credit. */
    long double ns = (long double)bytes * NS_PER_SEC / (op->rate_mbps * 1048576.0L);
    if (ns >= UINT64_MAX - op->last_grant) {
        return UINT64_MAX;
    }
    uint64_t whole = (uint64_t)ns;
    return op->last_grant + whole + (ns > whole);
}

void op_wait(struct ota_policy *op, uint64_t chunk_bytes)
{
    uint64_t rate_until = rate_deadline(op, chunk_bytes);
    if (op->stat_fd < 0) {
        if (rate_until) {
            sleep_until(rate_until);
        }
        op->last_grant = now_ns();
        return;
    }

    for (;;) {
        uint64_t reads;
        int activity = reads_completed(op->stat_fd, &reads) == 0 && reads != op->last_reads;
        uint64_t now = now_ns();
        if (activity) {
            op->last_reads = reads;
            op->quiet_until = now + op->quiet_ns;
        }
        uint64_t ready = rate_until > op->quiet_until ? rate_until : op->quiet_until;
        if (now >= ready) {
            op->last_grant = now;
            return;
        }
        uint64_t poll = now + NS_PER_MS;
        sleep_until(ready < poll ? ready : poll);
        /* Count only time added by the quiet rule, beyond the rate deadline. */
        if (op->quiet_until > rate_until) {
            uint64_t start = now > rate_until ? now : rate_until;
            uint64_t end = now_ns();
            if (end > start) {
                op->paused_ns += end - start;
            }
        }
    }
}

uint64_t op_paused_ns(const struct ota_policy *op)
{
    return op->paused_ns;
}

void op_close(struct ota_policy *op)
{
    if (op->stat_fd >= 0) {
        close(op->stat_fd);
    }
    free(op);
}
