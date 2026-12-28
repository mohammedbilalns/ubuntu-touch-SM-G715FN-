// SPDX-License-Identifier: GPL-2.0
#ifndef XCOVER_TOUCH_H
#define XCOVER_TOUCH_H
#include <linux/input.h>
#include <stdbool.h>

enum { WIDTH = 1080, HEIGHT = 2340, SLOTS = 10 };

struct touch_state {
    int slot;
    bool held;
    struct { int x, y; bool active; } fingers[SLOTS];
};

int touch_open(struct touch_state *state);
int touch_event(struct touch_state *state, const struct input_event *event, int *x, int *y);
int touch_next(int fd, struct touch_state *state, int *x, int *y);
int boot_status(int self_test);
int touch_panel(void (*status)(const char *));
#endif
