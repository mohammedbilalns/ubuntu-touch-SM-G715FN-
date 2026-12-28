// Host-only replay of the NT36672A's type B event stream.
#include <assert.h>
#include <stdio.h>
#include "../linux/touch.h"

static struct touch_state state;
static int x, y;
static int send_event(int type, int code, int value)
{
    struct input_event event = { .type = type, .code = code, .value = value };
    return touch_event(&state, &event, &x, &y);
}
#define abs_event(code, value) assert(send_event(EV_ABS, code, value) == 0)
#define report() send_event(EV_SYN, SYN_REPORT, 0)
int main(void)
{
    abs_event(ABS_MT_SLOT, 2);
    abs_event(ABS_MT_TRACKING_ID, 42);
    abs_event(ABS_MT_POSITION_X, 1080);
    abs_event(ABS_MT_POSITION_Y, 2340);
    assert(report() == 1 && x == 1079 && y == 2339);
    abs_event(ABS_MT_POSITION_X, 500);
    assert(report() == 0); // Do not repeat actions while held.
    abs_event(ABS_MT_TRACKING_ID, -1);
    assert(report() == 0);
    abs_event(ABS_MT_TRACKING_ID, 43);
    assert(report() == 1 && x == 500 && y == 2339); // Unchanged axes are omitted.
    abs_event(ABS_MT_TRACKING_ID, -1);
    abs_event(ABS_MT_SLOT, 1);
    abs_event(ABS_MT_TRACKING_ID, 44);
    abs_event(ABS_MT_SLOT, 3);
    abs_event(ABS_MT_TRACKING_ID, 45);
    assert(report() == 0);
    abs_event(ABS_MT_TRACKING_ID, -1);
    assert(report() == 0);
    abs_event(ABS_MT_SLOT, 1);
    abs_event(ABS_MT_TRACKING_ID, -1);
    assert(report() == 0);
    abs_event(ABS_MT_SLOT, 0);
    abs_event(ABS_MT_TRACKING_ID, 46);
    assert(report() == 1 && x == 0 && y == 0);
    assert(send_event(EV_SYN, SYN_DROPPED, 0) == -1);
    assert(send_event(EV_ABS, ABS_MT_SLOT, 10) == -1);
    assert(send_event(EV_ABS, ABS_MT_SLOT, -1) == -1);
    assert(send_event(EV_ABS, ABS_MT_POSITION_Y, 2341) == -1);
    assert(send_event(EV_ABS, ABS_MT_POSITION_X, -1) == -1);
    puts("PASS single tap, edge clipping, retained axes, multi-touch and stream loss");
}
