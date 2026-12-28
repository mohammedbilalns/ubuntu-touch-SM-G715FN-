# Native Linux on the Galaxy XCover Pro SM-G715FN

**Goal — Linux is the only operating system.** The proposed normal boot image contains an ARM64 kernel and a self-contained Linux initramfs. Its `/init` starts automatically without a menu, buttons or Android services. Samsung's existing bootloader and device-specific firmware remain part of the hardware design.

**Status — no confirmed Linux startup on the phone.** See the [latest device state](#physical-boot-trial) and [one-time authorization](AGENTS.md#one-time-boot-trial). A Linux-only design requires no data wipe during development.

## Internal storage design

The [host build](README.md) has two separate startup paths. Neither needs microSD.

1. **Self-contained boot image.** The [compact variant](README.md#compact-startup-test) packages a static Linux PID 1, minimal Ubuntu commands, the Exynos kernel and the exact stock base DTB table. It uses gzip and fits within the size of the stock ramdisk. The larger prototype includes the full Ubuntu Base archive and community DTB table. Samsung firmware would read the normal image from internal UFS. Linux would unpack Ubuntu into RAM and start its own PID 1. It would display a status screen if the framebuffer matches and remain running. Changes disappear with RAM. No data partition is required.
2. **Persistent storage research, VM only.** Model an independent Linux volume with a GPT entry named `linux-root` on emulated UFS. Verify its size and contents, mount ext4 read-only and hand off to Ubuntu. Failed discovery or verification leaves diagnostics in RAM. The test image's partition number, size and PCI controller belong only to the VM. This profile is never included in the phone image.

There is no provisioned Linux data volume on the handset. The existing userdata is encrypted F2FS. An eventual conversion for persistence would destroy its contents and needs separate authorization, backups, matching restoration files and a verified way to regain control. No such conversion is part of the current build.

## Read-only inventory from 2026-12-28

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

The latest read using ADB 37.0.1 confirmed the firmware fingerprint, boot completion, USB power, UFS controller, revision, overlay index, verified boot state and warranty property. The standard Android shell returned no usable data for `/proc/cmdline`, the live device tree's chosen properties, the panic timeout or watchdog states. The `ro.boot.force_normal_boot` and `ro.boot.mode` properties were empty. None of these gaps establishes a default value. No elevated privileges were requested.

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
- The host build intentionally omits AVB metadata and makes no changes to vbmeta. See the [stock comparison](STOCK-CHECK.md) for verified fields, AVB checks and outstanding questions. [Samsung's source portal](https://opensource.samsung.com/uploadSearch?searchValue=SM-G715FN) did not provide a verified match during research.

The [host packaging tests](STOCK-CHECK.md#packaging-and-host-restoration-tests) confirmed space for standard AVB metadata and exact recovery of the stock boot file after two simulated writes. Samsung acceptance of the unsigned image and physical restoration remain unverified.

## Hardware safety and remaining work

**The owner authorized a single experimental BOOT trial.** The owner has entered Download Mode over ADB and recovered from a frozen boot with both volume buttons and USB. The power button is broken. Download Mode re-entry is therefore a reported capability. It does not establish a way to start Linux from that mode or validate a restoration. The [on-device stream checks](STOCK-CHECK.md#csc-integrity-and-handset-checks) passed under Android. The local CSC differences were confined to offsets 0–255. Both complete in-memory reference checks passed. Keep both CSC images unchanged. Neither is a Linux boot component. [All four stock logical partitions](STOCK-CHECK.md#logical-partitions-and-signed-chain) passed verification. Both Linux prototypes differ from the signed boot record as expected. Replacing a CSC archive cannot change that result.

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
