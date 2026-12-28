// SPDX-License-Identifier: GPL-2.0
#ifndef XCOVER_CACHE_PROBE_H
#define XCOVER_CACHE_PROBE_H
#include <stddef.h>

// Compute lowercase hex SHA-256 of buf[0..len). out_hex must hold >= 65 bytes.
void cache_sha256_bytes(const void *buf, size_t len, char out_hex[65]);

// Compute lowercase hex SHA-256 of an open readable fd from offset 0.
int cache_sha256_fd(int fd, unsigned long long *total_bytes, char out_hex[65]);

// Locate unique UFS PARTNAME=<partname> under 13520000.ufs matching expected_bytes,
// force BLKROSET, verify expected_sha256, and mount ext4 read-only at mount_dir.
// Never writes to storage; writes concise status to status_path.
int ufs_probe_mount_ro(const char *partname,
                       const char *mount_dir,
                       const char *status_path,
                       const char *expected_sha256,
                       unsigned long long expected_bytes,
                       char *status_out, size_t status_cap);

struct ufs_extent {
    unsigned long long offset;
    unsigned long long length;
    const char *sha256;
};

// Verify only the written RAW extents of a sparse-flashed partition (RAW+DONT_CARE),
// force BLKROSET, and mount ext4 read-only at mount_dir (optionally shifted by
// mount_offset bytes via a read-only loopback device). Never writes to storage.
int ufs_probe_mount_ro_extents(const char *partname,
                               const char *mount_dir,
                               const char *status_path,
                               unsigned long long expected_bytes,
                               unsigned long long mount_offset,
                               const struct ufs_extent *extents,
                               unsigned extent_count,
                               char *status_out, size_t status_cap);

int ufs_probe_mount_rw(const char *partname,
                       const char *mount_dir,
                       const char *status_path,
                       unsigned long long expected_bytes,
                       unsigned long long mount_offset,
                       const char *expected_label,
                       char *status_out, size_t status_cap);

int cache_probe_mount_ro(const char *expected_sha256,
                         unsigned long long expected_bytes,
                         char *status_out, size_t status_cap);

#endif
