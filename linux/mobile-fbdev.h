// SPDX-License-Identifier: GPL-2.0
#ifndef XCOVER_MOBILE_FBDEV_H
#define XCOVER_MOBILE_FBDEV_H
#include <stdint.h>

enum { MOBILE_W = 540, MOBILE_H = 1170, FB_W = 1080, FB_H = 2340 };

// Exact 2x integer scale from 540x1170 RGB24 to 1080x2340 0xffRRGGBB.
void mobile_fbdev_blit2x(const unsigned char src[MOBILE_H][MOBILE_W][3], uint32_t *dst);

// Map a 1080x2340 touch coordinate to the 540x1170 logical canvas.
int mobile_fbdev_scale_coord(int raw, int raw_max, int logical_max);

// Present the mobile UI on /dev/fb0 using the verified Exynos DPU20 sequence and
// read-only NT36672A touch input. Never opens storage or writes non-fbdev devices.
int mobile_fbdev_run(void (*render_cb)(void),
                     const unsigned char src[MOBILE_H][MOBILE_W][3],
                     void (*tap_cb)(int x, int y),
                     void (*status_cb)(const char *));

#endif
