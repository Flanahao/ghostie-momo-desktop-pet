from __future__ import annotations

import argparse
import ctypes
import os
import sys
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QLockFile, Qt, QTimer
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from daily_plan_dialog import DailyPlanWindow
from momo_v2.win_native import enable_per_monitor_dpi_v2
from pet_window import DesktopPetWindow
from state_store import DailyPlanStore, PetProfileStore

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
DATA_DIR = os.path.join(BASE_DIR, "data")
ERROR_LOG = os.path.join(DATA_DIR, "error.log")


def _desktop_lock_and_trigger_names() -> tuple[str, str]:
    """Use default lock on user's Default desktop, isolate non-Default desktops (e.g. test sandboxes)."""
    if os.name == "nt":
        try:
            import ctypes.wintypes as W
            import re

            u = ctypes.windll.user32
            k = ctypes.windll.kernel32
            hd = u.GetThreadDesktop(k.GetCurrentThreadId())
            buf = ctypes.create_unicode_buffer(256)
            need = W.DWORD()
            if u.GetUserObjectInformationW(hd, 2, buf, ctypes.sizeof(buf), ctypes.byref(need)):
                name = buf.value.strip()
                if name and name.lower() != "default":
                    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", name)[:32].strip("_") or "alt"
                    return f"pet_{safe}.lock", f"show_plan_{safe}.trigger"
        except Exception:
            pass
    return "pet.lock", "show_plan.trigger"


def _set_app_user_model_id() -> None:
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "Kyson.GhostieMomo.DesktopPet.1"
        )
    except Exception:
        pass


def _install_excepthook() -> None:
    os.makedirs(DATA_DIR, exist_ok=True)

    def _hook(exc_type, exc_value, exc_tb) -> None:
        msg = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        with open(ERROR_LOG, "a", encoding="utf-8") as f:
            f.write(msg + "\n" + "=" * 50 + "\n")
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = _hook


def _parse_args(argv: list[str]) -> tuple[argparse.Namespace, list[str]]:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--backend", choices=("v2", "rig", "v1", "live2d"), default=None)
    parser.add_argument("--walk", choices=("interpolated", "keys"), default=None)
    parser.add_argument("--live2d-model", type=Path, default=None)
    parser.add_argument("--perf", action="store_true")
    return parser.parse_known_args(argv)


def main() -> int:
    enable_per_monitor_dpi_v2()
    _set_app_user_model_id()
    _install_excepthook()

    args, qt_args = _parse_args(sys.argv[1:])

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication([sys.argv[0]] + qt_args)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("Ghostie Momo 桌宠")

    ico_path = os.path.join(ASSETS_DIR, "ghostie_momo.ico")
    tray_png = os.path.join(ASSETS_DIR, "tray_icon.png")
    app_icon = QIcon(ico_path) if os.path.exists(ico_path) else (
        QIcon(tray_png) if os.path.exists(tray_png) else QIcon()
    )
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    lock_name, trigger_name = _desktop_lock_and_trigger_names()
    show_trigger = os.path.join(DATA_DIR, trigger_name)
    lock_file = QLockFile(os.path.join(DATA_DIR, lock_name))
    lock_file.setStaleLockTime(0)
    if not lock_file.tryLock(100):
        try:
            with open(show_trigger, "w", encoding="utf-8") as f:
                f.write(str(time.time()))
        except Exception:
            pass
        return 0

    if os.path.exists(show_trigger):
        try:
            os.remove(show_trigger)
        except Exception:
            pass

    plan_store = DailyPlanStore(DATA_DIR)
    profile_store = PetProfileStore(DATA_DIR)

    plan_window = DailyPlanWindow(plan_store, profile_store, ASSETS_DIR)
    pet_window = DesktopPetWindow(
        plan_store,
        profile_store,
        plan_window,
        ASSETS_DIR,
        backend_mode=args.backend,
        walk_mode=args.walk,
        live2d_model=args.live2d_model,
        perf_enabled=args.perf,
    )
    app.aboutToQuit.connect(pet_window.cleanup)
    pet_window.show()

    trigger_timer = QTimer(app)
    trigger_timer.setInterval(400)

    def _check_wakeup() -> None:
        if os.path.exists(show_trigger):
            try:
                os.remove(show_trigger)
            except Exception:
                pass
            if not plan_window.isVisible():
                pet_window.toggle_plan_board()
            else:
                plan_window.refresh()
                plan_window.raise_()
                plan_window.activateWindow()
            pet_window.say("来啦来啦~ 今日冲刺计划给你打开咯 ✨", 3200)

    trigger_timer.timeout.connect(_check_wakeup)
    trigger_timer.start()

    tray = QSystemTrayIcon(app_icon, app)
    tray.setToolTip("Ghostie Momo V2 桌宠 · 点击打开14天冲刺计划")

    tray_menu = QMenu()
    tray.setContextMenu(tray_menu)

    def _rebuild_tray_menu() -> None:
        pet_window.build_menu(include_quit_cb=app.quit, target_menu=tray_menu)
        if pet_window.click_through and tray_menu.actions():
            restore_act = QAction("✨ 解除鼠标穿透", tray_menu)
            restore_act.triggered.connect(lambda: pet_window.set_click_through(False))
            tray_menu.insertAction(tray_menu.actions()[0], restore_act)

    _rebuild_tray_menu()
    tray_menu.aboutToShow.connect(_rebuild_tray_menu)

    def _on_tray_activated(reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            pet_window.toggle_plan_board()

    tray.activated.connect(_on_tray_activated)
    tray.show()

    exit_code = app.exec()
    lock_file.unlock()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
