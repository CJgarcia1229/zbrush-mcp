"""Capture the ZBrush document or its window. Never fall back to the whole desktop."""

import sys
from io import BytesIO

from PIL import Image

from client import call, health
from paths import EXCHANGE, path_for


def canvas_image():
    from pathlib import Path
    from tempfile import TemporaryDirectory

    # ZBrush can leave the OS window showing an old frame after a scripted edit.
    # Ask the UI thread for the composited document, even when unfocused.
    with TemporaryDirectory(dir=EXCHANGE) as folder:
        file, target = path_for(Path(folder) / "canvas.psd", {".psd"}, output=True)
        call("canvas", file=target)
        with Image.open(file, formats=["PSD"]) as document:
            return document.convert("RGB")


def capture(width, source="canvas"):
    import os

    if os.getenv("ZBMCP_ALLOW_VIEWPORT") != "1":
        raise RuntimeError("Window capture is disabled for privacy.")
    if source == "canvas":
        img = canvas_image()
    elif source == "window":
        pid = health()["pid"]
        img = windows_image(pid) if sys.platform == "win32" else x11_image()
    else:
        raise ValueError("Unknown capture source")
    img.thumbnail((width, width * 2))
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def windows_image(pid):
    import ctypes as ct
    from ctypes import wintypes as wt
    from pathlib import Path

    from PIL import ImageGrab

    user = ct.WinDLL("user32", use_last_error=True)
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = (wt.DWORD, wt.BOOL, wt.DWORD)
    kernel.OpenProcess.restype = wt.HANDLE
    kernel.CloseHandle.argtypes = (wt.HANDLE,)
    kernel.QueryFullProcessImageNameW.argtypes = (
        wt.HANDLE,
        wt.DWORD,
        wt.LPWSTR,
        ct.POINTER(wt.DWORD),
    )
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        raise ct.WinError(ct.get_last_error())
    try:
        buf = ct.create_unicode_buffer(32768)
        length = wt.DWORD(len(buf))
        if not kernel.QueryFullProcessImageNameW(handle, 0, buf, ct.byref(length)):
            raise ct.WinError(ct.get_last_error())
        if Path(buf.value).name.lower() != "zbrush.exe":
            raise RuntimeError("The bridge process is not ZBrush")
    finally:
        kernel.CloseHandle(handle)
    user.GetWindowThreadProcessId.argtypes = (wt.HWND, ct.POINTER(wt.DWORD))
    user.GetWindowRect.argtypes = (wt.HWND, ct.POINTER(wt.RECT))
    user.IsWindowVisible.argtypes = (wt.HWND,)
    user.IsIconic.argtypes = (wt.HWND,)
    candidates = []

    @ct.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def visit(hwnd, _):
        owner = wt.DWORD()
        user.GetWindowThreadProcessId(hwnd, ct.byref(owner))
        if (
            owner.value == pid
            and user.IsWindowVisible(hwnd)
            and not user.IsIconic(hwnd)
        ):
            rect = wt.RECT()
            if (
                user.GetWindowRect(hwnd, ct.byref(rect))
                and rect.right - rect.left >= 960
                and rect.bottom - rect.top >= 600
            ):
                candidates.append(hwnd)
        return True

    if not user.EnumWindows(visit, 0):
        raise ct.WinError(ct.get_last_error())
    if len(candidates) != 1:
        raise RuntimeError("Expected one visible ZBrush window at least 960 x 600")
    return ImageGrab.grab(window=candidates[0])


def x11_image():
    from Xlib import X, display

    d = display.Display()
    try:
        windows = []
        root = d.screen().root
        for w in root.query_tree().children:
            cl = w.get_wm_class()
            if (
                cl
                and cl[-1].lower() == "zbrush.exe"
                and w.get_attributes().map_state == X.IsViewable
            ):
                g = w.get_geometry()
                if g.width >= 960 and g.height >= 600:
                    windows.append((w, g))
        if len(windows) != 1:
            raise RuntimeError(
                f"Expected one mapped ZBrush window, found {len(windows)}"
            )
        w, g = windows[0]
        data = w.get_image(0, 0, g.width, g.height, X.ZPixmap, 0xFFFFFFFF)
        img = Image.frombytes("RGB", (g.width, g.height), data.data, "raw", "BGRX")
        return img
    finally:
        d.close()
