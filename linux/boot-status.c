// SPDX-License-Identifier: GPL-2.0
// Read-only system status. Render only on the known XCover Pro fbdev layout.
#include "touch.h"
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/utsname.h>
#include <unistd.h>

static const uint8_t font[4096] = {
#include "font.inc"
};

enum { LEFT = 84, TOP = 1900, BOTTOM = 2120 };
static const uint32_t MARKER = 0xff94ef94;

struct panel {
    bool testing, marked;
    int x, y;
};

static void line(uint32_t *pixels, int y, int scale, uint32_t color, const char *s)
{
    int x = 84;
    if (y < 0 || y + 16 * scale > HEIGHT)
        return;
    for (; *s && x + 8 * scale <= WIDTH - 84; ++s, x += 8 * scale) {
        const uint8_t *glyph = font + 16 * (unsigned char)*s;
        for (int row = 0; row < 16 * scale; ++row)
            for (int col = 0; col < 8 * scale; ++col)
                if (glyph[row / scale] & (0x80 >> (col / scale)))
                    pixels[(y + row) * WIDTH + x + col] = color;
    }
}

static void render(uint32_t *pixels)
{
    struct utsname sys;
    for (size_t i = 0; i < WIDTH * HEIGHT; ++i)
        pixels[i] = 0xff131519;
    line(pixels, 220, 4, 0xffbcbcbc, "GALAXY XCOVER PRO");
    line(pixels, 440, 7, 0xffffffff, "Ubuntu 22.04");
    line(pixels, 610, 4, 0xff94ef94, "Linux userspace started");
    if (uname(&sys) == 0) {
        line(pixels, 930, 3, 0xffbcbcbc, "KERNEL");
        line(pixels, 1010, 3, 0xffffffff, sys.release);
    }
    line(pixels, 1190, 3, 0xffbcbcbc, "ROOT FILESYSTEM");
    line(pixels, 1270, 4, 0xffffffff, "RAM / volatile");
    line(pixels, 1470, 3, 0xffbcbcbc, "STORAGE");
    line(pixels, 1550, 3, 0xffffffff, "No partitions mounted");
}

static bool tap(struct panel *view, int x, int y)
{
    if (x >= LEFT && x < WIDTH - LEFT && y >= TOP && y < BOTTOM) {
        *view = (struct panel){ .testing = !view->testing };
        return true;
    }
    if (!view->testing) return false;
    view->x = x;
    view->y = y;
    view->marked = true;
    return true;
}

static void render_panel(uint32_t *pixels, const struct panel *view)
{
    if (!view->testing) {
        render(pixels);
    } else {
        for (size_t i = 0; i < WIDTH * HEIGHT; ++i)
            pixels[i] = 0xff131519;
        line(pixels, 220, 6, 0xffffffff, "Touch test");
        line(pixels, 390, 3, 0xffbcbcbc, "Tap to place a marker");
        if (view->marked) {
            char coords[48];
            snprintf(coords, sizeof coords, "X %d    Y %d", view->x, view->y);
            line(pixels, 540, 4, MARKER, coords);
        }
    }
    for (int y = TOP; y < BOTTOM; ++y)
        for (int x = LEFT; x < WIDTH - LEFT; ++x)
            pixels[y * WIDTH + x] = 0xff404650;
    line(pixels, TOP + 78, 4, 0xffffffff,
         view->testing ? "     Back to status" : "       Touch test");
    if (view->marked) {
        for (int dy = -34; dy <= 34; ++dy)
            for (int dx = -34; dx <= 34; ++dx) {
                int x = view->x + dx, y = view->y + dy;
                if (x >= 0 && x < WIDTH && y >= 0 && y < HEIGHT && dx*dx + dy*dy <= 34*34)
                    pixels[y * WIDTH + x] = MARKER;
            }
    }
}

static int read_mode(int fd, struct fb_var_screeninfo *v, size_t size)
{
    struct fb_fix_screeninfo fixed;
    return ioctl(fd, FBIOGET_FSCREENINFO, &fixed) == 0 &&
           ioctl(fd, FBIOGET_VSCREENINFO, v) == 0 &&
           v->xres == WIDTH && v->yres == HEIGHT && v->bits_per_pixel == 32 &&
           v->xres_virtual == WIDTH && v->yres_virtual >= HEIGHT && !v->xoffset &&
           fixed.line_length == 4 * WIDTH && fixed.smem_len >= size;
}

static int run_panel(int fd, struct fb_var_screeninfo *v, uint32_t *pixels,
                     void (*status)(const char *))
{
    status("COMPACT_DISPLAY_READY");
    struct touch_state state;
    int input = -1;
    for (int i = 0; i < 10; ++i) {
        input = touch_open(&state);
        if (input >= 0) break;
        sleep(1);
    }
    if (input < 0) {
        status("COMPACT_TOUCH_UNAVAILABLE");
        return 0;
    }

    status("COMPACT_TOUCH_READY");
    struct panel view = {0};
    int x, y;
    render_panel(pixels, &view);
    int result = ioctl(fd, FBIOPAN_DISPLAY, v);
    while (result >= 0) {
        if (touch_next(input, &state, &x, &y) < 0) {
            status("COMPACT_TOUCH_LOST");
            render(pixels);
            result = ioctl(fd, FBIOPAN_DISPLAY, v);
            break;
        }
        if (tap(&view, x, y)) {
            render_panel(pixels, &view);
            result = ioctl(fd, FBIOPAN_DISPLAY, v);
        }
    }
    int err = errno;
    close(input);
    errno = err;
    return result < 0 ? 7 : 0;
}

int touch_panel(void (*status)(const char *))
{
    size_t size = WIDTH * HEIGHT * sizeof(uint32_t);
    struct fb_var_screeninfo v;
    int fd = open("/dev/fb0", O_RDWR | O_CLOEXEC);
    if (fd < 0)
        return 1;
    int failed = 2;
    // Exynos DPU20 returns success without presenting in INIT or OFF.
    // Its pan path also omits decon_set_par, so reapply the existing mode.
    if (!read_mode(fd, &v, size))
        goto done;
    failed = 3;
    if (ioctl(fd, FBIOBLANK, FB_BLANK_UNBLANK) < 0)
        goto done;
    v.yoffset = 0;
    v.activate = FB_ACTIVATE_NOW | FB_ACTIVATE_FORCE;
    failed = 4;
    if (ioctl(fd, FBIOPUT_VSCREENINFO, &v) < 0)
        goto done;
    failed = 5;
    if (!read_mode(fd, &v, size))
        goto done;
    failed = 6;
    uint32_t *pixels = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (pixels == MAP_FAILED) goto done;
    render(pixels);
    v.yoffset = 0;
    v.activate = FB_ACTIVATE_NOW;
    failed = ioctl(fd, FBIOPAN_DISPLAY, &v) < 0 ? 7 : 0;
    if (!failed && status)
        failed = run_panel(fd, &v, pixels, status);
    int pan_err = errno;
    munmap(pixels, size);
    errno = pan_err;
done:
    {
        int err = errno;
        close(fd);
        errno = err;
    }
    return failed;
}

int boot_status(int self_test)
{
    size_t size = WIDTH * HEIGHT * sizeof(uint32_t);
    if (self_test) {
        uint32_t *test = calloc(1, size);
        if (!test) return 1;
        render(test);
        size_t lit = 0;
        for (size_t i = 0; i < WIDTH * HEIGHT; ++i)
            lit += test[i] != 0xff131519;
        struct panel view = {0};
        struct touch_state state = {0};
        int x, y;
        const struct input_event events[] = {
            { .type = EV_ABS, .code = ABS_MT_TRACKING_ID, .value = 1 },
            { .type = EV_ABS, .code = ABS_MT_POSITION_X, .value = WIDTH / 2 },
            { .type = EV_ABS, .code = ABS_MT_POSITION_Y, .value = TOP + 40 },
            { .type = EV_SYN, .code = SYN_REPORT }
        };
        int pressed = 0;
        for (unsigned i = 0; i < sizeof events / sizeof events[0]; ++i)
            pressed = touch_event(&state, &events[i], &x, &y);
        bool ok = pressed == 1 && tap(&view, x, y) && view.testing && tap(&view, 0, 0);
        render_panel(test, &view);
        ok = ok && test[0] == MARKER;
        free(test);
        return lit > 10000 && ok ? 0 : 1;
    }
    return touch_panel(NULL);
}

#ifndef STATUS_LIBRARY
int main(int argc, char **argv)
{
    (void)argv;
    return boot_status(argc == 2);
}
#endif
