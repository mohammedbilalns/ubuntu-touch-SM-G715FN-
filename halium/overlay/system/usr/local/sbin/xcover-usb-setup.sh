#!/bin/sh
# Keep SM-G715FN USB ACM (usb-diag / button-free reboot-download) + RNDIS (qmult=2)
# available after switching into Ubuntu Touch (broken power button safety net).
set -eu

LOCAL_IP=10.15.19.82
write() { printf '%s' "$2" >"$1" 2>/dev/null || true; }

# Ubuntu Touch rootfs is read-only without /config; use /sys/kernel/config (or /android/config).
CFG_ROOT=""
for c in /sys/kernel/config /android/config /config; do
    if [ -d "$c" ]; then
        CFG_ROOT="$c"
        break
    fi
done
[ -n "$CFG_ROOT" ] || exit 1
mountpoint -q "$CFG_ROOT" 2>/dev/null || mount -t configfs none "$CFG_ROOT" 2>/dev/null || true
GADGET_DIR="$CFG_ROOT/usb_gadget"

UDC="$(ls /sys/class/udc 2>/dev/null | grep -v dummy | head -n 1 || true)"
if [ -n "$UDC" ] && [ -d "$GADGET_DIR" ]; then
    G="$GADGET_DIR/xcover-halium"
    CURRENT_UDC="$(cat "$G/UDC" 2>/dev/null || true)"
    if [ "$CURRENT_UDC" != "$UDC" ]; then
        for other in "$GADGET_DIR"/*; do
            [ -d "$other" ] && [ "$other" != "$G" ] && [ -f "$other/UDC" ] && write "$other/UDC" ""
        done
        mkdir -p "$G/strings/0x409" "$G/configs/c.1/strings/0x409" \
            "$G/functions/acm.usb0" "$G/functions/rndis.usb0"
        write "$G/idVendor" "0x0525"
        write "$G/idProduct" "0xa4aa"
        write "$G/bDeviceClass" "0xef"
        write "$G/bDeviceSubClass" "0x02"
        write "$G/bDeviceProtocol" "0x01"
        write "$G/strings/0x409/manufacturer" "Halium"
        write "$G/strings/0x409/product" "XCover Pro Ubuntu Touch"
        write "$G/configs/c.1/strings/0x409/configuration" "acm+rndis"
        # SM-G715FN Exynos 4.14 TX deadlock fix: write qmult=2 before symlinking.
        write "$G/functions/rndis.usb0/qmult" "2"
        [ -e "$G/configs/c.1/acm.usb0" ] || ln -s "$G/functions/acm.usb0" "$G/configs/c.1/acm.usb0"
        [ -e "$G/configs/c.1/rndis.usb0" ] || ln -s "$G/functions/rndis.usb0" "$G/configs/c.1/rndis.usb0"
        write "$G/UDC" "$UDC"
    fi
fi

i=0
while [ "$i" -lt 10 ]; do
    for n in rndis0 usb0; do
        if ip link show "$n" >/dev/null 2>&1; then
            ip addr show dev "$n" | grep -q "inet ${LOCAL_IP}/" || \
                ip addr add "${LOCAL_IP}/24" dev "$n" 2>/dev/null || true
            ip link set "$n" up 2>/dev/null || true
            exit 0
        fi
    done
    i=$((i + 1))
    sleep 1
done
exit 0
