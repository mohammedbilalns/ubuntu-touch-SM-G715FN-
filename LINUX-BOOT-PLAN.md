# Native Linux on the Galaxy XCover Pro SM-G715FN

**Goal — Linux is the only operating system.** The proposed normal boot image contains an ARM64 kernel and a self-contained Linux initramfs. Its `/init` starts automatically without a menu, buttons or Android services. Samsung's existing bootloader and device-specific firmware remain part of the hardware design.

**Status — host development only.** The [power and transition rules](AGENTS.md) still apply. No verified button-free path can start this image and retain control on an early boot failure. A Linux-only design requires no data wipe during development.

## Intended boot sequence

1. Samsung firmware loads a compatible normal boot image, with the correct device tree and overlay. This step remains unverified on the phone.
2. Linux starts a static PID 1 in RAM, mounts its virtual filesystems and provides diagnostics. This first milestone must work without a card, network or internal filesystem.
3. For a full system, PID 1 automatically validates the configured Linux root on microSD and hands off to its init. Start with Ubuntu Base ARM64 and a console. Keep runtime writes in RAM during bring-up.
4. If the card is absent or fails validation, stay in the Linux initramfs with a clear diagnostic. Never guess another root, change storage or restart the phone.

The first prototype uses microSD to keep root filesystem iteration independent of internal storage. A future internal Linux root would require its own storage design, backups and explicit authorization. No Android userspace, Halium, OS selector or secondary boot image is part of the target.

## Read-only inventory from 2026-12-28

Read-only checks used one authorized USB ADB device, selected by serial. The serial is omitted. Android reported a completed boot, an unprivileged shell, SELinux enforcing, USB power and 87% charge. No transition, partition readout, write, unlock or flash was attempted.

| Evidence | Result and implication |
| --- | --- |
| Model and platform | SM-G715FN, `xcoverpro`, Exynos 9611, AArch64. Hardware revision 4, DTBO index 2. |
| Firmware | Samsung Android 13, SDK 33, first API 29, vendor SDK 33, sales code XSG, patch 2024-02-01. PDA and bootloader both `G715FNXXSDFXA1`. |
| Kernel | `4.14.113-27176471`, Clang 6.0.1. SHA-256 of decompressed `/proc/config.gz` is `3eb5500449fa855e0e4dd9f255393f3ac0f74f4fd2047512951760602859764c`. Exact Samsung source revision unconfirmed. |
| Boot state | `ro.boot.verifiedbootstate=orange`, `ro.boot.vbmeta.device_state=unlocked`, `ro.boot.flash.locked=0`, `ro.boot.veritymode=enforcing`, `ro.boot.warranty_bit=0`. No unlock step is indicated. |
| Storage | Single unsuffixed boot and recovery, no visible second slot. Dynamic partitions enabled. Vendor fstab lists logical system, vendor, product and ODM, plus encrypted F2FS userdata. |
| Removable media | Vendor fstab maps the SD slot to `13550000.dwmmc2`. The MMC host exists. Neither Android's disk list nor the kernel partition list showed a card. Early card detection is untested. |
| Kernel features | Built-in initrd, devtmpfs, MMC block, Exynos DW MMC, ext4, framebuffer, NT36672A touch, USB ConfigFS ACM/NCM. EFI, kexec, VT, DRM, AppArmor and user namespaces disabled. Panic timeout 5 seconds, watchdog enabled. |
| Unknowns | Shell access to the boot block device, kernel command line and live device tree was restricted. The stock header, ramdisk, boot arguments, DT contents and signature chain still need offline inspection. |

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

## Build plan

### 1. Establish the stock baseline and recovery limits

- Obtain an authenticated SM-G715FN XSG firmware package matching the above build and the corresponding [Samsung kernel source](https://opensource.samsung.com/uploadSearch?searchValue=SM-G715FN). Record provenance, revision and hashes privately. Preserve the originals. The source portal did not yield a verifiable matching archive during research.
- On the host, inspect copies of boot, recovery, DTBO and both vbmeta images with LZ4 as needed, `unpack_bootimg`, `avbtool info_image` and DT inspection tools. Record header and page size, compression, ramdisk contents and init path, load offsets, Samsung trailers, DTB placement, overlay selection, AVB descriptors and rollback indexes. Determine how the bootloader delivers the kernel, ramdisk and DTB to Linux. Follow [AOSP header documentation](https://source.android.com/docs/core/architecture/bootloader/boot-image-header) and [UBports stock image inspection](https://docs.ubports.com/en/latest/porting/build_and_boot/standalone_kernel_build.html).
- Check the stock files against the [pinned board sources](KERNEL-RESEARCH.md). Header v2 and 2048-byte pages are candidates. Revision 4 and index 2 suggest the third entry, suffix `03`, in the [overlay list](https://github.com/MrCloudy2/android_device_samsung_universal9611-common/blob/bb9101174cf7f81a7e832371d63c95c57dcc9d26/configs/kernel/xcoverpro.cfg). Its [SD node](https://github.com/MrCloudy2/android_kernel_samsung_universal9611/blob/839b4030bec84c4116850de36d4b5f7c20c85fda/arch/arm64/boot/dts/samsung/exynos9611-xcoverpro_eur_open_03.dts#L1731-L1750) enables DWMMC2 and declares `skip-init-mmc-scan`. Check driver behavior and actual stock metadata before relying on early discovery.

**Pass when** the stock image manifest explains all components and capacity differences. A copy unpacked and repacked offline must reproduce the layout, with every byte difference accounted for. This does not confer signing authority. Steps 2 and 3 can proceed independently while stock files are missing.

### 2. Build a reproducible hardware baseline on the host

1. Reserve a separate build directory with ample space. The current volume had about 17 GiB free, 11 GiB RAM and 8 CPUs. Start with a kernel-only build. Use an isolated toolchain with matching Clang, LLD and LLVM utilities. The current PATH mixes system Clang with a MinGW LLD.
2. Pin the [XCover Pro kernel branch and commits](KERNEL-RESEARCH.md#pin-these-revisions-before-building). Use `ARCH=arm64`, an out-of-tree object directory, `exynos9611-xcoverpro_defconfig`, then `Image` and `dtbs`. The community 4.14.357 kernel is a hardware reference. Keep the stock 4.14.113 source track separate. Review [PhoneKit's build settings](https://github.com/MrCloudy2/phonekit-os/blob/12b2c943d0d58c20327359bef90879306ddbc8ad/scripts/build-kernel.sh) without running its automation.
3. Save the generated configuration, tool versions, patch list, base DTB, four allowlisted overlays, build log and artifact hashes. Compare built-in SD, USB, display, touch, battery, thermal and watchdog drivers with stock. Audit vendor panic handlers and implicit restarts before considering any device use.

**Pass when** two clean builds reproduce the artifacts or explain all differences. Keep packaging and validation independent of compilation. No build, test or cleanup target receives USB access.

### 3. Demonstrate unattended Linux startup in an ARM64 VM

Use [QEMU virt](https://www.qemu.org/docs/master/system/arm/virt.html) with a **virt-compatible ARM64 kernel**, a static [Linux initramfs](https://docs.kernel.org/filesystems/ramfs-rootfs-initramfs.html), a simulated removable disk and a read-only dummy internal disk. QEMU system AArch64 was absent from PATH at inventory time. The VM cannot validate Samsung hardware.

- First run without disks. Have PID 1 mount devtmpfs, proc and sysfs, set up a console, report readiness and remain alive. Keep diagnostics available on errors. No automatic timeout reboot, shutdown or PID 1 exit.
- Add a virtual root disk. Use a test-specific mapping for the virtual controller. On the phone the intended controller is DWMMC2. Match exactly one designated partition UUID on that controller. Reject ambiguous media and internal disks. Authenticate the root against a trusted digest outside the card, for example with [dm-verity](https://docs.kernel.org/admin-guide/device-mapper/verity.html). A UUID alone provides no integrity guarantee.
- Use a verified [Ubuntu Base ARM64](https://cdimage.ubuntu.com/ubuntu-base/releases/22.04/release/) filesystem with a known working init and console. Build a clean ext4 image compatible with kernel 4.14. Reject dirty images. Mount [without journal replay](https://docs.kernel.org/admin-guide/ext4.html) using `ro,noload`, provide tmpfs for writable state and validate init before handoff. No swap, automatic repairs or internal mounts.
- Log root identity and userspace readiness. Before handoff, any error must leave RAM diagnostics active. Test failures after handoff separately. Once PID 1 has been replaced, the old initramfs cannot be assumed to recover a crashed init.

**Pass when** the VM reaches a Linux console unattended with a valid disk and stays in Linux diagnostics with missing, late beyond the deadline, corrupt, duplicate or mismatched media. Test bad hashes and missing init. Check the dummy internal disk for zero writes and the event log for zero restart requests.

### 4. Package and validate the Linux image offline

- Build a normal boot image as a host file only, using the stock layout confirmed in step 1, the device kernel from step 2 and the tested Linux initramfs. Keep VM and phone kernels separate. Avoid boot header command-line overrides because the maintainer reports they are ignored.
- Unpack the result independently. Check architecture, init permissions, compression, DTB and overlay compatibility, verification metadata and total size including trailers. Fail on unknown fields, omitted dependencies, incompatible signatures or a file exceeding 61,865,984 bytes. Keep device transport outside these tools.
- For the full Linux system, verify the chosen init and native packages against the generated kernel configuration. Track USB diagnostics, charging and thermal management first, then SD stability, framebuffer, touch, networking, graphics, suspend, audio, cameras and telephony. Identify device firmware and licensing needs per driver. All remain untested on this handset.

**Pass when** a reproducible host artifact and validation report account for every component. A correctly packaged image alone gives no evidence of bootloader acceptance.

### 5. Stop before any hardware experiment

**Currently blocked.** Even a successful build would not resolve the following requirements.

- Document an exact-model, exact-build Linux startup and recovery path compatible with [AGENTS.md](AGENTS.md), including failures before a screen, ADB or userspace exists. Neither Android nor Linux nor recovery is an allowed reboot target. No verified UEFI transition exists. Entering Download Mode without a verified way to retain or regain control would strand the experiment.
- Account for kernel panic, watchdog, installer defaults, timeouts and cleanup paths. Require safe button-free control throughout. RAM diagnostics cannot recover a failure before PID 1 starts.
- Before any device automation, isolate ADB and Heimdall behind one dry-run mode check. Mock missing or unknown destinations, wrong serial, multiple targets, offline or unauthorized ADB, unsupported UEFI, implicit reboot, detection timeout and already-correct mode. Assert zero transitions on rejection or already-correct mode, at most one on an allowed path, and no retries, shutdowns or writes.
- Require verified off-device backups including protected data, matching restoration files, an independently demonstrated restoration plan compatible with the power rules, and explicit authorization for any storage or boot-chain change. A backup cannot reverse Knox damage.

**Next deliverable** — a VM boot log showing Linux reaching a console without input, plus a second run showing Linux diagnostics with the virtual SD disk absent. Include a disk-integrity report. Complete the stock image manifest independently.

## Verification to date

Checked the live properties, kernel configuration, partition names and sizes, vendor fstab, battery and storage enumeration. Reviewed the [listed resources](resources.md), exact-model test records and linked platform documentation. Checked host tools and partition arithmetic. No kernel build, VM test, image packaging, restore test or Linux boot ran. The last confirmed state was Android 13, authorized ADB, USB power and 87% battery.
