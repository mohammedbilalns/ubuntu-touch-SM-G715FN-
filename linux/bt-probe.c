// SPDX-License-Identifier: GPL-2.0
// Minimal read-only HCI H4 probe for SM-G715FN /dev/scsc_h4_0.
// Sends HCI_Reset (0x0c03) and HCI_Read_Local_Version_Information (0x1001).
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

static int send_cmd(int fd, uint16_t opcode, const uint8_t *params, uint8_t plen)
{
    uint8_t buf[260];
    buf[0] = 0x01; // H4 HCI Command Packet
    buf[1] = (uint8_t)(opcode & 0xff);
    buf[2] = (uint8_t)((opcode >> 8) & 0xff);
    buf[3] = plen;
    if (plen && params)
        memcpy(buf + 4, params, plen);
    size_t total = 4u + plen;
    ssize_t n = write(fd, buf, total);
    if (n != (ssize_t)total) {
        fprintf(stderr, "write(0x%04x) failed: n=%zd errno=%d\n", opcode, n, errno);
        return -1;
    }
    return 0;
}

static int read_evt(int fd, uint8_t *buf, size_t cap, int timeout_ms)
{
    struct pollfd pfd = { .fd = fd, .events = POLLIN };
    int pr = poll(&pfd, 1, timeout_ms);
    if (pr <= 0) {
        fprintf(stderr, "poll timeout/error: pr=%d errno=%d\n", pr, errno);
        return -1;
    }
    ssize_t n = read(fd, buf, cap);
    if (n <= 0) {
        fprintf(stderr, "read failed: n=%zd errno=%d\n", n, errno);
        return -1;
    }
    return (int)n;
}

static void dump_hex(const char *label, const uint8_t *buf, int n)
{
    printf("%s (%d B):", label, n);
    for (int i = 0; i < n; ++i)
        printf(" %02x", buf[i]);
    putchar('\n');
}

static int wait_cmd_complete(int fd, uint16_t opcode, uint8_t *evt, size_t cap)
{
    for (int tries = 0; tries < 6; ++tries) {
        int n = read_evt(fd, evt, cap, 3000);
        if (n <= 0)
            return -1;
        if (n >= 7 && evt[0] == 0x04 && evt[1] == 0x0e) {
            uint16_t got = (uint16_t)evt[4] | ((uint16_t)evt[5] << 8);
            if (got == opcode)
                return n;
        }
        dump_hex("HCI_event(skipped)", evt, n);
    }
    return -1;
}

int main(void)
{
    const char *dev = "/dev/scsc_h4_0";
    int fd = open(dev, O_RDWR | O_CLOEXEC);
    if (fd < 0) {
        perror("open /dev/scsc_h4_0");
        return 1;
    }
    printf("Opened %s (fd=%d)\n", dev, fd);
    uint8_t evt[264];

    if (send_cmd(fd, 0x0c03, NULL, 0) != 0) {
        close(fd);
        return 1;
    }
    int n = wait_cmd_complete(fd, 0x0c03, evt, sizeof evt);
    if (n > 0)
        dump_hex("HCI_Reset reply", evt, n);

    if (send_cmd(fd, 0x1001, NULL, 0) != 0) {
        close(fd);
        return 1;
    }
    n = wait_cmd_complete(fd, 0x1001, evt, sizeof evt);
    if (n > 0) {
        dump_hex("HCI_Read_Local_Version reply", evt, n);
        if (n >= 15 && evt[6] == 0x00) {
            unsigned hci_ver = evt[7];
            unsigned hci_rev = (unsigned)evt[8] | ((unsigned)evt[9] << 8);
            unsigned lmp_ver = evt[10];
            unsigned mfg = (unsigned)evt[11] | ((unsigned)evt[12] << 8);
            unsigned lmp_sub = (unsigned)evt[13] | ((unsigned)evt[14] << 8);
            printf("BT_OK hci_ver=%u hci_rev=0x%04x lmp_ver=%u mfg=0x%04x lmp_sub=0x%04x\n",
                   hci_ver, hci_rev, lmp_ver, mfg, lmp_sub);
        }
    }

    close(fd);
    return n > 0 ? 0 : 1;
}
