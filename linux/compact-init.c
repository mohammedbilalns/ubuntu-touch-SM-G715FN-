// SPDX-License-Identifier: GPL-2.0
// Early diagnostics only. No disk operations or USB control.
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/wait.h>
#include <unistd.h>

int boot_status(int self_test);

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

static int virt_machine(void)
{
    const char expected[] = "linux,dummy-virt";
    char buf[sizeof expected + 1];
    int fd = open("/proc/device-tree/compatible", O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return 0;
    ssize_t n = read(fd, buf, sizeof buf);
    close(fd);
    return n == sizeof expected && memcmp(buf, expected, sizeof expected) == 0;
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
    if (virt_machine())
        vm_console();

    // Observe the UFS controller only. Do not open, mount or repair block devices.
    const char *ufs = "/sys/devices/platform/13520000.ufs";
    for (int i = 0; i < 15; ++i) {
        if (access(ufs, F_OK) == 0 && access("/dev/fb0", F_OK) == 0)
            break;
        sleep(1);
    }
    log_status(access(ufs, F_OK) == 0 ? "UFS controller present" : "UFS controller unseen");
    hold(boot_status(0) == 0 ? "COMPACT_DISPLAY_READY" : "COMPACT_NO_DISPLAY");
}
