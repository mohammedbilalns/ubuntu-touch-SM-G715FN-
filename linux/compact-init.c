// SPDX-License-Identifier: GPL-2.0
// Early diagnostics only. No disk operations or physical shell.
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

#include "touch.h"
#ifdef COMPACT_USB_DIAG
#include "usb-diag.h"
#endif

static void log_status(const char *message)
{
    // PID 1 may start with no console descriptors. Never depend on stdout.
    const char *paths[] = {"/boot.log", "/dev/kmsg", "/dev/console"};
    for (unsigned i = 0; i < 3; i++) {
        int flags = O_WRONLY | O_CLOEXEC | O_NOCTTY | O_NONBLOCK;
        int fd = open(paths[i], flags | (i == 0 ? O_CREAT | O_APPEND : 0), 0600);
        if (fd >= 0) {
            dprintf(fd, "xcover: %s\n", message);
            close(fd);
        }
    }
}

static _Noreturn void hold(const char *message)
{
    log_status(message);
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
    return n == (ssize_t)strlen(expected) + 1 && !memcmp(buf, expected, n);
}

static int log_usb_error(const char *step)
{
    int err = errno;
    char msg[192];
    snprintf(msg, sizeof msg, "USB_ERR %s: %s (%d)", step, strerror(err), err);
    log_status(msg);
    return -1;
}

static void log_available_udcs(void)
{
    DIR *dir = opendir("/sys/class/udc");
    if (!dir) {
        log_usb_error("opendir /sys/class/udc");
        return;
    }
    char msg[192] = "USB_UDCS:";
    size_t used = strlen(msg);
    int found = 0;
    struct dirent *ent;
    while ((ent = readdir(dir)) != NULL) {
        if (ent->d_name[0] == '.')
            continue;
        size_t need = strlen(ent->d_name) + 1;
        if (used + need >= sizeof msg)
            break;
        msg[used++] = ' ';
        memcpy(msg + used, ent->d_name, need - 1);
        used += need - 1;
        msg[used] = '\0';
        found = 1;
    }
    closedir(dir);
    if (!found)
        snprintf(msg, sizeof msg, "USB_UDCS: none");
    log_status(msg);
}

static int set_attribute(const char *path, const char *value)
{
    int fd = open(path, O_WRONLY | O_CLOEXEC);
    if (fd < 0)
        return log_usb_error(path);
    size_t len = strlen(value);
    ssize_t written = write(fd, value, len);
    int err = errno;
    close(fd);
    if (written != (ssize_t)len) {
        errno = written < 0 ? err : EIO;
        return log_usb_error(path);
    }
    return 0;
}

// Advertise the standard Linux CDC ACM gadget. No input handler, disk or shell.
// Run in a child so a stalled controller cannot block the framebuffer attempt.
static int usb_indicator(const char *controller)
{
    if (mkdir("/config", 0700))
        return log_usb_error("mkdir /config");
    if (mount("configfs", "/config", "configfs", MS_NOSUID | MS_NODEV | MS_NOEXEC, NULL))
        return log_usb_error("mount configfs");
    if (mkdir("/config/usb_gadget/status", 0700) || chdir("/config/usb_gadget/status"))
        return log_usb_error("gadget dir");
    // Match drivers/usb/gadget/legacy/serial.c in CDC ACM mode.
    if (set_attribute("idVendor", "0x0525") || set_attribute("idProduct", "0xa4a7") ||
        set_attribute("bDeviceClass", "2"))
        return -1;
    if (mkdir("strings/0x409", 0700))
        return log_usb_error("mkdir strings/0x409");
    if (set_attribute("strings/0x409/manufacturer", "Linux") ||
        set_attribute("strings/0x409/product", "XCover Pro Linux PID 1"))
        return -1;
    if (mkdir("configs/c.1", 0700))
        return log_usb_error("mkdir configs/c.1");
    if (set_attribute("configs/c.1/MaxPower", "500"))
        return -1;
    if (mkdir("functions/acm.usb0", 0700))
        return log_usb_error("mkdir functions/acm.usb0");
    if (symlink("/config/usb_gadget/status/functions/acm.usb0", "configs/c.1/acm.usb0"))
        return log_usb_error("symlink acm.usb0");
    char path[128];
    snprintf(path, sizeof path, "/sys/class/udc/%s", controller);
    for (int i = 0; i < 10; i++) {
        if (access(path, F_OK) == 0)
            return set_attribute("UDC", controller);
        sleep(1);
    }
    log_available_udcs();
    return -1;
}

static void start_indicator(const char *controller)
{
    pid_t child = fork();
    if (child < 0) {
        log_status("COMPACT_USB_UNAVAILABLE");
    } else if (child == 0) {
        int bound = usb_indicator(controller) == 0;
        log_status(bound ? "COMPACT_USB_BOUND" : "COMPACT_USB_UNAVAILABLE");
#ifdef COMPACT_USB_DIAG
        if (bound) {
            for (int tries = 0; tries < 20; ++tries) {
                int gs = open("/dev/ttyGS0", O_RDWR | O_NOCTTY | O_CLOEXEC);
                if (gs >= 0) {
                    log_status("COMPACT_DIAG_SERVING");
                    for (;;) {
                        usb_diag_serve_fd(gs, NULL);
                        close(gs);
                        sleep(1);
                        gs = open("/dev/ttyGS0", O_RDWR | O_NOCTTY | O_CLOEXEC);
                        if (gs < 0)
                            break;
                    }
                }
                sleep(1);
            }
            log_status("COMPACT_DIAG_UNAVAILABLE");
        }
#endif
        _exit(0);
    }
}

static _Noreturn void vm_console(void)
{
    // This branch requires the QEMU virt DT. Never open a physical serial shell.
    if (boot_status(1) != 0)
        hold("COMPACT_FAILED render");
    log_status("COMPACT_RENDER_OK");
    pid_t child = fork();
    if (child < 0)
        hold("COMPACT_FAILED fork");
    if (child == 0) {
        if (setsid() < 0)
            _exit(125);
        int tty = open("/dev/ttyAMA0", O_RDWR | O_NOCTTY);
        if (tty < 0 || ioctl(tty, TIOCSCTTY, 0) < 0)
            _exit(126);
        for (int i = 0; i < 3; i++)
            if (dup2(tty, i) < 0)
                _exit(126);
        if (tty > 2)
            close(tty);
        char *env[] = {"HOME=/", "PATH=/bin", "PS1=xcover-vm# ", "TERM=vt100", NULL};
        execle("/bin/dash", "dash", "-i", (char *)NULL, env);
        _exit(127);
    }
    while (waitpid(child, NULL, 0) < 0 && errno == EINTR) {}
    hold("COMPACT_CONSOLE_CLOSED");
}

int main(void)
{
    if (getpid() != 1)
        return 1;
    if (mount("devtmpfs", "/dev", "devtmpfs", MS_NOSUID, NULL) ||
        mount("proc", "/proc", "proc", MS_NOSUID | MS_NODEV, NULL) ||
        mount("sysfs", "/sys", "sysfs", MS_NOSUID | MS_NODEV | MS_RDONLY, NULL))
        hold("COMPACT_FAILED virtual mounts");
    log_status("COMPACT_READY PID=1");
    const char *compatible = "/proc/device-tree/compatible";
    if (dt_matches(compatible, "linux,dummy-virt"))
        vm_console();
    // A running panel can outlive the USB setup child indefinitely.
    signal(SIGCHLD, SIG_IGN);
    int handset = dt_matches("/proc/device-tree/model", "Samsung XCOVERPRO EUR OPEN REV02 based on Exynos9611");
    if (dt_matches(compatible, "test,headless"))
        start_indicator("dummy_udc.0");
    else if (handset)
        start_indicator("13200000.dwc3");

    // Show progress as soon as fbdev exists, even if UFS never probes.
    // Observe only the controller. Never open a block device.
    const char *ufs = "/sys/devices/platform/13520000.ufs";
    for (int i = 0; i < 15; ++i) {
        if (access("/dev/fb0", F_OK) == 0)
            break;
        sleep(1);
    }
    log_status(access(ufs, F_OK) == 0 ? "UFS controller present" : "UFS controller unseen");
    errno = 0;
    int disp = touch_panel(handset ? log_status : NULL);
    if (disp == 0)
        hold(handset ? "COMPACT_STATIC_DISPLAY" : "COMPACT_DISPLAY_READY");
    char msg[96];
    snprintf(msg, sizeof msg, "COMPACT_NO_DISPLAY rc=%d errno=%d", disp, errno);
    hold(msg);
}
