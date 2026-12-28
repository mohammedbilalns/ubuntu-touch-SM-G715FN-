// Exercise the real framebuffer path without touching any physical display.
#include <assert.h>
#include <stdarg.h>
#include <string.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>

static int fake_open(const char *, int, ...);
static ssize_t fake_read(int, void *, size_t);
static unsigned fake_sleep(unsigned delay) { assert(delay == 1); return 0; }
static int fake_close(int);
static int fake_ioctl(int, unsigned long, ...);
static void *fake_mmap(void *, size_t, int, int, int, off_t);
static int fake_munmap(void *, size_t);
#define read fake_read
#define sleep fake_sleep
#define open fake_open
#define close fake_close
#define ioctl fake_ioctl
#define mmap fake_mmap
#define munmap fake_munmap
#define STATUS_LIBRARY
#include "../linux/boot-status.c"
#include "../linux/touch.c"

static uint32_t screen[WIDTH * HEIGHT];
static int opened, mapped, awake, window, presented;
static unsigned long fail;
static int invalid_stride;
static int device_open, bad_bus, status_count, marker_seen;
static void note(const char *message)
{
    assert(status_count < 3);
    const char *expected[] = {"COMPACT_DISPLAY_READY", bad_bus ? "COMPACT_TOUCH_UNAVAILABLE" :
                              "COMPACT_TOUCH_READY", "COMPACT_TOUCH_LOST"};
    assert(!strcmp(message, expected[status_count++]));
}

static ssize_t fake_read(int fd, void *buf, size_t size)
{
    if (fd == 48) {
        const char name[] = "sec_touchscreen\n";
        assert(size >= sizeof name);
        memcpy(buf, name, sizeof name);
        return sizeof name - 1;
    }
    assert(fd == 49 && device_open && size == sizeof(struct input_event));
    static unsigned pos;
    const struct input_event replay[] = {
        { .type = EV_ABS, .code = ABS_MT_TRACKING_ID, .value = 7 },
        { .type = EV_ABS, .code = ABS_MT_POSITION_X, .value = 500 },
        { .type = EV_ABS, .code = ABS_MT_POSITION_Y, .value = 2000 },
        { .type = EV_SYN, .code = SYN_REPORT },
        { .type = EV_ABS, .code = ABS_MT_TRACKING_ID, .value = -1 },
        { .type = EV_SYN, .code = SYN_REPORT },
        { .type = EV_ABS, .code = ABS_MT_TRACKING_ID, .value = 8 },
        { .type = EV_ABS, .code = ABS_MT_POSITION_Y, .value = 700 },
        { .type = EV_SYN, .code = SYN_REPORT },
        { .type = EV_SYN, .code = SYN_DROPPED },
    };
    assert(pos < sizeof replay / sizeof replay[0]);
    memcpy(buf, &replay[pos++], size);
    return size;
}

static int fake_open(const char *path, int flags, ...)
{
    if (!strncmp(path, "/sys/", 5)) {
        assert((flags & O_ACCMODE) == O_RDONLY);
        return !strcmp(path, "/sys/class/input/event7/device/name") ? 48 : -1;
    }
    if (!strcmp(path, "/dev/input/event7")) {
        assert(!device_open && (flags & O_ACCMODE) == O_RDONLY);
        device_open = 1;
        return 49;
    }
    assert(!strcmp(path, "/dev/fb0") && (flags & O_RDWR));
    opened++;
    return 47;
}
static int fake_close(int fd)
{
    if (fd == 48) return 0;
    if (fd == 49) {
        assert(device_open);
        device_open = 0;
        return 0;
    }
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
    assert((fd == 47 || (fd == 49 && device_open)) && opened == 1);
    if (op == fail) return -1;
    va_list args;
    va_start(args, op);
    switch (op) {
    case EVIOCGNAME(64):
        strcpy(va_arg(args, char *), "sec_touchscreen");
        va_end(args);
        return sizeof "sec_touchscreen";
    case EVIOCGID:
        *va_arg(args, struct input_id *) = (struct input_id){ .bustype = bad_bus ? BUS_USB : BUS_I2C };
        break;
    case EVIOCGABS(ABS_MT_SLOT):
    case EVIOCGABS(ABS_MT_POSITION_X):
    case EVIOCGABS(ABS_MT_POSITION_Y):
        *va_arg(args, struct input_absinfo *) = (struct input_absinfo){
            .maximum = op == EVIOCGABS(ABS_MT_SLOT) ? SLOTS - 1 :
                       op == EVIOCGABS(ABS_MT_POSITION_X) ? WIDTH : HEIGHT
        };
        break;
    case EVIOCGMTSLOTS(sizeof(int) * (SLOTS + 1)): {
        int *values = va_arg(args, int *);
        for (int i = 1; i <= SLOTS; ++i)
            values[i] = values[0] == ABS_MT_TRACKING_ID ? -1 : 0;
        break;
    }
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
        if (screen[700 * WIDTH + 500] == MARKER) marker_seen = 1;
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
    assert(boot_status(1) == 0);
    struct panel view = {0};
    assert(!tap(&view, 1, 1));
    assert(tap(&view, 540, 2010) && view.testing);
    assert(tap(&view, 0, 0));
    render_panel(screen, &view);
    assert(screen[0] == MARKER);
    assert(tap(&view, WIDTH - 1, HEIGHT - 1));
    render_panel(screen, &view);
    assert(screen[WIDTH * HEIGHT - 1] == MARKER);
    assert(tap(&view, 540, 2010) && !view.testing);
    assert(boot_status(0) == 0);
    assert(presented && "successful pan left the Samsung boot screen unchanged");
    assert(!opened && !mapped);
    assert(touch_panel(note) == 0 && status_count == 3 && marker_seen);
    assert(!device_open && !opened && !mapped && screen[700 * WIDTH + 500] != MARKER);
    bad_bus = 1;
    status_count = 0;
    assert(touch_panel(note) == 0 && status_count == 2);
    assert(!device_open && !opened && !mapped);
    puts("PASS read-only input discovery, touch marker, lost stream and rejected USB input");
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
