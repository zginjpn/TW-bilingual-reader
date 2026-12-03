"""Windows の「ファイルをドラッグ＆ドロップ」を受け取る小さなヘルパー。

tkinter 単体にはファイル D&D の API がないため、Windows の
WM_DROPFILES を ctypes で受け取る。tkinterdnd2 などの追加ライブラリは
不要。Windows 以外では何もしない（None を返す）。
"""

from __future__ import annotations

import ctypes
import sys

WM_DROPFILES = 0x0233
GWLP_WNDPROC = -4

if sys.platform == "win32":
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _shell32 = ctypes.WinDLL("shell32", use_last_error=True)

    _LONG_PTR = ctypes.c_ssize_t
    _WNDPROC = ctypes.WINFUNCTYPE(
        _LONG_PTR, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
    )

    _user32.SetWindowLongPtrW.argtypes = [
        wintypes.HWND, ctypes.c_int, ctypes.c_void_p,
    ]
    _user32.SetWindowLongPtrW.restype = ctypes.c_void_p
    _user32.CallWindowProcW.argtypes = [
        ctypes.c_void_p, wintypes.HWND, wintypes.UINT,
        wintypes.WPARAM, wintypes.LPARAM,
    ]
    _user32.CallWindowProcW.restype = _LONG_PTR
    _user32.DefWindowProcW.argtypes = [
        wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
    ]
    _user32.DefWindowProcW.restype = _LONG_PTR

    _shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
    _shell32.DragAcceptFiles.restype = None
    _shell32.DragQueryFileW.argtypes = [
        ctypes.c_void_p, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT,
    ]
    _shell32.DragQueryFileW.restype = wintypes.UINT
    _shell32.DragQueryPoint.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(wintypes.POINT),
    ]
    _shell32.DragQueryPoint.restype = wintypes.BOOL
    _shell32.DragFinish.argtypes = [ctypes.c_void_p]
    _shell32.DragFinish.restype = None


class _FileDropTarget:
    """1 つの tkinter ウィンドウをファイルのドロップ先にする。"""

    def __init__(self, widget, callback):
        self.widget = widget
        self.callback = callback
        self.hwnd = int(widget.winfo_id())
        self._proc = _WNDPROC(self._wndproc)
        self._old_proc = _user32.SetWindowLongPtrW(
            self.hwnd, GWLP_WNDPROC,
            ctypes.cast(self._proc, ctypes.c_void_p),
        )
        if not self._old_proc:
            raise OSError("SetWindowLongPtrW failed")
        _shell32.DragAcceptFiles(self.hwnd, True)

    def _read_paths(self, hdrop) -> list[str]:
        count = int(_shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0))
        paths = []
        for i in range(max(0, count)):
            need = int(_shell32.DragQueryFileW(hdrop, i, None, 0))
            if need <= 0:
                continue
            buf = ctypes.create_unicode_buffer(need + 1)
            _shell32.DragQueryFileW(hdrop, i, buf, need + 1)
            if buf.value:
                paths.append(buf.value)
        return paths

    def _wndproc(self, hwnd, msg, wparam, lparam):
        if msg == WM_DROPFILES:
            paths = []
            x = y = 0
            try:
                paths = self._read_paths(wparam)
                point = wintypes.POINT()
                if _shell32.DragQueryPoint(wparam, ctypes.byref(point)):
                    x, y = int(point.x), int(point.y)
            except Exception:
                paths = []
            finally:
                try:
                    _shell32.DragFinish(wparam)
                except Exception:
                    pass
            if paths:
                # WndProc の中から Tk を直接触らず、イベントループに戻してから処理する。
                try:
                    self.widget.after(
                        0, lambda p=list(paths), px=x, py=y:
                        self._dispatch(p, px, py)
                    )
                except Exception:
                    pass
            return 0
        if self._old_proc:
            return _user32.CallWindowProcW(
                self._old_proc, hwnd, msg, wparam, lparam
            )
        return _user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _dispatch(self, paths, x, y):
        try:
            if not self.widget.winfo_exists():
                return
            self.callback(paths, x, y, self.widget)
        except Exception:
            # ドロップ処理の失敗でアプリを止めない。
            pass


def enable_file_drop(widget, callback):
    """widget をファイルのドロップ先にする。

    callback(paths, x, y, widget) が Tk のイベントループ内で呼ばれる。
    Windows 以外や失敗時は None を返す。
    """
    if sys.platform != "win32":
        return None
    try:
        widget.update_idletasks()
        return _FileDropTarget(widget, callback)
    except Exception:
        return None
