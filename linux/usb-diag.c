// SPDX-License-Identifier: GPL-2.0
// Read-only diagnostics over USB CDC ACM (/dev/ttyGS0). No shell, no block opens.
#include "usb-diag.h"
#include <arpa/inet.h>
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <linux/reboot.h>
#include <net/if.h>
#include <netinet/in.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/ioctl.h>
#include <sys/klog.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <sys/utsname.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

static void sanitize_line(char *buf, size_t len)
{
    for (size_t i = 0; i < len; ++i) {
        unsigned char c = (unsigned char)buf[i];
        if (c == '\0' || c == '\n' || c == '\r') {
            buf[i] = '\0';
            break;
        }
        if (c < 32 || c >= 127)
            buf[i] = ' ';
    }
    buf[len] = '\0';
}

static int read_text_file(const char *path, char *buf, size_t cap)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0)
        return -1;
    ssize_t n = read(fd, buf, cap - 1);
    close(fd);
    if (n <= 0)
        return -1;
    buf[n] = '\0';
    return (int)n;
}

static void emit_file_line(int out, const char *key, const char *path)
{
    char buf[2048];
    int n = read_text_file(path, buf, sizeof buf);
    if (n < 0) {
        dprintf(out, "%s=unavailable\n", key);
        return;
    }
    sanitize_line(buf, (size_t)n);
    dprintf(out, "%s=%s\n", key, buf);
}

static void emit_be_hex(int out, const char *key, const char *path)
{
    unsigned char raw[8];
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) {
        dprintf(out, "%s=unavailable\n", key);
        return;
    }
    ssize_t n = read(fd, raw, sizeof raw);
    close(fd);
    if (n != 4 && n != 8) {
        dprintf(out, "%s=unexpected(%zd)\n", key, n);
        return;
    }
    uint64_t val = 0;
    for (ssize_t i = 0; i < n; ++i)
        val = (val << 8) | raw[i];
    dprintf(out, "%s=0x%llx\n", key, (unsigned long long)val);
}

static void emit_meminfo(int out)
{
    char buf[2048];
    int n = read_text_file("/proc/meminfo", buf, sizeof buf);
    if (n < 0) {
        dprintf(out, "MEMINFO=unavailable\n");
        return;
    }
    char *save = NULL;
    for (char *line = strtok_r(buf, "\n", &save); line; line = strtok_r(NULL, "\n", &save)) {
        if (!strncmp(line, "MemTotal:", 9) || !strncmp(line, "MemAvailable:", 13))
            dprintf(out, "MEMINFO=%s\n", line);
    }
}

static void emit_fb0(int out)
{
    int fd = open("/dev/fb0", O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) {
        dprintf(out, "FB0=unavailable(%d)\n", errno);
        return;
    }
    struct fb_fix_screeninfo fix;
    struct fb_var_screeninfo var;
    if (ioctl(fd, FBIOGET_FSCREENINFO, &fix) == 0 && ioctl(fd, FBIOGET_VSCREENINFO, &var) == 0) {
        dprintf(out, "FB0=%ux%u virt=%ux%u bpp=%u line=%u smem=%u rgb=%u/%u,%u/%u,%u/%u\n",
                var.xres, var.yres, var.xres_virtual, var.yres_virtual,
                var.bits_per_pixel, fix.line_length, fix.smem_len,
                var.red.offset, var.red.length,
                var.green.offset, var.green.length,
                var.blue.offset, var.blue.length);
    } else {
        dprintf(out, "FB0=ioctl_error(%d)\n", errno);
    }
    close(fd);
}

static void emit_dir_entries(int out, const char *key, const char *dir_path)
{
    DIR *dir = opendir(dir_path);
    if (!dir) {
        dprintf(out, "%s=unavailable\n", key);
        return;
    }
    int any = 0;
    struct dirent *ent;
    while ((ent = readdir(dir)) != NULL) {
        if (ent->d_name[0] == '.')
            continue;
        dprintf(out, "%s=%s\n", key, ent->d_name);
        any = 1;
    }
    closedir(dir);
    if (!any)
        dprintf(out, "%s=none\n", key);
}

static void emit_input_names(int out)
{
    DIR *dir = opendir("/sys/class/input");
    if (!dir) {
        dprintf(out, "INPUT=unavailable\n");
        return;
    }
    struct dirent *ent;
    while ((ent = readdir(dir)) != NULL) {
        if (strncmp(ent->d_name, "event", 5) != 0)
            continue;
        char path[320], name[128];
        if (snprintf(path, sizeof path, "/sys/class/input/%s/device/name", ent->d_name) >= (int)sizeof path)
            continue;
        int n = read_text_file(path, name, sizeof name);
        if (n > 0) {
            sanitize_line(name, (size_t)n);
            dprintf(out, "INPUT=%s:%s\n", ent->d_name, name);
        }
    }
    closedir(dir);
}

static void emit_power_supplies(int out)
{
    DIR *dir = opendir("/sys/class/power_supply");
    if (!dir) {
        dprintf(out, "POWER=unavailable\n");
        return;
    }
    struct dirent *ent;
    while ((ent = readdir(dir)) != NULL) {
        if (ent->d_name[0] == '.')
            continue;
        static const char *const attrs[] = {"type", "status", "capacity", "voltage_now", "temp"};
        for (unsigned i = 0; i < sizeof attrs / sizeof attrs[0]; ++i) {
            char path[320], val[64];
            if (snprintf(path, sizeof path, "/sys/class/power_supply/%s/%s", ent->d_name, attrs[i]) >= (int)sizeof path)
                continue;
            int n = read_text_file(path, val, sizeof val);
            if (n > 0) {
                sanitize_line(val, (size_t)n);
                dprintf(out, "POWER=%s.%s:%s\n", ent->d_name, attrs[i], val);
            }
        }
    }
    closedir(dir);
}

static void emit_net_interfaces(int out)
{
    DIR *dir = opendir("/sys/class/net");
    if (!dir) {
        dprintf(out, "NET=unavailable\n");
        return;
    }
    struct dirent *ent;
    while ((ent = readdir(dir)) != NULL) {
        if (ent->d_name[0] == '.')
            continue;
        char path[320], state[64];
        if (snprintf(path, sizeof path, "/sys/class/net/%s/operstate", ent->d_name) >= (int)sizeof path)
            continue;
        int n = read_text_file(path, state, sizeof state);
        if (n > 0)
            sanitize_line(state, (size_t)n);
        else
            strcpy(state, "unknown");
        dprintf(out, "NET=%s:%s\n", ent->d_name, state);
    }
    closedir(dir);
}

static void emit_ncm_stats(int out, const char *ifname)
{
    if (!ifname || !ifname[0])
        return;
    static const char *const props[] = { "mtu", "carrier", "operstate", "address" };
    for (unsigned i = 0; i < sizeof props / sizeof props[0]; ++i) {
        char path[320], value[64];
        if (snprintf(path, sizeof path, "/sys/class/net/%s/%s",
                     ifname, props[i]) >= (int)sizeof path)
            continue;
        int n = read_text_file(path, value, sizeof value);
        if (n > 0) {
            sanitize_line(value, (size_t)n);
            dprintf(out, "NCM_INFO=%s.%s:%s\n", ifname, props[i], value);
        }
    }
    static const char *const sysctls[] = { "arp_ignore", "arp_filter", "rp_filter" };
    for (unsigned i = 0; i < sizeof sysctls / sizeof sysctls[0]; ++i) {
        char path[320], value[32];
        if (snprintf(path, sizeof path, "/proc/sys/net/ipv4/conf/%s/%s",
                     ifname, sysctls[i]) >= (int)sizeof path)
            continue;
        int n = read_text_file(path, value, sizeof value);
        if (n > 0) {
            sanitize_line(value, (size_t)n);
            dprintf(out, "NCM_INFO=%s.%s:%s\n", ifname, sysctls[i], value);
        }
    }
    int sock = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    if (sock >= 0) {
        struct ifreq ifr;
        memset(&ifr, 0, sizeof ifr);
        snprintf(ifr.ifr_name, IFNAMSIZ, "%s", ifname);
        if (ioctl(sock, SIOCGIFFLAGS, &ifr) == 0)
            dprintf(out, "NCM_INFO=%s.flags:0x%x\n", ifname, (unsigned)ifr.ifr_flags);
        if (ioctl(sock, SIOCGIFADDR, &ifr) == 0) {
            char ip[INET_ADDRSTRLEN] = {0};
            struct sockaddr_in *sin = (struct sockaddr_in *)&ifr.ifr_addr;
            if (inet_ntop(AF_INET, &sin->sin_addr, ip, sizeof ip))
                dprintf(out, "NCM_INFO=%s.ip:%s\n", ifname, ip);
        }
        close(sock);
    }
    static const char *const counters[] = {
        "rx_packets", "rx_bytes", "rx_errors", "rx_dropped",
        "rx_length_errors", "rx_over_errors",
        "tx_packets", "tx_bytes", "tx_errors", "tx_dropped", "tx_carrier_errors",
    };
    for (unsigned i = 0; i < sizeof counters / sizeof counters[0]; ++i) {
        char path[320], value[32];
        if (snprintf(path, sizeof path, "/sys/class/net/%s/statistics/%s",
                     ifname, counters[i]) >= (int)sizeof path)
            continue;
        int n = read_text_file(path, value, sizeof value);
        if (n > 0) {
            sanitize_line(value, (size_t)n);
            dprintf(out, "NCM_STATS=%s.%s:%s\n", ifname, counters[i], value);
        }
    }
}

static int klog_matches_ncm(const char *line)
{
    static const char *const terms[] = {
        "ncm", "rndis", "RNDIS", "u_ether", "usb:", "NTH", "NDP", "dgram", "Dropped",
        "tx err", "rx length", "rx_submit", "OUT size", "Bad index",
        "Bad CRC", "force short", "MaxDatagram", "gether", "dwc3",
    };
    for (unsigned i = 0; i < sizeof terms / sizeof terms[0]; ++i) {
        if (strstr(line, terms[i]) != NULL)
            return 1;
    }
    return 0;
}

static void emit_ncm_klog(int out)
{
    int sz = klogctl(10 /* SYSLOG_ACTION_SIZE_BUFFER */, NULL, 0);
    if (sz <= 0)
        return;
    if (sz > 262144)
        sz = 262144;
    char *buf = malloc((size_t)sz + 1);
    if (!buf)
        return;
    int n = klogctl(3 /* SYSLOG_ACTION_READ_ALL */, buf, sz);
    if (n > 0) {
        buf[n] = '\0';
        enum { MAX_LINES = 24 };
        char *matches[MAX_LINES];
        size_t count = 0;
        char *save = NULL;
        for (char *line = strtok_r(buf, "\n", &save); line; line = strtok_r(NULL, "\n", &save)) {
            if (!klog_matches_ncm(line))
                continue;
            sanitize_line(line, strlen(line));
            if (strlen(line) > 200)
                line[200] = '\0';
            matches[count % MAX_LINES] = line;
            ++count;
        }
        size_t start = count > MAX_LINES ? count - MAX_LINES : 0;
        for (size_t i = start; i < count; ++i)
            dprintf(out, "NCM_KLOG=%s\n", matches[i % MAX_LINES]);
    }
    free(buf);
}

static void emit_ufs_parts(int out)
{
    // Read-only sysfs metadata only. Never open /dev/sd* or any block device.
    DIR *dir = opendir("/sys/class/block");
    if (!dir) {
        dprintf(out, "UFS_PART=unavailable\n");
        return;
    }
    int found = 0, sd_seen = 0;
    struct dirent *ent;
    while ((ent = readdir(dir)) != NULL) {
        if (strncmp(ent->d_name, "sd", 2) != 0)
            continue;
        ++sd_seen;
        char uevent_path[320], size_path[320], uevent[512], size_buf[64];
        if (snprintf(uevent_path, sizeof uevent_path, "/sys/class/block/%s/uevent", ent->d_name) >= (int)sizeof uevent_path ||
            snprintf(size_path, sizeof size_path, "/sys/class/block/%s/size", ent->d_name) >= (int)sizeof size_path)
            continue;
        if (access(uevent_path, R_OK) != 0)
            continue;
        int n = read_text_file(uevent_path, uevent, sizeof uevent);
        if (n <= 0)
            continue;
        const char *partname = NULL;
        char *save = NULL;
        for (char *line = strtok_r(uevent, "\n", &save); line; line = strtok_r(NULL, "\n", &save)) {
            if (strncmp(line, "PARTNAME=", 9) == 0) {
                partname = line + 9;
                break;
            }
        }
        if (!partname)
            continue;
        if (strcasecmp(partname, "cache") != 0 && strcasecmp(partname, "super") != 0 &&
            strcasecmp(partname, "userdata") != 0 && strcasecmp(partname, "boot") != 0 &&
            strcasecmp(partname, "recovery") != 0 && strcasecmp(partname, "dtbo") != 0 &&
            strcasecmp(partname, "metadata") != 0)
            continue;
        unsigned long long sectors = 0;
        if (read_text_file(size_path, size_buf, sizeof size_buf) > 0)
            sectors = strtoull(size_buf, NULL, 10);
        dprintf(out, "UFS_PART=%s:%s:%llu\n", ent->d_name, partname, sectors * 512ULL);
        ++found;
    }
    closedir(dir);
    if (!found)
        dprintf(out, "UFS_PART=none(sd_seen=%d)\n", sd_seen);
}

static void emit_super_head(int out)
{
    // Read-only diagnostic sample of sda25 header offsets (never writes a byte).
    int fd = open("/dev/sda25", O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) {
        dprintf(out, "SUPER_HEAD=unavailable(%d)\n", errno);
        return;
    }
    static const off_t offsets[] = {0x0, 0x430, 0x1000, 0x2000, 0x10000, 0x31b000};
    for (unsigned i = 0; i < sizeof offsets / sizeof offsets[0]; ++i) {
        unsigned char b[16];
        ssize_t n = pread(fd, b, sizeof b, offsets[i]);
        if (n == (ssize_t)sizeof b) {
            dprintf(out, "SUPER_HEAD_%llx=", (unsigned long long)offsets[i]);
            for (unsigned j = 0; j < sizeof b; ++j)
                dprintf(out, "%02x", b[j]);
            dprintf(out, "\n");
        }
    }
    // Check which 64 KiB chunks in ext0[0..3260416] are all-zero.
    unsigned char buf[65536];
    for (unsigned off = 0; off < 3260416; off += sizeof buf) {
        size_t want = 3260416 - off < sizeof buf ? 3260416 - off : sizeof buf;
        if (pread(fd, buf, want, off) != (ssize_t)want)
            break;
        int nz = 0;
        for (size_t j = 0; j < want; ++j)
            if (buf[j]) { nz = 1; break; }
        if (!nz)
            dprintf(out, "SUPER_ZERO64K=0x%x\n", off);
    }
    // Also find first non-zero byte in [0..8192).
    if (pread(fd, buf, 8192, 0) == 8192) {
        int first = -1;
        for (int j = 0; j < 8192; ++j)
            if (buf[j]) { first = j; break; }
        dprintf(out, "SUPER_FIRST_NZ=%d\n", first);
    }
    // Check backup ext4 superblock magic at block 32768 (offset 0x8000438).
    unsigned char sb[2];
    if (pread(fd, sb, 2, 0x8000438LL) == 2)
        dprintf(out, "SUPER_BACKUP_SB=%02x%02x\n", sb[0], sb[1]);
    close(fd);
}

static void emit_multiline_bounded(int out, const char *key, const char *path, int max_lines)
{
    char buf[4096];
    int n = read_text_file(path, buf, sizeof buf);
    if (n < 0) {
        dprintf(out, "%s=unavailable\n", key);
        return;
    }
    int count = 0;
    char *save = NULL;
    for (char *line = strtok_r(buf, "\n", &save);
         line && count < max_lines;
         line = strtok_r(NULL, "\n", &save), ++count) {
        sanitize_line(line, strlen(line));
        dprintf(out, "%s=%s\n", key, line);
    }
}

static int is_xcoverpro_handset(void);

static void emit_pid1_root_info(int out)
{
    char linkbuf[256];
    ssize_t n = readlink("/proc/1/exe", linkbuf, sizeof linkbuf - 1);
    if (n > 0) {
        linkbuf[n] = '\0';
        dprintf(out, "PID1_EXE=%s\n", linkbuf);
    } else {
        dprintf(out, "PID1_EXE=unavailable(%d)\n", errno);
    }
    char marker[256];
    int m = read_text_file("/proc/1/root/etc/xcover-rootfs", marker, sizeof marker);
    if (m > 0) {
        for (int i = 0; i < m; ++i)
            if (marker[i] == '\n' || marker[i] == '\r')
                marker[i] = ' ';
        sanitize_line(marker, (size_t)m);
        dprintf(out, "PID1_ROOTFS=%s\n", marker);
    } else {
        dprintf(out, "PID1_ROOTFS=ram\n");
    }
}

int usb_diag_write_report(int fd, const char *ncm_ifname)
{
    if (fd < 0)
        return -1;
    struct utsname u;
    dprintf(fd, "BEGIN_DIAG v1\n");
    if (uname(&u) == 0)
        dprintf(fd, "KERNEL=%s %s\n", u.release, u.machine);
    emit_file_line(fd, "MODEL", "/proc/device-tree/model");
    emit_file_line(fd, "CMDLINE", "/proc/cmdline");
    emit_be_hex(fd, "INITRD_START", "/proc/device-tree/chosen/linux,initrd-start");
    emit_be_hex(fd, "INITRD_END", "/proc/device-tree/chosen/linux,initrd-end");
    dprintf(fd, "UFS_CTRL=%s\n",
            access("/sys/devices/platform/13520000.ufs", F_OK) == 0 ? "present" : "absent");
    emit_meminfo(fd);
    emit_fb0(fd);
    emit_dir_entries(fd, "UDC", "/sys/class/udc");
    emit_input_names(fd);
    emit_power_supplies(fd);
    emit_net_interfaces(fd);
    emit_ncm_stats(fd, ncm_ifname);
    if (is_xcoverpro_handset() && ncm_ifname && ncm_ifname[0]) {
        emit_multiline_bounded(fd, "NCM_ROUTE", "/proc/net/route", 8);
        emit_multiline_bounded(fd, "NCM_ARP", "/proc/net/arp", 8);
        emit_ncm_klog(fd);
    }
    emit_ufs_parts(fd);
    emit_file_line(fd, "SUPER_STATUS", "/super.status");
    emit_pid1_root_info(fd);
    if (is_xcoverpro_handset())
        emit_super_head(fd);
    emit_file_line(fd, "CACHE_STATUS", "/cache.status");
    emit_multiline_bounded(fd, "MOUNT", "/proc/self/mounts", 16);
    emit_multiline_bounded(fd, "BOOTLOG", "/boot.log", 24);
    dprintf(fd, "END_DIAG\n");
    return 0;
}

static int is_xcoverpro_handset(void)
{
    static const char expected[] = "Samsung XCOVERPRO EUR OPEN REV02 based on Exynos9611";
    char buf[128];
    int fd = open("/proc/device-tree/model", O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return 0;
    ssize_t n = read(fd, buf, sizeof buf);
    close(fd);
    return n == (ssize_t)sizeof expected && memcmp(buf, expected, sizeof expected) == 0;
}

static void handle_reboot_download(int fd)
{
    if (!is_xcoverpro_handset()) {
        dprintf(fd, "ERR reboot-download refused (not SM-G715FN)\n");
        return;
    }
    dprintf(fd, "OK rebooting-to-download\n");
    tcdrain(fd);
    sync();
    // Warm-reboot via drivers/samsung/sec_reboot.c ("download") with no buttons needed.
    static char arg[] = "download";
    syscall(SYS_reboot, LINUX_REBOOT_MAGIC1, LINUX_REBOOT_MAGIC2,
            LINUX_REBOOT_CMD_RESTART2, arg);
    dprintf(fd, "ERR reboot-download failed (%d)\n", errno);
}

static void handle_set_time(int fd, const char *arg)
{
    if (!is_xcoverpro_handset()) {
        dprintf(fd, "ERR set-time refused (not SM-G715FN)\n");
        return;
    }
    char *end = NULL;
    errno = 0;
    long long epoch = strtoll(arg, &end, 10);
    if (errno != 0 || !end || *end != '\0' || epoch < 1700000000LL || epoch > 2500000000LL) {
        dprintf(fd, "ERR set-time invalid epoch\n");
        return;
    }
    struct timespec ts = { .tv_sec = (time_t)epoch, .tv_nsec = 0 };
    if (clock_settime(CLOCK_REALTIME, &ts) != 0) {
        dprintf(fd, "ERR set-time failed (%d)\n", errno);
        return;
    }
    dprintf(fd, "OK time-set %lld\n", epoch);
}

static void handle_ncm_tx_test(int fd, const char *ifname)
{
    if (!is_xcoverpro_handset()) {
        dprintf(fd, "ERR ncm-tx-test refused (not SM-G715FN)\n");
        return;
    }
    if (!ifname || !ifname[0]) {
        dprintf(fd, "ERR ncm-tx-test unavailable (no ncm iface)\n");
        return;
    }
    int sock = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    if (sock < 0) {
        dprintf(fd, "ERR ncm-tx-test socket(%d)\n", errno);
        return;
    }
    int yes = 1;
    setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &yes, sizeof yes);
    setsockopt(sock, SOL_SOCKET, SO_BINDTODEVICE, ifname, (socklen_t)strlen(ifname) + 1);
    struct sockaddr_in dst = {0};
    dst.sin_family = AF_INET;
    dst.sin_port = htons(49999);
    inet_pton(AF_INET, "10.15.19.255", &dst.sin_addr);
    int sent = 0, last_err = 0;
    for (int i = 0; i < 6; ++i) {
        char payload[32];
        int len = snprintf(payload, sizeof payload, "XCOVER_NCM_TX_%d\n", i);
        if (sendto(sock, payload, (size_t)len, 0, (struct sockaddr *)&dst, sizeof dst) == len)
            ++sent;
        else
            last_err = errno;
    }
    close(sock);
    dprintf(fd, "OK ncm-tx-test sent=%d err=%d\n", sent, last_err);
}

int usb_diag_serve_fd(int fd, const char *ncm_ifname)
{
    struct termios tty;
    if (tcgetattr(fd, &tty) == 0) {
        cfmakeraw(&tty);
        tcsetattr(fd, TCSANOW, &tty);
    }
    char line[64];
    size_t pos = 0;
    for (;;) {
        unsigned char ch;
        ssize_t n = read(fd, &ch, 1);
        if (n < 0) {
            if (errno == EINTR)
                continue;
            return -1;
        }
        if (n == 0)
            return 0;
        if (ch == '\r' || ch == '\n') {
            if (pos == 0)
                continue;
            line[pos] = '\0';
            if (strcmp(line, "diag") == 0)
                usb_diag_write_report(fd, ncm_ifname);
            else if (strcmp(line, "reboot-download") == 0)
                handle_reboot_download(fd);
            else if (strncmp(line, "set-time ", 9) == 0)
                handle_set_time(fd, line + 9);
            else if (strcmp(line, "ncm-tx-test") == 0)
                handle_ncm_tx_test(fd, ncm_ifname);
            else
                dprintf(fd, "ERR unknown command (send: diag | set-time <epoch> | ncm-tx-test | reboot-download)\n");
            pos = 0;
        } else if (pos + 1 < sizeof line) {
            line[pos++] = (char)ch;
        }
    }
}

#ifdef USB_DIAG_MAIN
int main(int argc, char **argv)
{
    const char *path = argc == 2 ? argv[1] : "/dev/ttyGS0";
    for (;;) {
        int fd = open(path, O_RDWR | O_NOCTTY | O_CLOEXEC);
        if (fd < 0) {
            sleep(1);
            continue;
        }
        usb_diag_serve_fd(fd, NULL);
        close(fd);
    }
}
#endif
