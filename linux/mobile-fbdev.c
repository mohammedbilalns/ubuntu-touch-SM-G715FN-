// SPDX-License-Identifier: GPL-2.0
// Separate fbdev + NT36672A backend for linux/mobile.c. Keeps QEMU backend unchanged.
#include "mobile-fbdev.h"
#include "touch.h"
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <poll.h>
#include <stddef.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#ifndef MOBILE_FBDEV_PID1
#include <signal.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <sys/wait.h>
#endif
#include <unistd.h>

_Static_assert((int)FB_W == (int)WIDTH && (int)FB_H == (int)HEIGHT,
               "fbdev dimensions must match touch.h");
_Static_assert(FB_W == 2 * MOBILE_W && FB_H == 2 * MOBILE_H, "expected exact 2x scale");

void mobile_fbdev_blit2x_fmt(const unsigned char src[MOBILE_H][MOBILE_W][3], uint32_t *dst,
                             unsigned r_shift, unsigned g_shift, unsigned b_shift)
{
    for (int y = 0; y < MOBILE_H; ++y) {
        uint32_t *row0 = dst + (size_t)(2 * y) * FB_W;
        uint32_t *row1 = row0 + FB_W;
        for (int x = 0; x < MOBILE_W; ++x) {
            const unsigned char *p = src[y][x];
            uint32_t px = 0xff000000u | ((uint32_t)p[0] << r_shift) |
                          ((uint32_t)p[1] << g_shift) | ((uint32_t)p[2] << b_shift);
            size_t dx = (size_t)(2 * x);
            row0[dx] = px;
            row0[dx + 1] = px;
            row1[dx] = px;
            row1[dx + 1] = px;
        }
    }
}

void mobile_fbdev_blit2x(const unsigned char src[MOBILE_H][MOBILE_W][3], uint32_t *dst)
{
    mobile_fbdev_blit2x_fmt(src, dst, 16, 8, 0);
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

#ifndef MOBILE_FBDEV_PID1
static void start_super_ssh(void)
{
    if (getpid() != 1 || access("/usr/sbin/dropbear", X_OK) != 0 ||
        access("/usr/bin/dropbearkey", X_OK) != 0)
        return;
    pid_t p = fork();
    if (p != 0)
        return;
    signal(SIGCHLD, SIG_DFL);
    (void)mkdir("/run/dropbear", 0700);
    int logfd = open("/tmp/dropbear.log", O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0600);
    if (logfd >= 0) {
        dup2(logfd, STDOUT_FILENO);
        dup2(logfd, STDERR_FILENO);
        close(logfd);
    }
    const char *key = "/run/dropbear/dropbear_ed25519_host_key";
    if (access(key, R_OK) != 0) {
        pid_t kg = fork();
        if (kg == 0) {
            char *kargv[] = { "dropbearkey", "-t", "ed25519", "-f", (char *)key, NULL };
            execv("/usr/bin/dropbearkey", kargv);
            _exit(127);
        }
        if (kg > 0)
            waitpid(kg, NULL, 0);
    }
    if (access(key, R_OK) != 0)
        _exit(1);
    setenv("PATH", "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin", 1);
    setenv("HOME", "/root", 1);
    char *sargv[] = { "dropbear", "-E", "-F", "-s", "-p", "22", "-r", (char *)key, NULL };
    execv("/usr/sbin/dropbear", sargv);
    _exit(127);
}
#endif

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

    // SM-G715FN Exynos DPU20 physically scans out R,G,B,A (0xffBBGGRR on LE) even when
    // fb_var_screeninfo reports 16/8/0; boot-status missed it because R==B in grey/mint.
    const unsigned r_shift = 0, g_shift = 8, b_shift = 16;

#ifndef MOBILE_FBDEV_PID1
    start_super_ssh();
#endif

    render_cb();
    mobile_fbdev_blit2x_fmt(src, pixels, r_shift, g_shift, b_shift);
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
            struct pollfd pfd = { .fd = input, .events = POLLIN };
            for (;;) {
                int pr = poll(&pfd, 1, 15000);
                if (pr < 0) {
                    if (errno == EINTR)
                        continue;
                    break;
                }
                if (access("/run/fb.pause", F_OK) == 0) {
                    // External desktop/terminal owns fb0 and touchscreen; release input cleanly.
                    if (input >= 0) {
                        close(input);
                        input = -1;
                        pfd.fd = -1;
                    }
                    sleep(1);
                    continue;
                }
                if (input < 0) {
                    input = touch_open(&state);
                    pfd.fd = input;
                    render_cb();
                    mobile_fbdev_blit2x_fmt(src, pixels, r_shift, g_shift, b_shift);
                    (void)ioctl(fd, FBIOPAN_DISPLAY, &v);
                    continue;
                }
                if (pr == 0) {
                    // Periodic redraw keeps live clock and battery percentage fresh.
                    render_cb();
                    mobile_fbdev_blit2x_fmt(src, pixels, r_shift, g_shift, b_shift);
                    if (ioctl(fd, FBIOPAN_DISPLAY, &v) < 0) {
                        failed = 7;
                        break;
                    }
                    continue;
                }
                if (touch_next(input, &state, &tx, &ty) <= 0)
                    break;
                tap_cb(mobile_fbdev_scale_coord(tx, WIDTH, MOBILE_W),
                       mobile_fbdev_scale_coord(ty, HEIGHT, MOBILE_H));
                render_cb();
                mobile_fbdev_blit2x_fmt(src, pixels, r_shift, g_shift, b_shift);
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

#ifdef MOBILE_FBDEV_PID1
#include "usb-diag.h"
#include "cache-probe.h"
#include <arpa/inet.h>
#include <dirent.h>
#include <net/if.h>
#include <netinet/in.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>

static void log_status(const char *msg)
{
    static const char *const paths[] = {"/boot.log", "/dev/kmsg", "/dev/console"};
    for (unsigned i = 0; i < 3; ++i) {
        int flags = O_WRONLY | O_CLOEXEC | O_NOCTTY | O_NONBLOCK;
        int fd = open(paths[i], flags | (i == 0 ? O_CREAT | O_APPEND : 0), 0600);
        if (fd >= 0) {
            dprintf(fd, "xcover: %s\n", msg);
            close(fd);
        }
    }
}

static _Noreturn void hold(const char *msg)
{
    log_status(msg);
    for (;;) {
        if (wait(NULL) < 0 && errno == ECHILD)
            sleep(60);
    }
}

static int dt_matches(const char *path, const char *expected)
{
    char buf[128];
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return 0;
    ssize_t n = read(fd, buf, sizeof buf);
    close(fd);
    return n == (ssize_t)strlen(expected) + 1 && !memcmp(buf, expected, (size_t)n);
}

static int write_attr(const char *path, const char *value)
{
    int fd = open(path, O_WRONLY | O_CLOEXEC);
    if (fd < 0)
        return -1;
    size_t len = strlen(value);
    ssize_t n = write(fd, value, len);
    close(fd);
    return n == (ssize_t)len ? 0 : -1;
}

static int read_attr(const char *path, char *buf, size_t cap)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return -1;
    ssize_t n = read(fd, buf, cap - 1);
    close(fd);
    if (n <= 0)
        return -1;
    while (n > 0 && (buf[n - 1] == '\n' || buf[n - 1] == '\r' || buf[n - 1] == ' '))
        --n;
    buf[n] = '\0';
    return n > 0 ? 0 : -1;
}

static int configure_usb_net(const char *ifname, const char *ip, const char *mask)
{
    int sock = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    if (sock < 0)
        return -1;
    struct ifreq ifr;
    memset(&ifr, 0, sizeof ifr);
    snprintf(ifr.ifr_name, IFNAMSIZ, "%s", ifname);

    struct sockaddr_in *addr = (struct sockaddr_in *)&ifr.ifr_addr;
    addr->sin_family = AF_INET;
    if (inet_pton(AF_INET, ip, &addr->sin_addr) != 1 || ioctl(sock, SIOCSIFADDR, &ifr) != 0) {
        close(sock);
        return -1;
    }
    if (inet_pton(AF_INET, mask, &addr->sin_addr) != 1 || ioctl(sock, SIOCSIFNETMASK, &ifr) != 0) {
        close(sock);
        return -1;
    }
    if (ioctl(sock, SIOCGIFFLAGS, &ifr) != 0) {
        close(sock);
        return -1;
    }
    ifr.ifr_flags |= IFF_UP | IFF_RUNNING;
    int rc = ioctl(sock, SIOCSIFFLAGS, &ifr);
    close(sock);
    return rc;
}

static int bind_usb_gadget(const char *controller, int *ncm_enabled)
{
    *ncm_enabled = 0;
    if (mkdir("/config", 0700) ||
        mount("configfs", "/config", "configfs", MS_NOSUID | MS_NODEV | MS_NOEXEC, NULL) ||
        mkdir("/config/usb_gadget/status", 0700) ||
        chdir("/config/usb_gadget/status") ||
        write_attr("idVendor", "0x0525") ||
        write_attr("idProduct", "0xa4a7") ||
        write_attr("bDeviceClass", "2") ||
        mkdir("strings/0x409", 0700) ||
        write_attr("strings/0x409/manufacturer", "Linux") ||
        write_attr("strings/0x409/product", "XCover Pro Linux PID 1") ||
        mkdir("configs/c.1", 0700) ||
        write_attr("configs/c.1/MaxPower", "500") ||
        mkdir("functions/acm.usb0", 0700) ||
        symlink("/config/usb_gadget/status/functions/acm.usb0", "configs/c.1/acm.usb0"))
        return -1;

    // Optional composite RNDIS alongside ACM (never allowed to block ACM).
    // Samsung's Exynos 4.14 kernel calls gether_alloc_request() during bind()
    // when gadget->speed == USB_SPEED_UNKNOWN, allocating only DEFAULT_QLEN=2
    // TX requests. With CONFIG_USB_RNDIS_MULTIPACKET=y (QMULT_DEFAULT=10),
    // eth_start_xmit() sets req->no_interrupt=1 until tx_qlen == qmult/2 (5),
    // permanently exhausting all 2 TX requests and deadlocking TX after 2
    // packets (Trials 19-22). Set qmult=2 before symlinking (refcnt==0) so
    // qmult/2 == 1 and every TX packet fires tx_complete() immediately.
    if (mkdir("functions/rndis.usb0", 0700) == 0) {
        if (write_attr("functions/rndis.usb0/qmult", "2") == 0 &&
            symlink("/config/usb_gadget/status/functions/rndis.usb0", "configs/c.1/rndis.usb0") == 0 &&
            write_attr("bDeviceClass", "0xef") == 0 &&
            write_attr("bDeviceSubClass", "0x02") == 0 &&
            write_attr("bDeviceProtocol", "0x01") == 0 &&
            write_attr("idProduct", "0xa4aa") == 0) {
            *ncm_enabled = 1;
        } else {
            unlink("configs/c.1/rndis.usb0");
            rmdir("functions/rndis.usb0");
            write_attr("bDeviceClass", "2");
            write_attr("bDeviceSubClass", "0");
            write_attr("bDeviceProtocol", "0");
            write_attr("idProduct", "0xa4a7");
        }
    }

    char path[128];
    snprintf(path, sizeof path, "/sys/class/udc/%s", controller);
    for (int i = 0; i < 10; ++i) {
        if (access(path, F_OK) == 0) {
            if (write_attr("UDC", controller) == 0)
                return 0;
            if (*ncm_enabled) {
                // Fall back to pure ACM if the composite bind is rejected.
                unlink("configs/c.1/rndis.usb0");
                rmdir("functions/rndis.usb0");
                write_attr("bDeviceClass", "2");
                write_attr("bDeviceSubClass", "0");
                write_attr("bDeviceProtocol", "0");
                write_attr("idProduct", "0xa4a7");
                *ncm_enabled = 0;
                return write_attr("UDC", controller);
            }
            return -1;
        }
        sleep(1);
    }
    return -1;
}

static void start_usb_diag(const char *controller)
{
    pid_t child = fork();
    if (child < 0) {
        log_status("MOBILE_USB_UNAVAILABLE");
        return;
    }
    if (child == 0) {
        char ifname[IFNAMSIZ] = {0};
        int ncm_enabled = 0;
        int bound = bind_usb_gadget(controller, &ncm_enabled) == 0;
        log_status(bound ? (ncm_enabled ? "MOBILE_USB_BOUND_RNDIS" : "MOBILE_USB_BOUND")
                         : "MOBILE_USB_UNAVAILABLE");
        if (bound && ncm_enabled) {
            if (read_attr("functions/rndis.usb0/ifname", ifname, sizeof ifname) == 0) {
                int ok = 0;
                for (int i = 0; i < 5; ++i) {
                    if (configure_usb_net(ifname, "10.15.19.82", "255.255.255.0") == 0) {
                        ok = 1;
                        break;
                    }
                    sleep(1);
                }
                char msg[96];
                snprintf(msg, sizeof msg, ok ? "MOBILE_RNDIS_UP %s=10.15.19.82/24"
                                             : "MOBILE_RNDIS_FAILED %s", ifname);
                log_status(msg);
            } else {
                log_status("MOBILE_RNDIS_NO_IFNAME");
            }
        }
        if (bound) {
            for (int i = 0; i < 20; ++i) {
                int gs = open("/dev/ttyGS0", O_RDWR | O_NOCTTY | O_CLOEXEC);
                if (gs >= 0) {
                    log_status("MOBILE_DIAG_SERVING");
                    for (;;) {
                        usb_diag_serve_fd(gs, ifname);
                        close(gs);
                        sleep(1);
                        gs = open("/dev/ttyGS0", O_RDWR | O_NOCTTY | O_CLOEXEC);
                        if (gs < 0)
                            break;
                    }
                }
                sleep(1);
            }
            log_status("MOBILE_DIAG_UNAVAILABLE");
        }
        _exit(0);
    }
}

int mobile_fbdev_pid1_run(void (*render_cb)(void),
                          const unsigned char src[MOBILE_H][MOBILE_W][3],
                          void (*tap_cb)(int x, int y))
{
    if (getpid() != 1)
        return 1;
    if (mount("devtmpfs", "/dev", "devtmpfs", MS_NOSUID, NULL) ||
        mount("proc", "/proc", "proc", MS_NOSUID | MS_NODEV, NULL) ||
        mount("sysfs", "/sys", "sysfs", MS_NOSUID | MS_NODEV, NULL))
        hold("MOBILE_FAILED virtual mounts");
    log_status("MOBILE_READY PID=1");
    signal(SIGCHLD, SIG_IGN);
    int handset = dt_matches("/proc/device-tree/model",
                             "Samsung XCOVERPRO EUR OPEN REV02 based on Exynos9611");
    if (dt_matches("/proc/device-tree/compatible", "test,headless"))
        start_usb_diag("dummy_udc.0");
    else if (handset)
        start_usb_diag("13200000.dwc3");
#ifdef SUPER_EXTENTS_INC
#include "super-extents.inc"
#endif
#ifdef SUPER_EXTENTS_INC
    if (handset) {
        char msg[128], log_line[160];
        int ok = -1;
#ifdef SUPER_PERSISTENT_RW
        ok = ufs_probe_mount_rw("super", "/mnt/super", "/super.status",
                                6644826112ULL, 1048576ULL, "linux-root",
                                msg, sizeof msg);
        snprintf(log_line, sizeof log_line, "SUPER_PROBE %s", msg);
        log_status(log_line);
        if (ok != 0) {
            ok = ufs_probe_mount_ro_extents("super", "/mnt/super", "/super.status",
                                            6644826112ULL, 1048576ULL,
                                            SUPER_EXTENTS, SUPER_EXTENT_COUNT,
                                            msg, sizeof msg);
            snprintf(log_line, sizeof log_line, "SUPER_FALLBACK %s", msg);
            log_status(log_line);
        }
#else
        ok = ufs_probe_mount_ro_extents("super", "/mnt/super", "/super.status",
                                        6644826112ULL, 1048576ULL,
                                        SUPER_EXTENTS, SUPER_EXTENT_COUNT,
                                        msg, sizeof msg);
        snprintf(log_line, sizeof log_line, "SUPER_PROBE %s", msg);
        log_status(log_line);
#endif
        if (ok == 0) {
            for (int i = 0; i < 15; ++i) {
                if (access("/dev/fb0", F_OK) == 0)
                    break;
                sleep(1);
            }
#ifdef SUPER_PERSISTENT_RW
            const char *newroot = "/mnt/super";
            (void)mkdir("/mnt/super/root", 0700);
            if (access("/mnt/super/root/.bashrc", F_OK) != 0) {
                int rc_fd = open("/mnt/super/root/.bashrc",
                                 O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
                if (rc_fd >= 0) {
                    dprintf(rc_fd, "export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin\n");
                    close(rc_fd);
                }
            }
#else
            // Prefer a 1 GiB RAM overlayfs on top of read-only, SHA-256-verified SUPER
            // so apt/userspace writes work cleanly while sda25 stays immutable.
            // Fall back to direct read-only /mnt/super if overlayfs is unavailable.
            const char *newroot = "/mnt/super";
            if (mkdir("/mnt/rw", 0755) == 0 || errno == EEXIST) {
                if (mount("tmpfs", "/mnt/rw", "tmpfs", MS_NOSUID | MS_NODEV, "mode=0755,size=1024m") == 0) {
                    (void)mkdir("/mnt/rw/upper", 0755);
                    (void)mkdir("/mnt/rw/work", 0755);
                    (void)mkdir("/mnt/overlay", 0755);
                    if (mount("overlay", "/mnt/overlay", "overlay", 0,
                              "lowerdir=/mnt/super,upperdir=/mnt/rw/upper,workdir=/mnt/rw/work") == 0) {
                        newroot = "/mnt/overlay";
                        // Ensure /usr/sbin and /sbin are on PATH in dropbear bash shells.
                        (void)mkdir("/mnt/overlay/root", 0700);
                        int rc_fd = open("/mnt/overlay/root/.bashrc",
                                         O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
                        if (rc_fd >= 0) {
                            dprintf(rc_fd, "export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin\n");
                            close(rc_fd);
                        }
                        log_status("SUPER_OVERLAY rw-tmpfs(1024m)");
                    }
                }
            }
#endif
            char mp[64];
            snprintf(mp, sizeof mp, "%s/dev", newroot);
            int d_ok = mount("devtmpfs", mp, "devtmpfs", MS_NOSUID, NULL) == 0;
            snprintf(mp, sizeof mp, "%s/proc", newroot);
            int p_ok = mount("proc", mp, "proc", MS_NOSUID | MS_NODEV, NULL) == 0;
            snprintf(mp, sizeof mp, "%s/sys", newroot);
            int s_ok = mount("sysfs", mp, "sysfs", MS_NOSUID | MS_NODEV, NULL) == 0;
            if (d_ok && p_ok && s_ok) {
                snprintf(mp, sizeof mp, "%s/run", newroot);
                (void)mount("tmpfs", mp, "tmpfs", MS_NOSUID | MS_NODEV, "mode=0755,size=16m");
                snprintf(mp, sizeof mp, "%s/tmp", newroot);
                (void)mount("tmpfs", mp, "tmpfs", MS_NOSUID | MS_NODEV, "mode=1777,size=256m");
                snprintf(mp, sizeof mp, "%s/dev/pts", newroot);
                (void)mkdir(mp, 0755);
                (void)mount("devpts", mp, "devpts", MS_NOSUID | MS_NOEXEC, "gid=5,mode=0620");
                if (chroot(newroot) == 0 && chdir("/") == 0) {
                    char *args[] = { "/usr/sbin/mobile-fbdev", "Ubuntu 22.04.5 LTS (SUPER)", NULL };
                    execv(args[0], args);
                }
                char fail[96];
                snprintf(fail, sizeof fail, "SUPER_EXEC_FAILED errno=%d", errno);
                log_status(fail);
            } else {
                char fail[96];
                snprintf(fail, sizeof fail, "SUPER_VMOUNTS_FAILED errno=%d", errno);
                log_status(fail);
            }
        }
    }
#elif defined(SUPER_ROOT_SHA256)
    if (handset) {
        // Verify 6.19 GiB sda25:super in a child so UI, diag, and reboot-download stay instant.
        pid_t p = fork();
        if (p == 0) {
            char msg[128], log_line[160];
            ufs_probe_mount_ro("super", "/mnt/super", "/super.status",
                               SUPER_ROOT_SHA256, 6644826112ULL, msg, sizeof msg);
            snprintf(log_line, sizeof log_line, "SUPER_PROBE %s", msg);
            log_status(log_line);
            _exit(0);
        }
    }
#elif defined(CACHE_ROOT_SHA256)
    if (handset) {
        char cache_msg[128];
        cache_probe_mount_ro(CACHE_ROOT_SHA256, 209715200ULL, cache_msg, sizeof cache_msg);
        char log_line[160];
        snprintf(log_line, sizeof log_line, "CACHE_PROBE %s", cache_msg);
        log_status(log_line);
    }
#endif
    for (int i = 0; i < 15; ++i) {
        if (access("/dev/fb0", F_OK) == 0)
            break;
        sleep(1);
    }
    errno = 0;
    int rc = mobile_fbdev_run(render_cb, src, tap_cb, log_status);
    char msg[96];
    snprintf(msg, sizeof msg, "MOBILE_NO_DISPLAY rc=%d errno=%d", rc, errno);
    hold(msg);
}
#endif
