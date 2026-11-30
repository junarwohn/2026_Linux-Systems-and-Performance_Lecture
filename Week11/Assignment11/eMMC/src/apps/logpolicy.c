/*
 * logpolicy.c: when log lines go from RAM to the file and the device (Assignment 11, Level 2).
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "logpolicy.h"

struct logpolicy {
    int fd, use_fdatasync;
    int io_error;
    char *buf;
    size_t capacity, used;
    uint64_t oldest_ns, last_seq, delay_ns;
    uint64_t durable_seq, syncs;
};

static int write_all(int fd, const char *p, size_t n)
{
    while (n) {
        ssize_t w = write(fd, p, n);
        if (w < 0) {
            if (errno == EINTR) {
                continue;
            }
            return -1;
        }
        if (!w) {
            errno = EIO;
            return -1;
        }
        p += w;
        n -= (size_t)w;
    }
    return 0;
}

static int sync_fd(int fd, int data_only)
{
    int rc;
    do {
        rc = data_only ? fdatasync(fd) : fsync(fd);
    } while (rc < 0 && errno == EINTR);
    return rc;
}

static int open_log(const char *path)
{
    const char *slash = strrchr(path, '/');
    const char *name = slash ? slash + 1 : path;
    char *parent = slash && slash != path ? strndup(path, (size_t)(slash - path)) : NULL;
    if (slash && slash != path && !parent) {
        return -1;
    }
    int dir = open(parent ? parent : (slash ? "/" : "."), O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    free(parent);
    if (dir < 0) {
        return -1;
    }
    int fd = openat(dir, name, O_WRONLY | O_CREAT | O_TRUNC | O_APPEND | O_CLOEXEC, 0644);
    if (fd >= 0 && (sync_fd(fd, 0) < 0 || sync_fd(dir, 0) < 0)) {
        int error = errno;
        close(fd);
        fd = -1;
        errno = error;
    }
    int error = errno;
    close(dir);
    errno = error;
    return fd;
}

static int sync_lines(struct logpolicy *lp, const char *lines, size_t len, uint64_t seq)
{
    if (write_all(lp->fd, lines, len) < 0 || sync_fd(lp->fd, lp->use_fdatasync) < 0) {
        /* A partial append may already be on disk. Do not replay the batch. */
        lp->io_error = errno;
        return -1;
    }
    lp->syncs++;
    lp->durable_seq = seq;
    return 0;
}

static int flush_buffer(struct logpolicy *lp)
{
    if (lp->io_error) {
        errno = lp->io_error;
        return -1;
    }
    if (lp->used && sync_lines(lp, lp->buf, lp->used, lp->last_seq) < 0) {
        return -1;
    }
    lp->used = 0;
    return 0;
}

struct logpolicy *lp_open(const struct lp_params *p)
{
    if ((uint64_t)p->buf_kb * 1024 > SIZE_MAX) {
        errno = EOVERFLOW;
        return NULL;
    }
    struct logpolicy *lp = calloc(1, sizeof *lp);
    if (!lp) {
        return NULL;
    }
    lp->capacity = (size_t)p->buf_kb * 1024;
    lp->delay_ns = (uint64_t)p->max_delay_ms * 1000000;
    lp->use_fdatasync = p->use_fdatasync;
    if (lp->capacity && !(lp->buf = malloc(lp->capacity))) {
        free(lp);
        return NULL;
    }
    lp->fd = open_log(p->path);
    if (lp->fd < 0) {
        free(lp->buf);
        free(lp);
        return NULL;
    }
    return lp;
}

int lp_append(struct logpolicy *lp, const char *line, size_t len, int level, uint64_t seq,
    uint64_t now_ns)
{
    if (lp_tick(lp, now_ns) < 0) {
        return -1;
    }
    int direct = len > lp->capacity || !lp->delay_ns || !len;
    if (direct || len > lp->capacity - lp->used) {
        if (flush_buffer(lp) < 0) {
            return -1;
        }
    }
    if (direct) {
        return sync_lines(lp, line, len, seq);
    }
    if (!lp->used) {
        lp->oldest_ns = now_ns;
    }
    memcpy(lp->buf + lp->used, line, len);
    lp->used += len;
    lp->last_seq = seq;
    if (level != 0) {
        return flush_buffer(lp);
    }
    return 0;
}

int lp_tick(struct logpolicy *lp, uint64_t now_ns)
{
    if (lp->io_error || (lp->used && now_ns - lp->oldest_ns >= lp->delay_ns)) {
        return flush_buffer(lp);
    }
    return 0;
}

uint64_t lp_durable_seq(const struct logpolicy *lp)
{
    return lp->durable_seq;
}
uint64_t lp_syncs(const struct logpolicy *lp)
{
    return lp->syncs;
}

int lp_close(struct logpolicy *lp)
{
    int rc = flush_buffer(lp);
    int error = errno;
    if (close(lp->fd) < 0 && rc == 0) {
        rc = -1;
        error = errno;
    }
    free(lp->buf);
    free(lp);
    errno = error;
    return rc;
}
