// SPDX-License-Identifier: GPL-2.0
#ifndef XCOVER_MOBILE_FBDEV_H
#define XCOVER_MOBILE_FBDEV_H
#include <stdint.h>

enum { MOBILE_W = 540, MOBILE_H = 1170, FB_W = 1080, FB_H = 2340 };

// Pack 540x1170 RGB24 at exact 2x scale using fb_var_screeninfo channel offsets.
void mobile_fbdev_blit2x_fmt(const unsigned char src[MOBILE_H][MOBILE_W][3], uint32_t *dst,
                             unsigned r_shift, unsigned g_shift, unsigned b_shift);

// Convenience wrapper using standard 0xffRRGGBB (r=16, g=8, b=0).
void mobile_fbdev_blit2x(const unsigned char src[MOBILE_H][MOBILE_W][3], uint32_t *dst);

// Map a 1080x2340 touch coordinate to the 540x1170 logical canvas.
int mobile_fbdev_scale_coord(int raw, int raw_max, int logical_max);

// Present the mobile UI on /dev/fb0 using the verified Exynos DPU20 sequence and
// read-only NT36672A touch input. Never opens storage or writes non-fbdev devices.
int mobile_fbdev_run(void (*render_cb)(void),
                     const unsigned char src[MOBILE_H][MOBILE_W][3],
                     void (*tap_cb)(int x, int y),
                     void (*status_cb)(const char *));

// Full PID 1 entry: mounts virtual FS, starts 13200000.dwc3 CDC ACM + read-only
// usb-diag responder in a child, then drives /dev/fb0 + NT36672A touch forever.
int mobile_fbdev_pid1_run(void (*render_cb)(void),
                          const unsigned char src[MOBILE_H][MOBILE_W][3],
                          void (*tap_cb)(int x, int y));

#endif
