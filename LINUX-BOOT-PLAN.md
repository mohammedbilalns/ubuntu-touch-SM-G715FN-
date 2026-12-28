# Native Linux on the Galaxy XCover Pro SM-G715FN

**Goal — Linux is the only operating system.** The proposed normal boot image contains an ARM64 kernel and a self-contained Linux initramfs. Its `/init` starts automatically without a menu, buttons or Android services. Samsung's existing bootloader and device-specific firmware remain part of the hardware design.

**Status — native ARM64 Linux 4.14.357 booted on the physical SM-G715FN (2026-12-28).** See the [fourth physical BOOT trial](#fourth-physical-boot-trial--linux-booted-on-hardware-2026-12-28) and [device operation limits](AGENTS.md#one-time-boot-trial). The phone is currently running the RAM-only Ubuntu 22.04 diagnostic initramfs (`No partitions mounted`) with verified display, NT36672A touch input, and USB CDC ACM gadget enumeration (`0525:a4a7`). Stock `vbmeta` remained untouched and Knox warranty bit is `1`.

## Internal storage design

The [host build](README.md) has two separate startup paths. Neither needs microSD.

1. **Self-contained boot image.** The [compact variant](README.md#compact-startup-test) packages a static Linux PID 1, minimal Ubuntu commands, the Exynos kernel and the exact stock base DTB table. It uses gzip and fits within the size of the stock ramdisk. The larger prototype includes the full Ubuntu Base archive and community DTB table. Samsung firmware would read the normal image from internal UFS. Linux would unpack Ubuntu into RAM and start its own PID 1. It would display a status screen if the framebuffer matches and remain running. Changes disappear with RAM. No data partition is required.
2. **Persistent storage research, VM only.** Model an independent Linux volume with a GPT entry named `linux-root` on emulated UFS. Verify its size and contents, mount ext4 read-only and hand off to Ubuntu. Failed discovery or verification leaves diagnostics in RAM. The test image's partition number, size and PCI controller belong only to the VM. This profile is never included in the phone image.

There is no provisioned Linux data volume on the handset. The existing userdata is encrypted F2FS. An eventual conversion for persistence would destroy its contents and needs separate authorization, backups, matching restoration files and a verified way to regain control. No such conversion is part of the current build.

## Read-only inventory from 2026-12-28

This baseline predates both trials. See the [post-restore inventory](#post-restore-inventory-and-rollback-review) for current readings.

Read-only checks used one authorized USB ADB device, selected by serial. The serial is omitted. Android reported a completed boot, an unprivileged shell, SELinux enforcing, USB power and 85% charge during that inventory. No transition, partition readout, write, unlock or flash was attempted.

| Evidence | Result and implication |
| --- | --- |
| Model and platform | SM-G715FN, `xcoverpro`, Exynos 9611, AArch64. Hardware revision 4, DTBO index 2. |
| Firmware | Samsung Android 13, SDK 33, first API 29, vendor SDK 33, sales code XSG, patch 2024-02-01. PDA and bootloader both `G715FNXXSDFXA1`. |
| Kernel | `4.14.113-27176471`, Clang 6.0.1. SHA-256 of decompressed `/proc/config.gz` is `3eb5500449fa855e0e4dd9f255393f3ac0f74f4fd2047512951760602859764c`. Exact Samsung source revision unconfirmed. |
| Boot state | `ro.boot.verifiedbootstate=orange`, `ro.boot.vbmeta.device_state=unlocked`, `ro.boot.flash.locked=0`, `ro.boot.veritymode=enforcing`, `ro.boot.warranty_bit=0`. No unlock step is indicated. |
| Storage | Single unsuffixed boot and recovery, no visible second slot. Dynamic partitions enabled. Vendor fstab lists logical system, vendor, product and ODM, plus encrypted F2FS userdata. |
| Internal UFS | Read-only sysfs shows `13520000.ufs/host0/target0:0:0/0:0:0:0/block/sda/sda32` for userdata. The controller agrees with `ro.boot.boot_devices`. The framebuffer is on `148b0000.decon_f`. |
| Kernel features | Built-in initrd, devtmpfs, MMC block, Exynos DW MMC, ext4, framebuffer, NT36672A touch, USB ConfigFS ACM/NCM. EFI, kexec, VT, DRM, AppArmor and user namespaces disabled. Panic timeout 5 seconds, watchdog enabled. |
| Unknowns | The [offline stock comparison](STOCK-CHECK.md) establishes the header, ramdisk, DTB and overlay layout. Effective boot arguments, stock loader relocation and device trust policy remain unverified. |

The pre-trial read using ADB 37.0.1 confirmed the firmware fingerprint, boot completion, USB power, UFS controller, revision, overlay index, verified boot state and warranty property. The standard Android shell returned no usable data for `/proc/cmdline`, the live device tree's chosen properties, the panic timeout or watchdog states. The `ro.boot.force_normal_boot` and `ro.boot.mode` properties were empty. None of these gaps establishes a default value. No elevated privileges were requested.

Partition capacities below come from pairing `/dev/block/by-name` with `/proc/partitions` and multiplying KiB by 1024. These are size checks, never write targets.

| Partition | Bytes | Treatment |
| --- | ---: | --- |
| boot | 61,865,984 | Size limit for the proposed normal image. Archive the original privately. No spare slot. |
| recovery | 71,106,560 | Preserve Samsung recovery. |
| dtbo | 8,388,608 | Compare overlays offline. |
| vbmeta, vbmeta_samsung | 65,536 each | Inspect verification chains offline. |
| super | 6,644,826,112 | No Linux dependency. Leave untouched. |
| userdata | 55,998,152,704 | Encrypted. Exclude from Linux mounts, along with metadata, EFS and other internal partitions. |

**Data risk remains even with an unlocked bootloader.** [Android's boot flow](https://source.android.com/docs/security/features/verifiedboot/boot-flow) explains the orange state. It does not guarantee that Samsung will accept an altered image. [Samsung documents](https://docs.samsungknox.com/admin/fundamentals/whitepaper/samsung-knox-mobile-security/system-security/hw-backed-security/) that an unsigned kernel can permanently trip the Knox Warranty Bit and make device-bound data inaccessible. The reported zero is a property reading. Restoring stock software cannot reverse a tripped fuse.

## Evidence for the design

[PhoneKit's SM-G715FN test record](https://github.com/MrCloudy2/phonekit-os/blob/12b2c943d0d58c20327359bef90879306ddbc8ad/docs/verification/M0.md) reports native Linux PID 1, framebuffer output and touch on this model. Its [device record](https://github.com/MrCloudy2/phonekit-os/blob/12b2c943d0d58c20327359bef90879306ddbc8ad/devices/samsung-xcoverpro/device.yaml) describes a recovery image and different verification metadata. Use the hardware findings only. The recovery image exceeds the normal boot partition's capacity and the documented procedure violates the power rules.

Use the [pinned XCover Pro kernel](KERNEL-RESEARCH.md) to bring up Linux drivers. Treat the [other Exynos 9611 ports](KERNEL-RESEARCH.md#alternatives-and-limits) as references only. The [tablet's default root](https://github.com/Fabio-San/gta4xlwifi-mainline-pmos/blob/340ed6ddda4ae9b85b366b1f0cecd5b20ee45e7e/README.md) names the same block node as this phone's userdata.

No UEFI or kexec dependency is assumed. Download Mode is a transfer interface. It does not establish a way to start Linux.

Heimdall 2.2.2 help describes remaining in Download Mode after a transfer with automatic reboot suppressed. It lists no command to start an arbitrary kernel in RAM or enter UEFI. A [report covering this exact build](https://community.e.foundation/t/how-i-prepared-a-samsung-xcover-pro-for-flashing-e-os-gsi/69332) and the [XCover Pro maintainer's installation notes](https://github.com/MrCloudy2/android_device_samsung_xcoverpro) rely on modes or controls excluded here. Neither verifies button-free control after an early failure.

## Build and validation status

The [QEMU test using the 4.14 source](README.md#test-the-compact-ramdisk-with-the-414-kernel-source) started the recovered compact ramdisk under `4.14.357-xcover-virt`. It also started a copy padded with zeros to 2,097,151 bytes. The third test used a synthetic device tree without QEMU's normal identification. PID 1 logged the absence of UFS and the display and stayed in RAM without a shell. These tests exercise the kernel's archive handling under a virtual platform configuration. Samsung firmware, the Exynos kernel binary and the phone's actual boot arguments remain outside the test.

- The [kernel research](KERNEL-RESEARCH.md) identifies the Exynos UFS binding and a ramdisk delivery risk. Check for `skip_initramfs`, `rdinit=` and vendor-specific arguments in any verified stock boot path.
- The [SM-G715FN community release](https://github.com/MrCloudy2/android_device_samsung_xcoverpro/releases/tag/lineage-24.0-20261102) supplies a normal boot reference. The two ZIP members inspected were `boot.img` (SHA-256 `b1d6e2937e0589a343fa8b05806fb8804856e7fcfe2c92f00b307281ece29fb9`) and `dtbo.img` (SHA-256 `9dcfd9bff53fc6199a2b508a4cca96062146f4b895eaa1dc61a7467f87d32279`). These are community artifacts, distinct from the installed Samsung build.
- The reference normal boot header is v2 with 2048-byte pages, an uncompressed ARM64 Image, gzip ramdisk and DTB table. The full Ubuntu prototype uses XZ with CRC32 to fit Ubuntu. The kernel has built-in XZ decoding. Whether the loader passes this larger archive intact is unknown. The header addresses for the kernel and ramdisk overlap if interpreted as literal load ranges, even for the community image. Verify relocation before hardware use.
- The rebuilt base table and each of the four overlay payloads match the reference. The local table builder adds four alignment bytes before the second overlay. Revision 4 and index 2 correspond to overlay 03 in this layout. The stock comparison confirms those same four revision ranges and payloads. The stock base table differs.
- The full prototype omits AVB metadata. The compact image includes an unsigned footer. Both leave stock vbmeta untouched. See the [stock comparison](STOCK-CHECK.md) for verified fields, AVB checks and outstanding questions. [Samsung's source portal](https://opensource.samsung.com/uploadSearch?searchValue=SM-G715FN) did not provide a verified match during research.

The [host packaging tests](STOCK-CHECK.md#packaging-and-host-restoration-tests) confirmed space for standard AVB metadata and exact recovery of the stock boot file after three simulated writes. The two BOOT-only restores on hardware led to recovery. Android startup was confirmed only after the subsequent full firmware restore.

## Hardware safety and remaining work

**All prior trial and restore authorizations are spent.** The owner has entered Download Mode over ADB and recovered from a frozen boot with both volume buttons and USB. The power button is broken. Download Mode re-entry is therefore a reported capability. It does not establish a way to start Linux from that mode or validate a restoration. The [on-device stream checks](STOCK-CHECK.md#csc-integrity-and-handset-checks) passed under Android. The local CSC differences were confined to offsets 0–255. Both complete in-memory reference checks passed. Keep both CSC images unchanged. Neither is a Linux boot component. [All four stock logical partitions](STOCK-CHECK.md#logical-partitions-and-signed-chain) passed verification. Both Linux prototypes differ from the signed boot record as expected. Replacing a CSC archive cannot change that result.

The owner verified the off-phone backup and confirmed no additional protected data is needed. The backup contents were not accessed from this workspace. The four original firmware ZIPs passed a fresh read and matched the recorded TAR hashes. Restoring the phone after an early boot failure is a separate unresolved issue.

Use the compact image for further host testing. Its compressed ramdisk fits the [static device tree range](STOCK-CHECK.md#ramdisk-delivery). The next evidence needed is the effective boot arguments and ramdisk bounds passed by this firmware, plus the actual boot result.

- Document an exact-model, exact-build Linux startup and recovery path compatible with [AGENTS.md](AGENTS.md), including failures before a screen, ADB or userspace exists. The [recovery check](STOCK-CHECK.md#stock-recovery-and-adb-sideload) failed to establish control or a compatible update. The one-time Linux and rollback transfer authorizations are spent. No verified UEFI transition exists. Entering Download Mode without a verified way to retain or regain control would strand the experiment.
- Account for kernel panic, watchdog, installer defaults, timeouts and cleanup paths. Preserve a recovery path independent of the broken power button. RAM diagnostics cannot recover a failure before PID 1 starts.
- The [offline mode check](scripts/mode_gate.py) and [mock tests](scripts/test-mode-gate.py) reject invalid requests, wrong or multiple devices, offline or unauthorized ADB, unverified UEFI and implicit restarts. They also cover an already-correct mode and detection timeouts with no retries. There is no live transition transport. The separate [read-only inventory](scripts/boot_inventory.py) shares the USB target checks.
- Require verified off-device backups including protected data, matching restoration files, an independently demonstrated restoration plan compatible with the power rules, and explicit authorization for any storage or boot-chain change. A backup cannot reverse Knox damage.

The new USB diagnostic has passed virtual testing only. A future physical trial would require separate authorization and a review of the remaining startup risks. The host build disables two debug reset settings and uses a zero panic timeout. The [software watchdog](KERNEL-RESEARCH.md#early-linux-diagnostics-and-safety) can still request a restart if armed. Other watchdog and power management paths need review. Keep all partitions outside BOOT unchanged. USB diagnostics, charging and thermal protection, display, touch, modem, connectivity and persistent storage under native Linux all remain untested.

### Physical boot preflight

The owner confirmed access to the Download Mode prompt without using the broken power button. That route depends on the volume buttons. The owner also reported success recovering from a freeze without buttons. The exact command, initial mode and USB result for that separate recovery are still unknown. Neither report identifies a way to start the compact image from Download Mode under the current power rules.

The installed Heimdall 2.2.2 help lists no action for starting a temporary kernel or selecting UEFI. Retaining Download Mode after an operation would leave Linux unstarted. The compact init in the trial opened a console only on QEMU. On hardware it stayed in RAM without a USB service by design. A successful handoff to Linux would therefore also require a separate way to regain control.

The first ADB check reported an unauthorized phone. A host reconnect and local ADB server restart restored authorization without deleting keys. Android 13 reported G715FNXXSDFXA1, orange verified boot, unlocked state, enforcing verity and warranty bit 0. Android's vbmeta digest matched the local chain. Both USB stream checks passed. The owner verified the backup and accepted the permanent Knox and non-boot risk.

The [Heimdall 2.2.2 flash action](https://git.sr.ht/~grimler/Heimdall/blob/v2.2.2/heimdall/source/FlashAction.cpp) can pass the default restart request to [EndSession](https://git.sr.ht/~grimler/Heimdall/blob/v2.2.2/heimdall/source/BridgeManager.cpp) even after transfer failure. Suppress automatic reboot on every transfer. A separate [session close](https://git.sr.ht/~grimler/Heimdall/blob/v2.2.2/heimdall/source/ClosePcScreenAction.cpp) requests a normal restart without writing a partition. No automatic retries or cleanup reboots.

At 87% charge and on USB power, one serial-specific ADB request entered Download Mode. Heimdall detected the single Samsung device on the same USB port.

### Physical BOOT trial

The owner saw a caution label and no error text. The Download Mode screen did not show the lock fields. The earlier Android properties were the available lock evidence. Heimdall read the device PIT, uploaded only BOOT and reported success. Automatic reboot was disabled. A separate session close reported a successful restart request. The candidate SHA-256 was `aae92d9af619be9133640696c72adf99bdcd96f684f4e37ea9d4b0774ef6957b`. The pinned stock BOOT SHA-256 was `bd2a09d60ddd04bdef77b893f23cf2e523fb72db1a1fa4a27f2b90171c5a68d2`.

The transfer and restart responses establish neither kernel execution nor successful startup of PID 1. On this build the expected positive indication is the framebuffer message “Linux userspace started”. The trial authorization is consumed. No further Linux writes are authorized by this trial.

The owner reported a continuous Samsung unofficial-software warning for over a minute. No Ubuntu message appeared. The laptop saw no USB interface at the original port after the restart. The trial image did not start USB services on hardware, so this observation cannot distinguish bootloader rejection, a kernel hang or a running initramfs without a working display. Treat the visible startup test as failed. Do not repeat this image. The owner was asked to return to Download Mode for the authorized stock BOOT restore.

**Stock BOOT transferred on 2026-12-28.** The owner returned to Download Mode. After a cable change, the original port had a single stable Samsung target and Heimdall detected it. The original BOOT passed the pinned SHA-256 and AVB checks. Heimdall reported a successful BOOT-only upload with automatic reboot suppressed. A separate restart reached stock Android Recovery on the SM-G715FN. No partition readback was performed. Neither transfer may be repeated under the trial authorization.

The owner saw “Can’t load Android system” with Try again, Factory data reset and View recovery logs. Recovery did not provide a usable shell or a readable battery summary. The message alone does not establish data loss. No reset or wipe was selected. The owner authorized one separate ADB request for a normal stock start.

**Stock start attempted once.** With the owner's approval to use the earlier 87% reading and confirmation of no power warning, the host rechecked both image hashes, the stock AVB footer, stable USB connection, one matching recovery device and the USB and ADB serial match. The serial-specific normal ADB reboot returned success. USB disconnected and the same model reappeared on the same port in ADB recovery mode. The owner confirmed the same “Can’t load Android system” prompt. Android boot completion, post-trial vbmeta and warranty status, user data access and the reason for recovery remain unknown. No further restart, flash or wipe is authorized. Keep the phone powered. The original trial files are retained separately in the ignored `private/stock/trial-original/` directory.

### Stock recovery follow-up

The owner subsequently reported the full recovery menu with “Reboot system now” and no warning. The reason for that change is unknown. After rechecking both image hashes, the stock AVB footer, the active USB connection, serial and original port, the host issued one normal stock ADB start from this different menu. There was no fresh charge reading. ADB returned success, USB disconnected and the phone reappeared in recovery after 53 seconds. The owner confirmed the same red “Can’t load Android system” prompt. Do not repeat the request. No wipe or additional flash was sent.

Recovery denied ordinary reads of the current Samsung recovery log, recovery cause and previous kernel log. The cached recovery logs, rescue summary and pstore console were unavailable. These results cannot distinguish an Android service failure from a mount, encryption or other startup problem. They do not establish that a factory reset would help.

The matching firmware's recovery UI maps Enter (28) and Power (116) to the same menu action. Volume Down (114) and Volume Up (115) navigate. The two extra handset buttons have codes 252 and 672 in the merged revision 4 device tree. Neither maps directly to Enter. The stock boot and recovery kernels are identical and include USB HID, generic HID and dual-role USB. This does not prove that an external keyboard works in recovery or that a hub can maintain power. The installed ADB help has no factory reset action. The recovery shell is unavailable. Do not send blind menu input.

### Changes after the first trial

The framebuffer regression test models a successful pan that presents no frame while the Exynos display is still in INIT. The revised renderer unblanks, forces the existing window mode, checks the geometry again and then draws. The test covers rejected modes and failed ioctls. This is a possible explanation for the unchanged screen. There is no evidence that the trial reached this code.

The rebuilt compact image SHA-256 is `833d0f33fd4874e6a323a24f00d651dc791b3a7a443b78ff5d41990004a0e588`. Two builds matched. In the 4.14 headless QEMU test, the virtual host recognized `XCover Pro Linux PID 1` as a CDC ACM device before the missing-display report. With no usable USB gadget in the Debian guest, diagnostics stayed in RAM. This indicator requires a running initramfs and cannot diagnose a failure before PID 1 by itself. The physical trial of this revision is recorded below.

### Second physical BOOT trial

On 2026-12-28 the owner requested one more Linux attempt and authorized a single stock BOOT restore and start on failure. The owner returned the SM-G715FN to Download Mode, reported OEM Lock off and Secure Download enabled with no battery warning, and accepted the earlier 87% reading. Current phone charge was unavailable. Heimdall 2.2.2 detected one matching device on the original USB port. The host was on AC. Both image hashes, the original AVB footer and the revised image layout passed verification.

The second image was the 37,535,744-byte compact package with SHA-256 `833d0f33fd4874e6a323a24f00d651dc791b3a7a443b78ff5d41990004a0e588`. The retained copy is in the ignored `private/stock/trial-usb-diagnostics/` directory. Heimdall read the PIT and reported a successful upload of BOOT alone with size checks enabled and automatic reboot suppressed. A separate resumed session close reported a normal restart. The first new USB interface on that port appeared after 30 seconds. ADB reported SM-G715FN in recovery and the owner confirmed Android Recovery. No Linux USB indicator was observed. This fails the startup test. It does not tell us whether the bootloader selected recovery directly or the Linux kernel executed. Do not repeat this write or start.

**Second stock BOOT rollback completed.** The owner returned to “Downloading…” with no warnings. Heimdall detected one fresh Download Mode session on the original USB port. The full 61,865,984-byte original BOOT matched SHA-256 `bd2a09d60ddd04bdef77b893f23cf2e523fb72db1a1fa4a27f2b90171c5a68d2` and passed AVB verification. Heimdall reported BOOT upload success with automatic restart disabled. A separate resumed session close confirmed the restart request. After 30 seconds the same port again enumerated as recovery and ADB identified one SM-G715FN in recovery. Android startup remains unconfirmed. There was no partition readback, wipe, verified boot change or additional restart.

Both handoffs reached recovery in about the same time. A pending recovery request or bootloader selection could explain that observation, but the timing does not establish a cause or prove that either BOOT image ran. Determine why recovery was selected before another trial. Both trial and rollback authorizations are spent. Keep the phone powered.

### Monitored stock startup after the second rollback

The owner reported the full “Reboot system now” menu with no warnings, a stationary highlight and both volume keys released. The owner described reaching Download Mode with both volume keys and USB. The matching recovery binary calls `FinishRecovery` with the clear-bootloader-message flag set on its manual menu path. This is a requested operation. We cannot tell whether it succeeded on the phone.

The owner approved one normal ADB start from this menu and accepted the earlier battery reading. The host verified the stock image and signed metadata, prior transfer record, USB identity, port stability and laptop AC power. During the start, the Linux host observed the recovery USB device disconnect at 0 seconds and return at 53 seconds. No intermediate USB device appeared. ADB identified the same model in recovery. The owner saw the Samsung logo twice and the red “Can’t load Android system” prompt. The earlier start from the full menu also took 53 seconds. This is consistent with a stock startup failure followed by another recovery boot. It cannot identify the cause.

ADB could not read the boot reason. The shell subprocess exited 134 with a fatal SELinux-related diagnostic. Recovery denied the kernel command line and the cached log, crash, last command and rescue summary were absent at the checked paths. The test did not send a wipe, another flash or a second restart. Do not repeat the monitored start. The next useful evidence is the recovery log's reason and first failure line. Omit device identifiers and personal data.

### Full stock firmware restore (2026-12-28)

After the recovery loop, the owner placed the phone in Download Mode and explicitly authorized flashing all 17 staged `G715FNXXSDFXA1` stock partitions (including BL and a `USERDATA` wipe), skipping `PRISM` and `OPTICS` due to the offset 0–255 AVB/verity mismatch as supplied, keeping `--no-reboot` and size checks enabled, and restarting via `heimdall close-pc-screen --resume` only after confirmed upload success. All 17 staged images matched the source `.tar.md5` archives bit-for-bit, including streaming sparse verification of `SUPER` and `USERDATA`. Host AC was online (`51–66%` charging) during transfers. The live device PIT (8,192 bytes) matched `XCOVERPRO_EUR_OPEN.pit` (parsed output identical; first 5,836 bytes identical, remaining 2,356 bytes zero). No `--repartition` or PIT write was performed.

Two `--resume` transfer attempts failed cleanly with `libusb error -7` (`LIBUSB_ERROR_TIMEOUT`) at ~117–150 MiB (51 s each), and `EndSession` timed out the same way. Running **fresh (non-`--resume`)** Download Mode sessions with Samsung's original sparse images transferred all 17 partitions cleanly:

| Attempt | Session | Payload | Result |
| --- | --- | --- | --- |
| Raw `SUPER` | `--resume` after `download-pit` | Raw `6.19 GiB` | Failed at `2%` (`~126–150 MiB`), 51 s; phone showed emergency recovery screen (`voltage level 4088`). No other partition started. |
| Sparse `SUPER` | Fresh (no `--resume`) | Original sparse `5.89 GiB` | **100% `upload successful`** in 2m 40s (~38.5 MB/s). |
| Remaining 16 | `--resume` after sparse `SUPER` | Original sparse `USERDATA` `1.64 GiB` + 15 others | Failed on `USERDATA` at `7%` (`~117–134 MiB`), 51 s. None of the other 15 started. |
| Remaining 16 | Fresh (no `--resume`) | Original sparse `USERDATA`, `METADATA`, `CACHE`, `OMR` + 12 others (`BL` last) | **16/16 `upload successful`** in 1m 3s (`VBMETA_SAMSUNG` had 3 transient `libusb error -7` retries before completing `100%`). |

Earlier in the session, opening stale USB nodes after disconnects also hit `errno=19` (`ENODEV`) before any session opened. Re-entering a fresh `Downloading…` screen via **Vol Up + Vol Down + USB** (without powering off) restored clean access. Logs are retained in the ignored `private/stock/` directory (`heimdall-flash.log`, `heimdall-super-sparse.log`, `heimdall-rest-16.log`, `heimdall-rest-16-fresh.log`).

After confirming `1` + `16` = `17/17` `upload successful` entries, `heimdall close-pc-screen --resume` reported `Ending session...`, `Rebooting device...`, `Attempt complete`. USB disconnected and no `04e8` interface re-enumerated within 60 s (unlike the earlier ~30 s recovery loops). The owner then confirmed **stock Android booted**. The [subsequent ADB inventory](#post-restore-inventory-and-rollback-review) confirmed startup and the warranty property. On-device `PRISM`/`OPTICS` integrity and partition readback remain unverified. All restore authorizations are spent.

### Boot failure analysis and host fixes

Offline inspection of `private/stock/flash-staging/sboot.bin`, `private/stock/trial-original/`, `private/stock/trial-usb-diagnostics/` and the working LineageOS 24.0 reference (`out/reference/boot.img`) identified packaging problems and possible failure paths. No handset log identifies the cause.

1. **Missing `AVB0`/`AVBf` footer and stale stock pointer (both trials).** `package-compact.sh` wrote a `37,535,744`-byte image—24,330,240 bytes shorter than the `61,865,984`-byte `BOOT` partition—without `AVB0`, `AVBf` or `SEANDROIDENFORCE`. If the transfer preserved the partition tail, overwriting only the first `37,535,744` bytes would have left the stock `AVBf` footer at `61,865,920` pointing to `vbmeta_offset = 31,649,792` (`0x1e2f000`), which holds 16 zero bytes inside the `36,175,904`-byte Linux kernel `Image`. `sboot.bin` includes `lib/libavb/avb_footer.c`, `avb_slot_verify.c`, `[AVB 2.0 ERR]` and `[TIMA trusted boot]: SEAndroid MAGIC failure (boot.img)`. Stock `vbmeta.img` also remained at `Flags: 0` pinning stock `boot`'s hash.
2. **Trial 1 silent display path and missing USB diagnostic.** Trial 1 had no USB gadget indicator, and its `boot_status()` omitted `FBIOBLANK(FB_BLANK_UNBLANK)` and `FBIOPUT_VSCREENINFO`. `decon_pan_display()` in `drivers/video/fbdev/exynos/dpu20/decon_dsi.c` silently returns `0` without drawing when `decon->state` is `INIT` or `OFF`, so Trial 1 could not distinguish bootloader rejection from PID 1 running behind the frozen Samsung warning.
3. **Possible pending recovery state in trial 2.** After Stock Rollback #1 hit `"Can't load Android system"`, both Trial 2 and Stock Rollback #2 entered Recovery in 30 s with no USB indicator, while the manual start from the full recovery menu (which clears the bootloader message via `FinishRecovery`) took 53 s and showed the Samsung logo twice. That split suggests Trial 2's USB/unblank changes never executed. Why Rollback #1's stock `BOOT` looped into Recovery until full stock restore wiped `USERDATA`/`METADATA`/`CACHE`/`OMR` remains unknown (no recovery log was readable).
4. **Ruled out on host.** `out/obj/.config` matches `out/reference/unpack/kernel` except for the three intentional panic/watchdog options (`CONFIG_PANIC_TIMEOUT=0`, `CONFIG_DEBUG_SNAPSHOT_PANIC_REBOOT=n`, `CONFIG_DEBUG_SNAPSHOT_WATCHDOG_RESET=n`). Both trial images carry the exact stock `boot/dtb`, and `boot-merged.dtb`'s `/model` matches `dt_matches()` in `linux/compact-init.c`. Kernel `Image` headers match the reference (`text_off=0x80000`, `img_sz=46,665,728`, `flags=0xa`), fitting before `linux,initrd-start = 0x84000000`.
5. **Remaining unverified variables.** The local kernel was compiled with Clang 23.1.7 (reference: Clang 22.0.2; stock: Clang 6.0.1). Stock `vbmeta` acceptance of an `Algorithm: NONE` AVB footer in `orange` state is unverified (LineageOS pairs its `AVB0` `NONE` boot image with a modified `vbmeta`). Exynos `CONFIG_USB_DWC3_DUAL_ROLE=y` gadget bind behavior without MUIC/CCIC events is also untested on hardware.

**First host rebuild after trial 2 (superseded below)**

- `scripts/package-compact.sh` now sets `--os_version 13.0.0 --os_patch_level 2024-02 --cmdline loop.max_part=7`, appends the 16-byte `SEANDROIDENFORCE` trailer, and runs `avbtool add_hash_footer --partition_size 61865984 --partition_name boot --hash_algorithm sha256 --algorithm NONE` with a deterministic SHA-256-derived salt, producing a reproducible `61,865,984`-byte image (`37,535,760` payload bytes, SHA-256 `1357ee9d3c8fada8cc208b706544f0d43ef5918a89d576c97de7623782f87b55`).
- `linux/compact-init.c` now logs exact USB gadget setup step/`errno`, sets `configs/c.1/MaxPower` to `500`, enumerates `/sys/class/udc` if `13200000.dwc3` is absent after 10 s, and logs `boot_status()` return code and `errno` on `COMPACT_NO_DISPLAY`.
- `linux/boot-status.c` preserves `errno` across `close(fd)` and returns distinct failure codes (`2`–`7`) for mode checks, `FBIOBLANK`, `FBIOPUT_VSCREENINFO`, post-set mode check, `mmap` and `FBIOPAN_DISPLAY` (`1` for self-test or `open` failure).
- `scripts/check_compact.py`, `scripts/boot_compat.py`, `scripts/test-compact.py`, `scripts/test-boot-compat.py`, `scripts/test-package.py` and `scripts/test-restore.py` were updated to validate the full-partition AVB layout (including a `boot.img` temp symlink helper for `avbtool verify_image`) and verify exact stock restoration after partial and full overwrites. The original trial images remain archived in `private/stock/trial-original/` and `private/stock/trial-usb-diagnostics/`.

### Touch and stock boot checks

The current compact image has SHA-256 `b7f9a212c9a81456dd1aabffae876be2fc4f264a4fb7816736efbcb2d3cd4a69`. Two builds matched. It has never been transferred to the phone.

- The revision 4 stock and local device trees agree on an NT36672A panel with ten slots and 1080 × 2340 coordinates. The original probe called an updater capable of erasing the controller's flash. The [kernel patch](patches/touch-preserve-firmware.patch) keeps the installed firmware. The kernel build checks the compiled probe for the old updater reference. This change addresses the touchscreen driver only.
- The [compact touch reader](linux/touch.c) consumes [Linux type B events](https://docs.kernel.org/input/multi-touch-protocol.html) read-only. Host tests replay input through a mock framebuffer, including missing, dropped and multiple contacts. QEMU checks the in-memory renderer and the missing-hardware path. It cannot test the real display, touch controller or bootloader.
- The pinned top-level metadata in `G715FNXXSDFXA1` matches the original BOOT and disagrees with both Linux prototypes. The compact image's own footer passes local integrity checks. These are separate results. No change was made to verified boot.
- The [dry-run gate](scripts/mode_gate.py) requires separate evidence of loader acceptance and a proven rollback path before recommending a Linux trial. Neither is established. The simulated restoration checks the complete backup and its signed stock descriptor. The phone's recovery selection and Android startup are separate observations. A recovery prompt, transfer success or a file checksum cannot demonstrate a working BOOT-only rollback.

Keep the device in its current mode. Evidence still needed includes an exact-build loader decision or early boot log, the reason Android entered recovery after the original BOOT was restored, and a demonstrated restoration route compatible with the broken power button and data protection rules. The [post-restore inventory](#post-restore-inventory-and-rollback-review) reports the current startup and the available recovery records.


### Post-restore inventory and rollback review

**2026-12-28 — stay in stock Android.** One authorized USB SM-G715FN on the recorded rollback port passed the identity checks before and after the reads. No restart, partition readback, transfer, wipe, privilege escalation or change to verified boot occurred during this review.

| Observation | Result |
| --- | --- |
| Android | Boot completed, Android 13, `G715FNXXSDFXA1`, patch 2024-02-01, kernel release prefix `4.14.113-27176471`. Exynos 9611, revision 4, overlay index 2. |
| Power | USB powered. Battery rose from 83% to 84%. |
| Security | `unlocked`, flash lock 0, `orange`, verity enforcing. Android reported file-based encryption. The reported vbmeta digest matched the local stock chain. This checks metadata only. |
| Knox | `ro.boot.warranty_bit=1` on repeated reads, up from 0 before the trials. [Samsung documents a permanent e-fuse and possible loss of access to device-bound keys](https://docs.samsungknox.com/admin/fundamentals/whitepaper/samsung-knox-mobile-security/system-security/hw-backed-security/). The reading cannot identify the triggering event or prove that Linux ran. |
| Boot reasons | Both `ro.boot.bootreason` and `sys.boot.reason` reported `reboot,factory_reset`. The last-reason property reported `reboot,userrequested,recovery`. These describe the restore sequence. |

The Android diagnostic service had one recovery log and one recovery kernel record. The available excerpts showed successful F2FS mounts of `/data`, a successful `/metadata` format and requests to clear the bootloader message and remove the cached recovery command. The retained pstore console ended with a requested recovery restart. Watchdog setup messages preceded that restart. They do not demonstrate watchdog expiry. No raw records were saved.

The accessible records cover the full restore. They contain no identified first failure from either BOOT-only rollback. The direct recovery cause, earlier cached log, effective command line and initrd range remained unavailable. A recovery prompt alone cannot distinguish a pending recovery request, failed decryption or a system startup failure. The Knox change makes loss of key access a concern, but the logs do not establish that it caused recovery.

The [host restore check](scripts/check_restore_inputs.py) matched all 17 staged inputs to the four pinned firmware TARs. The BOOT used for the full restore matches the BOOT-only backup byte for byte. This rules out two different local stock BOOT files as the explanation. It cannot confirm what was written or what ran during either trial. The successful restore replaced several partitions and wiped userdata. It does not establish that a wipe was necessary, or that a BOOT-only restore will preserve access to data.

**Decision.** Keep further work on the host. Neither [reference image](STOCK-CHECK.md#reference-boot-metadata) establishes loader acceptance under the restored stock metadata. No data-preserving rollback compatible with the broken power button has been demonstrated. Reconsider a new trial only with exact-build evidence for both points, current verified backups and new authorization. Do not reuse the prior full restore as an automatic fallback.

### Stock startup timing and recovery records

The follow-up read on 2026-12-28 found the same authorized SM-G715FN on the recorded USB port, still running Android 13 on `G715FNXXSDFXA1`. Battery charge was 88% with USB power. No mode change or write was attempted.

Samsung's `/proc/boot_stat` was readable even though the early and previous kernel logs and debug history were unavailable. The [driver in the pinned tree](https://github.com/MrCloudy2/android_kernel_samsung_universal9611/blob/839b4030bec84c4116850de36d4b5f7c20c85fda/drivers/samsung/debug/sec_bootstat.c#L221-L282) adds the timer offset to the kernel clock. The [inventory](scripts/boot_inventory.py) accepts named events only when both columns agree with that offset.

| First Android startup after the full restore | Samsung time | Kernel clock |
| --- | ---: | ---: |
| Kernel timer starts | 15.830 s | 0 s |
| Init marker | 18.491 s | 2.661 s |
| Preload begins | 32.631 s | 16.801 s |
| Android system server starts | 35.226 s | 19.396 s |
| Package manager finishes | 68.454 s | 52.624 s |
| Android reports boot complete | 156.012 s | 140.182 s |

The first boot after a reset includes setup work. These clocks also have different origins from the host's USB disconnect timer. Neither the 30-second nor the 53-second recovery return identifies a kernel or an Android startup stage. Do not infer a hang or initiate a restart from elapsed time.

The [firmware review](STOCK-CHECK.md#stock-startup-and-recovery-reasons) identified markers for several different failure paths. The redacted diagnostic check found one entry in each recovery tag. Both contained a successful data mount, metadata format and a request to clear the bootloader message. The kernel record was truncated. Neither retained the earlier failure reason. The boot reason history provided no matching failure marker either.

The missing evidence is a record from the failed start itself, such as an existing photo or saved recovery log with a reason line. Another startup could overwrite evidence and is not a diagnostic prerequisite. The original BOOT backup matches both restore sets, but that alone cannot establish a data-preserving recovery. No supported normal Linux startup under the installed stock verification policy has been demonstrated.

### Third physical BOOT trial and stock rollback (2026-12-28)

After the full stock restore, the owner explicitly requested a new hardware trial with the rebuilt compact image (`b7f9a212c9a81456dd1aabffae876be2fc4f264a4fb7816736efbcb2d3cd4a69`, `61,865,984` bytes, `SEANDROIDENFORCE`, unsigned `AVB0`/`AVBf` `Algorithm: NONE`, NT36672A firmware-preserving touch patch, USB CDC ACM indicator). Pre-flight checks matched one authorized SM-G715FN (`G715FNXXSDFXA1`, `sys.boot_completed=1`, `ro.boot.flash.locked=0`, `ro.boot.verifiedbootstate=orange`, `ro.boot.warranty_bit=1`, `ro.boot.vbmeta.device_state=unlocked`, battery 100% USB-powered, host AC online, port `3-5`). Both `private/stock/compact.host-only.img` and `private/stock/images/boot.img` (`bd2a09d60ddd04bdef77b893f23cf2e523fb72db1a1fa4a27f2b90171c5a68d2`) matched their hashes. No partition other than `BOOT` was targeted; `vbmeta` and PIT were untouched.

- **Download Mode entry:** `adb reboot download` enumerated cleanly as `04e8:685d` on port `3-5` after 13 s (`heimdall detect` succeeded).
- **Compact `BOOT` upload (fresh session, `--no-reboot`, size checks enabled):** `heimdall flash --BOOT private/stock/trial-compact-avb/compact.host-only.img --no-reboot` reached 100% and printed `BOOT upload successful` (confirming `EndPhoneFileTransferPacket` ACK). Immediately afterward, `EndSession(false)` printed `ERROR: Failed to receive session end confirmation!` (`EXIT_CODE=1`). Running `heimdall close-pc-screen --resume` failed with `errno=19` (`ENODEV`) because the phone had already disconnected from USB. No USB device (`04e8:*`, Linux gadget, `/dev/ttyACM*`, or ADB) appeared over the following 60+ s.
- **On-screen result:** The owner reported a bare Download Mode rejection screen showing only the red text `only offical released binaries are allowed to be flashed` (no top-left status lines). Offline string inspection of `private/stock/flash-staging/sboot.bin` found both a flash-time message (`Only official released binaries are allowed to be flashed(%s)` at `0x14bfa0`) and a boot-time message without a partition suffix (`Only official released binaries are allowed to be flashed` at `0x161a48`), alongside `[KG]`/`[RLC]` `Prenormal` state strings (`0x140818`, `0x140a48`). Because `KG STATE` was not visible on the bare screen or exposed via `ro.boot.kg.state`, the exact trigger (`KG`/`RLC` `Prenormal` vs `sboot` rejection of the unsigned `BOOT` image) remains unconfirmed.
- **Stock `BOOT` rollback:** The owner re-entered a fresh Download Mode screen via **Vol Up + Vol Down + USB** (without powering off). `heimdall detect` passed on port `3-5`. A fresh-session `heimdall flash --BOOT private/stock/images/boot.img --no-reboot` completed cleanly with `BOOT upload successful` and `EXIT_CODE=0` (clean `Ending session...`). `heimdall close-pc-screen --resume` reported `Rebooting device...` / `Attempt complete` (`CLOSE_EXIT_CODE=0`).
- **Post-rollback verification:** ADB enumerated as `device` (`04e8:6860`) on port `3-5` after 42.3 s (no recovery loop, no wipe). Subsequent read-only ADB confirmed `SM-G715FN`, `G715FNXXSDFXA1`, `sys.boot_completed=1`, `ro.boot.flash.locked=0`, `ro.boot.verifiedbootstate=orange`, `ro.boot.vbmeta.device_state=unlocked`, `sys.oem_unlock_allowed=1`, `ro.boot.em.status=0x0`, `ro.boot.warranty_bit=1`, USB power at 94%. Follow-up read-only ADB after the owner reported **no *OEM unlocking* toggle in Developer options** confirmed `Active default network: none`, `init.svc.vaultkeeper=running`, `init.svc.vaultkeeper_hal=running`, and `ro.boot.fmm_lock=0`. Logs are saved in ignored `private/stock/trial-compact-avb/`.

All authorizations for this third trial and its rollback are spent. Do not retry flashing an unsigned `BOOT` image until the exact `KG STATE` / `OEM LOCK` / `CURRENT BINARY` lines on a fresh Download Mode screen and the `sboot.bin` rejection path are understood.

### Fourth physical BOOT trial — Linux booted on hardware (2026-12-28)

After connecting the restored stock Android 13 installation to Wi-Fi (`Active default network: 100`), Developer options displayed *OEM unlocking* as *"Bootloader already unlocked"*. The phone entered `ODIN MODE (By Param)` on port `3-5` (`04e8:685d`), where `heimdall detect` passed. Note that `ODIN MODE (By Param)` only prints that header and a red `Cause:` line (clipped behind the camera cutout); `CURRENT BINARY`, `OEM LOCK`, and `KG STATE` are shown only in the hardware `Vol Up + Vol Down + USB` Download Mode screen.

The owner explicitly authorized one new `BOOT`-only trial of the rebuilt compact image (`b7f9a212c9a81456dd1aabffae876be2fc4f264a4fb7816736efbcb2d3cd4a69`, `61,865,984` bytes, `SEANDROIDENFORCE`, unsigned `AVB0`/`AVBf` `Algorithm: NONE`, NT36672A firmware-preserving touch patch, USB CDC ACM gadget indicator) with stock `vbmeta` and PIT untouched, and stock `BOOT` (`bd2a09d6…`) rollback on failure.

- **Transfer (fresh session, `--no-reboot`, size checks enabled):** `heimdall flash --BOOT private/stock/trial-compact-avb-4/compact.host-only.img --no-reboot` reached 100%, printed `BOOT upload successful`, completed `Ending session...` cleanly, and exited `0` (contrast with Trial 3's `Failed to receive session end confirmation!` before internet check-in).
- **Handoff:** `heimdall close-pc-screen --resume` returned `Rebooting device...` / `Attempt complete` (`CLOSE_EXIT_CODE=0`).
- **Confirmed hardware boot (+27.5 s):** Port `3-5` enumerated directly as the Linux ConfigFS CDC ACM gadget (`0525:a4a7`, `speed: 480`, `bcdDevice: 0414`, `manufacturer: Linux`, `product: XCover Pro Linux PID 1`, `/dev/ttyACM0`).
- **Confirmed display and touch:** The owner uploaded a photo showing the rendered 1080 × 2340 framebuffer screen (`GALAXY XCOVER PRO`, `Ubuntu 22.04`, `Linux userspace started`, `KERNEL 4.14.357-Everline-AOSP`, `ROOT FILESYSTEM RAM / volatile`, `STORAGE No partitions mounted`, `Touch test`) and confirmed **`touch test works`**.
- **Scope & limits:** Stock `vbmeta`, `recovery`, `DTBO`, `PIT`, and `USERDATA` were untouched. No internal storage partitions are mounted. Logs are saved in ignored `private/stock/trial-compact-avb-4/`. All authorizations for this trial are spent.

**What this proves on hardware:**
1. The unlocked `G715FNXXSDFXA1` bootloader accepts and boots a full-partition `61,865,984`-byte `BOOT` image carrying `SEANDROIDENFORCE` and an unsigned (`Algorithm: NONE`) `AVB0`/`AVBf` footer while stock `vbmeta` remains unmodified.
2. After a full stock restore, Samsung's VaultKeeper/KnoxGuard check-in over the internet is required before *OEM unlocking* reappears and Download Mode accepts custom `BOOT` images.
3. The custom-built `4.14.357-Everline-AOSP` kernel (Clang 23.1.7), Exynos `13200000.dwc3` USB ConfigFS gadget, Exynos `decon_dsi` framebuffer unblank/mode-set/pan path, and NT36672A touchscreen with `patches/touch-preserve-firmware.patch` all work on the physical SM-G715FN.

### Fifth physical BOOT trial — live USB diagnostics (2026-12-28)

The owner re-entered hardware Download Mode via **Vol Up + Vol Down + USB** (confirming `CURRENT BINARY: Custom (0x3)`, `KG STATE : Checking (00)`, `FRP LOCK: OFF`, `OEM LOCK: OFF(U)`, `Secure Download : Enabled`, `WARRANTY VOID: 1 (0x0303)`, `RP SWREV: B:13 K:13 S:13`) and authorized one `BOOT`-only trial of `private/stock/compact-diag.host-only.img` (`e18aa3e91191037b06a467c57967bc384f157e08db0ec5bdbff6aea268a46457`, `61,865,984` bytes).

- **Transfer & boot:** Fresh-session `heimdall flash --BOOT ... --no-reboot` succeeded (`EXIT_CODE=0`), `close-pc-screen --resume` returned `Attempt complete` (`CLOSE_EXIT_CODE=0`), and port `3-5` enumerated as `0525:a4a7` (`XCover Pro Linux PID 1`, `/dev/ttyACM0`) at +29.1 s. Logs are saved in ignored `private/stock/trial-compact-diag-5/`.
- **Live read-only `diag` report (`scripts/read-usb-diag.py --device /dev/ttyACM0`):**
  - `INITRD_START=0x89000000`, `INITRD_END=0x8912b000` (`1,224,704` B = `1,223,462`-byte `compact-diag.cpio.gz` rounded to 4 KiB page boundary). **`sboot` replaced the static DT `0x84000000..0x841fffff` range with the relocated ramdisk range.**
  - `CMDLINE` (first 511 B before truncation): included `root=/dev/ram0`, `androidboot.boot_devices=13520000.ufs`, `console=ram`, `loglevel=4`, `sec_debug.lpddr4_size=4`, `sec_watchdog.sec_pet=5`; no `skip_initramfs` appeared in the returned prefix (buffer bumped to `2048` B in `linux/usb-diag.c` for future captures).
  - `UFS_CTRL=present` (`13520000.ufs` probed).
  - `MemTotal: 3637164 kB`, `MemAvailable: 3339832 kB`.
  - `FB0=1080x2340 virt=1080x4680 bpp=32 line=4320 smem=20217600` (double-buffered, exact stride match to `linux/mobile-fbdev.c`).
  - `UDC=13200000.dwc3`.
  - `INPUT`: `event5:sec_touchscreen`, `event4:gpio_keys`, `event3:Exynos9610-Audio Headset Jack`, `event1:grip_sensor`, `event2:grip_notifier`, `event0:meta_event`.
  - `POWER`: `battery` `Charging`, `91%`, `4143000` uV, `340` (34.0°C); `sm5713-fuelgauge`, `sm5713-charger`, `ac` (`369`), `usb`, `wireless`, `otg`, `ps`.
  - `NET`: `wlan0`, `wlan1`, `p2p0`, `wifi-aware0`, `rmnet0`–`rmnet7`, `umts_dm0` (all `down`).
  - `BOOTLOG`: `COMPACT_READY PID=1` → `UFS controller present` → `COMPACT_USB_BOUND` → `COMPACT_DISPLAY_READY` → `COMPACT_DIAG_SERVING` → `COMPACT_TOUCH_READY`.
  - `MOUNT=unavailable` was caused by `O_NOFOLLOW` rejecting the `/proc/mounts` symlink (fixed to `/proc/self/mounts` in `linux/usb-diag.c`).

All authorizations for Trial 5 are spent. The phone remains running Trial 5 in RAM on USB power with no partitions mounted.

### Sixth physical BOOT trial — native mobile touch UI on hardware (2026-12-28)

The owner authorized Trial 6 (`private/stock/mobile-diag.host-only.img`, `93cbd67b32a0d733a2fad7de353cff4025b1be0922df396ddc54d880f4ac68b9`, `61,865,984` B, `454,517`-byte gzipped initramfs) containing `linux/mobile.c` (`MOBILE_FBDEV` + `MOBILE_FBDEV_PID1`), fixed `usb-diag` (`2048` B `CMDLINE`, `/proc/self/mounts`), and the explicit SM-G715FN-guarded `reboot-download` USB command (`sec_reboot("download")`).

- **Pre-flight catch:** Initial Download Mode connection appeared on port `3-1` with host AC offline (82% battery); stopped before any write until moved back to port `3-5` with AC online (`1`).
- **Transfer & boot:** Fresh-session `heimdall flash --BOOT ... --no-reboot` succeeded (`EXIT_CODE=0`), `close-pc-screen --resume` returned `Attempt complete` (`CLOSE_EXIT_CODE=0`), and port `3-5` enumerated as `0525:a4a7` (`XCover Pro Linux PID 1`, `/dev/ttyACM0`) at +29.1 s. Logs are saved in ignored `private/stock/trial-mobile-diag-6/`.
- **Live `diag` report:**
  - `INITRD_START=0x89000000`, `INITRD_END=0x8906f000` (`454,656` B).
  - First `2,047` B of `CMDLINE` contained **no `skip_initramfs` or `rdinit=`** (confirmed `androidboot.revision=4`, `androidboot.dtbo_idx=2`, `androidboot.bootloader=G715FNXXSDFXA1`, `androidboot.selinux=enforcing`, `softdog.soft_margin=100`, `softdog.soft_panic=1`, `sec_watchdog.sec_pet=5`, `lcdtype=1241664`).
  - `MOUNT=` confirmed virtual mounts only (`rootfs`, `devtmpfs`, `proc`, `sysfs ro`, `configfs`; zero internal partitions mounted).
  - `BOOTLOG`: `MOBILE_READY PID=1` → `MOBILE_USB_BOUND` → `MOBILE_DIAG_SERVING` → `MOBILE_DISPLAY_READY` → `MOBILE_TOUCH_READY`.
  - `battery` `Charging`, `90%`, `4129000` uV, `340` (34.0°C).
- **Confirmed UI & touch photos (4 images):**
  - Twilight mountain launcher (`12:02`, `Tuesday, January 1`, `UTC`, `Notes`, `Settings`, `System`), Notes list (`Rebooting clears all notes.`, two notes typed and saved in RAM), Editor + on-screen keyboard (`26 / 1024`, `RAM only, clears on reboot`, pressed key highlight, caret), and System (`Ubuntu 22.04.5 LTS`, `aarch64`, `4.14.357-Everline-AOSP`, `3551 MiB`, `RAM only`, `Running on SM-G715FN`) all rendered and responded to touch input.
- **Two hardware visual issues caught by the photos (fixed on host for next build):**
  1. **R/B channel swap:** Exynos DPU20 `/dev/fb0` displayed `0xffRRGGBB` with red and blue swapped (peach sun appeared cyan, blue sky amber, coral Delete button light blue). Updated `linux/mobile-fbdev.c` to pack channels using `fb_var_screeninfo` `red`/`green`/`blue` offsets (falling back to ABGR `r=0, g=8, b=16`).
  2. **Punch-hole cutout overlap:** Top-left clock (`12:02`) was clipped to `12` behind the front camera. Shifted `status_x` to `68` under `#ifdef MOBILE_FBDEV` in `linux/mobile.c`.

Trial 6 authorizations are spent.

### Seventh physical BOOT trial — punch-hole fix and button-free `reboot-download` verified (2026-12-28)

- **Button-free Download Mode entry verified on hardware:** `scripts/read-usb-diag.py --device /dev/ttyACM0 --reboot-download` warm-rebooted directly from Trial 6 Linux PID 1 into Samsung Download Mode (`04e8:685d` on port `3-5`) with **zero buttons** (using `drivers/samsung/sec_reboot.c` `reboot("download")`).
- **Transfer & boot:** `private/stock/mobile-diag.host-only.img` (`e8b8bd8a91da9a86f63adb4814ffb958d54b6eb442ed6f50e620023004ef296b`, `61,865,984` B, `454,626`-byte initramfs) flashed cleanly with `--no-reboot` (`EXIT_CODE=0`), `close-pc-screen --resume` exited `0`, and port `3-5` enumerated as `0525:a4a7` (`/dev/ttyACM0`) at +28.1 s. Logs are in ignored `private/stock/trial-mobile-diag-7/`.
- **Photo results (2 images):**
  - **Clock cutout fix confirmed:** `12:08 PM UTC` rendered cleanly beside the top-left punch-hole camera cutout.
  - **Color swap still present:** Relying on `fb_var_screeninfo` offsets left red and blue swapped on the physical panel (cyan sun, brown sky, blue Notes tile, peach System tile). `boot-status.c` had missed this because greyscale and mint (`0xff94ef94`) have `R == B`. Switched `linux/mobile-fbdev.c` unconditionally to ABGR (`r=0, g=8, b=16`) and added `rgb=` reporting to `FB0=` in `linux/usb-diag.c`.

Trial 7 authorizations are spent.

### Eighth physical BOOT trial — ABGR color fix verified on hardware (2026-12-28)

- **Transfer & boot:** Returned via button-free `--reboot-download`. `private/stock/mobile-diag.host-only.img` (`332f6b1efa07853c1509c73fa4750159fc6b737c7a77f4ea7c135082114b246f`, `61,865,984` B, `454,601`-byte initramfs) flashed cleanly with `--no-reboot` (`EXIT_CODE=0`), `close-pc-screen --resume` exited `0`, and port `3-5` enumerated as `0525:a4a7` (`/dev/ttyACM0`) at +28.1 s. Logs are in ignored `private/stock/trial-mobile-diag-8/`.
- **Confirmed `decon_dsi` pixel-format quirk:** Live `diag` reported `FB0=1080x2340 virt=1080x4680 bpp=32 line=4320 smem=20217600 rgb=16/8,8/8,0/8`, proving the driver advertises `XRGB` while physically scanning out `ABGR`/`RGBX` (`r=0, g=8, b=16` on little-endian ARM64).
- **Photo results (2 images):** Colors rendered exactly per `DESIGN.md` (deep blue sky, warm peach/gold sun, dusty rose and teal ridges, peach `Notes`, mint `Settings`, soft blue `System`, charcoal editor with cool slate keys and mint `return`), and `12:13 UTC` cleared the punch-hole camera cutout cleanly.

Trial 8 authorizations are spent.

### Ninth physical BOOT trial — live battery, `--sync-time`, and auto-refresh verified (2026-12-28)

- **Transfer & boot:** Returned via button-free `--reboot-download`. `private/stock/mobile-diag.host-only.img` (`1a77ba4fe0a89b23b841e27581ea2ceed429c8988cbabfd630477062a249e62d`, `61,865,984` B, `456,617`-byte initramfs) flashed cleanly with `--no-reboot` (`EXIT_CODE=0`), `close-pc-screen --resume` exited `0`, and port `3-5` enumerated as `0525:a4a7` (`/dev/ttyACM0`) at +28.1 s. Logs are in ignored `private/stock/trial-mobile-diag-9/`.
- **Verified live on hardware (2 photos + `diag`):**
  - `--sync-time` (`set-time <epoch>`) updated the live RAM clock from `12:20 / Tuesday, January 1` to **`15:45 / Monday, December 28 / UTC`** without rebooting or touching storage.
  - Status bar displayed live battery **`89%+`** matching `POWER=battery.capacity:89` and `POWER=battery.status:Charging` (`4119000` uV, `347` = 34.7°C).
  - `BOOTLOG`: `MOBILE_READY PID=1` → `MOBILE_USB_BOUND` → `MOBILE_DIAG_SERVING` → `MOBILE_DISPLAY_READY` → `MOBILE_TOUCH_READY`.
  - `UFS_PART=none` because `emit_ufs_parts()` matched uppercase PIT names (`CACHE`/`SUPER`/...) instead of lowercase GPT `PARTNAME=` values (fixed to `strcasecmp()` in `linux/usb-diag.c` for the next build).
- **Host kernel config verified:** `CONFIG_USB_CONFIGFS_NCM=y` / `CONFIG_USB_F_NCM=y` (USB Ethernet) and `CONFIG_SCSC_CORE=y` with `CONFIG_SCSC_CORE_FW_LOCATION="/vendor/etc/wifi"` (Wi-Fi firmware path).

Trial 9 authorizations are spent.

### Tenth physical BOOT trial — exact live UFS partition layout verified (2026-12-28)

- **Transfer & boot:** Returned via button-free `--reboot-download`. `private/stock/mobile-diag.host-only.img` (`2310e67f48ee08c786cf13c886c742cf15f4100a68754d0b907dc80e1df97b59`, `61,865,984` B, `456,665`-byte initramfs) flashed cleanly with `--no-reboot` (`EXIT_CODE=0`), `close-pc-screen --resume` exited `0`, and port `3-5` enumerated as `0525:a4a7` (`/dev/ttyACM0`) at +28.1 s. Logs are in ignored `private/stock/trial-mobile-diag-10/`.
- **Verified live read-only UFS sysfs partition map (`UFS_CTRL=present`, lowercase GPT `PARTNAME=`):**
  - `sda10:dtbo:8388608` (`8.00 MiB`)
  - `sda12:boot:61865984` (`59.00 MiB`)
  - `sda13:recovery:71106560` (`67.81 MiB`)
  - `sda24:metadata:33554432` (`32.00 MiB`)
  - `sda25:super:6644826112` (`6,337.00 MiB`)
  - `sda28:cache:209715200` (`200.00 MiB` — exact match to `out/cache-root.ext4`)
  - `sda32:userdata:55998152704` (`~52.15 GiB`)
- `battery` `Charging`, `88%`, `4105000` uV, `348` (34.8°C).

Trial 10 authorizations are spent.

### Eleventh physical trial — `CACHE` flash triggered Samsung post-flash recovery; clean rollback to Trial 10 (2026-12-28)

- **Transfer:** Returned via button-free `--reboot-download`. Flashed `private/stock/trial-cache-11/mobile-diag.host-only.img` (`f542d8698cdb00e27393eff2f85df0d3c8998b7dc8a8039ff09d7858e52de082`, `BOOT`) and `private/stock/trial-cache-11/cache-root.sparse.img` (`81,658,068` B sparse → exact `209,715,200` B raw `ext4`, SHA-256 `785598c2…`, `CACHE`) in one fresh session with `--no-reboot` (`EXIT_CODE=0`, 18 s). `SUPER`, `USERDATA`, `METADATA`, `DTBO`, `RECOVERY`, `VBMETA`, and `PIT` were untouched.
- **Result:** After `close-pc-screen --resume`, the phone entered **Android Recovery** (never enumerating `0525:a4a7`) and displayed `failed to save locale to /cache/recovery/last_locale No such file or directory`. Offline read-only inspection (`debugfs`) of stock `private/stock/flash-staging/cache.img` showed `/recovery/command` containing `--data_resizing` and `--delete_apn_changes`. Samsung's Download Mode sets a post-flash recovery boot when `CACHE` is flashed.
- **Clean rollback (zero buttons, zero wipes):**
  - `adb reboot download` from Recovery entered Download Mode in +7 s.
  - Restored stock `private/stock/flash-staging/cache.sparse.img` (`65,684` B) + Trial 10 `BOOT` (`2310e67f…`) in one fresh session (`EXIT_CODE=0`).
  - Recovery booted once at +29.4 s, ran `Resizing data...` cleanly with no error code, and a single normal `adb reboot` returned **straight to Trial 10 Linux PID 1 (`0525:a4a7`, `/dev/ttyACM0`) at +28.3 s**.
- **Takeaway for persistent UFS:** Leave `CACHE` (`sda28`) alone on Samsung stock bootloaders; target `SUPER` (`sda25`, `6,644,826,112` B) for the persistent Linux-only rootfs (see [UFS-ROOTFS-PLAN.md](UFS-ROOTFS-PLAN.md)).

Trial 11 authorizations are spent.

### Twelfth to sixteenth physical trials — verified persistent `6.19 GiB` `SUPER` (`sda25`) rootfs mounted on hardware (2026-12-28)

- **Trial 12 (`BOOT` `cc661575…` + `img2simg` `SUPER` `68d00f4b…`):** `img2simg` emitted 109 `FILL` (`0xcac2`) chunks (~6.0 GiB of zeros), causing Download Mode `EndSession` to time out (`EXIT_CODE=1`) and dropping USB. After re-entering Download Mode cleanly via Vol Up + Vol Down + USB (showing the expected update-error prompt), flashing `BOOT` alone booted Trial 12 Linux (+29.3 s, no recovery loop), confirming `SUPER` does not trigger Samsung's post-flash recovery. Full-partition software SHA-256 finished with `bad-digest(sda25:fa42881fe290)`.
- **Trial 13 (`BOOT` `04ba6ddf…` + Samsung-native `RAW`+`DONT_CARE` `SUPER` `d0cb4915…`):** `scripts/sparse-samsung.py` converted `FILL` zero runs into `DONT_CARE` (`0xcac3`, matching stock `super.sparse.img`) and emitted 24 verified `RAW` extents (`80.99 MiB`). Upload finished cleanly in seconds (`EXIT_CODE=0`), booted in +27.2 s, and reported `bad-extent(sda25:ext0:e065bbac51)`.
- **Trials 14 & 15 (`BOOT` `0ecf14e0…` / `93a56f41…`, read-only `sda25` sampling):** Confirmed `0x1000`, `0x2000`, `0x10000`, and `0x31b000` on `sda25` matched our written `ext4` image byte-for-byte, while bytes inside `0x400..0x7ff` (the `ext4` superblock at offset `0x400`) were zeroed (`SUPER_FIRST_NZ=1025`, `SUPER_HEAD_430=0000...`).
- **Trial 16 (`BOOT` `7e3e38f2…` + 1 MiB-shifted `SUPER` `711b0891…`) — VERIFIED MOUNT:**
  - `private/stock/trial-super-16/super-root-1m.sparse.img` (`84,923,980` B, pure `RAW`+`DONT_CARE`) leaves a `256`-block `DONT_CARE` prefix covering `0x0..0xFFFFF` and places the `6,643,777,536`-byte `ext4` rootfs at offset `1 MiB` (`0x100000`).
  - Fresh-session `heimdall flash --BOOT ... --SUPER ... --no-reboot` finished cleanly (`EXIT_CODE=0`); `close-pc-screen --resume` exited `0`; port `3-5` enumerated as `0525:a4a7` (`/dev/ttyACM0`) at +28.3 s.
  - **Live `diag` output confirmed:**
    - `UFS_PART=sda25:super:6644826112`
    - `SUPER_STATUS=verified-ro(sda25)`
    - `MOUNT=/dev/loop0 /mnt/super ext4 ro,nosuid,nodev,relatime,norecovery 0 0`
    - `BOOTLOG=xcover: SUPER_PROBE verified-ro(sda25)`
  - All 24 written `RAW` extents (`80.99 MiB`) passed SHA-256 verification under `BLKROSET=1`, bound via `/dev/loop0` (`lo_offset=1048576`, `LO_FLAGS_READ_ONLY`), and confirmed both `/mnt/super/usr/sbin/mobile-fbdev` and `/mnt/super/usr/sbin/usb-diag` are executable.
- `CACHE`, `USERDATA`, `METADATA`, `DTBO`, `RECOVERY`, `VBMETA`, and `PIT` remain **untouched**. Logs are in ignored `private/stock/trial-super-12/` through `private/stock/trial-super-16/`.

Trial 12–16 authorizations are spent.

### Seventeenth physical BOOT trial — PID 1 executing directly from `SUPER` (`sda25`) (2026-12-28)

- **Transfer & boot:** Returned via button-free `--reboot-download`. Flashed `BOOT` only (`private/stock/trial-super-17/mobile-diag.host-only.img`, `244b6f39d8fec6a196b7dbef0c47e8ff93c9900ab1e90212d5c3a260a4e1e186`, `61,865,984` B, `462,578`-byte initramfs) with `--no-reboot` (`EXIT_CODE=0`); `SUPER` (`711b0891…`) remained untouched on `sda25`. `heimdall close-pc-screen --resume` exited `0`, and port `3-5` enumerated as `0525:a4a7` (`/dev/ttyACM0`) at +28.3 s. Logs are in ignored `private/stock/trial-super-17/`.
- **Verified pivot into persistent internal UFS (`diag` + screen confirmation):**
  - `SUPER_STATUS=verified-ro(sda25)`
  - `PID1_EXE=/mnt/super/usr/sbin/mobile-fbdev`
  - `PID1_ROOTFS=target=super offset=1048576 capacity=6644826112`
  - `MOUNT=/dev/loop0 /mnt/super ext4 ro,nosuid,nodev,relatime,norecovery 0 0` plus fresh virtual mounts at `/mnt/super/{dev,proc,sys,run,tmp}` (`sysfs ro`, `run` `16 MiB` `tmpfs`, `tmp` `64 MiB` `tmpfs`).
  - `BOOTLOG`: `MOBILE_READY PID=1` → `MOBILE_USB_BOUND` → `MOBILE_DIAG_SERVING` → `SUPER_PROBE verified-ro(sda25)`.
  - The RAM `usb-diag` child stayed alive on its original root so `diag` and button-free `reboot-download` remain available uninterrupted.
  - The owner confirmed the **System** screen displays **`Ubuntu 22.04.5 LTS (SUPER)`**.

Trial 17 authorizations are spent.

### Eighteenth physical BOOT trial — composite ACM+NCM `f_ncm.c` NULL-deref boot loop; restored Trial 17 (2026-12-28)

- **Attempt:** Flashed `BOOT` only (`private/stock/trial-ncm-18/mobile-diag.host-only.img`, `308d252c482429c60bcc56ca0147c2a9a15e91092974f828de1762ae90902d49`, `61,865,984` B) adding `functions/ncm.usb0` alongside `acm.usb0`. The phone looped into the boot screen repeatedly and never enumerated USB.
- **Root cause confirmed in kernel source:** In Samsung's Exynos 4.14 `drivers/usb/gadget/function/f_ncm.c`, `ncm_alloc_inst()` leaves `opts->net = NULL` until `ncm_bind()` calls `gether_setup_name_default("ncm")` during `UDC` bind. Trial 18 wrote `functions/ncm.usb0/dev_addr` before binding `UDC`, triggering a NULL dereference (`netdev_priv(NULL)`) inside `gether_set_dev_addr()` (`u_ether.c`) under `oops=panic`.
- **Clean restoration:** After the owner re-entered Download Mode on port `3-5` (`04e8:685d`, AC online), restoring known-good Trial 17 `BOOT` (`244b6f39…`, `--no-reboot`, `EXIT_CODE=0`) and restarting via `close-pc-screen --resume` booted straight back to `0525:a4a7` (`/dev/ttyACM0`) at +29.3 s (`SUPER` untouched).
- **Host fix prepared (Trial 19, `9a9464f3…`):** Removed pre-bind `dev_addr`/`host_addr` writes in `linux/mobile-fbdev.c` so `gether_setup_name_default("ncm")` initializes `ncm0` and random locally administered MAC addresses safely during `UDC` bind.

Trial 18 and restoration authorizations are spent.

### Nineteenth physical BOOT trial — ACM+NCM enumeration verified, IPv4 unresolved (2026-12-28)

- The `BOOT`-only image (`9a9464f37a83cabcb71db5fc708b54f01ffb8ac3efd0d7e44041bb0c5e4f0f20`, `61,865,984` bytes) transferred successfully with `--no-reboot`. The separate startup succeeded. `SUPER` was left intact.
- USB enumerated after 27.3 s as `0525:a4a9` (`XCover Pro Linux PID 1`). The host saw both `/dev/ttyACM0` and a USB Ethernet interface bound to `cdc_ncm` with carrier present.
- The owner's ACM report showed `MOBILE_USB_BOUND_NCM`, `MOBILE_NCM_UP ncm0=10.15.19.82/24`, `MOBILE_DIAG_SERVING`, `SUPER_STATUS=verified-ro(sda25)`, and `PID1_EXE=/mnt/super/usr/sbin/mobile-fbdev`.
- IPv4 pings from `10.15.19.100/24` to `10.15.19.82` failed with `Destination Host Unreachable`. The host reproduced this twice using a temporary static NetworkManager profile bound to the USB interface. The on-link route was present, ARP reached `FAILED`, and the host RX packet counter stayed at 2 while TX increased. The temporary profile was removed. IPv4 traffic is still unverified and the failing layer is undetermined.
- The handset is still enumerated in native Linux with the Trial 19 composite gadget. The Trial 19 authorization is spent.

### Twentieth to twenty-third physical BOOT trials — working USB RNDIS IPv4 networking via `qmult=2` (2026-12-28)

- **Root cause found across Trials 20–22:**
  - **Trial 20** (`f09d2b9593f6508c9290730f1e1bc111c8dc7f39c199c6ef7e07e522325c7951`): Added `NCM_INFO=`, `NCM_STATS=`, and `NCM_KLOG=`. Phone RX worked cleanly (`ncm0.rx_packets=33`, `rx_bytes=5512`, `0` errors/`0` drops, `mtu=8178`, `ip=10.15.19.82`, `carrier=1`), while `tx_packets=0`, `tx_errors=0`, `tx_dropped=0` and host `RX` stayed at `2 pkts / 152 B`.
  - **Trial 21** (`2e710ded0b41b43218faa35fe46faea8df82c5e8ee6f16570bfd39c07a16f6c4`): Added `NCM_ROUTE=`, `NCM_ARP=`, sysctls, and `--ncm-tx-test`. Confirmed `10.15.19.0/24` route present, `10.15.19.100` resolved in `NCM_ARP`, `arp_ignore=arp_filter=rp_filter=0`, `OK ncm-tx-test sent=6 err=0`, and static-ARP ICMP Echo Requests incremented `ncm0.rx_packets` `33 -> 39` (`+504` B) with `tx_packets=0`.
  - **Trial 22** (`be2e0f92c0c7e33cc4bb2d709e18f2e2d62d1ea4358c9addc9bb2f052cb34f41`): Switched from `ncm.usb0` to `rndis.usb0` (`0525:a4aa`, `rndis_host`). Hit the exact same `rx_packets=36` / `tx_packets=0` / host `RX=2 pkts / 148 B` signature — ruling out `f_ncm.c`.
  - **Exact Samsung Exynos 4.14 kernel bug:** Samsung moved `alloc_requests()` out of `gether_connect()` into `gether_alloc_request()` called during `bind()` while `gadget->speed == USB_SPEED_UNKNOWN`, so `qlen()` in `drivers/usb/gadget/function/u_ether.c` allocates only `DEFAULT_QLEN = 2` TX requests. With `CONFIG_USB_RNDIS_MULTIPACKET=y`, `u_ether.h` sets `QMULT_DEFAULT = 10`, so `eth_start_xmit()` sets `req->no_interrupt = 1` until `tx_qlen == qmult/2 (5)`. Because `2 < 5`, packets 1 and 2 transmit to the host with `no_interrupt = 1` (never firing `tx_complete()`, so `tx_packets` stays `0`) and every subsequent packet hits `list_empty(&dev->tx_reqs)` and returns `NETDEV_TX_BUSY` permanently.
- **Trial 23 — zero-kernel-rebuild fix verified on hardware (`a332ba52006d8b58b53aa95221b406407a38007d4081ff9b116a68785decbab5`):**
  - Wrote `functions/rndis.usb0/qmult = "2"` **before** symlinking `configs/c.1/rndis.usb0` (`opts->refcnt == 0` in `u_ether_configfs.h`), making `qmult/2 == 1` so every TX packet sets `no_interrupt = 0` and fires `tx_complete()` immediately.
  - Flashed `BOOT` only (`--no-reboot`, `EXIT_CODE=0`, `SUPER` untouched); `close-pc-screen --resume` exited `0`, and port `3-5` enumerated at `+27 s` as `0525:a4aa` with both `/dev/ttyACM0` (`cdc_acm`) and `enp0s20f0u5i2` (`rndis_host`).
  - `ping -c 4 10.15.19.82` from `10.15.19.100/24` succeeded with **0% packet loss (`4/4`, RTT `0.373 / 0.642 / 0.994 ms`)**, `10.15.19.82 REACHABLE`, and `RX: 13 packets / 908 B`, `0` errors, `0` dropped.

Trials 20–23 authorizations are spent.

### Twenty-fourth physical BOOT+SUPER trial — key-only SSH shell and native `wlan0` Wi-Fi up (2026-12-28)

- **Transfer & boot:** Flashed `SUPER` (`private/stock/super-root-1m.sparse.img`, `110,036,580` B, `134` chunks: `26` `RAW`, `108` `DONT_CARE`, `1 MiB` prefix, `068a6325840f0d722052eb859ab378b93f26666955be0b02fb8e1f7829eabff8`) and `BOOT` (`cc5aa8733f753d2ec968d78d6b581b2794bf5405e73dc34db9d5bd4132f7c675`, `61,865,984` B, `26` extents + `devpts`) in one fresh Download Mode session with `--no-reboot` (`EXIT_CODE=0`). `CACHE`, `USERDATA`, `VBMETA`, `EFS`, and `PIT` remained untouched. `heimdall close-pc-screen --resume` exited `0`, and port `3-5` enumerated at `+27 s` as `0525:a4aa` (`/dev/ttyACM0` + `rndis_host`).
- **Verified SSH + persistent `SUPER` shell:**
  - `ping 10.15.19.82`: `2/2`, `0%` loss, `0.542 / 0.783 / 1.024 ms` RTT.
  - `ssh root@10.15.19.82` (key-only `dropbear` on port `22`, ED25519 host key generated into RAM `/run/dropbear/`, `devpts` mounted at `/mnt/super/dev/pts`, password auth disabled) opened an interactive `root` shell on `4.14.357-Everline-AOSP aarch64` with `target=super`, `offset=1048576`, `capacity=6644826112`, `/proc/1/exe -> /usr/sbin/mobile-fbdev`.
- **Verified native Wi-Fi (`wlan0`) firmware bring-up (no `EFS` mounted):**
  - `ip link set wlan0 up` booted `mx140.bin`, loaded `mx140_wlan.hcf` (flat fallback) and `slsi_reg_database.bin` (`Regulatory Version: 1.8`, `252` countries), received `SM_MSG_START_CFM` (`service_id=1`), and reported `HW Version: 0xA480`, `Platform: 0x004E`, `BANDS SUPPORTED -> 2.4:'Y' 5:'Y'`, `HT/VHT SUPPORTED -> HT:'Y' VHT:'Y'`, and `slsi_net_open: ifnum:1 r:0` (randomized MAC; `EFS` untouched).
  - **Verified live Wi-Fi internet access:** `iw dev wlan0 scan` scanned 2.4 GHz APs natively (`-33.00 dBm`). Running `/usr/local/sbin/wifi-up /tmp/wpa_supplicant.conf` (`wpa_supplicant` + busybox `udhcpc`) associated, obtained a DHCP IPv4 lease and default route, and `ping -c 3 1.1.1.1` succeeded with **0% packet loss (`3/3`, RTT `20.670 / 20.814 / 21.058 ms`)**. *(Minor UX note: `bash` over `dropbear` did not include `/usr/sbin` in `PATH` by default; run `export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin` before `iw`, or add it to `/root/.bashrc` in the next `SUPER` image.)*
  - **Verified live DNS & hardware subsystem inventory (read-only over SSH):**
    - DNS + Ubuntu archive: `ping -c 2 archive.ubuntu.com` succeeded (`2/2`, `0%` loss, `208.405 / 214.836 / 221.268 ms`).
    - Memory & filesystems: `3,551 MiB` total / `3,199 MiB` free (`292 MiB` used); `tmpfs`, `devtmpfs`, and `overlay` all registered in `/proc/filesystems`.
    - Power / display / vibration: `battery: Charging 95% 4325 mV`, `usb: 1`, `ac: 0`; `/sys/class/backlight/panel`, `/sys/class/leds/vibrator`.
    - Audio (ALSA): card `0 [Exynos9610Audio]` with `controlC0`, `pcmC0D0p`–`pcmC0D7p`, `pcmC0D8c`–`pcmC0D12c`, `comprC0D5`, `hwC0D3`, `hwC0D9`.
    - GPU: `/dev/mali0` (`0666`, `CONFIG_MALI_BIFROST_R38P1=y`) and `/dev/ion` (no `/dev/dri*`).
    - Bluetooth: `/dev/scsc_h4_0`, `/dev/scsc_ant_0`, `/dev/ttySAC0` (`CONFIG_SCSC_BT=y`, `CONFIG_SCSC_BT_BLUEZ` disabled).
    - Input: `event0` (`meta_event`), `event1` (`grip_sensor`), `event2` (`grip_notifier`), `event3` (`Exynos9610-Audio Headset Jack`), `event4` (`gpio_keys`), `event5` (`sec_touchscreen`).
    - Modem: `/dev/radio0`, `/dev/umts_{boot0,cass,csd,dm0,ipc0,ipc1,ramdump0,rfs0,router}`, plus `umts_dm0` and `rmnet0`–`rmnet7` (all `DOWN`, untouched).

Trial 24 authorization is spent.

### Twenty-fifth physical BOOT trial — writable `1 GiB` RAM `overlayfs` + auto `PATH` + live `apt` (2026-12-28)

- **Transfer & boot:** Flashed `BOOT` only (`226e695549198788bcc2b2da1291c200293ac721959c1ba80f1a34355260a8c1`, `61,865,984` B) with `--no-reboot` (`EXIT_CODE=0`); `SUPER` (`068a6325…`), `CACHE`, `USERDATA`, `VBMETA`, `EFS`, and `PIT` remained untouched. `heimdall close-pc-screen --resume` exited `0`, and port `3-5` enumerated at `+27 s` as `0525:a4aa` (`rndis0` `2/2`, `0.683 ms` min RTT).
- **Verified live over SSH:**
  - Zero `lastlog` read-only warning on login.
  - `PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin` automatically resolved `/usr/sbin/iw`, `/usr/sbin/wpa_supplicant`, and `/usr/sbin/ip`.
  - `df -h /` reported `overlay 1.0G 40K 1.0G 1% /`; `touch /root/rw-ok` and `rm /root/rw-ok` succeeded while physical `sda25` remained mounted read-only.
  - `apt update` downloaded all four `ports.ubuntu.com` `jammy` `InRelease` files directly over native Wi-Fi (requiring `--sync-time` so the phone's RAM clock matches UTC before `apt` validates release dates).
  - **Verified live `apt` + hardware tests after `--sync-time`:**
    - `apt update` fetched `52.0 MB` in `21 s` (`2,515 kB/s`); `apt install -y alsa-utils evtest` (`4,605 kB` in `4 s`) and `apt install -y tmux htop curl python3` (`10.2 MB` in `7 s`) installed cleanly into the `1 GiB` RAM `overlayfs` (including `ca-certificates` + `openssl`).
    - ALSA `Exynos9610Audio`: `amixer -c 0 scontrols` enumerated live mixer controls (`Headphone`, `I2SDOLS`, `Mono ADC`, `Mono DAC`, etc.).
    - `evtest /dev/input/event4` (`gpio_keys`): verified live `KEY_VOLUMEUP` (115) and `KEY_VOLUMEDOWN` (114) press/release events (`KEY_POWER` 116 plus codes `252`, `672` supported).
    - Backlight & vibrator: `/sys/class/backlight/panel` (`brightness=128`, `max_brightness=306`); `/sys/class/leds/vibrator` (`dc_vibrator`, `activate`, `duration`, `brightness`, `max_brightness`).

Trial 25 authorization is spent.

### Twenty-sixth physical BOOT trial — persistent writable `5.6 GiB` `SUPER`, full X11 desktop, and thermal telemetry (2026-12-29)

- **Transfer & boot:** Flashed `BOOT` only (`ac6c4550347d72e80ac5eca399933940e6f0ca3d486be9a65b86d1567c555947`, `61,865,984` B) with `--no-reboot` (`EXIT_CODE=0`); `SUPER` (`sda25`), `CACHE`, `USERDATA`, `VBMETA`, `EFS`, and `PIT` remained untouched. `heimdall close-pc-screen --resume` exited `0`, and port `3-5` enumerated at `+28 s` as `0525:a4aa` (`rndis0` `2/2`, `0.479 / 0.505 / 0.531 ms` RTT).
- **Verified persistent writable internal UFS:**
  - `SUPER_STATUS=persistent-rw(sda25)` (verified `PARTNAME=super`, `ext4` magic `0xEF53`, and label `linux-root` at `1 MiB` offset).
  - `df -h / /tmp`: `/dev/loop0` `6.1G` total / `101M` used / **`5.6G` free** (`ext4 rw,nosuid,nodev,noatime,errors=remount-ro`); `/tmp` `256M` `tmpfs`.
  - Installed **227 Ubuntu 22.04 `arm64` desktop packages (`142 MB` in `42 s`, `3,383 kB/s`)** directly onto persistent `SUPER` (`xvfb`, `openbox`, `lxterminal`, `pcmanfm`, `gcc`, `libllvm15`, `libgl1-mesa-dri`, `gtk3`, `libx11-dev`, `libxtst-dev`), compiled `/usr/local/bin/x11-fbdev`, and launched `/usr/local/sbin/desktop-start` (`540 × 1170` → `1080 × 2340` 2× HiDPI ABGR with `/run/fb.pause` handoff).
- **Verified thermal telemetry:** `BIG` `42.0°C`, `LITTLE` `42.0°C`, `G3D` `43.0°C`, `ISP` `42.0°C`, `ac` `38.3°C`, `battery` `34.3°C`.
- **Verified persistent disk, battery, Bluetooth & desktop:**
  - `df -h /` after full desktop install: `6.1G` total, `1.1G` used, **`4.7G` free** (`19%`).
  - Battery: `status=Full`, `capacity=100`, `voltage_now=4348000` (`4.348 V`), `current_now=279`, `health=Good`.
  - Bluetooth: `/dev/scsc_h4_0` (`245,0`) and `/vendor/etc/wifi/mx140_bt.hcf` present (`CONFIG_SCSC_BT=y`, `CONFIG_SCSC_BT_BLUEZ` disabled; BlueZ requires either `CONFIG_SCSC_BT_BLUEZ=y` or an H4-to-PTY bridge). **Verified live via `linux/bt-probe.c`:** `scsc_bt_h4_open` started BT service (`version=2`), loaded `/vendor/etc/wifi/mx140_bt.hcf` (`flat conf = 0`), returned `HCI_Command_Complete` `04 0e 04 01 03 0c 00` (`HCI_Reset` status `0x00` success), and released cleanly.
  - Desktop confirmed on screen: `x11-fbdev: running 540x1170 -> 1080x2340 ABGR, touch=ok`; resized `52x26+8+44` terminal fits cleanly inside the screen below the punch hole, and `onboard` / `matchbox-keyboard` were installed persistently and wired into `scripts/desktop-start`.
  - **Reboot persistence & flash-fix verified (zero partition writes):** Updated `/usr/sbin/mobile-fbdev` atomically over SSH, rebooted via `--reboot-download` → fresh `heimdall close-pc-screen` (`+27 s`, `0525:a4aa`, `0.615 ms` min RTT). All 227 packages, `x11-fbdev`, `onboard`, `matchbox-keyboard`, and `bt-probe` survived reboot; `/run/fb.pause` **completely eliminated the tap flash**; tapping keys on the on-screen keyboard worked directly.
  - **Owner direction clarified:** The owner wants **real Ubuntu Touch (Lomiri)** — not a generic X11 desktop.
- **Notes fixed in source for next `BOOT`:** `/sys` inherited `MS_RDONLY` from the RAM parent mount (removed `MS_RDONLY` in `linux/mobile-fbdev.c`); added `export PATH=...` inside `wifi-up` in `scripts/super-rootfs.sh` (`dash` does not read `/root/.bashrc`).

Trial 26 authorization is spent.
