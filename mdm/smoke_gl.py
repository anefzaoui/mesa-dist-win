"""Draw once with a built opengl32.dll (llvmpipe), off-screen, and print what it says it is.

    python mdm/smoke_gl.py <folder holding opengl32.dll and libgallium_wgl.dll>

Loads that folder's opengl32.dll by its full path (its libgallium_wgl.dll is found beside it),
makes a hidden window, picks a pixel format through Mesa's own wgl functions, makes a context
current, clears to a known colour and reads one pixel back. Prints GL_RENDERER, GL_VERSION and
the time from loading the DLL to the pixel read back; fails if the renderer isn't llvmpipe or the
pixel isn't the colour cleared to. The Python must be the DLL's bitness (x86 for the 32-bit one).
"""

import ctypes
import os
import sys
import time
from ctypes import wintypes as w

GL_VENDOR, GL_RENDERER, GL_VERSION = 0x1F00, 0x1F01, 0x1F02
GL_COLOR_BUFFER_BIT, GL_RGBA, GL_UNSIGNED_BYTE = 0x4000, 0x1908, 0x1401
PFD_DRAW_TO_WINDOW, PFD_SUPPORT_OPENGL, PFD_DOUBLEBUFFER = 0x4, 0x20, 0x1
WS_OVERLAPPEDWINDOW = 0x00CF0000


class PIXELFORMATDESCRIPTOR(ctypes.Structure):
    _fields_ = [
        ("nSize", w.WORD), ("nVersion", w.WORD), ("dwFlags", w.DWORD), ("iPixelType", w.BYTE),
        ("cColorBits", w.BYTE), ("cRedBits", w.BYTE), ("cRedShift", w.BYTE),
        ("cGreenBits", w.BYTE), ("cGreenShift", w.BYTE), ("cBlueBits", w.BYTE),
        ("cBlueShift", w.BYTE), ("cAlphaBits", w.BYTE), ("cAlphaShift", w.BYTE),
        ("cAccumBits", w.BYTE), ("cAccumRedBits", w.BYTE), ("cAccumGreenBits", w.BYTE),
        ("cAccumBlueBits", w.BYTE), ("cAccumAlphaBits", w.BYTE), ("cDepthBits", w.BYTE),
        ("cStencilBits", w.BYTE), ("cAuxBuffers", w.BYTE), ("iLayerType", w.BYTE),
        ("bReserved", w.BYTE), ("dwLayerMask", w.DWORD), ("dwVisibleMask", w.DWORD),
        ("dwDamageMask", w.DWORD),
    ]


def main(folder):
    dll = os.path.join(os.path.abspath(folder), "opengl32.dll")
    start = time.perf_counter()
    gl = ctypes.WinDLL(dll)  # full path: its own folder is searched for libgallium_wgl.dll
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    loaded = ctypes.create_unicode_buffer(32768)
    kernel32.GetModuleFileNameW.argtypes = [w.HMODULE, w.LPWSTR, w.DWORD]
    kernel32.GetModuleFileNameW(w.HMODULE(gl._handle), loaded, 32768)

    user32.CreateWindowExW.restype = w.HWND
    user32.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int,
                                       ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HWND,
                                       w.HMENU, w.HINSTANCE, w.LPVOID]
    user32.GetDC.restype = w.HDC
    user32.GetDC.argtypes = [w.HWND]
    # A window of the system's STATIC class: no window procedure of our own needed. Never shown.
    hwnd = user32.CreateWindowExW(0, "STATIC", "mdm-smoke", WS_OVERLAPPEDWINDOW, 0, 0, 64, 64,
                                  None, None, None, None)
    if not hwnd:
        sys.exit(f"CreateWindowExW failed: {ctypes.get_last_error()}")
    hdc = user32.GetDC(hwnd)

    pfd = PIXELFORMATDESCRIPTOR()
    pfd.nSize, pfd.nVersion = ctypes.sizeof(pfd), 1
    pfd.dwFlags = PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER
    pfd.cColorBits, pfd.cAlphaBits, pfd.cDepthBits = 32, 8, 24
    gl.wglChoosePixelFormat.restype = ctypes.c_int
    gl.wglChoosePixelFormat.argtypes = [w.HDC, ctypes.POINTER(PIXELFORMATDESCRIPTOR)]
    gl.wglSetPixelFormat.restype = w.BOOL
    gl.wglSetPixelFormat.argtypes = [w.HDC, ctypes.c_int, ctypes.POINTER(PIXELFORMATDESCRIPTOR)]
    fmt = gl.wglChoosePixelFormat(hdc, ctypes.byref(pfd))
    if not fmt or not gl.wglSetPixelFormat(hdc, fmt, ctypes.byref(pfd)):
        sys.exit(f"no pixel format (format {fmt})")
    gl.wglCreateContext.restype = w.HANDLE
    gl.wglCreateContext.argtypes = [w.HDC]
    gl.wglMakeCurrent.argtypes = [w.HDC, w.HANDLE]
    ctx = gl.wglCreateContext(hdc)
    if not ctx or not gl.wglMakeCurrent(hdc, ctx):
        sys.exit("no OpenGL context")

    gl.glGetString.restype = ctypes.c_char_p
    gl.glGetString.argtypes = [ctypes.c_uint]
    renderer = (gl.glGetString(GL_RENDERER) or b"").decode()
    version = (gl.glGetString(GL_VERSION) or b"").decode()
    vendor = (gl.glGetString(GL_VENDOR) or b"").decode()
    gl.glClearColor.argtypes = [ctypes.c_float] * 4
    gl.glClearColor(0.0, 1.0, 0.0, 1.0)
    gl.glClear(GL_COLOR_BUFFER_BIT)
    gl.glFinish()
    pixel = (ctypes.c_ubyte * 4)()
    gl.glReadPixels(0, 0, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, pixel)
    elapsed = time.perf_counter() - start

    gl.wglMakeCurrent(None, None)
    gl.wglDeleteContext.argtypes = [w.HANDLE]
    gl.wglDeleteContext(ctx)
    user32.ReleaseDC.argtypes = [w.HWND, w.HDC]
    user32.ReleaseDC(hwnd, hdc)
    user32.DestroyWindow.argtypes = [w.HWND]
    user32.DestroyWindow(hwnd)

    print(f"loaded:   {loaded.value}")
    print(f"vendor:   {vendor}")
    print(f"renderer: {renderer}")
    print(f"version:  {version}")
    print(f"pixel:    {tuple(pixel)}")
    print(f"time:     {elapsed * 1000:.0f} ms from loading the DLL to the pixel read back")
    if os.path.normcase(loaded.value) != os.path.normcase(dll):
        sys.exit("another opengl32.dll was loaded")
    if "llvmpipe" not in renderer:
        sys.exit("the renderer isn't llvmpipe")
    if tuple(pixel) != (0, 255, 0, 255):
        sys.exit("the pixel read back isn't the colour cleared to")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
