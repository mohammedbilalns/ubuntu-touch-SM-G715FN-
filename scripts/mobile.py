#!/usr/bin/env python3
"""A local window for the ARM64 guest. No disk, monitor or network device."""
import os
from pathlib import Path
import select
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
WIDTH, HEIGHT = 540, 1170
FRAME = WIDTH * HEIGHT * 3


class Guest:
    def __init__(self):
        qemu = ROOT / "out/tools/usr/bin/qemu-system-aarch64"
        kernel = ROOT / "out/debian/boot/vmlinuz-6.12.117+deb13-arm64"
        image = ROOT / "out/mobile.cpio.gz"
        if not kernel.is_file() or not image.is_file():
            raise SystemExit("Run ./scripts/fetch.sh vm and ./scripts/mobile.sh first.")
        self.vm = subprocess.Popen([
            qemu if qemu.exists() else shutil.which("qemu-system-aarch64") or "qemu-system-aarch64",
            "-machine", "virt", "-cpu", "cortex-a72", "-m", "768", "-smp", "1",
            "-nodefaults", "-display", "none", "-monitor", "none", "-serial", "none",
            "-nic", "none", "-no-reboot", "-kernel", kernel, "-initrd", image,
            "-append", "console=ttyAMA0 panic=0 loglevel=5",
            "-device", "virtio-serial-pci", "-chardev", "stdio,id=ui,signal=off",
            "-device", "virtserialport,chardev=ui,name=mobile",
        ], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
        self.pending = 1
        self.buffer = bytearray()

    def send(self, event):
        if self.pending < 32:
            self.vm.stdin.write((event + "\n").encode("ascii"))
            self.pending += 1

    def read(self):
        chunk = os.read(self.vm.stdout.fileno(), FRAME - len(self.buffer))
        if not chunk:
            raise RuntimeError("QEMU closed the display channel.")
        self.buffer.extend(chunk)
        if len(self.buffer) == FRAME:
            self.pending -= 1
            pixels = bytes(self.buffer)
            self.buffer.clear()
            return pixels
        return None

    def frame(self, timeout=30):
        deadline = time.monotonic() + timeout
        while select.select([self.vm.stdout], [], [], max(0, deadline-time.monotonic()))[0]:
            pixels = self.read()
            if pixels:
                return pixels
        raise TimeoutError("No complete frame from the ARM64 guest.")

    def close(self):
        self.vm.terminate()
        try:
            self.vm.wait(timeout=4)
        except subprocess.TimeoutExpired:
            self.vm.kill()
            self.vm.wait()
        self.vm.stdin.close()
        self.vm.stdout.close()


def window():
    import tkinter as tk
    from PIL import Image, ImageTk

    root = tk.Tk()
    root.title("Ubuntu in QEMU  ·  Notes clear on exit")
    scale = min(1, (root.winfo_screenheight()-108)/HEIGHT, root.winfo_screenwidth()/WIDTH)
    w, h = int(WIDTH*scale), int(HEIGHT*scale)
    root.geometry(f"{w}x{h}")
    root.resizable(False, False)
    view = tk.Label(root, bg="#11191c", fg="#94efb4", text="Starting Ubuntu in QEMU...",
                    borderwidth=0, highlightthickness=0)
    view.pack(fill="both", expand=True)
    guest = Guest()
    last_frame = time.monotonic()

    def fail(message):
        root.deletefilehandler(guest.vm.stdout)
        view.configure(image="", text=message, wraplength=w-30)
        root.unbind("<KeyPress>")
        view.unbind("<Button-1>")

    def receive(*_):
        nonlocal last_frame
        try:
            pixels = guest.read()
        except RuntimeError as error:
            fail(str(error))
            return
        if pixels:
            last_frame = time.monotonic()
            img = Image.frombytes("RGB", (WIDTH, HEIGHT), pixels)
            view.photo = ImageTk.PhotoImage(img.resize((w, h), Image.Resampling.LANCZOS))
            view.configure(image=view.photo)

    def send(event):
        try:
            guest.send(event)
        except BrokenPipeError:
            fail("QEMU disconnected.")

    def tick():
        if guest.pending and time.monotonic()-last_frame > 45:
            fail("The guest display stopped responding. Close this window to end QEMU.")
            return
        if not guest.pending:
            send("tick")
        root.after(5000, tick)

    def key(event):
        code = {"BackSpace": 8, "Return": 10, "Left": 1, "Right": 2}.get(event.keysym)
        if code or (len(event.char) == 1 and 32 <= ord(event.char) < 127):
            send(f"key {code or ord(event.char)}")

    release = None

    def pointer(event):
        nonlocal release
        x, y = event.x*WIDTH//w, event.y*HEIGHT//h
        send(f"tap {x} {y}")
        if 744 <= y < 1108:
            if release:
                root.after_cancel(release)
            release = root.after(120, lambda: send("tick"))

    root.createfilehandler(guest.vm.stdout, tk.READABLE, receive)
    view.bind("<Button-1>", pointer)
    root.bind("<KeyPress>", key)
    root.after(5000, tick)
    try:
        root.mainloop()
    finally:
        guest.close()


if __name__ == "__main__":
    window()
