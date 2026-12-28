// SPDX-License-Identifier: GPL-2.0
#ifndef XCOVER_USB_DIAG_H
#define XCOVER_USB_DIAG_H

// Write one bounded, read-only diagnostic snapshot to fd (no shell, no block opens).
int usb_diag_write_report(int fd, const char *ncm_ifname);

// Serve the allowlisted commands on a gadget serial node (e.g. /dev/ttyGS0).
// Pass NULL when the gadget has no NCM function.
int usb_diag_serve_fd(int fd, const char *ncm_ifname);

#endif
