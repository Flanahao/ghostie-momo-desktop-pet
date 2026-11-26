from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import os
from dataclasses import dataclass
from typing import List, Optional, Tuple

from PySide6.QtCore import QRect
from PySide6.QtGui import QGuiApplication

from momo_v2.win_native import MONITORINFO, phys_to_logical_rect


@dataclass
class PlatformSurface:
    """Represents a horizontal walkable surface (window top edge or taskbar)."""

    left: int
    right: int
    y: int
    kind: str  # "taskbar" | "window"
    hwnd: int = 0
    title: str = ""
    win_bottom: int = 0

    @property
    def width(self) -> int:
        return self.right - self.left


GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14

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

user32 = ctypes.windll.user32
dwmapi = ctypes.windll.dwmapi

WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
MONENUMPROC = ctypes.WINFUNCTYPE(
    wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM
)


def get_dpi_scale(screen=None) -> float:
    """Compute the ratio between Win32 physical pixels and Qt logical pixels."""
    if screen is None:
        screen = QGuiApplication.primaryScreen()
    if screen is None:
        return 1.0
    try:
        phys_w = user32.GetSystemMetrics(0)
        logical_w = screen.geometry().width()
        if phys_w > 0 and logical_w > 0:
            ratio = phys_w / float(logical_w)
            if 0.75 <= ratio <= 4.0:
                return ratio
    except Exception:
        pass
    dpr = float(screen.devicePixelRatio())
    return dpr if dpr > 0 else 1.0


def collect_screens_info() -> List[Tuple[int, int, int, int, float, int, int]]:
    """Collect per-monitor physical rects matched to Qt logical screen positions and DPR."""
    qt_screens = QGuiApplication.screens()
    if not qt_screens:
        return []

    mon_rects: List[Tuple[int, int, int, int]] = []

    def mon_cb(hmon, _hdc, _lprect, _lparam) -> bool:
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(mi)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            r = mi.rcMonitor
            mon_rects.append((r.left, r.top, r.right, r.bottom))
        return True

    user32.EnumDisplayMonitors(0, 0, MONENUMPROC(mon_cb), 0)

    info: List[Tuple[int, int, int, int, float, int, int]] = []
    for idx, scr in enumerate(qt_screens):
        g = scr.geometry()
        dpr = float(scr.devicePixelRatio()) or 1.0
        if idx < len(mon_rects):
            ml, mt, mr, mb = mon_rects[idx]
            # Derive effective ratio from monitor physical width vs Qt logical width
            eff_dpr = (mr - ml) / float(g.width()) if g.width() > 0 else dpr
            if 0.75 <= eff_dpr <= 4.0:
                dpr = eff_dpr
            info.append((ml, mt, mr, mb, dpr, g.left(), g.top()))
        else:
            info.append(
                (
                    round(g.left() * dpr),
                    round(g.top() * dpr),
                    round(g.right() * dpr),
                    round(g.bottom() * dpr),
                    dpr,
                    g.left(),
                    g.top(),
                )
            )
    return info


def _get_visual_rect(hwnd: int) -> Optional[Tuple[int, int, int, int]]:
    rect = wintypes.RECT()
    hr = dwmapi.DwmGetWindowAttribute(
        wintypes.HWND(hwnd),
        wintypes.DWORD(DWMWA_EXTENDED_FRAME_BOUNDS),
        ctypes.byref(rect),
        ctypes.sizeof(rect),
    )
    if hr != 0:
        if not user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rect)):
            return None
    return rect.left, rect.top, rect.right, rect.bottom


def _is_cloaked(hwnd: int) -> bool:
    cloaked = ctypes.c_int(0)
    hr = dwmapi.DwmGetWindowAttribute(
        wintypes.HWND(hwnd),
        wintypes.DWORD(DWMWA_CLOAKED),
        ctypes.byref(cloaked),
        ctypes.sizeof(cloaked),
    )
    return hr == 0 and cloaked.value != 0


def _get_class_name(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(wintypes.HWND(hwnd), buf, 256)
    return buf.value


def _get_window_title(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(wintypes.HWND(hwnd))
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(wintypes.HWND(hwnd), buf, length + 1)
    return buf.value.strip()


def _subtract_occluded_segments(
    left: int,
    right: int,
    y: int,
    occluders: List[Tuple[int, int, int, int]],
) -> List[Tuple[int, int]]:
    segments = [(left, right)]
    probe_y = y + 4
    for ox1, oy1, ox2, oy2 in occluders:
        if not (oy1 <= probe_y <= oy2 or oy1 <= y <= oy2):
            continue
        next_segments: List[Tuple[int, int]] = []
        for s_l, s_r in segments:
            if ox2 <= s_l or ox1 >= s_r:
                next_segments.append((s_l, s_r))
            else:
                if ox1 > s_l:
                    next_segments.append((s_l, ox1))
                if ox2 < s_r:
                    next_segments.append((ox2, s_r))
        segments = next_segments
        if not segments:
            break
    return segments


class WindowTracker:
    """Tracks desktop taskbar surface and visible unoccluded window top edges with per-monitor DPI."""

    def __init__(self) -> None:
        self._own_pid = os.getpid()

    def get_work_area(self, at_point: Optional[Tuple[int, int]] = None) -> QRect:
        if at_point is not None:
            for scr in QGuiApplication.screens():
                if scr.geometry().contains(at_point[0], at_point[1]):
                    return scr.availableGeometry()
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            return screen.availableGeometry()
        return QRect(0, 0, 1920, 1040)

    def get_virtual_bounds(self) -> QRect:
        screens = QGuiApplication.screens()
        if not screens:
            return QRect(0, 0, 1920, 1040)
        rect = screens[0].availableGeometry()
        for s in screens[1:]:
            rect = rect.united(s.availableGeometry())
        return rect

    def get_dpi_scale(self) -> float:
        return get_dpi_scale(QGuiApplication.primaryScreen())

    def get_screens_info(self) -> List[Tuple[int, int, int, int, float, int, int]]:
        return collect_screens_info()

    def get_window_logical_rect(
        self,
        hwnd: int,
        screens_info: Optional[List[Tuple[int, int, int, int, float, int, int]]] = None,
        fallback_dpi: Optional[float] = None,
    ) -> Optional[Tuple[int, int, int, int]]:
        if not hwnd or not user32.IsWindow(wintypes.HWND(hwnd)):
            return None
        if not user32.IsWindowVisible(wintypes.HWND(hwnd)):
            return None
        if user32.IsIconic(wintypes.HWND(hwnd)) or user32.IsZoomed(wintypes.HWND(hwnd)):
            return None
        if _is_cloaked(hwnd):
            return None
        phys = _get_visual_rect(hwnd)
        if not phys:
            return None
        if screens_info:
            return phys_to_logical_rect(phys, screens_info, fallback_dpi or 1.0)
        scale = fallback_dpi if fallback_dpi is not None else self.get_dpi_scale()
        return (
            round(phys[0] / scale),
            round(phys[1] / scale),
            round(phys[2] / scale),
            round(phys[3] / scale),
        )

    def get_surfaces(
        self,
        work_area: Optional[QRect] = None,
        dpi_scale: Optional[float] = None,
        screens_info: Optional[List[Tuple[int, int, int, int, float, int, int]]] = None,
    ) -> List[PlatformSurface]:
        """Return visible unoccluded window top edges plus taskbar ground surfaces."""
        if work_area is None:
            work_area = self.get_work_area()
        scale = dpi_scale if dpi_scale is not None else 1.0

        min_y = work_area.top() + 55
        max_y = work_area.bottom() - 40

        surfaces: List[PlatformSurface] = []
        occluders: List[Tuple[int, int, int, int]] = []
        own_pid = self._own_pid

        def enum_cb(hwnd: int, _lparam: int) -> bool:
            if not user32.IsWindowVisible(wintypes.HWND(hwnd)):
                return True

            pid = wintypes.DWORD(0)
            user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
            if pid.value == own_pid:
                return True

            if _is_cloaked(hwnd):
                return True

            ex_style = user32.GetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE)
            if ex_style & (WS_EX_TOOLWINDOW | WS_EX_TRANSPARENT):
                return True

            cls_name = _get_class_name(hwnd)
            if cls_name in SKIP_CLASSES:
                return True

            phys = _get_visual_rect(hwnd)
            if not phys:
                return True

            if screens_info:
                l_left, l_top, l_right, l_bottom = phys_to_logical_rect(phys, screens_info, scale)
            else:
                l_left = round(phys[0] / scale)
                l_top = round(phys[1] / scale)
                l_right = round(phys[2] / scale)
                l_bottom = round(phys[3] / scale)

            w = l_right - l_left
            h = l_bottom - l_top
            if w < 140 or h < 60:
                return True

            if user32.IsIconic(wintypes.HWND(hwnd)):
                return True

            is_zoomed = bool(user32.IsZoomed(wintypes.HWND(hwnd)))
            title = _get_window_title(hwnd)

            if not is_zoomed and min_y <= l_top <= max_y and title:
                clamped_l = max(l_left, work_area.left())
                clamped_r = min(l_right, work_area.right())
                if clamped_r - clamped_l >= 140:
                    visible_segs = _subtract_occluded_segments(
                        clamped_l, clamped_r, l_top, occluders
                    )
                    for seg_l, seg_r in visible_segs:
                        if seg_r - seg_l >= 140:
                            surfaces.append(
                                PlatformSurface(
                                    left=seg_l,
                                    right=seg_r,
                                    y=l_top,
                                    kind="window",
                                    hwnd=hwnd,
                                    title=title,
                                    win_bottom=l_bottom,
                                )
                            )

            occluders.append((l_left, l_top, l_right, l_bottom))
            return True

        cb_ref = WNDENUMPROC(enum_cb)
        user32.EnumWindows(cb_ref, 0)

        surfaces.append(
            PlatformSurface(
                left=work_area.left(),
                right=work_area.right(),
                y=work_area.bottom(),
                kind="taskbar",
                hwnd=0,
                title="任务栏",
                win_bottom=work_area.bottom(),
            )
        )
        return surfaces
