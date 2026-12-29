#!/bin/sh
# Called from /scripts/halium after process_bind_mounts with rootmnt as $1.
# Seeds /home/phablet and button-free SM-G715FN Reboot-to-Download Mode helpers
# inside persistent xcover_data (no SUPER re-flash needed).
set -u
R="${1:-/root}"
SD="$R/userdata/system-data/etc/systemd/system"
PH="$R/userdata/user-data/phablet"
ROOT_HOME="$R/userdata/system-data/root"

mkdir -p "$SD/multi-user.target.wants" "$PH/.local/share/applications" "$ROOT_HOME"

# Always clear any stale Download Mode trigger from a previous boot before systemd starts.
rm -f "$PH/.cache/xcover-reboot-download" "$R/run/xcover-reboot-download"

cat > "$SD/xcover-reboot-download.service" <<'UNIT'
[Unit]
Description=SM-G715FN button-free warm reboot to Samsung Download Mode

[Service]
Type=oneshot
ExecStart=/bin/sh -c 'rm -f /run/xcover-reboot-download /home/phablet/.cache/xcover-reboot-download; sync; sleep 1; grep -q androidboot.em.model=SM-G715FN /proc/cmdline || exit 1; rm -f /run/xcover-r; mkfifo /run/xcover-r; (printf "reboot-download\n" > /run/xcover-r &); exec /usr/sbin/usb-diag /run/xcover-r'
UNIT

cat > "$SD/xcover-reboot-download.path" <<'UNIT'
[Unit]
Description=Watch for button-free Download Mode trigger

[Path]
PathExists=/run/xcover-reboot-download
PathExists=/home/phablet/.cache/xcover-reboot-download
Unit=xcover-reboot-download.service

[Install]
WantedBy=multi-user.target
UNIT

ln -sf /etc/systemd/system/xcover-reboot-download.path "$SD/multi-user.target.wants/xcover-reboot-download.path"

cat > "$PH/dl.qml" <<'QML'
import QtQuick 2.12
import QtQuick.Controls 2.12
ApplicationWindow {
    visible: true
    color: "#1a1a2e"
    Column {
        anchors.centerIn: parent
        spacing: 28
        Text {
            text: "Reboot to Download Mode?"
            color: "white"
            font.pixelSize: 28
        }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: 24
            Button {
                text: "Cancel"
                onClicked: Qt.quit()
            }
            Button {
                text: "Reboot Now"
                onClicked: {
                    console.log("XCOVER_DL_YES")
                    Qt.quit()
                }
            }
        }
    }
}
QML

cat > "$PH/reboot-download.sh" <<'SH'
#!/bin/sh
set -eu
grep -q 'androidboot.em.model=SM-G715FN' /proc/cmdline || { echo "Refused: not SM-G715FN"; exit 1; }
if [ -x /usr/bin/qmlscene ] && [ -n "${MIR_SOCKET:-}${WAYLAND_DISPLAY:-}" ]; then
    out=$(QT_QPA_PLATFORM=ubuntumirclient qmlscene "$HOME/dl.qml" 2>&1 || true)
    echo "$out" | grep -q XCOVER_DL_YES || exit 0
else
    printf 'Type YES to reboot SM-G715FN to Samsung Download Mode: '
    read -r ans
    [ "$ans" = "YES" ] || { echo "Cancelled."; exit 0; }
fi
mkdir -p "$HOME/.cache"
sync
touch "$HOME/.cache/xcover-reboot-download"
echo "Trigger sent. Entering Download Mode..."
SH
chmod 755 "$PH/reboot-download.sh"

cat > "$PH/.local/share/applications/xcover-reboot-download.desktop" <<'DESK'
[Desktop Entry]
Type=Application
Name=Download Mode
Comment=Warm-reboot SM-G715FN to Samsung Download Mode (asks confirmation first)
Exec=/home/phablet/reboot-download.sh
Icon=system-reboot
Terminal=false
Categories=System;
DESK
chmod 644 "$PH/.local/share/applications/xcover-reboot-download.desktop"
chown -R 32011:32011 "$PH/.local" "$PH/reboot-download.sh"

cat > "$ROOT_HOME/reboot-download.sh" <<'SH'
#!/bin/sh
set -eu
grep -q 'androidboot.em.model=SM-G715FN' /proc/cmdline || { echo "Refused: not SM-G715FN"; exit 1; }
sync
rm -f /run/xcover-r && mkfifo /run/xcover-r
(printf 'reboot-download\n' > /run/xcover-r &)
exec /usr/sbin/usb-diag /run/xcover-r
SH
chmod 755 "$ROOT_HOME/reboot-download.sh"

# Sync updated SM-G715FN overlay fixes into persistent xcover_data (no SUPER re-flash needed).
if [ -d /opt/xcover-overlay ]; then
	if [ -f /opt/xcover-overlay/10-xcover-mounts.conf ]; then
		mkdir -p "$SD/mount-android-partitions.service.d"
		cp -f /opt/xcover-overlay/10-xcover-mounts.conf "$SD/mount-android-partitions.service.d/10-xcover-mounts.conf"
	fi
	if [ -f /opt/xcover-overlay/xcover-usb-setup.sh ]; then
		cp -f /opt/xcover-overlay/xcover-usb-setup.sh "$ROOT_HOME/xcover-usb-setup.sh"
		chmod 755 "$ROOT_HOME/xcover-usb-setup.sh"
		cat > "$SD/xcover-usb-diag.service" <<'UNIT'
[Unit]
Description=SM-G715FN USB ACM (usb-diag) + RNDIS (qmult=2) safety channel
After=local-fs.target
DefaultDependencies=yes

[Service]
Type=simple
ExecStartPre=/root/xcover-usb-setup.sh
ExecStart=/usr/sbin/usb-diag /dev/ttyGS0
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
UNIT
	fi
	if [ -f /opt/xcover-overlay/70-xcoverpro.rules ]; then
		mkdir -p "$R/userdata/system-data/etc/udev/rules.d"
		cp -f /opt/xcover-overlay/70-xcoverpro.rules "$R/userdata/system-data/etc/udev/rules.d/70-xcoverpro.rules"
		chmod 644 "$R/userdata/system-data/etc/udev/rules.d/70-xcoverpro.rules"
	fi
fi
