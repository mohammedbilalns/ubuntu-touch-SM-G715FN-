// SPDX-License-Identifier: GPL-2.0
// Host test for FIPS 180-4 SHA-256 implementation inside linux/cache-probe.c.
#include "../linux/cache-probe.h"
#include <assert.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    char hex[65];
    cache_sha256_bytes("", 0, hex);
    assert(strcmp(hex, "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855") == 0);
    cache_sha256_bytes("abc", 3, hex);
    assert(strcmp(hex, "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad") == 0);
    // Exact 64-byte boundary test.
    char msg[64];
    memset(msg, 'a', sizeof msg);
    cache_sha256_bytes(msg, sizeof msg, hex);
    assert(strcmp(hex, "ffe054fe7ae0cb6dc65c3af9b61d5209f439851db43d0ba5997337df154668eb") == 0);
    if (argc == 3) {
        int fd = open(argv[1], O_RDONLY);
        assert(fd >= 0);
        unsigned long long total = 0;
        assert(cache_sha256_fd(fd, &total, hex) == 0);
        close(fd);
        assert(strcmp(hex, argv[2]) == 0);
        printf("PASS cache-probe sha256 on %s (%llu bytes)\n", argv[1], total);
    } else {
        puts("PASS cache-probe sha256 vectors");
    }
    return 0;
}
