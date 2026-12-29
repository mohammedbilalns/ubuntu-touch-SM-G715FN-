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

# Temporarily disable the .path watcher while diagnosing the boot-to-Download-Mode loop;
# keep /root/reboot-download.sh and /dev/ttyACM0 (--reboot-download) available for button-free entry.
rm -f "$PH/.cache/xcover-reboot-download" "$R/run/xcover-reboot-download" \
      "$SD/multi-user.target.wants/xcover-reboot-download.path" \
      "$SD/xcover-reboot-download.path" \
      "$SD/xcover-reboot-download.service"
if [ -d "$R/etc/systemd/system" ]; then
    rm -f "$R/etc/systemd/system/multi-user.target.wants/xcover-reboot-download.path" \
          "$R/etc/systemd/system/xcover-reboot-download.path" \
          "$R/etc/systemd/system/xcover-reboot-download.service"
fi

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
sync
python3 -c 'import socket; s=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM); s.connect("/run/xcover-dl.sock"); s.sendall(b"XCOVER_REBOOT_DOWNLOAD_CONFIRMED\n"); print(s.recv(64).decode().strip())'
echo "Entering Download Mode..."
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
	if [ -f /opt/xcover-overlay/override.conf ]; then
		mkdir -p "$SD/lxc-android-config.service.d"
		cp -f /opt/xcover-overlay/override.conf "$SD/lxc-android-config.service.d/override.conf"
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
	if [ -f /opt/xcover-overlay/halium.yaml ]; then
		cp -f /opt/xcover-overlay/halium.yaml "$ROOT_HOME/halium.yaml"
		chmod 644 "$ROOT_HOME/halium.yaml"
		# Bind-mount into /etc/deviceinfo/devices/halium.yaml so Lomiri and ofonod-wrapper see it.
		if [ -f "$R/etc/deviceinfo/devices/halium.yaml" ]; then
			mount -o bind "$ROOT_HOME/halium.yaml" "$R/etc/deviceinfo/devices/halium.yaml" 2>/dev/null || true
		fi
	fi
	# Unclip the top-right clock (AM) from the SM-G715FN rounded corner on Lomiri 0.5.0 (24.04-1.x),
	# which does not yet read DisplayCutoutsCollapsed.
	if [ -f "$R/usr/share/lomiri/Panel/PanelBar.qml" ]; then
		if [ ! -f "$ROOT_HOME/PanelBar.qml" ] || ! grep -q "rightMargin" "$ROOT_HOME/PanelBar.qml"; then
			cp -f "$R/usr/share/lomiri/Panel/PanelBar.qml" "$ROOT_HOME/PanelBar.qml"
			sed -i '/id: rowContainer/{n;s|anchors.fill: parent|anchors.fill: parent\n        anchors.rightMargin: expanded ? 0 : units.gu(2.5)|}' "$ROOT_HOME/PanelBar.qml"
		fi
		mkdir -p "$SD/lightdm.service.d"
		cat > "$SD/lightdm.service.d/10-xcover-panel.conf" <<'UNIT'
[Service]
ExecStartPre=-/bin/sh -c '[ -f /root/PanelBar.qml ] && [ -f /usr/share/lomiri/Panel/PanelBar.qml ] && (mountpoint -q /usr/share/lomiri/Panel/PanelBar.qml || mount -o bind /root/PanelBar.qml /usr/share/lomiri/Panel/PanelBar.qml); true'
UNIT
	fi
	if [ -f /opt/xcover-overlay/binder.conf ]; then
		mkdir -p "$ROOT_HOME/ofono" "$SD/ofono.service.d"
		cp -f /opt/xcover-overlay/binder.conf "$ROOT_HOME/ofono/binder.conf"
		chmod 644 "$ROOT_HOME/ofono/binder.conf"
		cat > "$SD/ofono.service.d/10-xcover-binder.conf" <<'UNIT'
[Service]
ExecStartPre=-/bin/sh -c '[ -f /root/halium.yaml ] && [ -f /etc/deviceinfo/devices/halium.yaml ] && (mountpoint -q /etc/deviceinfo/devices/halium.yaml || mount -o bind /root/halium.yaml /etc/deviceinfo/devices/halium.yaml); true'
ExecStartPre=-/bin/sh -c '[ -f /root/ofono/binder.conf ] && ! mountpoint -q /etc/ofono && { cp -rn /etc/ofono/. /root/ofono/ 2>/dev/null || true; mount -o bind /root/ofono /etc/ofono; }; true'
UNIT
	fi
	if [ -f /opt/xcover-overlay/xcover-power-key.py ]; then
		cp -f /opt/xcover-overlay/xcover-power-key.py "$ROOT_HOME/xcover-power-key.py"
		chmod 755 "$ROOT_HOME/xcover-power-key.py"
		cat > "$SD/xcover-power-key.service" <<'UNIT'
[Unit]
Description=Map SM-G715FN XCover button (KEY_HOT) to virtual KEY_POWER
After=systemd-udevd.service local-fs.target
ConditionPathExists=/dev/uinput

[Service]
Type=simple
ExecStart=/usr/bin/python3 /root/xcover-power-key.py --codes 252
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
UNIT
		ln -sf ../xcover-power-key.service "$SD/multi-user.target.wants/xcover-power-key.service"
	fi
	if [ -f /opt/xcover-overlay/xcover-dl-daemon.py ]; then
		cp -f /opt/xcover-overlay/xcover-dl-daemon.py "$ROOT_HOME/xcover-dl-daemon.py"
		chmod 755 "$ROOT_HOME/xcover-dl-daemon.py"
		cat > "$SD/xcover-dl-daemon.service" <<'UNIT'
[Unit]
Description=SM-G715FN pure-RAM Download Mode Unix socket daemon
After=local-fs.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 /root/xcover-dl-daemon.py
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
UNIT
		ln -sf ../xcover-dl-daemon.service "$SD/multi-user.target.wants/xcover-dl-daemon.service"
	fi
	if [ -f /opt/xcover-overlay/xcover-gnss-ready.service ]; then
		cp -f /opt/xcover-overlay/xcover-gnss-ready.service "$SD/xcover-gnss-ready.service"
		chmod 644 "$SD/xcover-gnss-ready.service"
		ln -sf ../xcover-gnss-ready.service "$SD/multi-user.target.wants/xcover-gnss-ready.service"
	fi
	if [ -f /opt/xcover-overlay/99-xcover-wifi.conf ]; then
		mkdir -p "$SD/NetworkManager.service.d"
		# The old BOOT seeds 10-xcover-wifi.conf and /root/nm-conf.d on
		# every boot. Keep the live repair separate until BOOT is upgraded.
		rm -f "$SD/NetworkManager.service.d/10-xcover-wifi.conf"
		cp -f /opt/xcover-overlay/99-xcover-wifi.conf "$ROOT_HOME/99-xcover-wifi.conf"
		chmod 644 "$ROOT_HOME/99-xcover-wifi.conf"
		# NetworkManager lacks CAP_SYS_ADMIN and sees /root read-only.
		# Install its per-boot config into writable /run before the daemon starts.
		cat > "$SD/NetworkManager.service.d/20-xcover-wifi.conf" <<'UNIT'
[Service]
ExecStartPre=/usr/bin/install -D -m 0644 /root/99-xcover-wifi.conf /run/NetworkManager/conf.d/99-xcover-wifi.conf
# The running indicator loses its AP list when NM replaces its D-Bus objects.
# Refresh only an existing session. Never start Lomiri or block NM on the UI.
ExecStartPost=-/bin/sh -c 'if [ -S /run/user/32011/bus ]; then /usr/bin/systemctl --user --machine=phablet@.host --no-block try-restart lomiri-indicator-network.service; fi'
UNIT
	fi
	if [ -f /opt/xcover-overlay/init.disabled.rc ]; then
		cp -f /opt/xcover-overlay/init.disabled.rc "$ROOT_HOME/init.disabled.rc"
		chmod 644 "$ROOT_HOME/init.disabled.rc"
	fi
fi
