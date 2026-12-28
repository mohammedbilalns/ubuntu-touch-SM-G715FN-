// Exercise the real framebuffer path without touching any physical display.
#include <assert.h>
#include <stdarg.h>
#include <string.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>

static int fake_open(const char *, int, ...);
static int fake_close(int);
static int fake_ioctl(int, unsigned long, ...);
static void *fake_mmap(void *, size_t, int, int, int, off_t);
static int fake_munmap(void *, size_t);
#define open fake_open
#define close fake_close
#define ioctl fake_ioctl
#define mmap fake_mmap
#define munmap fake_munmap
#define STATUS_LIBRARY
#include "../linux/boot-status.c"

static uint32_t screen[WIDTH * HEIGHT];
static int opened, mapped, awake, window, presented;
static unsigned long fail;
static int invalid_stride;

static int fake_open(const char *path, int flags, ...)
{
    assert(!strcmp(path, "/dev/fb0") && (flags & O_RDWR));
    opened++;
    return 47;
}
static int fake_close(int fd)
{
    assert(fd == 47 && opened == 1);
    opened--;
    return 0;
}
static void *fake_mmap(void *addr, size_t size, int prot, int flags, int fd, off_t off)
{
    assert(!addr && size == sizeof(screen) && (prot & PROT_WRITE) &&
           (flags & MAP_SHARED) && fd == 47 && !off);
    mapped++;
    return screen;
}
static int fake_munmap(void *addr, size_t size)
{
    assert(addr == screen && size == sizeof(screen));
    mapped--;
    return 0;
}
static int fake_ioctl(int fd, unsigned long op, ...)
{
    assert(fd == 47 && opened == 1);
    if (op == fail) return -1;
    va_list args;
    va_start(args, op);
    switch (op) {
    case FBIOGET_FSCREENINFO:
        *va_arg(args, struct fb_fix_screeninfo *) = (struct fb_fix_screeninfo) {
            .line_length = WIDTH * 4 + invalid_stride, .smem_len = sizeof(screen)*2
        };
        break;
    case FBIOGET_VSCREENINFO:
        *va_arg(args, struct fb_var_screeninfo *) = (struct fb_var_screeninfo) {
            .xres = WIDTH, .yres = HEIGHT, .bits_per_pixel = 32,
            .xres_virtual = WIDTH, .yres_virtual = 2 * HEIGHT
        };
        break;
    case FBIOBLANK:
        assert(va_arg(args, int) == FB_BLANK_UNBLANK);
        awake = 1;
        break;
    case FBIOPUT_VSCREENINFO: {
        struct fb_var_screeninfo *v = va_arg(args, struct fb_var_screeninfo *);
        assert(v->xres == WIDTH && v->yres == HEIGHT);
        window = awake && (v->activate & FB_ACTIVATE_FORCE);
        break;
    }
    case FBIOPAN_DISPLAY:
        // decon_pan_display returns 0 even if the display is still in INIT.
        if (awake && window && mapped && screen[0] == 0xff131519)
            presented = 1;
        break;
    default: assert(0);
    }
    va_end(args);
    return 0;
}
int main(void)
{
    assert(boot_status(0) == 0);
    assert(presented && "successful pan left the Samsung boot screen unchanged");
    assert(!opened && !mapped);
    unsigned long failures[] = { FBIOGET_FSCREENINFO, FBIOGET_VSCREENINFO,
        FBIOBLANK, FBIOPUT_VSCREENINFO, FBIOPAN_DISPLAY, 0 };
    for (unsigned i = 0; i < sizeof(failures)/sizeof(failures[0]); i++) {
        fail = failures[i];
        invalid_stride = !fail;
        awake = window = presented = 0;
        assert(boot_status(0) != 0);
        assert(!presented && !opened && !mapped);
        if (invalid_stride) assert(!awake);
    }
    puts("PASS display unblank, forced window setup, pan and error cleanup");
}
