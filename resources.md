# Native Linux resources for the Galaxy XCover Pro

Start with the [Linux-only build plan](LINUX-BOOT-PLAN.md), [pinned kernel sources](KERNEL-RESEARCH.md) and [device safety rules](AGENTS.md).

## SM-G715FN hardware and packaging

- [XCover Pro kernel branch](https://github.com/MrCloudy2/android_kernel_samsung_universal9611/tree/xcoverpro-24.0) — use the pinned revision and `exynos9611-xcoverpro_defconfig`.
- [Device tree](https://github.com/MrCloudy2/android_device_samsung_xcoverpro) and [common board tree](https://github.com/MrCloudy2/android_device_samsung_universal9611-common/tree/xcoverpro-24.0) — compare partition sizes, boot format and overlays against stock.
- [PhoneKit hardware tests](https://github.com/MrCloudy2/phonekit-os/blob/12b2c943d0d58c20327359bef90879306ddbc8ad/docs/verification/M0.md) — native PID 1, framebuffer and touch on another SM-G715FN. Its recovery installation and automatic restarts conflict with this project's rules.
- [Samsung source portal](https://opensource.samsung.com/uploadSearch?searchValue=SM-G715FN) and [vendor files](https://github.com/MrCloudy2/android_vendor_samsung_xcoverpro) — compare driver and firmware requirements. Keep proprietary artifacts out of version control.
- [Boot image headers](https://source.android.com/docs/core/architecture/bootloader/boot-image-header) and [UBports stock image inspection](https://docs.ubports.com/en/latest/porting/build_and_boot/standalone_kernel_build.html) — offline format references only.

## Linux startup and host tests

- [Linux initramfs](https://docs.kernel.org/filesystems/ramfs-rootfs-initramfs.html) — self-contained startup and root handoff.
- [QEMU ARM virt](https://www.qemu.org/docs/master/system/arm/virt.html) — test direct startup and missing-media behavior.
- [Ubuntu Base ARM64](https://cdimage.ubuntu.com/ubuntu-base/releases/22.04/release/) — Ubuntu 22.04.5 for the embedded ramdisk and the virtual UFS root.
- [dm-verity](https://docs.kernel.org/admin-guide/device-mapper/verity.html) and [ext4](https://docs.kernel.org/admin-guide/ext4.html) — integrity and read-only mounting.
- [QEMU UFS](https://www.qemu.org/docs/master/system/devices/ufs.html) and [Linux UFS](https://docs.kernel.org/scsi/ufs.html) — PCI emulation and platform driver differences.
- [XCover Pro community release](https://github.com/MrCloudy2/android_device_samsung_xcoverpro/releases/tag/lineage-24.0-20261102) — offline reference for normal boot layout and individual device tree hashes. Its installation method is outside the project's rules.
- [Debian ARM64 kernels](https://deb.debian.org/debian/pool/main/l/linux-signed-arm64/) and [static BusyBox](https://deb.debian.org/debian/pool/main/b/busybox/) — VM dependencies pinned in [inputs.sha256](inputs.sha256).

## Other Exynos 9611 devices

Use the [Galaxy M30s](https://github.com/bluelatios/lindroid) and [SM-P610 tablet](https://github.com/Fabio-San/gta4xlwifi-mainline-pmos) projects for driver research only. Their boot images, storage paths and installation scripts are unsafe to reuse on this handset.
