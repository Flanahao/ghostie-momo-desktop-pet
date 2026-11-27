"""Genuine 2-hour (7200s) real Windows PySide6 GUI stability soak test for Ghostie Momo V2.1."""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as W
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt, QtMsgType, qInstallMessageHandler
from PySide6.QtWidgets import QApplication, QWidget

from daily_plan_dialog import DailyPlanWindow
from momo_v2.win_native import enable_per_monitor_dpi_v2
from momo_v21.persistence import atomic_bytes
from pet_window import DesktopPetWindow
from state_store import DailyPlanStore, PetProfileStore
from tools.windows_acceptance_suite import get_process_stats
from window_tracker import PlatformSurface

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def _set_prevent_sleep(enable: bool) -> None:
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.SetThreadExecutionState.argtypes = [W.DWORD]
        k32.SetThreadExecutionState.restype = W.DWORD
        flags = (ES_CONTINUOUS | ES_SYSTEM_REQUIRED) if enable else ES_CONTINUOUS
        k32.SetThreadExecutionState(flags)
    except Exception:
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=7200.0)
    args = parser.parse_args()
    total_s = float(args.seconds)

    enable_per_monitor_dpi_v2()
    app = QApplication([sys.argv[0]])

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = W.HWND

    unhandled_exceptions = []

    def _excepthook(exc_type, exc_val, _tb):
        unhandled_exceptions.append(f"{exc_type.__name__}: {exc_val}")

    sys.excepthook = _excepthook

    qt_errors = []

    def _qt_msg_handler(mode, _ctx, msg):
        if mode in (QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg):
            qt_errors.append(str(msg))

    qInstallMessageHandler(_qt_msg_handler)

    _set_prevent_sleep(True)
    out_path = ROOT / "reports" / "v21_soak_2h.json"

    try:
        with tempfile.TemporaryDirectory() as tmp:
            ps = DailyPlanStore(tmp)
            prof = PetProfileStore(tmp)
            plan_win = DailyPlanWindow(ps, prof, str(ROOT / "assets"))
            pet = DesktopPetWindow(
                ps, prof, plan_win, str(ROOT / "assets"), backend_mode="v2", perf_enabled=False
            )
            pet.show()
            app.processEvents()

            host = QWidget()
            host.setWindowTitle("V2.1 2h Soak Host")
            host.setAttribute(Qt.WA_ShowWithoutActivating, True)
            host.setWindowFlag(Qt.WindowDoesNotAcceptFocus, True)
            host.resize(420, 260)
            host.move(320, 220)

            pet_hwnd = int(pet.winId())
            interval_draws = []
            interval_gaps = []
            last_paint = [None]
            orig_paint = pet.paintEvent

            def _tracked_paint(ev):
                t0 = time.perf_counter()
                orig_paint(ev)
                t1 = time.perf_counter()
                interval_draws.append((t1 - t0) * 1000.0)
                if last_paint[0] is not None:
                    interval_gaps.append((t0 - last_paint[0]) * 1000.0)
                last_paint[0] = t0

            pet.paintEvent = _tracked_paint

            wall0 = time.monotonic()
            last_sample_t = wall0
            cpu_prev, start_mem_mb = get_process_stats()
            peak_mem_mb = start_mem_mb
            focus_steal_count = 0
            window_drop_count = 0
            follow_latencies = []
            samples = []

            phase = -1
            did_pat = did_feed = did_shy = False
            pomo1_completed = False
            pomo1_study_mins = 0
            pomo1_affection = 0
            pomo2_stage = 0
            host_attached = False
            last_host_move = wall0
            host_toggle = False
            last_focus_poll = wall0

            # Trigger Phase 0 immediately: real 25-minute focus session
            pet.toggle_pomodoro()
            app.processEvents()
            phase = 0

            while True:
                now = time.monotonic()
                elapsed = now - wall0
                if elapsed >= total_s:
                    break

                app.processEvents()

                # Keep OS focus check non-intrusive
                if int(user32.GetForegroundWindow() or 0) == pet_hwnd:
                    focus_steal_count += 1

                # Phase schedule across 120 real minutes (7200s)
                if elapsed < 1620.0:  # 0-27 min: 25m focus + interactions
                    if elapsed >= 300.0 and not did_pat:
                        pet.trigger_pat()
                        did_pat = True
                    if elapsed >= 600.0 and not did_feed:
                        pet.feed_snack("cocoa")
                        did_feed = True
                    if elapsed >= 900.0 and not did_shy:
                        pet.trigger_shy()
                        did_shy = True
                    if not pomo1_completed and pet._v21_focus.session.status == "completed":
                        pomo1_completed = True
                        pomo1_study_mins = int(prof.data.get("study_minutes", 0))
                        pomo1_affection = int(prof.affection)

                elif elapsed < 3300.0:  # 27-55 min: Host window attachment & 200-300px moves
                    def _seat_on_host(target_hwnd: int) -> None:
                        rect = pet.tracker.get_window_logical_rect(target_hwnd, pet._cached_screens, pet._cached_dpi)
                        if not rect:
                            return
                        pet._current_surface = PlatformSurface(
                            rect[0], rect[2], rect[1], "window", target_hwnd, "SoakHost", rect[3]
                        )
                        pet._v2_hwnd = 0
                        pet._v2_rect = None
                        pet.state.action = "idle"
                        pet.place_feet_at((rect[0] + rect[2]) / 2.0, float(rect[1]))
                        pet._v2_next_follow = 0.0
                        pet._v2_follow(time.monotonic())
                        app.processEvents()

                    if phase < 1:
                        phase = 1
                        pet._v21_set_mode("normal")
                        pet._toggle_pin(False)
                        host.show()
                        pet._native.apply_non_activating_style(int(host.winId()))
                        app.processEvents()
                        _seat_on_host(int(host.winId()))
                        host_attached = True
                        last_host_move = now
                    elif elapsed >= 2460.0 and pet._v21_mode() != "leisure":
                        pet._v21_set_mode("leisure")

                    if host_attached and now - last_host_move >= 30.0:
                        last_host_move = now
                        hwnd = int(host.winId())
                        # If pet intentionally climbed/jumped off between 30s probes, re-seat & snapshot cleanly
                        if pet._current_surface is None or pet._current_surface.hwnd != hwnd:
                            _seat_on_host(hwnd)
                        host_toggle = not host_toggle
                        nx = 320 + (260 if host_toggle else 0)
                        ny = 220 + (200 if host_toggle else 0)
                        t_mv = time.perf_counter()
                        host.move(nx, ny)
                        for _ in range(15):
                            app.processEvents()
                            if abs(pet._fy - ny) <= 2.0:
                                break
                            time.sleep(0.004)
                        follow_latencies.append((time.perf_counter() - t_mv) * 1000.0)
                        if pet.state.action == "fall":
                            window_drop_count += 1

                elif elapsed < 5100.0:  # 55-85 min: stationary eco mode on taskbar (24ms)
                    if phase < 2:
                        phase = 2
                        host_attached = False
                        host.hide()
                        tb_rect = pet._cached_work_area
                        tb = PlatformSurface(tb_rect.left(), tb_rect.right(), tb_rect.bottom(), "taskbar", 0, "任务栏")
                        pet._current_surface = tb
                        pet.place_feet_at(float(tb_rect.left() + 420), float(tb_rect.bottom()))
                        pet._v21_set_eco(True)
                        pet._toggle_pin(True)

                elif elapsed < 6300.0:  # 85-105 min: 2.5D rig (15m) + night/dnd (5m)
                    if phase < 3:
                        phase = 3
                        pet._v21_set_eco(False)
                        pet._toggle_pin(False)
                        pet.set_backend_mode("rig")
                    if elapsed >= 6000.0 and phase < 4:
                        phase = 4
                        pet.set_backend_mode("v2")
                        pet._v21_set_mode("night")
                    if elapsed >= 6150.0 and pet._v21_mode() != "dnd":
                        pet._v21_set_mode("dnd")

                else:  # 105-120 min: 2nd focus start -> pause -> resume -> cancel -> restore v2 normal
                    if phase < 5:
                        phase = 5
                        pet._v21_set_mode("normal")
                        pet.toggle_pomodoro()
                        pomo2_stage = 1
                    elif elapsed >= 6420.0 and pomo2_stage == 1:
                        pet.toggle_pomodoro()  # pause
                        pomo2_stage = 2
                    elif elapsed >= 6480.0 and pomo2_stage == 2:
                        pet.toggle_pomodoro()  # resume
                        pomo2_stage = 3
                    elif elapsed >= 6600.0 and pomo2_stage == 3:
                        pet._v21_cancel_focus()
                        pomo2_stage = 4

                # Minute sample & atomic live JSON report
                if now - last_sample_t >= 60.0:
                    dt_win = now - last_sample_t
                    cpu_now, mem_mb = get_process_stats()
                    peak_mem_mb = max(peak_mem_mb, mem_mb)
                    cpu_pct = ((cpu_now - cpu_prev) / max(0.1, dt_win)) * 100.0
                    cpu_prev = cpu_now
                    last_sample_t = now

                    s_draw = sorted(interval_draws)
                    n_draw = len(s_draw)
                    fps = (
                        len(interval_gaps) / (sum(interval_gaps) / 1000.0)
                        if interval_gaps
                        else 0.0
                    )
                    samples.append({
                        "minute": round(elapsed / 60.0, 2),
                        "phase": phase,
                        "backend": getattr(pet.renderer, "backend_mode", "v2"),
                        "mode": pet._v21_mode(),
                        "action": pet.state.action,
                        "tick_interval_ms": pet._frame_timer.interval(),
                        "paint_callback_fps": round(fps, 2),
                        "mean_paint_ms": round(statistics.mean(interval_draws), 3) if n_draw else 0.0,
                        "p95_paint_ms": round(s_draw[max(0, int(n_draw * 0.95) - 1)], 3) if n_draw else 0.0,
                        "cpu_percent_single_core": round(cpu_pct, 2),
                        "working_set_mb": round(mem_mb, 2),
                        "unhandled_exceptions": len(unhandled_exceptions) + len(qt_errors),
                        "window_drop_count": window_drop_count,
                        "focus_steal_count": focus_steal_count,
                    })
                    interval_draws.clear()
                    interval_gaps.clear()

                    snapshot = {
                        "status": "running",
                        "target_seconds": total_s,
                        "elapsed_seconds": round(elapsed, 1),
                        "start_working_set_mb": round(start_mem_mb, 2),
                        "peak_working_set_mb": round(peak_mem_mb, 2),
                        "pomo1_completed": pomo1_completed,
                        "pomo1_study_minutes": pomo1_study_mins,
                        "pomo1_affection": pomo1_affection,
                        "window_drop_count": window_drop_count,
                        "focus_steal_count": focus_steal_count,
                        "unhandled_exceptions": unhandled_exceptions + qt_errors,
                        "samples": samples,
                    }
                    atomic_bytes(out_path, (json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))

                time.sleep(0.006)

            # Finalize & clean teardown
            wall_elapsed = time.monotonic() - wall0
            _cpu_end, end_mem_mb = get_process_stats()
            peak_mem_mb = max(peak_mem_mb, end_mem_mb)

            host.close()
            pet.bubble.hide()
            pet.bubble.close()
            pet.cleanup()
            hooks_remaining = len(pet._native.handles) if pet._native else 0
            pet.close()
            plan_win.close()
            app.processEvents()

            final_report = {
                "status": "completed",
                "target_seconds": total_s,
                "elapsed_seconds": round(wall_elapsed, 2),
                "sample_count": len(samples),
                "start_working_set_mb": round(start_mem_mb, 2),
                "end_working_set_mb": round(end_mem_mb, 2),
                "peak_working_set_mb": round(peak_mem_mb, 2),
                "mem_delta_mb": round(end_mem_mb - start_mem_mb, 2),
                "mean_cpu_percent_single_core": round(
                    statistics.mean(s["cpu_percent_single_core"] for s in samples), 2
                ) if samples else 0.0,
                "mean_paint_callback_fps": round(
                    statistics.mean(s["paint_callback_fps"] for s in samples if s["paint_callback_fps"] > 0), 2
                ) if any(s["paint_callback_fps"] > 0 for s in samples) else 0.0,
                "pomo1_completed": pomo1_completed,
                "pomo1_study_minutes": pomo1_study_mins,
                "pomo1_affection": pomo1_affection,
                "pomo2_cancelled_cleanly": (pomo2_stage == 4 or total_s < 6600.0),
                "host_moves_tested": len(follow_latencies),
                "avg_follow_latency_ms": round(statistics.mean(follow_latencies), 2) if follow_latencies else None,
                "window_drop_count": window_drop_count,
                "focus_steal_count": focus_steal_count,
                "hooks_remaining_after_cleanup": hooks_remaining,
                "unhandled_exceptions": unhandled_exceptions + qt_errors,
                "samples": samples,
            }
            atomic_bytes(out_path, (json.dumps(final_report, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
            print(json.dumps({k: v for k, v in final_report.items() if k != "samples"}, indent=2, ensure_ascii=False))

            assert len(unhandled_exceptions) + len(qt_errors) == 0, f"Unhandled errors: {unhandled_exceptions + qt_errors}"
            assert window_drop_count == 0, f"Window drops occurred: {window_drop_count}"
            assert focus_steal_count == 0, f"Focus steals occurred: {focus_steal_count}"
            assert hooks_remaining == 0, f"Hooks leaked: {hooks_remaining}"
            if total_s >= 1600.0:
                assert pomo1_completed, "25-minute real Pomodoro did not complete during soak!"
            print("V21_TWO_HOUR_SOAK_PASSED")
    finally:
        _set_prevent_sleep(False)


if __name__ == "__main__":
    main()
