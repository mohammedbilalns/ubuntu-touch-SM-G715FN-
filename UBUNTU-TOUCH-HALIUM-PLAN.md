# Ubuntu Touch (Lomiri) via Halium 13 — SM-G715FN (`xcoverpro`)

**Owner direction (2026-12-29):** Build **real Ubuntu Touch (Lomiri)** via **Halium 13** matched to our verified stock Android 13 firmware (`G715FNXXSDFXA1`, API 33), preserving all power-button, backup, USB verification, and rollback safety rules in [AGENTS.md](AGENTS.md).

## Internal storage on the provisioned SM-G715FN (2026-12-29)

The owner authorized erasing the old Android `USERDATA` once, without a personal
Android data backup. The 17 verified stock firmware files support a factory
restore only. This authorization is spent. **Do not format or flash `sda32`. It
now holds Ubuntu Touch user files and installed apps.** The new ext4 volume is
unencrypted. No repartitioning or BOOT or SUPER image transfer was needed.

| Live path | Backing storage | Purpose |
| --- | --- | --- |
| `/` | `ubuntu` in SUPER, read-only | Ubuntu Touch system image |
| `/userdata` | `xcover_data` in SUPER, 1900 MiB | System settings, Android container data, SSH, recovery helpers and the original home and app copies |
| `/userdata/xcover-storage` | `sda32`, 55,998,152,704 bytes, ext4 | Shared volume for the following two paths |
| `/home` | `sda32` → `user-data` | User files, downloads, media and app data |
| `/opt/click.ubuntu.com` | `sda32` → `system-data/opt/click.ubuntu.com` | Click packages |

The [storage service](halium/storage/xcover-storage.service) is enabled on this
handset through the writable `/etc/systemd/system` tree. It is intentionally
outside the generic image overlay. The [mount helper](halium/storage/xcover-storage.py)
and a locally pinned filesystem UUID live under `/userdata/system-data/root`.
Before Halium's generated home and Click mounts run, the helper checks the
model, firmware, UFS path, partition layout, filesystem type, label, UUID and
completion marker. It binds the two verified directories over the original
sources. It also supplies a RAM-only Settings override so capacity and free
space use the same filesystem. The service contains no provisioning step.

If the volume fails validation, the original paths remain available. Those
copies are a snapshot from the migration and do not receive new changes.
If older files reappear, stop editing and check the active mounts before
reconciling the copies. Replacing SUPER would remove the service, its local
UUID pin and the fallback copies. Preserve both volumes before any restore.

Data was copied with the desktop stopped and verified by checksum and metadata
comparison. After restarting Lomiri, both paths reported the same **50.65 GiB
free**. Writes and reads passed as `phablet` and `clickpkg`. Service activation
and ordering were checked live. A full phone restart remains untested.

Run `python3 scripts/test-halium-storage.py` on a Linux host with unprivileged
user and mount namespaces enabled. To check the phone without changing it,
run the following over the verified USB connection.

```sh
ssh root@10.15.19.82 'systemctl is-active xcover-storage && df -h /home/phablet /opt/click.ubuntu.com /userdata'
```

## Why Halium 13 (over Halium 12)
- Verified local stock firmware (`private/stock/flash-staging/super.sparse.img`, `6.32 GB`) is **Android 13 (API 33)**.
- UBports CI provides ready-made official artifacts:
  - **Halium 13.0 `arm64` generic system image:** `halium_halium_arm64.tar.xz` (`131 MB`)
  - **Ubuntu Touch `24.04-1.x` (or `focal` `20.04`) `android9plus` `arm64` rootfs:** `812 MB` (`24.04-1.x`) / `743 MB` (`focal`)
- **Exynos 9611 reference port:** [`kOtusin/samsung-exynos9611-ubports`](https://github.com/kOtusin/samsung-exynos9611-ubports) (`samsung_m21`, exact same `61,865,984`-byte v2 `BOOT` partition layout, `exynos9611` SoC, Mali-G72 Bifrost, SCSC `mx140`, `Exynos9610Audio`).

## Local assets already verified
- Stock `super.sparse.img` (`vendor`, `odm`, `product`, `system`, `G715FNXXSDFXA1`)
- Stock `boot.img`, `dtbo.img`, `vbmeta.img`, `vbmeta_samsung.img`, `cache.sparse.img`
- Working `4.14.357-Everline-AOSP` kernel source (`out/kernel`) with:
  - `patches/touch-preserve-firmware.patch`
  - `patches/watchdog-disabled.patch`
  - `patches/usb-uether-qlen.patch` (fixes Samsung `gether_alloc_request()` TX deadlock!)
- Verified hardware baseline (Trials 4–26): `fb0` (`1080×2340`), NT36672A touch, `13520000.ufs`, USB RNDIS (`qmult=2`) + ACM (`reboot-download`), dual-band `wlan0`, SCSC H4 Bluetooth (`mx140_bt.hcf`), `Exynos9610Audio`, `gpio_keys`, `battery`, `thermal_zone0`–`5`.

## SM-G715FN-specific constraints to preserve in Halium
1. **Broken power button:** Embed button-free `reboot-download` (or Telnet/SSH debug script over `rndis.usb0` with `qmult=2`) inside Halium's `ramdisk-overlay`.
2. **Header v2 `BOOT` format:** `61,865,984` B, stock base DTB, `SEANDROIDENFORCE`, unsigned `AVB0`/`AVBf` (`Algorithm: NONE`), leaving stock `vbmeta` untouched.
3. **`CACHE` (`sda28`):** Keep stock (flashing `CACHE` triggers Samsung post-flash Recovery).
4. **Fresh Heimdall sessions:** `--no-reboot` for all data transfers; `--resume` only for `close-pc-screen`.
5. **Dynamic partitions / `0x400..0x7ff` quirk:** Verify Android `lp_metadata` starts at `0x1000` (past `sboot`'s zeroed `0x400..0x7ff` range) before writing `super`.

## Build & bring-up phases (host-only first!)
1. **Phase 1 — Halium 13 kernel config & build (offline):**
   - Apply `patches/usb-uether-qlen.patch` + Halium config fragment (`halium.config`: `CONFIG_VT=y`, `CONFIG_SYSVIPC=y`, `CONFIG_USER_NS=y`, `CONFIG_IPC_NS=y`, `CONFIG_CGROUP_DEVICE=y`, `CONFIG_CGROUP_PERF=y`, `CONFIG_AUTOFS4_FS=y`, `CONFIG_DEVTMPFS_MOUNT=y`, `CONFIG_SECURITY_SELINUX_BOOTPARAM=y`, `CONFIG_ANDROID_BINDER_DEVICES="binder,hwbinder,vndbinder"`, `CONFIG_FUSE_FS=y`, `CONFIG_BLK_DEV_LOOP=y`, etc.).
   - Keep `CONFIG_WATCHDOG_NOWAYOUT=n` and `CONFIG_SECURITY_APPARMOR` checked against UBports `24.04-1.x`/`focal`.
   - Build `out/halium-obj/arch/arm64/boot/Image` and validate with `check-kernel-config`.
2. **Phase 2 — Fetch official Halium 13 + Ubuntu Touch rootfs (offline):**
   - Download `halium_halium_arm64.tar.xz` (`131 MB`, Halium 13.0), `initrd.img-touch-arm64`, and Ubuntu Touch rootfs (`focal` `743 MB` or `24.04-1.x` `812 MB`) into ignored `private/halium/`.
   - Extract `android-rootfs.img` and prepare `deviceinfo` + `ramdisk-overlay` + `overlay` adapted from `xcoverpro` + `samsung-exynos9611-ubports`.
3. **Phase 3 — Repack `halium-boot.img` & `super` plan (offline):**
   - Package `halium-boot.img` (v2, `61,865,984` B, `SEANDROIDENFORCE` + unsigned `AVB0`/`AVBf`).
   - Verify exact `system` + `vendor` + `odm` layout on `sda25:super` vs `userdata` (`ubuntu.img` / `rootfs.img`, requiring explicit owner authorization before touching `userdata` or `super`).
4. **Phase 4 — Hardware bring-up (explicitly authorized per flash):**
   - Boot `halium-boot.img` with USB RNDIS/telnet/SSH debug first, verify `mount-android.sh` + LXC Android container + `surfaceflinger`/hwcomposer, then bring up Lomiri!
