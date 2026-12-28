# Connectivity Bring-Up Plan (SM-G715FN)

Host-side engineering plan grounded in `out/obj/.config` and the pinned `4.14.357-Everline-AOSP` source. **No change to `EFS` or the working `0525:a4a7` `acm.usb0` safety channel is authorized without testing.**

## 1. USB Networking (CDC NCM + ACM Composite Gadget)

`out/obj/.config` already compiles the full NCM stack into the handset kernel:
- `CONFIG_USB_U_ETHER=y`
- `CONFIG_USB_F_NCM=y`
- `CONFIG_USB_CONFIGFS_NCM=y`
- `CONFIG_USB_F_ACM=y` / `CONFIG_USB_CONFIGFS_ACM=y` (proven in Trials 4–16)

*(Note: `out/virt-obj/.config` does not enable `CONFIG_USB_CONFIGFS_NCM`, so NCM bind must be tested on hardware or after enabling it in `configs/qemu-4.14.config`.)*

### Recommended configfs layout (preserve `acm.usb0`!)
Keep `acm.usb0` (`usb-diag` + `reboot-download`) as the **first** function alongside `ncm.usb0` under the existing `/config/usb_gadget/status` gadget (with a composite-class descriptor `bDeviceClass=0xEF`, `bDeviceSubClass=0x02`, `bDeviceProtocol=0x01`, distinct `idProduct` e.g. `0xa4a9` so host drivers bind both CDC ACM and CDC NCM cleanly):
1. `mkdir functions/ncm.usb0`
2. Set locally administered `dev_addr` / `host_addr` (avoiding collisions)
3. `ln -s functions/ncm.usb0 configs/c.1/ncm.usb0`
4. Bind `UDC` to `13200000.dwc3`
5. Bring up `usb0` inside Linux userspace (e.g., `10.15.19.82/24`, matching typical postmarketOS/Ubuntu Touch USB networking) with static host route `10.15.19.100/24` and optional host NAT forwarding for `apt` installs into `SUPER` (`~5.9 GiB` free).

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
1. **Extract Wi-Fi firmware strictly offline on the host** from the stock `vendor` logical partition inside the pinned `private/stock/flash-staging/super.sparse.img` (read-only, never touching the phone's `EFS`).
2. **Keep firmware private/ignored** (do not commit proprietary Samsung blobs to git) and install only into the next `SUPER` rootfs image under `/vendor/etc/wifi/`.
3. **Add minimal userspace packages** (`iproute2`, `wpa_supplicant` or `iwd`, DHCP client, OpenSSH server) once USB NCM internet sharing or a rebuilt `SUPER` image is ready.
4. **Verify `wlan0` safely** after bringing up `ip link set wlan0 up` and checking `dmesg` / `usb-diag` `NET=wlan0:up`.
