# Persistent UFS Rootfs Plan (SM-G715FN)

Design document only. **No internal partition write is authorized by this document.**

## 1. Verified Baseline (2026-12-28)

- **Trial 4 hardware boot confirmed:** Native ARM64 Linux `4.14.357-Everline-AOSP` booted directly from `BOOT` (`b7f9a212…`, `61,865,984` bytes, `SEANDROIDENFORCE`, unsigned `AVB0`/`AVBf` `Algorithm: NONE`, stock `vbmeta` untouched) with:
  - USB ConfigFS CDC ACM gadget (`13200000.dwc3`, `0525:a4a7`, `XCover Pro Linux PID 1`, `/dev/ttyACM0`, +27.5 s)
  - 1080 × 2340 Exynos `decon_dsi` framebuffer rendering
  - NT36672A touchscreen with `patches/touch-preserve-firmware.patch`
  - Zero internal partitions mounted (`RAM / volatile`)
- **Synthetic UFS prototype verified in QEMU (`scripts/vm.sh`, `out/all-tests.log`):**
  - `ubuntu`: GPT disk (`out/ufs.raw`, 132 MiB) booted to shell from read-only ext4; base image SHA-256 unchanged.
  - `missing`: stayed in `RAM_DIAGNOSTICS missing-root`.
  - `corrupt`: stayed in `RAM_DIAGNOSTICS bad-digest`.
  - `ram`: stayed in `RAM_DIAGNOSTICS no-provisioned-root`.
- **Host building blocks added (not yet flashed):**
  - [linux/usb-diag.c](linux/usb-diag.c) / [scripts/read-usb-diag.py](scripts/read-usb-diag.py): allowlisted read-only `diag` snapshot over `/dev/ttyGS0` -> `/dev/ttyACM0` (reports `/proc/cmdline`, `linux,initrd-*`, `13520000.ufs` presence, `MemTotal`/`MemAvailable`, `fb0` geometry, input names, power supply, net interfaces, `/proc/mounts`, `/boot.log`).
  - [linux/mobile-fbdev.c](linux/mobile-fbdev.c): separate 2× integer-scaled (`540 × 1170` -> `1080 × 2340`) `/dev/fb0` + NT36672A backend for `linux/mobile.c` (1.2 MiB static ARM64 ELF).

## 2. Recorded Partition Capacities

Source: `private/stock/live-device.pit` (40 entries, identical to `XCOVERPRO_EUR_OPEN.pit`) and `LINUX-BOOT-PLAN.md` (`/proc/partitions` for `userdata`). Sizes are planning references, **never** write targets without explicit authorization.

| Partition | Capacity | Role in stock Android | Linux-only treatment |
| --- | ---: | --- | --- |
| `BOOT` | `61,865,984` B (`59.00 MiB`) | Kernel + initramfs + DTB | Linux boot image (`AVB0`/`AVBf` NONE + `SEANDROIDENFORCE`). Archive stock `BOOT` (`bd2a09d6…`). |
| `RECOVERY` | `71,106,560` B (`67.81 MiB`) | Stock recovery | Preserve untouched. |
| `DTBO` | `8,388,608` B (`8.00 MiB`) | Board overlays (rev 4 = index 2) | Preserve untouched. |
| `VBMETA` / `VBMETA_SAMSUNG` | `65,536` B each | Signed AVB chain | Preserve untouched (proven unnecessary to alter for `BOOT` trial 4). |
| `MISC` | `1,048,576` B (`1.00 MiB`) | Bootloader message | Preserve untouched. |
| `METADATA` | `33,554,432` B (`32.00 MiB`) | Android FBE metadata | Exclude from Linux mounts. |
| `PRISM` / `OPTICS` | `550 MiB` / `20 MiB` | Carrier/CSC assets | Exclude from Linux mounts. |
| `OMR` | `20,971,520` B (`20.00 MiB`) | Regional/operator data | Exclude from Linux mounts. |
| `CACHE` | `209,715,200` B (`200.00 MiB`) | Android cache | Candidate only for tiny read-only test rootfs (too small for desktop Ubuntu Touch). |
| `SUPER` | `6,644,826,112` B (`6,337.00 MiB`) | Android dynamic logical partitions | Candidate for a **Linux-only** `system` / rootfs partition (replaces Android OS, requires full stock `SUPER` backup already archived in AP TAR). |
| `USERDATA` | `55,998,152,704` B (`~53.40 GiB`) | Encrypted F2FS Android data | **Never mount encrypted data or assume it is free.** Only usable if owner explicitly approves wiping/re-provisioning it as Linux storage. |

Also strictly excluded: `EFS`, `KEYSTORAGE`, `UH`, `CM`, `BOOTLOADER` (`sboot`), `RADIO`, `CP_DEBUG`, `UP_PARAM`, `PIT`.

## 3. Recommended Rootfs Partition Strategy

Keep **early initramfs** (`BOOT`, `RAM / volatile`) strictly responsible for:
1. Mounting virtual filesystems (`/dev`, `/proc`, `/sys`, `/config`).
2. Bringing up `13200000.dwc3` CDC ACM (`usb-diag`) and framebuffer status before touching storage.
3. Probing `13520000.ufs` read-only and locating **one** explicitly provisioned Linux rootfs by **GPT partition label / fixed PARTUUID + verified digest**.

### Option Comparison

| Option | Usable space | Preserves stock Android OS? | Preserves Android `USERDATA`? | Notes |
| --- | ---: | --- | --- | --- |
| **A. Stay RAM-only (`BOOT` initramfs)** | Up to ~`2 MiB` external initrd (or larger built-in if `skip_initramfs` is absent) | Yes (`SUPER` untouched) | Yes | Zero risk to storage. Right choice for `usb-diag` and `mobile-fbdev` bring-up. |
| **B. Small test rootfs on `CACHE`** | `200 MiB` | Yes | Yes (loses Android cache only) | Small enough to test real Exynos UFS ext4 mount + digest verification cleanly before touching `SUPER`/`USERDATA`. Too small for full Ubuntu Touch. |
| **C. Dedicated rootfs on `SUPER` (Linux-only target)** | `6.19 GiB` | No (replaces Android `SUPER`; restorable from pinned AP `super.sparse.img`) | Technically separate, though Android won't boot while replaced | Matches the project's **Linux-only** goal without changing the PIT layout. Full restore requires fresh Download Mode session (`~2m 40s`). |
| **D. Re-provision `USERDATA` (persistent `/home` or full root)** | `~53.4 GiB` | Could coexist with `BOOT` rollback only if `USERDATA` stays separate | **No — wipes all user data** | Only after read-only UFS bring-up and explicit wipe authorization. Use **separate** read-only root (`SUPER`) + writable data (`USERDATA` or sub-volume) for safest upgrades. |

**Recommended sequence:** **A -> B (optional UFS mount proof) -> C (`SUPER` read-only ext4/squashfs root) -> D (optional writable `USERDATA` ext4 data partition)**. Do **not** alter `PIT` (no repartitioning needed).

## 4. Integrity & Failure-Handling Contract

Match the contract already validated in `scripts/vm.sh` / `out/all-tests.log`:
1. **No blind probing:** Never scan internal partitions looking for a substitute root. Match **one** explicit identifier (`PARTUUID` or fixed label embedded in initramfs) and reject duplicates or mismatches.
2. **Read-only root first:** Mount rootfs `ro,nosuid,nodev` (no `fsck` auto-repair, no `mkfs`, no fallback formatting).
3. **Verify before `switch_root`:** Check manifest / root digest (or `dm-verity` once kernel support is enabled and verified on `4.14.357`). Keep a single immutable read-only rootfs.
4. **Stay alive in RAM on any failure:** If `13520000.ufs` is absent, the partition is missing, or verification fails:
   - Log a clear marker (`RAM_DIAGNOSTICS missing-root` / `bad-digest` / `mount-failed`) to `/boot.log`, `/dev/kmsg`, and the framebuffer.
   - Keep `usb-diag` (`0525:a4a7`) running on USB.
   - **Never** automatically reboot, panic-loop, wipe, or format storage.

## 5. Prerequisites Before Any Physical Storage Write

Complete these **in order** before requesting authorization for any non-`BOOT` write:

1. **Capture live handset diagnostics via `BOOT`-only `usb-diag`** (*completed across Trials 5–10, 2026-12-28*):
   - `INITRD_START=0x89000000`, `INITRD_END=0x8906f000`–`0x8912b000` — **`sboot` replaced the static DT `0x84000000..0x841fffff` range**.
   - Full `CMDLINE` prefix (2,047 B) had **no `skip_initramfs` or `rdinit=`** (`androidboot.boot_devices=13520000.ufs`, `androidboot.revision=4`, `androidboot.dtbo_idx=2`).
   - `UFS_CTRL=present` (`13520000.ufs`) with **exact live sysfs GPT partition map** (lowercase `PARTNAME=`):
     - `sda10:dtbo:8388608`, `sda12:boot:61865984`, `sda13:recovery:71106560`
     - `sda24:metadata:33554432`, `sda25:super:6644826112`
     - **`sda28:cache:209715200`** (exact byte match to `out/cache-root.ext4`)
     - `sda32:userdata:55998152704`
   - `MemTotal: 3,637,160 kB`, `FB0=1080x2340 virt=1080x4680 bpp=32 line=4320 smem=20217600 rgb=16/8,8/8,0/8` (physically ABGR `r=0, g=8, b=16`).
   - `POWER` (`battery` Charging, `sm5713-*`) and `NET` (`wlan0`/`wlan1`/`p2p0`/`wifi-aware0`, `rmnet0`–`rmnet7`, `umts_dm0`) registered.
   - **Lesson from Trial 11 (`CACHE`):** Flashing `CACHE` (`sda28`) via Download Mode triggered Samsung's post-flash boot into Android Recovery (stock `cache.img` contains `/recovery/command` with `--data_resizing` / `--delete_apn_changes`). Restoring stock `CACHE` + Trial 10 `BOOT` and running one normal `adb reboot` after Recovery finished recovered Trial 10 cleanly in +28.3 s. **Do not use `CACHE` for Linux rootfs on this bootloader — target `SUPER` (`sda25`, `6,644,826,112` B) instead.**
   - **Verified in Trial 16 (`SUPER` `sda25` mounted read-only!):** Samsung-native `RAW` (`0xcac1`) + `DONT_CARE` (`0xcac3`) sparse format (`scripts/sparse-samsung.py`) flashed cleanly (`EXIT_CODE=0`), and shifting `ext4` to offset `1 MiB` (`0x100000`) via a `256`-block `DONT_CARE` prefix bypassed the `0x400..0x7ff` header corruption seen in Trials 13–15. All 24 written `RAW` extents (`80.99 MiB`) verified under `BLKROSET=1`, and `/dev/loop0` (`lo_offset=1048576`, `LO_FLAGS_READ_ONLY`) mounted `/mnt/super` as `ext4 ro,nosuid,nodev,relatime,norecovery` (`SUPER_STATUS=verified-ro(sda25)`).
2. **Validate the rootfs image on host QEMU** using `scripts/vm.sh`-style isolated tests:
   - Exact target byte capacity (e.g., `<= 209,715,200` B for `CACHE` or `<= 6,644,826,112` B for `SUPER`).
   - Exact target `PARTUUID`, read-only ext4, digest verification pass, and `missing` / `corrupt` negative controls staying in RAM.
3. **Confirm Heimdall transport & rollback:**
   - Fresh Download Mode session (never `--resume` for data transfers — stalled at `~117–150 MiB` on this handset).
   - Sparse-image upload path verified for multi-GiB partitions (`SUPER`, `USERDATA`).
   - Verified stock backups on host (`scripts/check_restore_inputs.py` passed 17/17 against pinned `G715FNXXSDFXA1` TARs).
   - Explicit one-time authorization naming the exact partition, image hash, size, and whether data loss is accepted.
