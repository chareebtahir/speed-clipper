"""Save a PNG-less BMP of the YouTube Studio window."""
from __future__ import annotations

import ctypes
import struct
import sys
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_studio_upload as ui

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
user32.SetProcessDPIAware()

hwnd = None
for handle, title, _cls in ui._windows():
    if "YouTube Studio" in title and "Google Chrome" in title:
        hwnd = handle
        break
ui.focus(hwnd)
rect = wintypes.RECT()
user32.GetWindowRect(hwnd, ctypes.byref(rect))
width = rect.right - rect.left
height = rect.bottom - rect.top
hdc = user32.GetWindowDC(hwnd)
mem = gdi32.CreateCompatibleDC(hdc)
bmp = gdi32.CreateCompatibleBitmap(hdc, width, height)
gdi32.SelectObject(mem, bmp)
user32.PrintWindow(hwnd, mem, 2)

class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]

info = BITMAPINFOHEADER()
info.biSize = ctypes.sizeof(BITMAPINFOHEADER)
info.biWidth = width
info.biHeight = height
info.biPlanes = 1
info.biBitCount = 32
info.biCompression = 0
buf_size = width * height * 4
bits = ctypes.create_string_buffer(buf_size)
gdi32.GetDIBits(mem, bmp, 0, height, bits, ctypes.byref(info), 0)

# BMP is bottom-up BGRA. Write a 24-bit BMP top-down by flipping rows.
row_stride = ((width * 3 + 3) // 4) * 4
pixels = bytearray()
raw = bits.raw
for y in range(height):
    src_y = height - 1 - y
    row = bytearray()
    for x in range(width):
        i = (src_y * width + x) * 4
        row.extend(raw[i:i + 3])
    row.extend(b"\x00" * (row_stride - width * 3))
    pixels.extend(row)

file_size = 14 + 40 + len(pixels)
header = struct.pack("<2sIHHI", b"BM", file_size, 0, 0, 54)
dib = struct.pack("<IiiHHIIiiII", 40, width, -height, 1, 24, 0, len(pixels), 0, 0, 0, 0)
out = Path(__file__).resolve().parents[1] / "output" / "studio_now.bmp"
out.write_bytes(header + dib + pixels)
gdi32.DeleteObject(bmp)
gdi32.DeleteDC(mem)
user32.ReleaseDC(hwnd, hdc)
print(f"saved {out} {width}x{height}")
