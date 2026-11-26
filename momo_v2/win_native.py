"""Win32 helpers: WinEventHook tracking, Per-Monitor DPI, Z-order occlusion, fullscreen & taskbar detection."""
from __future__ import annotations

import ctypes as C
import os
from ctypes import wintypes as W
from typing import List, Optional, Tuple


class MONITORINFO(C.Structure):
    _fields_ = [
        ("cbSize", W.DWORD),
        ("rcMonitor", W.RECT),
        ("rcWork", W.RECT),
        ("dwFlags", W.DWORD),
    ]


class APPBARDATA(C.Structure):
    _fields_ = [
        ("cbSize", W.DWORD),
        ("hWnd", W.HWND),
        ("uCallbackMessage", W.UINT),
        ("uEdge", W.UINT),
        ("rc", W.RECT),
        ("lParam", C.c_ssize_t),
    ]


EVENT_SYSTEM_FOREGROUND = 0x0003
EVENT_SYSTEM_MINIMIZESTART = 0x0016
EVENT_OBJECT_DESTROY = 0x8001
EVENT_OBJECT_HIDE = 0x8003
EVENT_OBJECT_LOCATIONCHANGE = 0x800B
WINEVENT_OUTOFCONTEXT = 0x0000
WINEVENT_SKIPOWNPROCESS = 0x0002

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000

ABM_GETSTATE = 0x00000004
ABM_GETTASKBARPOS = 0x00000005
ABS_AUTOHIDE = 0x0000001


def enable_per_monitor_dpi_v2() -> bool:
    """Enable Per-Monitor DPI Awareness V2 on Windows 10/11 before QApplication initializes."""
    if os.name != "nt":
        return False
    try:
        user32 = C.WinDLL("user32", use_last_error=True)
        user32.SetProcessDpiAwarenessContext.argtypes = [C.c_void_p]
        user32.SetProcessDpiAwarenessContext.restype = W.BOOL
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = (HANDLE)-4
        return bool(user32.SetProcessDpiAwarenessContext(C.c_void_p(-4)))
    except Exception:
        return False


def phys_to_logical_rect(
    phys_rect: Tuple[int, int, int, int],
    screens_info: List[Tuple[int, int, int, int, float, int, int]],
    fallback_dpi: float = 1.0,
) -> Tuple[int, int, int, int]:
    """Convert physical Win32 rect to Qt logical coords using per-monitor DPI & negative offsets.

    screens_info items: (mon_phys_l, mon_phys_t, mon_phys_r, mon_phys_b, dpr, scr_log_l, scr_log_t)
    """
    pl, pt, pr, pb = phys_rect
    cx = (pl + pr) // 2
    cy = (pt + pb) // 2
    for ml, mt, mr, mb, dpr, sl, st in screens_info:
        if ml <= cx < mr and mt <= cy < mb:
            d = max(0.5, dpr)
            return (
                round(sl + (pl - ml) / d),
                round(st + (pt - mt) / d),
                round(sl + (pr - ml) / d),
                round(st + (pb - mt) / d),
            )
    d = max(0.5, fallback_dpi)
    return round(pl / d), round(pt / d), round(pr / d), round(pb / d)


class NativeWindows:
    """Win32 native window hooks, DWM bounds, Z-order occlusion, fullscreen & focus control."""

    SKIP_CLASSES = {
        "Progman",
        "WorkerW",
        "Shell_TrayWnd",
        "Shell_SecondaryTrayWnd",
        "Windows.UI.Core.CoreWindow",
        "NotifyIconOverflowWindow",
        "ForegroundStaging",
        "ApplicationManager_DesktopShellWindow",
    }

    def __init__(self):
        if os.name != "nt":
            raise RuntimeError("Windows only")
        self.u = C.WinDLL("user32", use_last_error=True)
        self.d = C.WinDLL("dwmapi", use_last_error=True)
        self.s = C.WinDLL("shell32", use_last_error=True)

        def sig(obj, name, args, rest):
            f = getattr(obj, name)
            f.argtypes = args
            f.restype = rest
            return f

        H = W.HWND
        self.get_window = sig(self.u, "GetWindow", [H, W.UINT], H)
        self.get_fg = sig(self.u, "GetForegroundWindow", [], H)
        self.visible = sig(self.u, "IsWindowVisible", [H], W.BOOL)
        self.iconic = sig(self.u, "IsIconic", [H], W.BOOL)
        self.zoomed = sig(self.u, "IsZoomed", [H], W.BOOL)
        self.is_window = sig(self.u, "IsWindow", [H], W.BOOL)
        self.pid = sig(self.u, "GetWindowThreadProcessId", [H, C.POINTER(W.DWORD)], W.DWORD)
        self.rect = sig(self.u, "GetWindowRect", [H, C.POINTER(W.RECT)], W.BOOL)
        self.dwm = sig(self.d, "DwmGetWindowAttribute", [H, W.DWORD, C.c_void_p, W.DWORD], C.c_long)
        self.getclass = sig(self.u, "GetClassNameW", [H, W.LPWSTR, C.c_int], C.c_int)
        self.get_exstyle = sig(self.u, "GetWindowLongW", [H, C.c_int], C.c_long)
        self.set_exstyle = sig(self.u, "SetWindowLongW", [H, C.c_int, C.c_long], C.c_long)
        self.mon_from_win = sig(self.u, "MonitorFromWindow", [H, W.DWORD], W.HMONITOR)
        self.get_mon_info = sig(self.u, "GetMonitorInfoW", [W.HMONITOR, C.POINTER(MONITORINFO)], W.BOOL)
        self.find_win = sig(self.u, "FindWindowW", [W.LPCWSTR, W.LPCWSTR], H)
        self.get_desktop = sig(self.u, "GetDesktopWindow", [], H)
        self.appbar_msg = sig(self.s, "SHAppBarMessage", [W.DWORD, C.POINTER(APPBARDATA)], C.c_size_t)

        self.hook_type = C.WINFUNCTYPE(None, W.HANDLE, W.DWORD, H, W.LONG, W.LONG, W.DWORD, W.DWORD)
        self.set_hook = sig(
            self.u,
            "SetWinEventHook",
            [W.DWORD, W.DWORD, W.HMODULE, self.hook_type, W.DWORD, W.DWORD, W.DWORD],
            W.HANDLE,
        )
        self.unhook = sig(self.u, "UnhookWinEvent", [W.HANDLE], W.BOOL)

        self.handles: List[W.HANDLE] = []
        self.callback = None
        self.target = 0
        self.dirty = True
        self.foreground_dirty = True

    def watch(self, hwnd: int) -> None:
        self.target = int(hwnd or 0)
        self.dirty = True
        if self.handles:
            return

        @self.hook_type
        def callback(hook, event, ev_hwnd, object_id, child_id, thread, timestamp):
            ihwnd = int(ev_hwnd or 0)
            if event == EVENT_SYSTEM_FOREGROUND:
                self.foreground_dirty = True
            if object_id == 0 and child_id == 0 and ihwnd == self.target:
                self.dirty = True

        self.callback = callback
        flags = WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS
        h1 = self.set_hook(EVENT_OBJECT_DESTROY, EVENT_OBJECT_LOCATIONCHANGE, None, callback, 0, 0, flags)
        h2 = self.set_hook(EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_MINIMIZESTART, None, callback, 0, 0, flags)
        for h in (h1, h2):
            if h:
                self.handles.append(h)

    def close(self) -> None:
        for h in self.handles:
            try:
                self.unhook(h)
            except Exception:
                pass
        self.handles.clear()
        self.callback = None

    def apply_non_activating_style(self, hwnd: int) -> None:
        if not hwnd:
            return
        try:
            cur = self.get_exstyle(W.HWND(hwnd), GWL_EXSTYLE)
            self.set_exstyle(W.HWND(hwnd), GWL_EXSTYLE, cur | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)
        except Exception:
            pass

    def set_transparent_input(self, hwnd: int, enabled: bool) -> None:
        if not hwnd:
            return
        try:
            cur = self.get_exstyle(W.HWND(hwnd), GWL_EXSTYLE)
            nxt = (cur | WS_EX_TRANSPARENT) if enabled else (cur & ~WS_EX_TRANSPARENT)
            self.set_exstyle(W.HWND(hwnd), GWL_EXSTYLE, nxt)
        except Exception:
            pass

    def bounds(self, hwnd: int) -> Optional[Tuple[int, int, int, int]]:
        h = W.HWND(hwnd)
        if not hwnd or not self.is_window(h) or not self.visible(h) or self.iconic(h):
            return None
        cloaked = W.DWORD()
        if self.dwm(h, 14, C.byref(cloaked), C.sizeof(cloaked)) == 0 and cloaked.value:
            return None
        r = W.RECT()
        if self.dwm(h, 9, C.byref(r), C.sizeof(r)) != 0 and not self.rect(h, C.byref(r)):
            return None
        if r.right <= r.left or r.bottom <= r.top:
            return None
        return r.left, r.top, r.right, r.bottom

    def is_foreground_fullscreen(self) -> bool:
        fg = self.get_fg()
        if not fg or not self.visible(fg) or self.iconic(fg):
            return False
        pid = W.DWORD()
        self.pid(fg, C.byref(pid))
        if pid.value == os.getpid():
            return False
        buf = C.create_unicode_buffer(256)
        self.getclass(fg, buf, len(buf))
        if buf.value in self.SKIP_CLASSES:
            return False
        r = W.RECT()
        if not self.rect(fg, C.byref(r)):
            return False
        hmon = self.mon_from_win(fg, 2)
        if not hmon:
            return False
        mi = MONITORINFO()
        mi.cbSize = C.sizeof(mi)
        if not self.get_mon_info(hmon, C.byref(mi)):
            return False
        mr = mi.rcMonitor
        return (
            r.left <= mr.left + 2
            and r.top <= mr.top + 2
            and r.right >= mr.right - 2
            and r.bottom >= mr.bottom - 2
        )

    def get_taskbar_info(self) -> Optional[dict]:
        abd = APPBARDATA()
        abd.cbSize = C.sizeof(abd)
        tray = self.find_win("Shell_TrayWnd", None)
        if tray:
            abd.hWnd = tray
        state = self.appbar_msg(ABM_GETSTATE, C.byref(abd))
        if self.appbar_msg(ABM_GETTASKBARPOS, C.byref(abd)):
            edges = {0: "left", 1: "top", 2: "right", 3: "bottom"}
            return {
                "edge": edges.get(int(abd.uEdge), "bottom"),
                "rect": (abd.rc.left, abd.rc.top, abd.rc.right, abd.rc.bottom),
                "autohide": bool(state & ABS_AUTOHIDE),
            }
        # Fallback to primary monitor work-area diff when Shell_TrayWnd / ABM_GETTASKBARPOS is unavailable
        hmon = self.mon_from_win(self.get_desktop(), 1)
        mi = MONITORINFO()
        mi.cbSize = C.sizeof(mi)
        if hmon and self.get_mon_info(hmon, C.byref(mi)):
            mr, wr = mi.rcMonitor, mi.rcWork
            if mr.bottom > wr.bottom:
                return {"edge": "bottom", "rect": (mr.left, wr.bottom, mr.right, mr.bottom), "autohide": False}
            if wr.top > mr.top:
                return {"edge": "top", "rect": (mr.left, mr.top, mr.right, wr.top), "autohide": False}
            if wr.left > mr.left:
                return {"edge": "left", "rect": (mr.left, mr.top, wr.left, mr.bottom), "autohide": False}
            if mr.right > wr.right:
                return {"edge": "right", "rect": (wr.right, mr.top, mr.right, mr.bottom), "autohide": False}
        return None

    def higher_rects(
        self,
        hwnd: int,
        screens_info: Optional[List[Tuple[int, int, int, int, float, int, int]] | float] = None,
        fallback_dpi: float = 1.0,
        max_windows: int = 96,
    ) -> List[Tuple[int, int, int, int]]:
        """Conservative rectangular occlusion for windows above the host HWND in Z-order."""
        if isinstance(screens_info, (int, float)):
            fallback_dpi = float(screens_info)
            screens_info = None
        if not hwnd or not self.is_window(W.HWND(hwnd)):
            return []
        result: List[Tuple[int, int, int, int]] = []
        seen = set()
        cur = W.HWND(hwnd)
        own_pid = os.getpid()
        for _ in range(max_windows):
            cur = self.get_window(cur, 3)  # GW_HWNDPREV
            if not cur:
                break
            icur = int(cur)
            if icur in seen:
                break
            seen.add(icur)
            pid = W.DWORD()
            self.pid(cur, C.byref(pid))
            if pid.value == own_pid:
                continue
            ex = self.get_exstyle(cur, GWL_EXSTYLE)
            if ex & (WS_EX_TOOLWINDOW | WS_EX_TRANSPARENT):
                continue
            buf = C.create_unicode_buffer(256)
            self.getclass(cur, buf, len(buf))
            if buf.value in self.SKIP_CLASSES:
                continue
            rect = self.bounds(icur)
            if rect:
                if screens_info:
                    result.append(phys_to_logical_rect(rect, screens_info, fallback_dpi))
                else:
                    d = max(0.1, fallback_dpi)
                    result.append(tuple(round(x / d) for x in rect))
        return result
