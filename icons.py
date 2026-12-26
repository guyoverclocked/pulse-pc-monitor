"""Read Windows executable icons in a bounded background queue."""

import ctypes as c
import io
import os
import queue
import secrets
import threading
from ctypes import wintypes as w

paths = {}
images = {}
tasks = queue.Queue(300)


def register(path):
    if (
        not path
        or os.name != "nt"
        or not path.lower().endswith(".exe")
        or path.startswith("\\\\")
    ):
        return None
    if path not in paths and len(paths) < 512:
        key = secrets.token_hex(8)
        try:
            tasks.put_nowait((key, path))
            paths[path] = key
        except queue.Full:
            return None
    key = paths.get(path)
    return key if key in images else None


def extract(path):
    from PIL import Image

    gdi, user, shell = c.windll.gdi32, c.windll.user32, c.windll.shell32
    for f in (gdi.CreateCompatibleDC, gdi.CreateDIBSection, gdi.SelectObject):
        f.restype = w.HANDLE
    icon = w.HICON()
    if (
        shell.ExtractIconExW(c.c_wchar_p(path), 0, c.byref(icon), None, 1) != 1
        or not icon.value
    ):
        return
    dc = w.HDC(gdi.CreateCompatibleDC(None))
    header = (c.c_int32 * 10)(40, 32, -32, 1 + (32 << 16), 0, 4096, 0, 0, 0, 0)
    bits = c.c_void_p()
    bmp = w.HBITMAP(
        gdi.CreateDIBSection(dc, c.byref(header), 0, c.byref(bits), None, 0)
    )
    try:
        if not bits.value:
            return
        prev = w.HANDLE(gdi.SelectObject(dc, bmp))
        ok = user.DrawIconEx(dc, 0, 0, icon, 32, 32, 0, None, 3)
        gdi.GdiFlush()
        gdi.SelectObject(dc, prev)
        if not ok:
            return
        img = Image.frombytes("RGBA", (32, 32), c.string_at(bits, 4096), "raw", "BGRA")
        if not img.getbbox():
            return
        out = io.BytesIO()
        img.save(out, "PNG")
        return out.getvalue()
    finally:
        gdi.DeleteObject(bmp)
        gdi.DeleteDC(dc)
        user.DestroyIcon(icon)


def worker():
    while True:
        key, path = tasks.get()
        try:
            data = extract(path)
            if data:
                images[key] = data
        except (OSError, ValueError, ImportError, AttributeError):
            pass


def start():
    if os.name == "nt":
        threading.Thread(target=worker, daemon=True).start()
