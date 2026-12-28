// SPDX-License-Identifier: GPL-2.0
// Host test for linux/usb-diag.c using a local socketpair (no USB or phone access).
#define _GNU_SOURCE
#include "../linux/usb-diag.h"
#include <assert.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <unistd.h>

int main(void)
{
    int fds[2];
    assert(socketpair(AF_UNIX, SOCK_STREAM, 0, fds) == 0);
    pid_t pid = fork();
    assert(pid >= 0);
    if (pid == 0) {
        close(fds[0]);
        usb_diag_serve_fd(fds[1], NULL);
        close(fds[1]);
        _exit(0);
    }
    close(fds[1]);
    assert(write(fds[0], "badcmd\n", 7) == 7);
    assert(write(fds[0], "reboot-download\n", 16) == 16);
    assert(write(fds[0], "ncm-tx-test\n", 12) == 12);
    assert(write(fds[0], "set-time 1798472000\n", 20) == 20);
    assert(write(fds[0], "diag\n", 5) == 5);
    shutdown(fds[0], SHUT_WR);

    char buf[16384];
    size_t total = 0;
    for (;;) {
        ssize_t n = read(fds[0], buf + total, sizeof buf - 1 - total);
        if (n <= 0)
            break;
        total += (size_t)n;
    }
    buf[total] = '\0';
    close(fds[0]);
    int status = 0;
    assert(waitpid(pid, &status, 0) == pid && WIFEXITED(status) && WEXITSTATUS(status) == 0);

    assert(strstr(buf, "ERR unknown command (send: diag | set-time <epoch> | ncm-tx-test | reboot-download)\n") != NULL);
    assert(strstr(buf, "ERR reboot-download refused (not SM-G715FN)\n") != NULL);
    assert(strstr(buf, "ERR ncm-tx-test refused (not SM-G715FN)\n") != NULL);
    assert(strstr(buf, "ERR set-time refused (not SM-G715FN)\n") != NULL);
    assert(strstr(buf, "UFS_PART=") != NULL);
    assert(strstr(buf, "PID1_EXE=") != NULL);
    assert(strstr(buf, "PID1_ROOTFS=") != NULL);
    assert(strstr(buf, "BEGIN_DIAG v1\n") != NULL);
    assert(strstr(buf, "KERNEL=") != NULL);
    assert(strstr(buf, "CMDLINE=") != NULL);
    assert(strstr(buf, "UFS_CTRL=") != NULL);
    assert(strstr(buf, "MEMINFO=MemTotal:") != NULL);
    assert(strstr(buf, "MOUNT=") != NULL && strstr(buf, "MOUNT=unavailable") == NULL);
    assert(strstr(buf, "END_DIAG\n") != NULL);
    puts("PASS usb-diag allowlist, error path, and read-only report");
    return 0;
}
