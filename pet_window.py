from __future__ import annotations

import json
import math
import os
import random
import threading
import time
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QCursor, QPainter, QRegion
from PySide6.QtWidgets import QMenu, QWidget

from daily_plan_dialog import DailyPlanWindow
from momo_v2.core import Perf, Rect, follow_surface
from momo_v2.qt_renderer import renderer_class
from momo_v2.win_native import NativeWindows
from pet_renderer import CANVAS_SIZE, GROUND_Y, ChibiRenderer, PetRenderState
from speech_bubble import SpeechBubbleWidget
from state_store import HAT_OPTIONS, SNACK_OPTIONS, DailyPlanStore, PetProfileStore
from window_tracker import PlatformSurface, WindowTracker


PAT_LINES = [
    "唔…再揉下去小幽灵斗篷都要歪掉啦~ (｡･ω･｡)",
    "今天也有在认真按计划前进呢，给你贴一朵小红花 ✨",
    "嘿嘿，头顶弯弯的呆毛最喜欢被摸摸啦~",
    "好暖和…想一直裹着小斗篷黏在你身边 ♡",
]

RANDOM_CHAT_LINES = [
    "轻点我一下就可以打开「每日计划看板」哦~",
    "别忘了喝口温水，伸个懒腰再继续加油！",
    "在窗口边缘和任务栏上晃悠好开心 ♪",
    "右键「渲染引擎」还可以切换 2.5D 参数骨骼体验哦~",
]


class _V21BaseDesktopPetWindow(QWidget):
    """Frameless transparent desktop pet with V2 animation, WinEventHook tracking & Z-order clipping."""

    def __init__(
        self,
        plan_store: DailyPlanStore,
        profile_store: PetProfileStore,
        plan_window: DailyPlanWindow,
        assets_dir: str,
        *,
        backend_mode: Optional[str] = None,
        walk_mode: Optional[str] = None,
        live2d_model: Optional[Path] = None,
        perf_enabled: bool = False,
    ) -> None:
        super().__init__(None)
        self.plan_store = plan_store
        self.profile_store = profile_store
        self.plan_window = plan_window
        self.assets_dir = assets_dir
        self.root_dir = Path(__file__).resolve().parent
        self.perf_enabled = perf_enabled

        self.setWindowFlags(
            Qt.Tool
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setMouseTracking(True)

        chosen_backend = backend_mode or str(self.profile_store.data.get("backend_mode", "v2"))
        chosen_walk = walk_mode or str(self.profile_store.data.get("walk_mode", "interpolated"))

        v2_cls = renderer_class(
            ChibiRenderer,
            self.root_dir,
            walk_mode=chosen_walk,
            model_path=live2d_model,
            backend_mode=chosen_backend,
        )
        self.renderer = v2_cls()
        self.renderer.owner = self

        self.tracker = WindowTracker()
        self.bubble = SpeechBubbleWidget()
        self._native = NativeWindows() if os.name == "nt" else None

        self.scale = float(self.profile_store.data.get("scale", 1.0))
        self._user_opacity = max(0.35, min(1.0, float(self.profile_store.data.get("opacity", 1.0))))
        self.setWindowOpacity(self._user_opacity)
        self.roam_enabled = bool(self.profile_store.data.get("roam_enabled", True))
        self.window_climb_enabled = bool(
            self.profile_store.data.get("window_climb_enabled", True)
        )
        self.click_through = False

        self.state = PetRenderState(
            action="idle",
            hat=str(self.profile_store.data.get("equipped_hat", "none")),
        )

        # Physics & navigation state
        self._vx = 0.0
        self._vy = 0.0
        self._fx = 0.0
        self._fy = 0.0
        self._last_wx: Optional[int] = None
        self._last_wy: Optional[int] = None
        self._surfaces: List[PlatformSurface] = []
        self._bg_surfaces: Optional[List[PlatformSurface]] = None
        self._bg_lock = threading.Lock()
        self._stop_bg = False
        self._current_surface: Optional[PlatformSurface] = None
        self._climb_target_y: Optional[int] = None
        self._climb_target_surface: Optional[PlatformSurface] = None

        # V2 Native attachment, Z-order occlusion, fullscreen & telemetry
        self._v2_hwnd = 0
        self._v2_rect: Optional[Rect] = None
        self._v2_next_follow = 0.0
        self._v2_next_occlusion = 0.0
        self._v2_occluders: List[tuple[int, int, int, int]] = []
        self._v2_perf = Perf()
        self._hidden_by_fullscreen = False
        self._next_fullscreen_check = 0.0
        self._last_idle_paint = 0.0

        # Spring states for ahoge & squash/stretch
        self._ahoge_vel = 0.0
        self._squash_vx = 0.0
        self._squash_vy = 0.0
        self._ghost_target_dx = 0.0
        self._ghost_target_dy = 0.0

        # Interaction state
        self._dragging = False
        self._drag_moved = False
        self._press_global = QPoint()
        self._press_offset = QPoint()
        self._last_drag_global = QPoint()
        self._last_drag_time = 0.0
        self._drag_samples: List[tuple[float, float, float]] = []

        # Hover pat detection
        self._pat_last_x: Optional[float] = None
        self._pat_dir = 0
        self._pat_flips = 0
        self._pat_window_start = 0.0
        self._last_pat_trigger = 0.0

        # Blink, AI, Pomodoro, Reminders
        self._next_blink_at = time.monotonic() + 4.0
        self._blink_until = 0.0
        self._action_until = 0.0
        self._pomodoro_end: Optional[float] = None
        self._last_reminded_task_id: Optional[str] = None
        self._last_hunger_beg = 0.0
        self._last_tick = time.monotonic()

        self.plan_window.taskCompleted.connect(self._on_plan_task_completed)
        self.plan_window.requestPetAction.connect(self._on_board_pet_action)

        self._apply_scale(self.scale, reposition=False)
        self._cached_work_area = self.tracker.get_work_area()
        self._cached_vbounds = self.tracker.get_virtual_bounds()
        self._cached_dpi = self.tracker.get_dpi_scale()
        self._cached_screens = self.tracker.get_screens_info()
        self._refresh_surfaces()

        work = self._cached_work_area
        taskbar = self._surfaces[-1] if self._surfaces else PlatformSurface(
            work.left(), work.right(), work.bottom(), "taskbar", 0, "任务栏"
        )
        self._current_surface = taskbar
        start_fx = max(work.left() + 120, work.right() - 220)
        self.place_feet_at(float(start_fx), float(taskbar.y))
        self._schedule_next_ai(8.0)

        self._bg_thread = threading.Thread(target=self._surface_worker, daemon=True)
        self._bg_thread.start()

        # 60Hz PreciseTimer aligned to display VSync cadence
        self._frame_timer = QTimer(self)
        self._frame_timer.setTimerType(Qt.PreciseTimer)
        self._frame_timer.timeout.connect(self._on_tick)
        self._frame_timer.start(16)

        self._surface_timer = QTimer(self)
        self._surface_timer.timeout.connect(self._on_surface_refresh)
        self._surface_timer.start(500)

        self._minute_timer = QTimer(self)
        self._minute_timer.timeout.connect(self._on_minute_tick)
        self._minute_timer.start(60000)

        if self.perf_enabled:
            self._perf_timer = QTimer(self)
            self._perf_timer.timeout.connect(self._write_perf_report)
            self._perf_timer.start(5000)

        QTimer.singleShot(
            900,
            lambda: self.say("我来啦！14天冲刺计划已同步，点我就能看哦 ✨", 4200),
        )

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._native is not None:
            self._native.apply_non_activating_style(int(self.winId()))

    def cleanup(self) -> None:
        self._stop_bg = True
        if self._native is not None:
            self._native.close()
        if getattr(self.renderer, "live", None):
            self.renderer.live.close()
        if self.perf_enabled:
            self._write_perf_report()

    def _write_perf_report(self) -> None:
        report = self._v2_perf.report()
        report["backend_mode"] = getattr(self.renderer, "backend_mode", "v2")
        report["walk_mode"] = getattr(self.renderer, "walk_mode", "interpolated")
        report["live2d_error"] = getattr(self.renderer, "live_error", None)
        dest = self.root_dir / "data" / "momo_v2_perf.json"
        dest.parent.mkdir(exist_ok=True)
        tmp = dest.with_suffix(".tmp")
        tmp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(dest)

    # ------------------------------------------------------------------
    # Coordinate & Geometry Helpers
    # ------------------------------------------------------------------
    def _apply_scale(self, new_scale: float, reposition: bool = True) -> None:
        old_fx, old_fy = self._fx, self._fy
        self.scale = max(0.75, min(1.6, float(new_scale)))
        self.profile_store.data["scale"] = self.scale
        self.profile_store.save()
        sz = round(CANVAS_SIZE * self.scale)
        self.resize(sz, sz)
        self._last_wx = None
        self._last_wy = None
        if reposition:
            self.place_feet_at(old_fx, old_fy)

    def foot_pos(self) -> QPoint:
        return QPoint(round(self._fx), round(self._fy))

    def place_feet_at(self, fx: float, fy: float) -> None:
        self._fx = fx
        self._fy = fy
        exact_wx = fx - 90.0 * self.scale
        exact_wy = fy - GROUND_Y * self.scale
        wx = math.floor(exact_wx)
        wy = math.floor(exact_wy)
        self.state.sub_x = (exact_wx - wx) / self.scale
        self.state.sub_y = (exact_wy - wy) / self.scale
        if wx != self._last_wx or wy != self._last_wy:
            self._last_wx = wx
            self._last_wy = wy
            self.move(wx, wy)
        if self.bubble.isVisible():
            self.bubble.reposition(round(fx), round(exact_wy + 34.0 * self.scale))

    def say(self, text: str, duration_ms: int = 3600) -> None:
        if self._hidden_by_fullscreen:
            return
        wx = self.x() + round(90.0 * self.scale)
        wy = self.y() + round(34.0 * self.scale)
        self.bubble.show_message(text, wx, wy, duration_ms)

    # ------------------------------------------------------------------
    # Platform & Native Window Tracking (WinEventHook + Per-Monitor DPI)
    # ------------------------------------------------------------------
    def _surface_worker(self) -> None:
        while not self._stop_bg:
            try:
                surfs = self.tracker.get_surfaces(
                    self._cached_work_area, self._cached_dpi, self._cached_screens
                )
                with self._bg_lock:
                    self._bg_surfaces = surfs
            except Exception:
                pass
            time.sleep(2.0)

    def _refresh_surfaces(self) -> None:
        self._cached_work_area = self.tracker.get_work_area((round(self._fx), round(self._fy)))
        self._cached_dpi = self.tracker.get_dpi_scale()
        self._cached_screens = self.tracker.get_screens_info()
        self._surfaces = self.tracker.get_surfaces(
            self._cached_work_area, self._cached_dpi, self._cached_screens
        )

    def _v2_follow(self, now: float) -> None:
        surface = self._current_surface
        if (
            self._dragging
            or self.state.action in ("fall", "dangled", "climb")
            or surface is None
            or surface.kind != "window"
        ):
            self._v2_hwnd = 0
            self._v2_rect = None
            self._v2_occluders = []
            if self._native is not None:
                self._native.target = 0
            return

        hwnd = int(surface.hwnd)
        if hwnd != self._v2_hwnd:
            self._v2_hwnd = hwnd
            self._v2_rect = None
            self._v2_next_occlusion = 0.0
            if self._native is not None:
                self._native.watch(hwnd)

        dirty = self._native.dirty if self._native is not None else False
        if now >= self._v2_next_follow or dirty:
            if self._native is not None:
                self._native.dirty = False
            self._v2_next_follow = now + 0.033
            raw = self.tracker.get_window_logical_rect(
                hwnd, self._cached_screens, self._cached_dpi
            )
            try:
                rect = Rect(*raw) if raw else None
            except ValueError:
                rect = None
            prior = self._v2_rect
            pos = follow_surface(prior, rect, self._fx, self._fy)
            if pos is None:
                self._v2_hwnd = 0
                self._v2_rect = None
                self._v2_occluders = []
                self._start_fall()
                return
            dx = rect.left - prior.left if prior else 0
            left = max(rect.left, surface.left + dx)
            right = min(rect.right, surface.right + dx)
            if right <= left:
                left, right = rect.left, rect.right
            self._current_surface = replace(
                surface, left=left, right=right, y=rect.top, win_bottom=rect.bottom
            )
            if abs(pos[0] - self._fx) > 0.001 or abs(pos[1] - self._fy) > 0.001:
                self.place_feet_at(*pos)
            self._v2_rect = rect

        if self._native is not None and now >= self._v2_next_occlusion:
            self._v2_next_occlusion = now + 0.1
            self._v2_occluders = self._native.higher_rects(
                hwnd, self._cached_screens, self._cached_dpi
            )

    def _on_surface_refresh(self) -> None:
        self._cached_work_area = self.tracker.get_work_area((round(self._fx), round(self._fy)))
        self._cached_vbounds = self.tracker.get_virtual_bounds()
        self._cached_dpi = self.tracker.get_dpi_scale()
        self._cached_screens = self.tracker.get_screens_info()
        with self._bg_lock:
            if self._bg_surfaces is not None:
                self._surfaces = self._bg_surfaces
                self._bg_surfaces = None

        if self._dragging or self.state.action in ("fall", "dangled", "climb"):
            return

        surf = self._current_surface
        if surf is not None and surf.kind == "taskbar":
            tb = next((s for s in reversed(self._surfaces) if s.kind == "taskbar"), None)
            if tb:
                self._current_surface = tb
                if abs(self._fy - tb.y) > 1:
                    self.place_feet_at(self._fx, float(tb.y))
        elif surf is not None and surf.kind == "window":
            self._v2_follow(time.monotonic())

    def _check_fullscreen(self, now: float) -> None:
        if self._native is None:
            return
        if now < self._next_fullscreen_check and not self._native.foreground_dirty:
            return
        self._native.foreground_dirty = False
        self._next_fullscreen_check = now + 0.8
        fs = self._native.is_foreground_fullscreen()
        if fs and not self._hidden_by_fullscreen:
            self._hidden_by_fullscreen = True
            self.bubble.hide()
            self.hide()
        elif not fs and self._hidden_by_fullscreen:
            self._hidden_by_fullscreen = False
            self.show()

    # ------------------------------------------------------------------
    # Physics & Animation Loop (60 Hz PreciseTimer)
    # ------------------------------------------------------------------
    def _on_tick(self) -> None:
        now = time.monotonic()
        dt = min(0.05, max(0.001, now - self._last_tick))
        self._last_tick = now
        self.state.t += dt

        self._check_fullscreen(now)
        if self._hidden_by_fullscreen:
            return

        self._v2_follow(now)

        # Blink (~0.24s natural blink every 6-12s)
        if now >= self._next_blink_at:
            self._blink_until = now + 0.24
            self._next_blink_at = now + random.uniform(6.0, 12.0)
        self.state.blink = now < self._blink_until

        # Eye tracking toward mouse cursor
        cursor = QCursor.pos()
        head_gx = self.x() + 90.0 * self.scale
        head_gy = self.y() + 68.0 * self.scale
        dx_eye = (cursor.x() - head_gx) / 90.0
        dy_eye = (cursor.y() - head_gy) / 90.0
        target_ex = max(-2.5, min(2.5, dx_eye))
        target_ey = max(-2.0, min(2.0, dy_eye))
        self.state.eye_dx += (target_ex - self.state.eye_dx) * min(1.0, dt * 10.0)
        self.state.eye_dy += (target_ey - self.state.eye_dy) * min(1.0, dt * 10.0)

        # Spring squash/stretch recovery
        self._squash_vx += ((1.0 - self.state.squash_x) * 140.0 - self._squash_vx * 14.0) * dt
        self._squash_vy += ((1.0 - self.state.squash_y) * 140.0 - self._squash_vy * 14.0) * dt
        self.state.squash_x += self._squash_vx * dt
        self.state.squash_y += self._squash_vy * dt

        if self.state.affection_fx > 0.0:
            self.state.affection_fx = max(0.0, self.state.affection_fx - dt)

        if self._pomodoro_end is not None and now >= self._pomodoro_end:
            self._finish_pomodoro()

        act = self.state.action
        work = self._cached_work_area

        if act == "dangled":
            pass
        elif act == "fall":
            self._step_fall(dt, work)
        elif act == "climb":
            self._step_climb(dt, work)
        elif act in ("walk", "run"):
            self._step_walk_or_run(dt, work)

        if (
            not self._dragging
            and self.roam_enabled
            and self._pomodoro_end is None
            and act not in ("fall", "dangled", "climb")
            and now >= self._action_until
        ):
            self._pick_next_behavior()

        if self.bubble.isVisible():
            self.bubble.reposition(
                round(self._fx),
                self.y() + round(34.0 * self.scale),
            )

        # Adaptive paint scheduling: full 60Hz when active/rigged, gentle ~24Hz when resting on PNG
        is_moving = act in ("walk", "run", "fall", "dangled", "climb", "happy", "eat", "peek", "mug", "shy", "sit")
        is_rig = getattr(self.renderer, "backend_mode", "v2") in ("rig", "live2d")
        has_fx = self.state.affection_fx > 0.0 or self.state.blink or abs(self.state.squash_x - 1.0) > 0.005
        if is_moving or is_rig or has_fx or self._dragging:
            self.update()
        elif now - self._last_idle_paint >= 0.041:
            self._last_idle_paint = now
            self.update()

    def _step_walk_or_run(self, dt: float, work: QRect) -> None:
        surf = self._current_surface
        if surf is None:
            self._start_fall()
            return

        # Calibrated world speeds matching V2 gait stride (zero foot sliding)
        speed = 40.0 if self.state.action == "run" else 26.0
        self._vx = speed * self.state.facing
        new_fx = self._fx + self._vx * dt

        vbounds = self._cached_vbounds
        min_x = max(vbounds.left() + 26.0, surf.left + 16.0)
        max_x = min(vbounds.right() - 26.0, surf.right - 16.0)

        if new_fx <= min_x:
            new_fx = min_x
            if (
                self.roam_enabled
                and self.window_climb_enabled
                and surf.kind == "taskbar"
                and abs(min_x - work.left() - 26.0) < 10.0
                and random.random() < 0.22
            ):
                if self._try_start_climb_screen_edge(side=-1):
                    return
            if self.roam_enabled and surf.kind == "window" and random.random() < 0.18:
                self.place_feet_at(surf.left - 12.0, self._fy)
                self._vx = -75.0
                self._vy = -120.0
                self._start_fall(keep_vel=True)
                return
            self.state.facing = 1
        elif new_fx >= max_x:
            new_fx = max_x
            if (
                self.roam_enabled
                and self.window_climb_enabled
                and surf.kind == "taskbar"
                and abs(max_x - (work.right() - 26.0)) < 10.0
                and random.random() < 0.22
            ):
                if self._try_start_climb_screen_edge(side=1):
                    return
            if self.roam_enabled and surf.kind == "window" and random.random() < 0.18:
                self.place_feet_at(surf.right + 12.0, self._fy)
                self._vx = 75.0
                self._vy = -120.0
                self._start_fall(keep_vel=True)
                return
            self.state.facing = -1

        self.place_feet_at(new_fx, float(surf.y))

    def _step_fall(self, dt: float, work: QRect) -> None:
        prev_fy = self._fy
        self._vy = min(920.0, self._vy + 1250.0 * dt)
        self._vx *= 0.992

        new_fx = self._fx + self._vx * dt
        new_fy = self._fy + self._vy * dt

        vbounds = self._cached_vbounds
        left_bound = vbounds.left() + 24.0
        right_bound = vbounds.right() - 24.0
        if new_fx < left_bound:
            new_fx = left_bound
            self._vx = abs(self._vx) * 0.5
        elif new_fx > right_bound:
            new_fx = right_bound
            self._vx = -abs(self._vx) * 0.5

        if self._vy > 0:
            for surf in self._surfaces:
                if surf.left + 12 <= new_fx <= surf.right - 12:
                    if prev_fy - 4.0 <= surf.y <= new_fy:
                        self._land_on(surf, new_fx)
                        return

        local_work = self.tracker.get_work_area((round(new_fx), round(new_fy)))
        if new_fy >= local_work.bottom():
            tb = PlatformSurface(
                local_work.left(), local_work.right(), local_work.bottom(), "taskbar", 0, "任务栏"
            )
            self._land_on(tb, new_fx)
            return

        self.place_feet_at(new_fx, new_fy)

    def _land_on(self, surf: PlatformSurface, fx: float) -> None:
        self._current_surface = surf
        self._vx = 0.0
        self._vy = 0.0
        self.state.squash_x = 1.15
        self.state.squash_y = 0.85
        self.state.action = "idle"
        self.place_feet_at(fx, float(surf.y))
        self._schedule_next_ai(random.uniform(3.0, 6.0))

    def _try_start_climb_screen_edge(self, side: int) -> bool:
        win_surfs = [s for s in self._surfaces if s.kind == "window" and s.y < self._fy - 40]
        if not win_surfs:
            return False
        target = random.choice(win_surfs)
        work = self._cached_work_area
        edge_x = work.left() + 26.0 if side < 0 else work.right() - 26.0
        self._climb_target_surface = target
        self._climb_target_y = target.y
        self.state.facing = -side
        self.state.action = "climb"
        self._current_surface = None
        self.place_feet_at(edge_x, self._fy)
        return True

    def _step_climb(self, dt: float, work: QRect) -> None:
        target = self._climb_target_surface
        target_y = self._climb_target_y
        if target is None or target_y is None:
            self._start_fall()
            return

        new_fy = self._fy - 46.0 * dt
        if new_fy <= target_y:
            if abs(self._fx - target.left) < abs(self._fx - target.right):
                dest_x = min(target.right - 30.0, target.left + 44.0)
                self.state.facing = 1
            else:
                dest_x = max(target.left + 30.0, target.right - 44.0)
                self.state.facing = -1

            self._current_surface = target
            self._climb_target_surface = None
            self._climb_target_y = None
            self.state.squash_x = 1.12
            self.state.squash_y = 0.88
            self.state.action = "walk"
            self.place_feet_at(dest_x, float(target.y))
            self._schedule_next_ai(random.uniform(12.0, 22.0))
            if random.random() < 0.35:
                short_title = (target.title[:10] + "…") if len(target.title) > 10 else target.title
                self.say(f"慢慢爬上来啦~ 在「{short_title}」上面歇一会儿")
            return

        self.place_feet_at(self._fx, new_fy)

    def _start_fall(self, keep_vel: bool = False) -> None:
        self._current_surface = None
        self._v2_hwnd = 0
        self._v2_rect = None
        self._v2_occluders = []
        if not keep_vel:
            self._vx = 0.0
            self._vy = 0.0
        self.state.action = "fall"

    # ------------------------------------------------------------------
    # Autonomous Behavior AI (Slow Cozy Pacing)
    # ------------------------------------------------------------------
    def _schedule_next_ai(self, sec: float) -> None:
        self._action_until = time.monotonic() + sec

    def _pick_next_behavior(self) -> None:
        now_dt = datetime.now()
        now_min = now_dt.hour * 60 + now_dt.minute
        is_nap_time = 13 * 60 + 30 <= now_min < 14 * 60 + 20
        is_sleep_time = now_min >= 40 and now_min < 5 * 60 + 40

        win_surfs = [s for s in self._surfaces if s.kind == "window"]
        if (
            self.window_climb_enabled
            and self._current_surface is not None
            and self._current_surface.kind == "taskbar"
            and win_surfs
            and not is_sleep_time
            and random.random() < 0.10
        ):
            side = -1 if random.random() < 0.5 else 1
            if self._try_start_climb_screen_edge(side):
                return

        if is_sleep_time or is_nap_time:
            choices = [("sleep", 60), ("peek", 16), ("idle", 14), ("mug", 10)]
        else:
            choices = [
                ("study", 24),
                ("idle", 22),
                ("sleep", 18),
                ("sit", 12),
                ("mug", 10),
                ("peek", 7),
                ("walk", 4),
                ("run", 2),
                ("shy", 1),
            ]

        actions, weights = zip(*choices)
        chosen = random.choices(actions, weights=weights, k=1)[0]

        if chosen == "sleep":
            self.state.action = "sleep"
            self._schedule_next_ai(random.uniform(35.0, 75.0))
        elif chosen == "study":
            self.state.action = "study"
            self._schedule_next_ai(random.uniform(30.0, 65.0))
        elif chosen == "idle":
            self.state.action = "idle"
            self._schedule_next_ai(random.uniform(25.0, 50.0))
        elif chosen in ("sit", "mug", "peek"):
            self.state.action = chosen
            self._schedule_next_ai(random.uniform(20.0, 42.0))
            if chosen == "peek" and random.random() < 0.18:
                self.say("趴在边缘静静看着你学习~ (・ω・)ﾉ")
        elif chosen == "walk":
            self.state.facing = random.choice([-1, 1])
            self.state.action = "walk"
            self._schedule_next_ai(random.uniform(12.0, 22.0))
        elif chosen == "run":
            self.state.facing = random.choice([-1, 1])
            self.state.action = "run"
            self._schedule_next_ai(random.uniform(7.0, 13.0))
        elif chosen == "shy":
            self.state.action = "shy"
            self._schedule_next_ai(random.uniform(10.0, 18.0))

        if random.random() < 0.06 and not self.bubble.isVisible():
            self.say(random.choice(RANDOM_CHAT_LINES), 3600)

    # ------------------------------------------------------------------
    # Mouse & Context Menu Interaction
    # ------------------------------------------------------------------
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._dragging = True
            self._drag_moved = False
            gpos = event.globalPosition().toPoint()
            self._press_global = gpos
            self._press_offset = gpos - self.frameGeometry().topLeft()
            self._last_drag_global = gpos
            self._last_drag_time = time.monotonic()
            self._drag_samples.clear()
            event.accept()
            return
        if event.button() == Qt.RightButton:
            self._show_context_menu(event.globalPosition().toPoint())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        gpos = event.globalPosition().toPoint()
        if self._dragging and (event.buttons() & Qt.LeftButton):
            dist = (gpos - self._press_global).manhattanLength()
            if not self._drag_moved and dist >= 7:
                self._drag_moved = True
                self._current_surface = None
                self._v2_hwnd = 0
                self._v2_rect = None
                self._v2_occluders = []
                self.state.action = "dangled"

            if self._drag_moved:
                now = time.monotonic()
                dt = max(0.004, now - self._last_drag_time)
                inst_vx = (gpos.x() - self._last_drag_global.x()) / dt
                inst_vy = (gpos.y() - self._last_drag_global.y()) / dt
                self._drag_samples.append((now, inst_vx, inst_vy))
                self._drag_samples = [s for s in self._drag_samples if now - s[0] <= 0.12]
                self.state.drag_vx = max(-35.0, min(35.0, inst_vx / 28.0))
                self._last_drag_global = gpos
                self._last_drag_time = now

                top_left = gpos - self._press_offset
                fx = top_left.x() + 90.0 * self.scale
                fy = top_left.y() + GROUND_Y * self.scale
                self.place_feet_at(fx, fy)
            event.accept()
            return

        local_pos = event.position()
        if not self._dragging and local_pos.y() <= 92.0 * self.scale:
            now = time.monotonic()
            lx = local_pos.x()
            if self._pat_last_x is not None:
                dx = lx - self._pat_last_x
                if abs(dx) >= 3.0:
                    new_dir = 1 if dx > 0 else -1
                    if self._pat_dir != 0 and new_dir != self._pat_dir:
                        if now - self._pat_window_start > 1.8:
                            self._pat_flips = 1
                            self._pat_window_start = now
                        else:
                            self._pat_flips += 1
                        if self._pat_flips >= 3 and now - self._last_pat_trigger > 2.5:
                            self._pat_flips = 0
                            self._last_pat_trigger = now
                            self.trigger_pat()
                    elif self._pat_dir == 0:
                        self._pat_window_start = now
                    self._pat_dir = new_dir
            self._pat_last_x = lx
        else:
            self._pat_last_x = None
            self._pat_dir = 0
            self._pat_flips = 0

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._dragging:
            self._dragging = False
            if not self._drag_moved:
                self.toggle_plan_board()
            else:
                if self._drag_samples:
                    avg_vx = sum(s[1] for s in self._drag_samples) / len(self._drag_samples)
                    avg_vy = sum(s[2] for s in self._drag_samples) / len(self._drag_samples)
                else:
                    avg_vx, avg_vy = 0.0, 0.0
                self._vx = max(-420.0, min(420.0, avg_vx * 0.55))
                self._vy = max(-360.0, min(420.0, avg_vy * 0.45))
                self.state.drag_vx = 0.0
                self._refresh_surfaces()
                self._start_fall(keep_vel=True)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    # ------------------------------------------------------------------
    # Actions & Signals
    # ------------------------------------------------------------------
    def toggle_plan_board(self) -> None:
        self.plan_window.toggle_near_pet(self.x(), self.y(), self.width(), self.height())

    def trigger_pat(self) -> None:
        self.profile_store.add_affection(2)
        self.state.affection_fx = 2.6
        if self._pomodoro_end is None and not self._dragging:
            self.state.action = "happy"
            self._schedule_next_ai(2.6)
        self.say(random.choice(PAT_LINES))
        if self.plan_window.isVisible():
            self.plan_window.refresh()

    def feed_snack(self, snack_key: str) -> None:
        info = next((s for s in SNACK_OPTIONS if s[0] == snack_key), SNACK_OPTIONS[0])
        _, name, h_gain, a_gain = info
        self.profile_store.add_hunger(h_gain)
        self.profile_store.add_affection(a_gain)
        self.state.snack = snack_key
        self.state.action = "eat"
        self.state.affection_fx = 2.4
        self._schedule_next_ai(4.0)
        self.say(f"哇~ 最喜欢{name}啦！嚼嚼嚼，好幸福 ✨")
        if self.plan_window.isVisible():
            self.plan_window.refresh()

    def toggle_pomodoro(self) -> None:
        if self._pomodoro_end is not None:
            self._pomodoro_end = None
            self.state.action = "idle"
            self._schedule_next_ai(2.5)
            self.say("休息一下也好，我就在旁边陪着你~")
        else:
            self._pomodoro_end = time.monotonic() + 25 * 60
            self.state.action = "study"
            self.say("25分钟专注模式开始！我和小幽灵陪你一起学习 📖", 4200)

    def _finish_pomodoro(self) -> None:
        self._pomodoro_end = None
        self.profile_store.add_study_minutes(25)
        self.profile_store.add_affection(5)
        self.state.action = "happy"
        self.state.affection_fx = 3.5
        self._schedule_next_ai(4.0)
        self.say("太棒了！25分钟专注完成，好感度 +5 ❤️ 起来活动一下吧~", 5000)
        if self.plan_window.isVisible():
            self.plan_window.refresh()

    def set_hat(self, hat_key: str) -> None:
        self.state.hat = hat_key
        self.profile_store.data["equipped_hat"] = hat_key
        self.profile_store.save()
        label = next((lbl for k, lbl in HAT_OPTIONS if k == hat_key), "新造型")
        self.say(f"换上「{label}」啦！可爱吗？ ✨")

    def cycle_hat(self) -> None:
        keys = [k for k, _ in HAT_OPTIONS]
        idx = keys.index(self.state.hat) if self.state.hat in keys else 0
        self.set_hat(keys[(idx + 1) % len(keys)])

    def play_manual_action(self, action: str) -> None:
        self._pomodoro_end = None
        self.state.action = action
        self._schedule_next_ai(12.0)
        if action == "peek":
            self.say("扒边探头模式启动~ ฅ՞•ﻌ•՞ฅ")
        elif action == "shy":
            self.say("唔…别一直盯着我看啦，斗篷要拉起来了！(⁄ ⁄•⁄ω⁄•⁄ ⁄)")

    def trigger_shy(self) -> None:
        self._pomodoro_end = None
        self.profile_store.add_affection(2)
        self.state.action = "shy"
        self.state.affection_fx = 2.4
        self._schedule_next_ai(6.0)
        self.say("唔…别一直盯着我看啦，斗篷要拉起来了！(⁄ ⁄•⁄ω⁄•⁄ ⁄)")
        if self.plan_window.isVisible():
            self.plan_window.refresh()

    def set_click_through(self, enabled: bool) -> None:
        """Toggle mouse click-through independently from window opacity (stays 100% crisp!)."""
        self.click_through = bool(enabled)
        self.setWindowFlag(Qt.WindowTransparentForInput, self.click_through)
        self.setWindowOpacity(self._user_opacity)
        self.show()
        if self._native is not None:
            self._native.apply_non_activating_style(int(self.winId()))
            self._native.set_transparent_input(int(self.winId()), self.click_through)
        if self.click_through:
            self.say("已开启鼠标穿透（保持原画透明度）；在托盘右键可恢复点击哦")

    def set_user_opacity(self, opacity: float) -> None:
        self._user_opacity = max(0.35, min(1.0, float(opacity)))
        self.profile_store.data["opacity"] = self._user_opacity
        self.profile_store.save()
        self.setWindowOpacity(self._user_opacity)

    def set_backend_mode(self, mode: str) -> None:
        self.renderer.set_backend_mode(mode)
        self.profile_store.data["backend_mode"] = mode
        self.profile_store.save()
        names = {"v2": "V2 流畅原画动画", "rig": "2.5D 参数骨骼 (motion3)", "v1": "V1 初代原画"}
        self.say(f"已切换渲染引擎：{names.get(mode, mode)} ✨")
        self.update()

    def set_walk_mode(self, mode: str) -> None:
        self.renderer.set_walk_mode(mode)
        self.profile_store.data["walk_mode"] = mode
        self.profile_store.save()
        self.say("步态已切换：" + ("12帧光流顺滑补间" if mode == "interpolated" else "4帧原画关键帧"))

    def _on_plan_task_completed(self, title: str) -> None:
        self.profile_store.add_affection(3)
        self.profile_store.increment_completed_tasks()
        self.state.affection_fx = 2.8
        if self._pomodoro_end is None and not self._dragging:
            self.state.action = "happy"
            self._schedule_next_ai(3.0)
        short = (title[:14] + "…") if len(title) > 14 else title
        self.say(f"完成「{short}」啦！好厉害，给你撒花 🎉")
        self.plan_window.refresh()

    def _on_board_pet_action(self, act: str) -> None:
        if act == "pat":
            self.trigger_pat()
        elif act == "feed":
            self.feed_snack(random.choice([s[0] for s in SNACK_OPTIONS]))
        elif act == "shy":
            self.trigger_shy()
        elif act == "pomodoro":
            self.toggle_pomodoro()
        elif act == "hat":
            self.cycle_hat()

    def _on_minute_tick(self) -> None:
        self.profile_store.add_hunger(-0.3)
        now = time.monotonic()
        if self.profile_store.hunger < 25.0 and now - self._last_hunger_beg > 300.0:
            self._last_hunger_beg = now
            self.say("肚子咕咕叫啦… 右键投喂我一点小点心好不好 🍰", 4500)
            return

        active = self.plan_store.get_current_active_item()
        if active and active.get("id") != self._last_reminded_task_id and not active.get("done"):
            self._last_reminded_task_id = active["id"]
            tr = active.get("time_range", "")
            self.say(f"⏰ 计划提醒 [{tr}]：{active.get('title', '')}", 5500)

    # ------------------------------------------------------------------
    # Context Menu Builder (shared with System Tray)
    # ------------------------------------------------------------------
    def build_menu(
        self,
        parent=None,
        include_quit_cb=None,
        target_menu: Optional[QMenu] = None,
    ) -> QMenu:
        menu = target_menu if target_menu is not None else QMenu(parent)
        menu.clear()
        menu.setStyleSheet(
            "QMenu { background: #fdf8f4; border: 1px solid #eadad6; border-radius: 8px; padding: 4px; font-family: 'Microsoft YaHei UI'; }"
            "QMenu::item { padding: 6px 18px; border-radius: 5px; color: #5c4d51; }"
            "QMenu::item:selected { background: #fbe8ea; color: #b5586c; }"
        )

        act_plan = QAction("📋 打开每日计划看板", menu)
        act_plan.triggered.connect(self.toggle_plan_board)
        menu.addAction(act_plan)

        act_pat = QAction("👋 摸摸头 (+好感)", menu)
        act_pat.triggered.connect(self.trigger_pat)
        menu.addAction(act_pat)

        feed_menu = menu.addMenu("☕ 暖心投喂")
        for key, label, _hg, _ag in SNACK_OPTIONS:
            a = QAction(label, feed_menu)
            a.triggered.connect(lambda _c=False, k=key: self.feed_snack(k))
            feed_menu.addAction(a)

        pomo_label = "⏹ 停止陪学番茄钟" if self._pomodoro_end is not None else "📖 陪学番茄钟 (25分钟)"
        act_pomo = QAction(pomo_label, menu)
        act_pomo.triggered.connect(self.toggle_pomodoro)
        menu.addAction(act_pomo)

        menu.addSeparator()

        pose_menu = menu.addMenu("🐾 点播动作")
        for key, label in [
            ("idle", "乖巧正坐呼吸"),
            ("sleep", "慢慢睡懒觉"),
            ("study", "安静看书"),
            ("mug", "捧幽灵杯暖手"),
            ("eat", "吃小点心"),
            ("peek", "扒边探头"),
            ("walk", "慢悠悠散步"),
            ("run", "轻快小碎步"),
            ("sit", "侧坐发呆"),
            ("shy", "害羞躲斗篷"),
            ("happy", "开心轻跳"),
        ]:
            a = QAction(label, pose_menu)
            a.triggered.connect(lambda _c=False, k=key: self.play_manual_action(k))
            pose_menu.addAction(a)

        hat_menu = menu.addMenu("🎀 换装小衣橱")
        hat_group = QActionGroup(hat_menu)
        for key, label in HAT_OPTIONS:
            a = QAction(label, hat_menu, checkable=True)
            a.setChecked(self.state.hat == key)
            a.triggered.connect(lambda _c=False, k=key: self.set_hat(k))
            hat_group.addAction(a)
            hat_menu.addAction(a)

        eng_menu = menu.addMenu("🎭 渲染引擎 (V2 / 骨骼)")
        eng_group = QActionGroup(eng_menu)
        cur_backend = getattr(self.renderer, "backend_mode", "v2")
        for key, label in [
            ("v2", "V2 原画流畅动画 (推荐)"),
            ("rig", "2.5D 参数骨骼 (28图层 + motion3)"),
            ("v1", "V1 初代原画全动作"),
        ]:
            a = QAction(label, eng_menu, checkable=True)
            a.setChecked(cur_backend == key)
            a.triggered.connect(lambda _c=False, k=key: self.set_backend_mode(k))
            eng_group.addAction(a)
            eng_menu.addAction(a)

        eng_menu.addSeparator()
        cur_walk = getattr(self.renderer, "walk_mode", "interpolated")
        walk_group = QActionGroup(eng_menu)
        for wk, wlabel in [("interpolated", "步态：12帧光流补间"), ("keys", "步态：4帧原画关键帧")]:
            a = QAction(wlabel, eng_menu, checkable=True)
            a.setChecked(cur_walk == wk)
            a.triggered.connect(lambda _c=False, m=wk: self.set_walk_mode(m))
            walk_group.addAction(a)
            eng_menu.addAction(a)

        scale_menu = menu.addMenu("🔍 体型缩放")
        scale_group = QActionGroup(scale_menu)
        for val, label in [(0.8, "小巧 (80%)"), (1.0, "标准 (100%)"), (1.25, "偏大 (125%)"), (1.5, "超大 (150%)")]:
            a = QAction(label, scale_menu, checkable=True)
            a.setChecked(abs(self.scale - val) < 0.05)
            a.triggered.connect(lambda _c=False, v=val: self._apply_scale(v))
            scale_group.addAction(a)
            scale_menu.addAction(a)

        opa_menu = menu.addMenu("💎 透明度")
        opa_group = QActionGroup(opa_menu)
        for val, label in [(1.0, "100% 不透明"), (0.75, "75% 柔和"), (0.5, "50% 半透明")]:
            a = QAction(label, opa_menu, checkable=True)
            a.setChecked(abs(self._user_opacity - val) < 0.05)
            a.triggered.connect(lambda _c=False, v=val: self.set_user_opacity(v))
            opa_group.addAction(a)
            opa_menu.addAction(a)

        menu.addSeparator()

        act_climb = QAction("🪟 允许爬窗口巡逻", menu, checkable=True)
        act_climb.setChecked(self.window_climb_enabled)
        act_climb.triggered.connect(self._toggle_window_climb)
        menu.addAction(act_climb)

        act_roam = QAction("📌 固定原地（暂停乱跑）", menu, checkable=True)
        act_roam.setChecked(not self.roam_enabled)
        act_roam.triggered.connect(self._toggle_pin)
        menu.addAction(act_roam)

        act_through = QAction("👻 鼠标穿透（不改变透明度）", menu, checkable=True)
        act_through.setChecked(self.click_through)
        act_through.triggered.connect(self.set_click_through)
        menu.addAction(act_through)

        if include_quit_cb is not None:
            menu.addSeparator()
            act_quit = QAction("❌ 退出桌宠", menu)
            act_quit.triggered.connect(include_quit_cb)
            menu.addAction(act_quit)

        return menu

    def _toggle_window_climb(self, checked: bool) -> None:
        self.window_climb_enabled = checked
        self.profile_store.data["window_climb_enabled"] = checked
        self.profile_store.save()

    def _toggle_pin(self, pinned: bool) -> None:
        self.roam_enabled = not pinned
        self.profile_store.data["roam_enabled"] = self.roam_enabled
        self.profile_store.save()
        if pinned:
            self.state.action = "idle"
            self.say("好哒，我乖乖待在这里不动啦~")
        else:
            self._schedule_next_ai(1.2)
            self.say("耶！又可以自由跑来跑去啦！")

    def _show_context_menu(self, gpos: QPoint) -> None:
        from PySide6.QtWidgets import QApplication

        menu = self.build_menu(self, include_quit_cb=QApplication.instance().quit)
        menu.exec(gpos)

    def paintEvent(self, _event) -> None:
        start = time.perf_counter()
        p = QPainter(self)
        try:
            if self._v2_occluders:
                region = QRegion(self.rect())
                for x1, y1, x2, y2 in self._v2_occluders:
                    region = region.subtracted(
                        QRegion(QRect(x1 - self.x(), y1 - self.y(), x2 - x1, y2 - y1))
                    )
                p.setClipRegion(region)
            self.renderer.render(p, self.state, scale=self.scale)
        finally:
            p.end()
            self._v2_perf.record(start, time.perf_counter())

# Ghostie Momo V2.1 integration
from momo_v21.integration import V21Mixin

class DesktopPetWindow(V21Mixin, _V21BaseDesktopPetWindow):
    pass
