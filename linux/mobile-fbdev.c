// SPDX-License-Identifier: GPL-2.0
// Separate fbdev + NT36672A backend for linux/mobile.c. Keeps QEMU backend unchanged.
#include "mobile-fbdev.h"
#include "touch.h"
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <stddef.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>

_Static_assert((int)FB_W == (int)WIDTH && (int)FB_H == (int)HEIGHT,
               "fbdev dimensions must match touch.h");
_Static_assert(FB_W == 2 * MOBILE_W && FB_H == 2 * MOBILE_H, "expected exact 2x scale");

void mobile_fbdev_blit2x(const unsigned char src[MOBILE_H][MOBILE_W][3], uint32_t *dst)
{
    for (int y = 0; y < MOBILE_H; ++y) {
        uint32_t *row0 = dst + (size_t)(2 * y) * FB_W;
        uint32_t *row1 = row0 + FB_W;
        for (int x = 0; x < MOBILE_W; ++x) {
            const unsigned char *p = src[y][x];
            uint32_t px = 0xff000000u | ((uint32_t)p[0] << 16) |
                          ((uint32_t)p[1] << 8) | (uint32_t)p[2];
            size_t dx = (size_t)(2 * x);
            row0[dx] = px;
            row0[dx + 1] = px;
            row1[dx] = px;
            row1[dx + 1] = px;
        }
    }
}

int mobile_fbdev_scale_coord(int raw, int raw_max, int logical_max)
{
    if (raw < 0)
        return 0;
    if (raw >= raw_max)
        return logical_max - 1;
    return raw / 2;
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

int mobile_fbdev_run(void (*render_cb)(void),
                     const unsigned char src[MOBILE_H][MOBILE_W][3],
                     void (*tap_cb)(int x, int y),
                     void (*status_cb)(const char *))
{
    size_t size = (size_t)WIDTH * HEIGHT * sizeof(uint32_t);
    struct fb_var_screeninfo v;
    int fd = open("/dev/fb0", O_RDWR | O_CLOEXEC);
    if (fd < 0)
        return 1;
    int failed = 2;
    if (!read_mode(fd, &v, size))
        goto close_fb;
    failed = 3;
    if (ioctl(fd, FBIOBLANK, FB_BLANK_UNBLANK) < 0)
        goto close_fb;
    v.yoffset = 0;
    v.activate = FB_ACTIVATE_NOW | FB_ACTIVATE_FORCE;
    failed = 4;
    if (ioctl(fd, FBIOPUT_VSCREENINFO, &v) < 0)
        goto close_fb;
    failed = 5;
    if (!read_mode(fd, &v, size))
        goto close_fb;
    failed = 6;
    uint32_t *pixels = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (pixels == MAP_FAILED)
        goto close_fb;

    render_cb();
    mobile_fbdev_blit2x(src, pixels);
    v.yoffset = 0;
    v.activate = FB_ACTIVATE_NOW;
    failed = ioctl(fd, FBIOPAN_DISPLAY, &v) < 0 ? 7 : 0;
    if (!failed) {
        if (status_cb)
            status_cb("MOBILE_DISPLAY_READY");
        struct touch_state state;
        int input = -1;
        for (int i = 0; i < 10; ++i) {
            input = touch_open(&state);
            if (input >= 0)
                break;
            sleep(1);
        }
        if (input < 0) {
            if (status_cb)
                status_cb("MOBILE_TOUCH_UNAVAILABLE");
        } else {
            if (status_cb)
                status_cb("MOBILE_TOUCH_READY");
            int tx, ty;
            while (touch_next(input, &state, &tx, &ty) > 0) {
                tap_cb(mobile_fbdev_scale_coord(tx, WIDTH, MOBILE_W),
                       mobile_fbdev_scale_coord(ty, HEIGHT, MOBILE_H));
                render_cb();
                mobile_fbdev_blit2x(src, pixels);
                if (ioctl(fd, FBIOPAN_DISPLAY, &v) < 0) {
                    failed = 7;
                    break;
                }
            }
            if (status_cb && !failed)
                status_cb("MOBILE_TOUCH_LOST");
            close(input);
        }
    }
    int err = errno;
    munmap(pixels, size);
    errno = err;
close_fb:
    {
        int err = errno;
        close(fd);
        errno = err;
    }
    return failed;
}
