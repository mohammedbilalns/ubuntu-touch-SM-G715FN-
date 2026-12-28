// SPDX-License-Identifier: GPL-2.0
// Read-only verified ext4 mount of SM-G715FN UFS PARTNAME=cache (sda28).
// Never formats, repairs, searches substitutes, or mounts writable.
#include "cache-probe.h"
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <linux/fs.h>
#include <linux/loop.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <unistd.h>

// Minimal FIPS 180-4 SHA-256 (zero external dependencies).
struct sha256_ctx {
    uint32_t state[8];
    uint64_t count;
    uint8_t buf[64];
};

static const uint32_t K[64] = {
    0x428a2f98u, 0x71374491u, 0xb5c0fbcfu, 0xe9b5dba5u, 0x3956c25bu, 0x59f111f1u, 0x923f82a4u, 0xab1c5ed5u,
    0xd807aa98u, 0x12835b01u, 0x243185beu, 0x550c7dc3u, 0x72be5d74u, 0x80deb1feu, 0x9bdc06a7u, 0xc19bf174u,
    0xe49b69c1u, 0xefbe4786u, 0x0fc19dc6u, 0x240ca1ccu, 0x2de92c6fu, 0x4a7484aau, 0x5cb0a9dcu, 0x76f988dau,
    0x983e5152u, 0xa831c66du, 0xb00327c8u, 0xbf597fc7u, 0xc6e00bf3u, 0xd5a79147u, 0x06ca6351u, 0x14292967u,
    0x27b70a85u, 0x2e1b2138u, 0x4d2c6dfcu, 0x53380d13u, 0x650a7354u, 0x766a0abbu, 0x81c2c92eu, 0x92722c85u,
    0xa2bfe8a1u, 0xa81a664bu, 0xc24b8b70u, 0xc76c51a3u, 0xd192e819u, 0xd6990624u, 0xf40e3585u, 0x106aa070u,
    0x19a4c116u, 0x1e376c08u, 0x2748774cu, 0x34b0bcb5u, 0x391c0cb3u, 0x4ed8aa4au, 0x5b9cca4fu, 0x682e6ff3u,
    0x748f82eeu, 0x78a5636fu, 0x84c87814u, 0x8cc70208u, 0x90befffau, 0xa4506cebu, 0xbef9a3f7u, 0xc67178f2u,
};

static inline uint32_t ror32(uint32_t x, unsigned n) { return (x >> n) | (x << (32 - n)); }

static void sha256_block(struct sha256_ctx *c, const uint8_t b[64])
{
    uint32_t w[64];
    for (int i = 0; i < 16; ++i)
        w[i] = ((uint32_t)b[4*i] << 24) | ((uint32_t)b[4*i+1] << 16) |
               ((uint32_t)b[4*i+2] << 8) | b[4*i+3];
    for (int i = 16; i < 64; ++i) {
        uint32_t s0 = ror32(w[i-15], 7) ^ ror32(w[i-15], 18) ^ (w[i-15] >> 3);
        uint32_t s1 = ror32(w[i-2], 17) ^ ror32(w[i-2], 19) ^ (w[i-2] >> 10);
        w[i] = w[i-16] + s0 + w[i-7] + s1;
    }
    uint32_t a=c->state[0], b0=c->state[1], c0=c->state[2], d=c->state[3];
    uint32_t e=c->state[4], f=c->state[5], g=c->state[6], h=c->state[7];
    for (int i = 0; i < 64; ++i) {
        uint32_t S1 = ror32(e, 6) ^ ror32(e, 11) ^ ror32(e, 25);
        uint32_t ch = (e & f) ^ ((~e) & g);
        uint32_t t1 = h + S1 + ch + K[i] + w[i];
        uint32_t S0 = ror32(a, 2) ^ ror32(a, 13) ^ ror32(a, 22);
        uint32_t maj = (a & b0) ^ (a & c0) ^ (b0 & c0);
        uint32_t t2 = S0 + maj;
        h = g; g = f; f = e; e = d + t1;
        d = c0; c0 = b0; b0 = a; a = t1 + t2;
    }
    c->state[0]+=a; c->state[1]+=b0; c->state[2]+=c0; c->state[3]+=d;
    c->state[4]+=e; c->state[5]+=f; c->state[6]+=g; c->state[7]+=h;
}

static void sha256_init(struct sha256_ctx *c)
{
    c->state[0]=0x6a09e667u; c->state[1]=0xbb67ae85u; c->state[2]=0x3c6ef372u; c->state[3]=0xa54ff53au;
    c->state[4]=0x510e527fu; c->state[5]=0x9b05688cu; c->state[6]=0x1f83d9abu; c->state[7]=0x5be0cd19u;
    c->count = 0;
}

static void sha256_update(struct sha256_ctx *c, const void *data, size_t len)
{
    const uint8_t *p = data;
    size_t idx = (size_t)(c->count & 63);
    c->count += len;
    if (idx) {
        size_t need = 64 - idx;
        if (len < need) { memcpy(c->buf + idx, p, len); return; }
        memcpy(c->buf + idx, p, need);
        sha256_block(c, c->buf);
        p += need; len -= need;
    }
    while (len >= 64) { sha256_block(c, p); p += 64; len -= 64; }
    if (len) memcpy(c->buf, p, len);
}

static void sha256_final(struct sha256_ctx *c, char out_hex[65])
{
    static const char hex[] = "0123456789abcdef";
    uint64_t bits = c->count * 8;
    size_t idx = (size_t)(c->count & 63);
    c->buf[idx++] = 0x80;
    if (idx > 56) {
        memset(c->buf + idx, 0, 64 - idx);
        sha256_block(c, c->buf);
        idx = 0;
    }
    memset(c->buf + idx, 0, 56 - idx);
    for (int i = 0; i < 8; ++i)
        c->buf[56 + i] = (uint8_t)(bits >> (56 - 8*i));
    sha256_block(c, c->buf);
    for (int i = 0; i < 8; ++i) {
        for (int j = 0; j < 4; ++j) {
            uint8_t byte = (uint8_t)(c->state[i] >> (24 - 8*j));
            out_hex[8*i + 2*j] = hex[byte >> 4];
            out_hex[8*i + 2*j + 1] = hex[byte & 15];
        }
    }
    out_hex[64] = '\0';
}

void cache_sha256_bytes(const void *buf, size_t len, char out_hex[65])
{
    struct sha256_ctx c;
    sha256_init(&c);
    sha256_update(&c, buf, len);
    sha256_final(&c, out_hex);
}

int cache_sha256_fd(int fd, unsigned long long *total_bytes, char out_hex[65])
{
    static uint8_t chunk[262144];
    struct sha256_ctx c;
    sha256_init(&c);
    unsigned long long total = 0;
    for (;;) {
        ssize_t n = read(fd, chunk, sizeof chunk);
        if (n < 0) {
            if (errno == EINTR)
                continue;
            return -1;
        }
        if (n == 0)
            break;
        sha256_update(&c, chunk, (size_t)n);
        total += (unsigned long long)n;
    }
    if (total_bytes)
        *total_bytes = total;
    sha256_final(&c, out_hex);
    return 0;
}

static void write_status(const char *status_path, const char *msg, char *out, size_t cap)
{
    if (out && cap)
        snprintf(out, cap, "%s", msg);
    if (!status_path)
        return;
    int fd = open(status_path, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
    if (fd >= 0) {
        dprintf(fd, "%s\n", msg);
        close(fd);
    }
}

static int find_ufs_partition(const char *target_part, char dev_name[32], char *err, size_t err_cap)
{
    DIR *dir = opendir("/sys/class/block");
    if (!dir) {
        snprintf(err, err_cap, "no-sys-block");
        return -1;
    }
    int found = 0;
    struct dirent *ent;
    while ((ent = readdir(dir)) != NULL) {
        if (strncmp(ent->d_name, "sd", 2) != 0)
            continue;
        char uevent_path[320], buf[512];
        if (snprintf(uevent_path, sizeof uevent_path, "/sys/class/block/%s/uevent", ent->d_name) >= (int)sizeof uevent_path)
            continue;
        int fd = open(uevent_path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
        if (fd < 0)
            continue;
        ssize_t n = read(fd, buf, sizeof buf - 1);
        close(fd);
        if (n <= 0)
            continue;
        buf[n] = '\0';
        int match = 0;
        char *save = NULL;
        for (char *line = strtok_r(buf, "\n", &save); line; line = strtok_r(NULL, "\n", &save)) {
            if (strncasecmp(line, "PARTNAME=", 9) == 0 && strcasecmp(line + 9, target_part) == 0) {
                match = 1;
                break;
            }
        }
        if (!match)
            continue;
        // Require the device to sit under Exynos UFS controller 13520000.ufs.
        char entry_path[320], resolved[PATH_MAX];
        if (snprintf(entry_path, sizeof entry_path, "/sys/class/block/%s", ent->d_name) >= (int)sizeof entry_path)
            continue;
        if (!realpath(entry_path, resolved) || !strstr(resolved, "13520000.ufs"))
            continue;
        if (found) {
            closedir(dir);
            snprintf(err, err_cap, "duplicate-%s", target_part);
            return -1;
        }
        if (strlen(ent->d_name) >= 32)
            continue;
        memcpy(dev_name, ent->d_name, strlen(ent->d_name) + 1);
        found = 1;
    }
    closedir(dir);
    if (!found) {
        snprintf(err, err_cap, "missing-%s", target_part);
        return -1;
    }
    return 0;
}

int ufs_probe_mount_ro(const char *partname,
                       const char *mount_dir,
                       const char *status_path,
                       const char *expected_sha256,
                       unsigned long long expected_bytes,
                       char *status_out, size_t status_cap)
{
    char dev_name[32] = {0}, reason[96] = {0};
    if (!partname || !mount_dir || !expected_sha256 || strlen(expected_sha256) != 64) {
        write_status(status_path, "unconfigured", status_out, status_cap);
        return -1;
    }
    if (find_ufs_partition(partname, dev_name, reason, sizeof reason) != 0) {
        write_status(status_path, reason, status_out, status_cap);
        return -1;
    }
    char dev_path[64];
    snprintf(dev_path, sizeof dev_path, "/dev/%s", dev_name);
    int fd = open(dev_path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) {
        snprintf(reason, sizeof reason, "open-failed(%s:%d)", dev_name, errno);
        write_status(status_path, reason, status_out, status_cap);
        return -1;
    }
    unsigned long long size = 0;
    if (ioctl(fd, BLKGETSIZE64, &size) != 0 || size != expected_bytes) {
        close(fd);
        snprintf(reason, sizeof reason, "wrong-size(%s:%llu)", dev_name, size);
        write_status(status_path, reason, status_out, status_cap);
        return -1;
    }
    int ro = 1;
    if (ioctl(fd, BLKROSET, &ro) != 0 || ioctl(fd, BLKROGET, &ro) != 0 || ro != 1) {
        close(fd);
        snprintf(reason, sizeof reason, "protect-failed(%s:%d)", dev_name, errno);
        write_status(status_path, reason, status_out, status_cap);
        return -1;
    }
    write_status(status_path, "hashing", status_out, status_cap);
    char actual[65];
    unsigned long long hashed = 0;
    int hrc = cache_sha256_fd(fd, &hashed, actual);
    close(fd);
    if (hrc != 0 || hashed != expected_bytes) {
        snprintf(reason, sizeof reason, "read-failed(%s:%llu)", dev_name, hashed);
        write_status(status_path, reason, status_out, status_cap);
        return -1;
    }
    if (strcmp(actual, expected_sha256) != 0) {
        snprintf(reason, sizeof reason, "bad-digest(%s:%.12s)", dev_name, actual);
        write_status(status_path, reason, status_out, status_cap);
        return -1;
    }
    if (mkdir("/mnt", 0755) != 0 && errno != EEXIST) {
        write_status(status_path, "mkdir-mnt-failed", status_out, status_cap);
        return -1;
    }
    if (mkdir(mount_dir, 0755) != 0 && errno != EEXIST) {
        write_status(status_path, "mkdir-target-failed", status_out, status_cap);
        return -1;
    }
    if (mount(dev_path, mount_dir, "ext4", MS_RDONLY | MS_NODEV | MS_NOSUID, "noload") != 0) {
        snprintf(reason, sizeof reason, "mount-failed(%s:%d)", dev_name, errno);
        write_status(status_path, reason, status_out, status_cap);
        return -1;
    }
    char bin1[160], bin2[160];
    snprintf(bin1, sizeof bin1, "%s/usr/sbin/mobile-fbdev", mount_dir);
    snprintf(bin2, sizeof bin2, "%s/usr/sbin/usb-diag", mount_dir);
    int ok = access(bin1, X_OK) == 0 && access(bin2, X_OK) == 0;
    snprintf(reason, sizeof reason, ok ? "verified-ro(%s)" : "mounted-incomplete(%s)", dev_name);
    write_status(status_path, reason, status_out, status_cap);
    return ok ? 0 : -1;
}

static int sha256_range(int fd, unsigned long long offset, unsigned long long length, char out_hex[65])
{
    static uint8_t chunk[262144];
    if (lseek(fd, (off_t)offset, SEEK_SET) != (off_t)offset)
        return -1;
    struct sha256_ctx c;
    sha256_init(&c);
    unsigned long long rem = length;
    while (rem > 0) {
        size_t want = rem > sizeof chunk ? sizeof chunk : (size_t)rem;
        ssize_t n = read(fd, chunk, want);
        if (n < 0) {
            if (errno == EINTR)
                continue;
            return -1;
        }
        if (n == 0)
            return -1;
        sha256_update(&c, chunk, (size_t)n);
        rem -= (unsigned long long)n;
    }
    sha256_final(&c, out_hex);
    return 0;
}

static int bind_loop_mode(const char *dev_path, unsigned long long offset,
                          unsigned long long size, int readonly, char loop_path[32])
{
    int backing = open(dev_path, (readonly ? O_RDONLY : O_RDWR) | O_CLOEXEC | O_NOFOLLOW);
    if (backing < 0)
        return -1;
    int ctl = open("/dev/loop-control", O_RDWR | O_CLOEXEC);
    int num = ctl >= 0 ? ioctl(ctl, LOOP_CTL_GET_FREE) : 0;
    if (ctl >= 0)
        close(ctl);
    if (num < 0)
        num = 0;
    snprintf(loop_path, 32, "/dev/loop%d", num);
    int lfd = open(loop_path, O_RDWR | O_CLOEXEC | O_NOFOLLOW);
    if (lfd < 0) {
        close(backing);
        return -1;
    }
    if (ioctl(lfd, LOOP_SET_FD, backing) != 0) {
        close(lfd);
        close(backing);
        return -1;
    }
    struct loop_info64 info;
    memset(&info, 0, sizeof info);
    info.lo_offset = offset;
    info.lo_sizelimit = size;
    info.lo_flags = readonly ? LO_FLAGS_READ_ONLY : 0;
    int rc = ioctl(lfd, LOOP_SET_STATUS64, &info);
    if (rc != 0)
        ioctl(lfd, LOOP_CLR_FD, 0);
    close(lfd);
    close(backing);
    return rc;
}

static int bind_loop_ro(const char *dev_path, unsigned long long offset,
                        unsigned long long size, char loop_path[32])
{
    return bind_loop_mode(dev_path, offset, size, 1, loop_path);
}

int ufs_probe_mount_ro_extents(const char *partname,
                               const char *mount_dir,
                               const char *status_path,
                               unsigned long long expected_bytes,
                               unsigned long long mount_offset,
                               const struct ufs_extent *extents,
                               unsigned extent_count,
                               char *status_out, size_t status_cap)
{
    char dev_name[32] = {0}, reason[96] = {0};
    if (!partname || !mount_dir || !extents || !extent_count) {
        write_status(status_path, "unconfigured", status_out, status_cap);
        return -1;
    }
    if (find_ufs_partition(partname, dev_name, reason, sizeof reason) != 0) {
        write_status(status_path, reason, status_out, status_cap);
        return -1;
    }
    char dev_path[64];
    snprintf(dev_path, sizeof dev_path, "/dev/%s", dev_name);
    int fd = open(dev_path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) {
        snprintf(reason, sizeof reason, "open-failed(%s:%d)", dev_name, errno);
        write_status(status_path, reason, status_out, status_cap);
        return -1;
    }
    unsigned long long size = 0;
    if (ioctl(fd, BLKGETSIZE64, &size) != 0 || size != expected_bytes) {
        close(fd);
        snprintf(reason, sizeof reason, "wrong-size(%s:%llu)", dev_name, size);
        write_status(status_path, reason, status_out, status_cap);
        return -1;
    }
    int ro = 1;
    if (ioctl(fd, BLKROSET, &ro) != 0 || ioctl(fd, BLKROGET, &ro) != 0 || ro != 1) {
        close(fd);
        snprintf(reason, sizeof reason, "protect-failed(%s:%d)", dev_name, errno);
        write_status(status_path, reason, status_out, status_cap);
        return -1;
    }
    write_status(status_path, "verifying", status_out, status_cap);
    for (unsigned i = 0; i < extent_count; ++i) {
        char actual[65];
        if (sha256_range(fd, extents[i].offset, extents[i].length, actual) != 0) {
            close(fd);
            snprintf(reason, sizeof reason, "read-failed(%s:ext%u)", dev_name, i);
            write_status(status_path, reason, status_out, status_cap);
            return -1;
        }
        if (strcmp(actual, extents[i].sha256) != 0) {
            close(fd);
            snprintf(reason, sizeof reason, "bad-extent(%s:ext%u:%.10s)", dev_name, i, actual);
            write_status(status_path, reason, status_out, status_cap);
            return -1;
        }
    }
    close(fd);
    if (mkdir("/mnt", 0755) != 0 && errno != EEXIST) {
        write_status(status_path, "mkdir-mnt-failed", status_out, status_cap);
        return -1;
    }
    if (mkdir(mount_dir, 0755) != 0 && errno != EEXIST) {
        write_status(status_path, "mkdir-target-failed", status_out, status_cap);
        return -1;
    }
    char mount_dev[64];
    if (mount_offset > 0) {
        char loop_path[32];
        if (bind_loop_ro(dev_path, mount_offset, expected_bytes - mount_offset, loop_path) != 0) {
            snprintf(reason, sizeof reason, "loop-failed(%s:%d)", dev_name, errno);
            write_status(status_path, reason, status_out, status_cap);
            return -1;
        }
        snprintf(mount_dev, sizeof mount_dev, "%s", loop_path);
    } else {
        snprintf(mount_dev, sizeof mount_dev, "%s", dev_path);
    }
    if (mount(mount_dev, mount_dir, "ext4", MS_RDONLY | MS_NODEV | MS_NOSUID, "noload") != 0) {
        snprintf(reason, sizeof reason, "mount-failed(%s:%d)", dev_name, errno);
        write_status(status_path, reason, status_out, status_cap);
        return -1;
    }
    char bin1[160], bin2[160];
    snprintf(bin1, sizeof bin1, "%s/usr/sbin/mobile-fbdev", mount_dir);
    snprintf(bin2, sizeof bin2, "%s/usr/sbin/usb-diag", mount_dir);
    int ok = access(bin1, X_OK) == 0 && access(bin2, X_OK) == 0;
    snprintf(reason, sizeof reason, ok ? "verified-ro(%s)" : "mounted-incomplete(%s)", dev_name);
    write_status(status_path, reason, status_out, status_cap);
    return ok ? 0 : -1;
}

int ufs_probe_mount_rw(const char *partname,
                       const char *mount_dir,
                       const char *status_path,
                       unsigned long long expected_bytes,
                       unsigned long long mount_offset,
                       const char *expected_label,
                       char *status_out, size_t status_cap)
{
    char dev_name[32] = {0}, reason[96] = {0};
    if (!partname || !mount_dir || !expected_label) {
        write_status(status_path, "unconfigured", status_out, status_cap);
        return -1;
    }
    if (find_ufs_partition(partname, dev_name, reason, sizeof reason) != 0) {
        write_status(status_path, reason, status_out, status_cap);
        return -1;
    }
    char dev_path[64];
    snprintf(dev_path, sizeof dev_path, "/dev/%s", dev_name);
    int fd = open(dev_path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) {
        snprintf(reason, sizeof reason, "open-failed(%s:%d)", dev_name, errno);
        write_status(status_path, reason, status_out, status_cap);
        return -1;
    }
    unsigned long long size = 0;
    if (ioctl(fd, BLKGETSIZE64, &size) != 0 || size != expected_bytes) {
        close(fd);
        snprintf(reason, sizeof reason, "wrong-size(%s:%llu)", dev_name, size);
        write_status(status_path, reason, status_out, status_cap);
        return -1;
    }
    unsigned char sb[128];
    if (pread(fd, sb, sizeof sb, (off_t)(mount_offset + 0x430ULL)) != (ssize_t)sizeof sb) {
        close(fd);
        snprintf(reason, sizeof reason, "sb-read-failed(%s:%d)", dev_name, errno);
        write_status(status_path, reason, status_out, status_cap);
        return -1;
    }
    close(fd);
    unsigned magic = (unsigned)sb[0x08] | ((unsigned)sb[0x09] << 8);
    if (magic != 0xEF53u) {
        snprintf(reason, sizeof reason, "bad-ext4-magic(%s:0x%04x)", dev_name, magic);
        write_status(status_path, reason, status_out, status_cap);
        return -1;
    }
    char label[17];
    memcpy(label, sb + 0x48, 16);
    label[16] = '\0';
    if (strcmp(label, expected_label) != 0) {
        snprintf(reason, sizeof reason, "bad-label(%s:%.16s)", dev_name, label);
        write_status(status_path, reason, status_out, status_cap);
        return -1;
    }
    if (mkdir("/mnt", 0755) != 0 && errno != EEXIST) {
        write_status(status_path, "mkdir-mnt-failed", status_out, status_cap);
        return -1;
    }
    if (mkdir(mount_dir, 0755) != 0 && errno != EEXIST) {
        write_status(status_path, "mkdir-target-failed", status_out, status_cap);
        return -1;
    }
    char mount_dev[64];
    if (mount_offset > 0) {
        char loop_path[32];
        if (bind_loop_mode(dev_path, mount_offset, expected_bytes - mount_offset, 0, loop_path) != 0) {
            snprintf(reason, sizeof reason, "loop-rw-failed(%s:%d)", dev_name, errno);
            write_status(status_path, reason, status_out, status_cap);
            return -1;
        }
        snprintf(mount_dev, sizeof mount_dev, "%s", loop_path);
    } else {
        snprintf(mount_dev, sizeof mount_dev, "%s", dev_path);
    }
    if (mount(mount_dev, mount_dir, "ext4", MS_NOATIME | MS_NODEV | MS_NOSUID,
              "errors=remount-ro") != 0) {
        snprintf(reason, sizeof reason, "mount-rw-failed(%s:%d)", dev_name, errno);
        write_status(status_path, reason, status_out, status_cap);
        return -1;
    }
    char bin1[160], bin2[160], marker[160];
    snprintf(bin1, sizeof bin1, "%s/usr/sbin/mobile-fbdev", mount_dir);
    snprintf(bin2, sizeof bin2, "%s/usr/sbin/usb-diag", mount_dir);
    snprintf(marker, sizeof marker, "%s/etc/xcover-rootfs", mount_dir);
    int ok = access(bin1, X_OK) == 0 && access(bin2, X_OK) == 0 && access(marker, R_OK) == 0;
    snprintf(reason, sizeof reason, ok ? "persistent-rw(%s)" : "mounted-incomplete(%s)", dev_name);
    write_status(status_path, reason, status_out, status_cap);
    return ok ? 0 : -1;
}

int cache_probe_mount_ro(const char *expected_sha256,
                         unsigned long long expected_bytes,
                         char *status_out, size_t status_cap)
{
    return ufs_probe_mount_ro("cache", "/mnt/cache", "/cache.status",
                              expected_sha256, expected_bytes, status_out, status_cap);
}
