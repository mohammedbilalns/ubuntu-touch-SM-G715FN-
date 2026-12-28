#!/bin/sh
# Keep SM-G715FN USB ACM (usb-diag / button-free reboot-download) + RNDIS (qmult=2)
# available after switching into Ubuntu Touch (broken power button safety net).
set -eu

GADGET_DIR=/config/usb_gadget
LOCAL_IP=10.15.19.82
write() { printf '%s' "$2" >"$1" 2>/dev/null || true; }

mkdir -p /config
mountpoint -q /config 2>/dev/null || mount -t configfs none /config 2>/dev/null || true

UDC="$(ls /sys/class/udc 2>/dev/null | grep -v dummy | head -n 1 || true)"
if [ -n "$UDC" ] && [ -d "$GADGET_DIR" ]; then
    G="$GADGET_DIR/xcover-halium"
    CURRENT_UDC="$(cat "$G/UDC" 2>/dev/null || true)"
    if [ "$CURRENT_UDC" != "$UDC" ]; then
        # Disable any pre-bound gadget so our ACM+RNDIS safety channel owns the UDC.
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

# Wait briefly for rndis0 and bring up static link-local IP if unconfigured.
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
