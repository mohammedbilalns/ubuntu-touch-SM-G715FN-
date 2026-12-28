# SM-G715FN stock firmware comparison

**Result on 2026-12-28 — the stock packages match the recorded build. The Linux prototype is still for host testing only.** No device connection, mode change or storage operation on the phone was needed for this comparison.

## Inputs and checks

The AP, BL and CP archives identify build `G715FNXXSDFXA1`. The CSC archive identifies `OJM_G715FNOJMDFXA1`. All four report Samsung build ID `76687873`. The OJM version agrees with the [XSG listing](https://samfw.com/firmware/SM-G715FN/XSG/G715FNXXSDFXA1). OJM alone does not establish the phone's active sales code. The earlier ADB reading supplied XSG.

- Firmware member CRC and Samsung TAR MD5 passed for all four packages. These detect file corruption. They cannot independently authenticate the source.
- The AP kernel is `4.14.113-27176471`. Its decompressed configuration hash matches the previous read-only inventory exactly.
- The CSC archive's offline PIT records agree with the recorded capacities for boot, recovery, DTBO, vbmeta, vbmeta_samsung and super. No PIT was requested from the phone.
- AP and BL contain identical vbmeta files. Stock boot, recovery and DTBO each passed `avbtool verify_image` with the embedded public key. The three direct hashes in BL vbmeta match the stock boot, bootloader and cm payloads.
- Full chain verification is incomplete. The top-level metadata signatures validated against embedded keys, but the independent trust anchor and all chained and logical partitions have not been verified. HOME_CSC was absent during this run. It is optional for boot analysis.

## Boot layout

| Field | Samsung normal boot | Compact Linux | Full Ubuntu Base |
| --- | --- | --- | --- |
| Header and page | v2, 2,048 bytes | Same | Same |
| Kernel | ARM64, 30,029,836 bytes | ARM64, 36,175,904 bytes | Same as compact |
| Ramdisk | gzip, 1,476,303 bytes | gzip, 1,217,275 bytes | XZ, 17,560,576 bytes |
| Base DTB table | 135,256 bytes | Exact stock bytes | 135,168 bytes including padding |
| DTB custom fields | `0`, `0x000000ff` | Same as stock | `0`, `0xff000000` |
| Boot metadata | Samsung trailer and signed AVB metadata | Unsigned | Unsigned |
| File length | 61,865,984 bytes including padding | 37,535,744 bytes | 53,876,736 bytes |

The [compact startup test](README.md#compact-startup-test) uses a small subset of Ubuntu Base. Its gzip archive is 17.5% smaller than stock and expands to 2,600,960 bytes versus 3,250,944 for stock. These are comparison budgets. The actual loader limits remain unknown. The [validator](scripts/check_compact.py) checks the recovered DTB bytes against the pinned normal boot image and checks the static ARM64 init. Both Linux validators compare the configuration embedded in the packaged kernel with the generated configuration.

The header load addresses agree. A literal interpretation would place the ramdisk inside the kernel address range even for stock. These fields alone cannot prove how the bootloader places either payload. The full Ubuntu ramdisk is about 11.9 times larger than the normal stock ramdisk. It is also larger than the stock recovery ramdisk of 14,003,395 bytes. Both stock ramdisks use gzip.

All four individual overlay payloads and revision ranges match. The third overlay covers board revision 4 and agrees with the reported index 2. Applying it to both base trees produces the same Exynos UFS binding and `root=/dev/ram0` hint. The decompiled community and stock base trees differ in Android vbmeta and fstab properties, including a disabled vendor mount. Only the full Ubuntu prototype uses the community base table with different custom fields. Neither the command line in the header nor the device tree proves the effective runtime arguments.

**Deployment remains blocked.** The signed stock metadata describes the stock boot payload. It does not authenticate our Linux image. The device's handling of the changed ramdisk, DTB metadata and early failure paths remains unverified. The [power rules](AGENTS.md) still preclude a direct Linux reboot. A complete set of downloaded firmware files cannot substitute for a verified backup and button-free restoration path.

## Ramdisk delivery

Both device trees merged with the revision 4 overlay give `linux,initrd-start=0x84000000` and `linux,initrd-end=0x841fffff` under `/chosen`. The candidate kernel [reads these properties](https://github.com/MrCloudy2/android_kernel_samsung_universal9611/blob/839b4030bec84c4116850de36d4b5f7c20c85fda/drivers/of/fdt.c#L944-L964) and [uses end minus start](https://github.com/MrCloudy2/android_kernel_samsung_universal9611/blob/839b4030bec84c4116850de36d4b5f7c20c85fda/init/initramfs.c#L636-L645), giving 2,097,151 bytes if unchanged. Stock and compact gzip archives fit. The full XZ archive exceeds that span. This comparison applies to the compressed archive loaded into memory.

The static range differs from the boot header's ramdisk address. The firmware may replace the device tree values before entering the kernel. Neither the header nor the merged device tree contains `skip_initramfs` or `rdinit=` in the inspected arguments. The actual range and arguments on this handset remain unknown.

## Repeat the offline comparison

Keep the original individual ZIPs in `stock fm/`. Run from the project root with the Linux prototype already built.

```sh
./scripts/stock.py
./scripts/compare-stock.py
```

The first command reads each firmware TAR from the original ZIP even when a cache exists. It compares the SHA-256 digest with the cached TAR or extracts a new copy, checks the Samsung trailer and inventories the contents. It decompresses only the boot-related images inside the TAR. Budget about 6 GiB for private TAR copies and analysis files. The second command checks the stock metadata and compares it with `out/xcoverpro.host-only.img` and `out/overlays.table`. Outputs include `private/stock/manifest.json`, `private/stock/comparison.json` and `private/stock/base.diff`. Both input and output directories are ignored by Git. No installer is included.
