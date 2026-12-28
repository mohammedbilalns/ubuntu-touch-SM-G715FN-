// SPDX-License-Identifier: GPL-2.0
// SM-G715FN NT36672A only. Never grab input, inject events or open a writable device.
#include "touch.h"
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

static bool identify(int fd, struct touch_state *state)
{
    char name[64] = {0};
    struct input_id id;
    struct input_absinfo slot, x, y;
    if (ioctl(fd, EVIOCGNAME(sizeof name), name) <= 0 ||
        strncmp(name, "sec_touchscreen", sizeof name) ||
        ioctl(fd, EVIOCGID, &id) || id.bustype != BUS_I2C ||
        ioctl(fd, EVIOCGABS(ABS_MT_SLOT), &slot) || slot.minimum || slot.maximum != SLOTS - 1 ||
        slot.value < 0 || slot.value >= SLOTS ||
        ioctl(fd, EVIOCGABS(ABS_MT_POSITION_X), &x) || x.minimum ||
        (x.maximum != WIDTH && x.maximum != WIDTH - 1) ||
        ioctl(fd, EVIOCGABS(ABS_MT_POSITION_Y), &y) || y.minimum ||
        (y.maximum != HEIGHT && y.maximum != HEIGHT - 1))
        return false;

    // Type B reports deltas. Seed all slots before the first SYN_REPORT.
    int ids[SLOTS + 1] = { ABS_MT_TRACKING_ID };
    int xs[SLOTS + 1] = { ABS_MT_POSITION_X };
    int ys[SLOTS + 1] = { ABS_MT_POSITION_Y };
    if (ioctl(fd, EVIOCGMTSLOTS(sizeof ids), ids) ||
        ioctl(fd, EVIOCGMTSLOTS(sizeof xs), xs) ||
        ioctl(fd, EVIOCGMTSLOTS(sizeof ys), ys))
        return false;
    *state = (struct touch_state){ .slot = slot.value };
    for (int i = 0; i < SLOTS; ++i) {
        if (xs[i+1] < 0 || xs[i+1] > WIDTH || ys[i+1] < 0 || ys[i+1] > HEIGHT)
            return false;
        state->fingers[i].x = xs[i+1];
        state->fingers[i].y = ys[i+1];
        state->fingers[i].active = ids[i+1] >= 0;
        state->held |= state->fingers[i].active;
    }
    return true;
}

int touch_open(struct touch_state *state)
{
    // Check the name in sysfs first. Opening an unrelated input node can wake its driver.
    for (int i = 0; i < 32; ++i) {
        char path[64], name[32];
        snprintf(path, sizeof path, "/sys/class/input/event%d/device/name", i);
        int fd = open(path, O_RDONLY | O_CLOEXEC);
        if (fd < 0) continue;
        ssize_t n = read(fd, name, sizeof name);
        close(fd);
        static const char expected[] = "sec_touchscreen\n";
        if (n != sizeof expected - 1 || memcmp(name, expected, sizeof expected - 1))
            continue;
        snprintf(path, sizeof path, "/dev/input/event%d", i);
        fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
        if (fd < 0) continue;
        if (identify(fd, state)) return fd;
        close(fd);
    }
    return -1;
}

// Return one tap per single-finger press, only at a complete frame boundary.
// Stop on loss of synchronization instead of guessing the selected slot.
int touch_event(struct touch_state *s, const struct input_event *e, int *x, int *y)
{
    int v = e->value;
    if (e->type == EV_ABS) {
        switch (e->code) {
        case ABS_MT_SLOT:
            if (v < 0 || v >= SLOTS) return -1;
            s->slot = v;
            break;
        case ABS_MT_TRACKING_ID:
            s->fingers[s->slot].active = v >= 0;
            break;
        case ABS_MT_POSITION_X:
            if (v < 0 || v > WIDTH) return -1;
            s->fingers[s->slot].x = v;
            break;
        case ABS_MT_POSITION_Y:
            if (v < 0 || v > HEIGHT) return -1;
            s->fingers[s->slot].y = v;
            break;
        }
    }
    if (e->type != EV_SYN) return 0;
    if (e->code == SYN_DROPPED) return -1;
    if (e->code != SYN_REPORT) return 0;
    int count = 0, index = 0;
    for (int i = 0; i < SLOTS; ++i)
        if (s->fingers[i].active) {
            index = i;
            ++count;
        }
    bool tap = !s->held && count == 1;
    s->held = count != 0;
    if (!tap) return 0;
    *x = s->fingers[index].x;
    *y = s->fingers[index].y;
    if (*x == WIDTH) --*x;
    if (*y == HEIGHT) --*y;
    return 1;
}

int touch_next(int fd, struct touch_state *state, int *x, int *y)
{
    for (;;) {
        struct input_event event;
        ssize_t n = read(fd, &event, sizeof event);
        if (n < 0 && errno == EINTR) continue;
        if (n != sizeof event) return -1;
        int result = touch_event(state, &event, x, y);
        if (result) return result;
    }
}
