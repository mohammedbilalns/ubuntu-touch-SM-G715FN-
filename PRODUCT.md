# Product

<!-- impeccable:product-schema 1 -->

## Platform

Native ARM64 Linux

## Users

The Galaxy XCover Pro owner testing a Linux interface without risking the handset.

## Product Purpose

Write, reopen and edit a note with touch input during one Linux session.

## Operating Context

Ubuntu Base runs in RAM on a QEMU virt machine. The host supplies a window and pointer. The handset has a broken power button.

## Capabilities and Constraints

No persistent storage, Android userspace, phone connection or automatic restart. The `mobile` prototype remains QEMU-only (a separate compact diagnostic image confirmed Linux startup, display, touch and USB CDC ACM on the SM-G715FN in Trial 4).

## Evidence on Hand

See LINUX-BOOT-PLAN.md for physical trial results and linux/boot-status.c for the diagnostic interface.

## Product Principles

- Make the lifetime of a note clear before entry.
- Keep common actions reachable with touch alone.
- Distinguish guest measurements from handset evidence.
