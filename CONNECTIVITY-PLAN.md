# Connectivity Bring-Up Plan (SM-G715FN)

Host-side engineering plan grounded in `out/obj/.config` and the pinned `4.14.357-Everline-AOSP` source. **No change to `EFS` or the working `0525:a4a7` `acm.usb0` safety channel is authorized without testing.**

## 1. USB Networking (RNDIS + ACM Composite Gadget — verified on hardware)

`out/obj/.config` compiles both `CONFIG_USB_F_NCM=y` and `CONFIG_USB_F_RNDIS=y` (`CONFIG_USB_U_ETHER=y`, `CONFIG_USB_F_ACM=y`). [Trial 23](LINUX-BOOT-PLAN.md#twentieth-to-twenty-third-physical-boot-trials--working-usb-rndis-ipv4-networking-via-qmult2-2026-12-28) **verified bidirectional IPv4 over composite `acm.usb0` + `rndis.usb0` (`0525:a4aa`, `rndis_host`)** with **0% packet loss (`0.642 ms` avg RTT, `10.15.19.100/24` ↔ `10.15.19.82/24`)** while keeping `/dev/ttyACM0` (`diag` + button-free `reboot-download`) alive.

### Working configfs layout (preserve `acm.usb0`!)
Keep `acm.usb0` (`usb-diag` + `reboot-download`) as the **first** function alongside `rndis.usb0` under `/config/usb_gadget/status` (`bDeviceClass=0xEF`, `bDeviceSubClass=0x02`, `bDeviceProtocol=0x01`, `idProduct=0xa4aa`):
1. `mkdir functions/rndis.usb0`
2. Write **`2`** to `functions/rndis.usb0/qmult` **before** symlinking (`opts->refcnt == 0` in `u_ether_configfs.h`).
   - **Exynos 4.14 TX deadlock fix (Trials 19–22):** Samsung calls `gether_alloc_request()` during `bind()` while `gadget->speed == USB_SPEED_UNKNOWN`, so `qlen()` allocates only `DEFAULT_QLEN = 2` TX requests. With `CONFIG_USB_RNDIS_MULTIPACKET=y` (`QMULT_DEFAULT = 10`), `eth_start_xmit()` sets `req->no_interrupt = 1` until `tx_qlen == qmult/2 (5)`, permanently deadlocking TX after 2 packets (`rx_packets` climbs, `tx_packets = 0`, `tx_dropped = 0`, `tx_errors = 0`). Setting `qmult = 2` makes `qmult/2 == 1` so every TX packet fires `tx_complete()`.
   - **Note on `ncm.usb0` (Trial 18):** Samsung's `f_ncm.c` leaves `opts->net = NULL` until `bind()`, so pre-bind `dev_addr`/`host_addr`/`qmult` writes panic (`oops=panic`). `f_rndis.c` allocates `opts->net` inside `rndis_alloc_inst()`, making pre-bind `qmult=2` safe.
3. `ln -s functions/rndis.usb0 configs/c.1/rndis.usb0`
4. Set `bDeviceClass=0xef`, `bDeviceSubClass=0x02`, `bDeviceProtocol=0x01`, `idProduct=0xa4aa`
5. Bind `UDC` to `13200000.dwc3`
6. Read `functions/rndis.usb0/ifname` (`rndis0`) and configure `10.15.19.82/24`. Use `10.15.19.100/24` on the host USB interface (`xcover-usb-ncm`).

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

### Staging steps for `SUPER` (`sda25`, `~5.8 GiB` free) — **verified on hardware (Trial 24)**
1. **Stock firmware staged privately and verified.** All 106 files under `private/stock/wifi-fw/wifi/` (kept ignored, never committed) are installed at `/vendor/etc/wifi/` in `SUPER` via [super-rootfs.sh](scripts/super-rootfs.sh).
2. **Flat HCF fallback works natively.** `mx140_file_request_conf()` fell back to flat `/vendor/etc/wifi/mx140_wlan.hcf` cleanly; `ip link set wlan0 up` booted `mx140.bin`, received `SM_MSG_START_CFM`, loaded `slsi_reg_database.bin` (`252` countries), and enabled **2.4 GHz + 5 GHz HT/VHT** (`slsi_net_open: ifnum:1 r:0`, randomized MAC, `EFS` untouched).
3. **Userspace tools installed:** `dropbear-bin` (key-only SSH on `:22`, host key in `/run/dropbear/`), `wpasupplicant`, `iw`, `iproute2`, `busybox-static` (`udhcpc`), `/usr/share/udhcpc/default.script`, and `/usr/local/sbin/wifi-up`.
4. **Verified on hardware (Trial 24):** `iw dev wlan0 scan` discovered 2.4 GHz APs (`-33.00 dBm`). `/usr/local/sbin/wifi-up /tmp/wpa_supplicant.conf` (`wpa_supplicant` + `udhcpc`) obtained a DHCP IPv4 lease and default route, and `ping -c 3 1.1.1.1` succeeded with **0% packet loss (`20.814 ms` avg RTT)**. *(Note: add `/usr/sbin` and `/sbin` to `/root/.bashrc` / `/etc/profile` in the next `SUPER` build so `iw` is on `PATH` without exporting it manually.)*
