// SPDX-License-Identifier: GPL-2.0
// Host unit test for exact 2x scaling and touch coordinate mapping.
#include "../linux/mobile-fbdev.h"
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

int main(void)
{
    unsigned char (*src)[MOBILE_W][3] = calloc(MOBILE_H, sizeof *src);
    uint32_t *dst = calloc((size_t)FB_W * FB_H, sizeof *dst);
    assert(src && dst);

    // Paint distinct RGB values at corners and center.
    src[0][0][0] = 0x12; src[0][0][1] = 0x34; src[0][0][2] = 0x56;
    src[0][MOBILE_W - 1][0] = 0xaa; src[0][MOBILE_W - 1][1] = 0xbb; src[0][MOBILE_W - 1][2] = 0xcc;
    src[MOBILE_H - 1][MOBILE_W - 1][0] = 0x94;
    src[MOBILE_H - 1][MOBILE_W - 1][1] = 0xef;
    src[MOBILE_H - 1][MOBILE_W - 1][2] = 0xb4;
    src[MOBILE_H / 2][MOBILE_W / 2][0] = 0xff;
    src[MOBILE_H / 2][MOBILE_W / 2][1] = 0xad;
    src[MOBILE_H / 2][MOBILE_W / 2][2] = 0x99;

    mobile_fbdev_blit2x(src, dst);

    // Verify 2x2 blocks for each painted pixel.
    for (int dy = 0; dy < 2; ++dy) {
        for (int dx = 0; dx < 2; ++dx) {
            assert(dst[(size_t)dy * FB_W + dx] == 0xff123456u);
            assert(dst[(size_t)dy * FB_W + (FB_W - 2 + dx)] == 0xffaabbccu);
            assert(dst[(size_t)(FB_H - 2 + dy) * FB_W + (FB_W - 2 + dx)] == 0xff94efb4u);
            assert(dst[(size_t)(MOBILE_H + dy) * FB_W + (MOBILE_W + dx)] == 0xffffad99u);
        }
    }

    assert(mobile_fbdev_scale_coord(-5, FB_W, MOBILE_W) == 0);
    assert(mobile_fbdev_scale_coord(0, FB_W, MOBILE_W) == 0);
    assert(mobile_fbdev_scale_coord(1, FB_W, MOBILE_W) == 0);
    assert(mobile_fbdev_scale_coord(2, FB_W, MOBILE_W) == 1);
    assert(mobile_fbdev_scale_coord(FB_W - 1, FB_W, MOBILE_W) == MOBILE_W - 1);
    assert(mobile_fbdev_scale_coord(FB_W, FB_W, MOBILE_W) == MOBILE_W - 1);
    assert(mobile_fbdev_scale_coord(FB_H - 1, FB_H, MOBILE_H) == MOBILE_H - 1);
    assert(mobile_fbdev_scale_coord(FB_H + 10, FB_H, MOBILE_H) == MOBILE_H - 1);

    // Verify ABGR (r=0, g=8, b=16) packing for Exynos DPU20 fb0.
    mobile_fbdev_blit2x_fmt(src, dst, 0, 8, 16);
    assert(dst[0] == 0xff563412u);
    assert(dst[(size_t)(FB_H - 1) * FB_W + (FB_W - 1)] == 0xffb4ef94u);

    free(dst);
    free(src);
    puts("PASS mobile-fbdev 2x blit and touch coordinate scaling");
    return 0;
}
