# Connectivity Bring-Up Plan (SM-G715FN)

Host-side engineering plan grounded in `out/obj/.config` and the pinned `4.14.357-Everline-AOSP` source. **No change to `EFS` or the working `0525:a4a7` `acm.usb0` safety channel is authorized without testing.**

## 1. USB Networking (CDC NCM + ACM Composite Gadget)

`out/obj/.config` already compiles the full NCM stack into the handset kernel:
- `CONFIG_USB_U_ETHER=y`
- `CONFIG_USB_F_NCM=y`
- `CONFIG_USB_CONFIGFS_NCM=y`
- `CONFIG_USB_F_ACM=y` / `CONFIG_USB_CONFIGFS_ACM=y` (proven in Trials 4–16)

The baseline `out/virt-obj/.config` enables ACM only. [Trial 19](LINUX-BOOT-PLAN.md#nineteenth-physical-boot-trial--acmncm-enumeration-verified-ipv4-unresolved-2026-12-28) verified composite ACM + NCM enumeration and read-only serial diagnostics on the handset. IPv4 pings failed at ARP despite an on-link route and carrier. Host NAT and USB-based package installation require working IP traffic first.

### Recommended configfs layout (preserve `acm.usb0`!)
Keep `acm.usb0` (`usb-diag` + `reboot-download`) as the **first** function alongside `ncm.usb0` under the existing `/config/usb_gadget/status` gadget (with a composite-class descriptor `bDeviceClass=0xEF`, `bDeviceSubClass=0x02`, `bDeviceProtocol=0x01`, distinct `idProduct` e.g. `0xa4a9` so host drivers bind both CDC ACM and CDC NCM cleanly):
1. `mkdir functions/ncm.usb0`
2. `ln -s functions/ncm.usb0 configs/c.1/ncm.usb0`
   - **Exynos 4.14 quirk (Trial 18):** Do **not** write `dev_addr` or `host_addr` (or read `ifname`) before binding `UDC`. Samsung's `f_ncm.c` (`ncm_alloc_inst()`) leaves `opts->net = NULL` until `ncm_bind()` calls `gether_setup_name_default("ncm")`, so pre-bind writes call `netdev_priv(NULL)` in `gether_set_dev_addr()` and panic (`oops=panic`). `gether_setup_name_default("ncm")` generates random locally administered MAC addresses automatically.
3. Set `bDeviceClass=0xef`, `bDeviceSubClass=0x02`, `bDeviceProtocol=0x01`, `idProduct=0xa4a9`
4. Bind `UDC` to `13200000.dwc3`
5. Read `functions/ncm.usb0/ifname` (now valid, `ncm0`) and configure `10.15.19.82/24`. Use `10.15.19.100/24` on the host USB interface for direct link testing.

## 2. Native Wi-Fi (`wlan0`, Samsung SCSC / Maxwell)

`wlan0`, `wlan1`, `p2p0`, and `wifi-aware0` already register on the physical handset (Trials 5–16). Exact kernel config and driver paths checked in `out/obj/.config`, `out/kernel/drivers/misc/samsung/scsc/mx140_file.c`, and `out/kernel/drivers/net/wireless/scsc/reg_info.c`:

| Setting / Path | Value |
| --- | --- |
| `CONFIG_SCSC_CORE` / `CONFIG_SCSC_WLAN` | `y` / `y` |
| `CONFIG_SCSC_WLBT_CONFIG_PLATFORM` | `"leman_s620_univ"` |
| `CONFIG_SCSC_CORE_FW_LOCATION` | `"/vendor/etc/wifi"` |
| Firmware binary | `/vendor/etc/wifi/mx140.bin` |
| Regulatory database | `/vendor/etc/wifi/slsi_reg_database.bin` |
| Calibration / config HCF | `/vendor/etc/wifi/mx140/conf/leman_s620_univ/wlan/wlan.hcf` (or flat `/vendor/etc/wifi/mx140_wlan.hcf`) |
| MAC address file | `/mnt/vendor/efs/wifi/.mac.info` (read-only if ever mounted; `CONFIG_SCSC_WLAN_ENABLE_MAC_RANDOMISATION=y` is enabled so `EFS` stays untouched during initial bring-up) |

### Staging steps for `SUPER` (`sda25`, `~5.9 GiB` free)
1. **Stock firmware staged offline.** The stock `vendor` logical partition in `private/stock/flash-staging/super.sparse.img` supplied the files under `private/stock/wifi-fw/wifi/`. All 106 files in the private checksum manifest were verified. The staged files include `mx140.bin`, `slsi_reg_database.bin`, `mx140_wlan.hcf`, and `platform.txt` (`leman_s620_g715fn_dualfem`).
2. **Keep firmware private/ignored** (do not commit proprietary Samsung blobs to git) and install only into the next `SUPER` rootfs image under `/vendor/etc/wifi/`.
3. **Add minimal userspace packages** (`iproute2`, `wpa_supplicant` or `iwd`, DHCP client, OpenSSH server) once USB NCM internet sharing or a rebuilt `SUPER` image is ready.
4. **Verify `wlan0` safely** after bringing up `ip link set wlan0 up` and checking `dmesg` / `usb-diag` `NET=wlan0:up`.
