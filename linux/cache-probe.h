// SPDX-License-Identifier: GPL-2.0
#ifndef XCOVER_CACHE_PROBE_H
#define XCOVER_CACHE_PROBE_H
#include <stddef.h>

// Compute lowercase hex SHA-256 of buf[0..len). out_hex must hold >= 65 bytes.
void cache_sha256_bytes(const void *buf, size_t len, char out_hex[65]);

// Compute lowercase hex SHA-256 of an open readable fd from offset 0.
int cache_sha256_fd(int fd, unsigned long long *total_bytes, char out_hex[65]);

// Locate unique UFS PARTNAME=cache matching expected_bytes, force BLKROSET,
// verify expected_sha256, and mount ext4 read-only (ro,noload,nodev,nosuid) at
// /mnt/cache. Always writes a concise status string to /cache.status and returns
// 0 on verified mount, nonzero on safe RAM fallback. Never writes to storage.
int cache_probe_mount_ro(const char *expected_sha256,
                         unsigned long long expected_bytes,
                         char *status_out, size_t status_cap);

#endif
