// SPDX-License-Identifier: GPL-2.0
// Lightweight Xvfb -> /dev/fb0 (ABGR, 2x scale) + NT36672A touch -> XTest bridge
// for SM-G715FN (CONFIG_VT=n, CONFIG_DRM=n, decon_dsi ABGR quirk).
// Build on phone: gcc -O2 -Wall -Wextra x11-fbdev.c -lX11 -lXtst -o /usr/local/bin/x11-fbdev
#define _GNU_SOURCE
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <X11/extensions/XTest.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <linux/input.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

enum { FB_W = 1080, FB_H = 2340, WIN_W = 540, WIN_H = 1170 };
static volatile sig_atomic_t g_stop = 0;

static void on_signal(int sig)
{
    (void)sig;
    g_stop = 1;
}

static int open_touch(void)
{
    for (int i = 0; i < 16; ++i) {
        char path[32], name[64] = {0};
        snprintf(path, sizeof path, "/dev/input/event%d", i);
        int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0)
            continue;
        if (ioctl(fd, EVIOCGNAME(sizeof name - 1), name) >= 0 &&
            strstr(name, "sec_touchscreen")) {
            return fd;
        }
        close(fd);
    }
    return -1;
}

static void pump_touch(int tfd, Display *dpy, int *x, int *y, int *down, int *dirty)
{
    if (tfd < 0)
        return;
    struct input_event ev;
    while (read(tfd, &ev, sizeof ev) == (ssize_t)sizeof ev) {
        if (ev.type == EV_ABS) {
            if (ev.code == ABS_MT_POSITION_X || ev.code == ABS_X) {
                int v = ev.value / 2;
                if (v < 0) v = 0;
                if (v >= WIN_W) v = WIN_W - 1;
                *x = v;
                *dirty = 1;
            } else if (ev.code == ABS_MT_POSITION_Y || ev.code == ABS_Y) {
                int v = ev.value / 2;
                if (v < 0) v = 0;
                if (v >= WIN_H) v = WIN_H - 1;
                *y = v;
                *dirty = 1;
            } else if (ev.code == ABS_MT_TRACKING_ID) {
                int next = (ev.value >= 0);
                if (next != *down) {
                    XTestFakeMotionEvent(dpy, -1, *x, *y, CurrentTime);
                    XTestFakeButtonEvent(dpy, 1, next ? True : False, CurrentTime);
                    XFlush(dpy);
                    *down = next;
                    *dirty = 0;
                }
            }
        } else if (ev.type == EV_SYN && ev.code == SYN_REPORT && *dirty) {
            XTestFakeMotionEvent(dpy, -1, *x, *y, CurrentTime);
            XFlush(dpy);
            *dirty = 0;
        }
    }
}

static void blit_abgr_2x(const XImage *img, uint32_t *dst)
{
    unsigned long rm = img->red_mask, gm = img->green_mask, bm = img->blue_mask;
    for (int y = 0; y < WIN_H; ++y) {
        uint32_t *row0 = dst + (size_t)(2 * y) * FB_W;
        uint32_t *row1 = row0 + FB_W;
        const uint8_t *src = (const uint8_t *)img->data + (size_t)y * (size_t)img->bytes_per_line;
        for (int x = 0; x < WIN_W; ++x) {
            uint32_t px = (uint32_t)(src[x * 4]) |
                          ((uint32_t)src[x * 4 + 1] << 8) |
                          ((uint32_t)src[x * 4 + 2] << 16);
            uint32_t r = (rm == 0xff0000u) ? ((px >> 16) & 0xffu) : (px & 0xffu);
            uint32_t g = (gm == 0x00ff00u) ? ((px >> 8) & 0xffu) : ((px >> 8) & 0xffu);
            uint32_t b = (bm == 0x0000ffu) ? (px & 0xffu) : ((px >> 16) & 0xffu);
            // SM-G715FN decon_dsi physically scans out R,G,B,A (0xffBBGGRR on LE).
            uint32_t out = 0xff000000u | (b << 16) | (g << 8) | r;
            size_t dx = (size_t)(2 * x);
            row0[dx] = out;
            row0[dx + 1] = out;
            row1[dx] = out;
            row1[dx + 1] = out;
        }
    }
}

int main(int argc, char **argv)
{
    const char *disp_name = argc > 1 ? argv[1] : getenv("DISPLAY");
    if (!disp_name || !disp_name[0])
        disp_name = ":0";

    signal(SIGINT, on_signal);
    signal(SIGTERM, on_signal);

    int pause_fd = open("/run/fb.pause", O_WRONLY | O_CREAT | O_CLOEXEC, 0644);
    if (pause_fd >= 0)
        close(pause_fd);

    int fbfd = open("/dev/fb0", O_RDWR | O_CLOEXEC);
    if (fbfd < 0) {
        perror("open /dev/fb0");
        unlink("/run/fb.pause");
        return 1;
    }
    struct fb_var_screeninfo v;
    if (ioctl(fbfd, FBIOGET_VSCREENINFO, &v) < 0 || v.xres != FB_W || v.yres != FB_H || v.bits_per_pixel != 32) {
        fprintf(stderr, "unexpected fb0 geometry\n");
        close(fbfd);
        unlink("/run/fb.pause");
        return 1;
    }
    size_t fb_size = (size_t)FB_W * FB_H * sizeof(uint32_t);
    uint32_t *fb = mmap(NULL, fb_size, PROT_READ | PROT_WRITE, MAP_SHARED, fbfd, 0);
    if (fb == MAP_FAILED) {
        perror("mmap /dev/fb0");
        close(fbfd);
        unlink("/run/fb.pause");
        return 1;
    }
    (void)ioctl(fbfd, FBIOBLANK, FB_BLANK_UNBLANK);

    Display *dpy = XOpenDisplay(disp_name);
    if (!dpy) {
        fprintf(stderr, "XOpenDisplay(%s) failed\n", disp_name);
        munmap(fb, fb_size);
        close(fbfd);
        unlink("/run/fb.pause");
        return 1;
    }
    Window root = DefaultRootWindow(dpy);
    XWindowAttributes wa;
    if (!XGetWindowAttributes(dpy, root, &wa) || wa.width < WIN_W || wa.height < WIN_H) {
        fprintf(stderr, "expected root >= %dx%d (got %dx%d)\n", WIN_W, WIN_H, wa.width, wa.height);
        XCloseDisplay(dpy);
        munmap(fb, fb_size);
        close(fbfd);
        unlink("/run/fb.pause");
        return 1;
    }

    int tfd = open_touch();
    fprintf(stderr, "x11-fbdev: running %dx%d -> %dx%d ABGR, touch=%s\n",
            WIN_W, WIN_H, FB_W, FB_H, tfd >= 0 ? "ok" : "unavailable");

    int tx = WIN_W / 2, ty = WIN_H / 2, tdown = 0, tdirty = 0;
    while (!g_stop) {
        pump_touch(tfd, dpy, &tx, &ty, &tdown, &tdirty);
        XImage *img = XGetImage(dpy, root, 0, 0, WIN_W, WIN_H, AllPlanes, ZPixmap);
        if (img) {
            if (img->bits_per_pixel == 32) {
                blit_abgr_2x(img, fb);
                v.yoffset = 0;
                v.activate = FB_ACTIVATE_NOW;
                (void)ioctl(fbfd, FBIOPAN_DISPLAY, &v);
            }
            XDestroyImage(img);
        }
        struct timespec ts = { 0, 40 * 1000 * 1000 }; // ~25 fps
        nanosleep(&ts, NULL);
    }

    if (tfd >= 0)
        close(tfd);
    XCloseDisplay(dpy);
    munmap(fb, fb_size);
    close(fbfd);
    unlink("/run/fb.pause");
    return 0;
}
