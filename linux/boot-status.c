// SPDX-License-Identifier: GPL-2.0
// Read-only system status. Render only on the known XCover Pro fbdev layout.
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

enum { WIDTH = 1080, HEIGHT = 2340 };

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
        free(test);
        return lit > 10000 ? 0 : 1;
    }
    struct fb_fix_screeninfo fixed;
    struct fb_var_screeninfo v;
    int fd = open("/dev/fb0", O_RDWR | O_CLOEXEC);
    if (fd < 0 || ioctl(fd, FBIOGET_FSCREENINFO, &fixed) ||
        ioctl(fd, FBIOGET_VSCREENINFO, &v) || v.xres != WIDTH ||
        v.yres != HEIGHT || v.bits_per_pixel != 32 || v.xoffset != 0 ||
        fixed.line_length != 4 * WIDTH || fixed.smem_len < size)
        return 1;
    uint32_t *pixels = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (pixels == MAP_FAILED) return 1;
    render(pixels);
    v.yoffset = 0;
    int failed = ioctl(fd, FBIOPAN_DISPLAY, &v) < 0;
    munmap(pixels, size);
    close(fd);
    return failed;
}

#ifndef STATUS_LIBRARY
int main(int argc, char **argv)
{
    (void)argv;
    return boot_status(argc == 2);
}
#endif
