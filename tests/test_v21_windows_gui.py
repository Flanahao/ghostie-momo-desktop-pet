"""Real Windows PySide6 GUI integration tests for Ghostie Momo V2.1."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from daily_plan_dialog import DailyPlanWindow
from momo_v21.persistence import DataError
from pet_window import DesktopPetWindow
from state_store import DailyPlanStore, PetProfileStore
from window_tracker import PlatformSurface


def _app() -> QApplication:
    inst = QApplication.instance()
    return inst if inst is not None else QApplication([])


class RealWindowsV21GuiTests(unittest.TestCase):
    """Exercise actual QWidget/PySide6 DesktopPetWindow + DailyPlanWindow + NativeWindows."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = _app()

    def _spawn_pet(self, tmp: str):
        ps = DailyPlanStore(tmp)
        prof = PetProfileStore(tmp)
        plan_win = DailyPlanWindow(ps, prof, str(ROOT / "assets"))
        pet = DesktopPetWindow(ps, prof, plan_win, str(ROOT / "assets"), backend_mode="v2", perf_enabled=False)
        pet.show()
        self.app.processEvents()
        return ps, prof, plan_win, pet

    def _cleanup_pet(self, pet: DesktopPetWindow, plan_win: DailyPlanWindow) -> None:
        pet.bubble.hide()
        pet.bubble.close()
        pet.cleanup()
        pet.close()
        plan_win.close()
        self.app.processEvents()

    def test_01_menus_tray_and_plan_board_focus_toggle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            _ps, prof, plan_win, pet = self._spawn_pet(tmp)
            try:
                fake_now = [10000.0]
                with patch("momo_v21.integration.time.monotonic", side_effect=lambda: fake_now[0]):
                    pet._v21_focus.clock = lambda: fake_now[0]

                    # Plan board open & start via requestPetAction("pomodoro")
                    pet.toggle_plan_board()
                    self.app.processEvents()
                    self.assertTrue(plan_win.isVisible())
                    self.assertEqual(plan_win.pomo_btn.text(), "📖 陪学番茄钟")

                    plan_win.requestPetAction.emit("pomodoro")
                    self.app.processEvents()
                    self.assertEqual(pet._v21_focus.session.status, "running")
                    self.assertEqual(plan_win.pomo_btn.text(), "⏸ 暂停专注")

                    # Shared context / tray menu reflects state & exposes submenus
                    tray_menu = QMenu()
                    pet.build_menu(target_menu=tray_menu)
                    top_texts = [a.text() for a in tray_menu.actions()]
                    self.assertTrue(any("暂停专注计时" in t for t in top_texts))
                    self.assertIn("⏳ 专注状态", top_texts)
                    self.assertIn("👻 陪伴模式", top_texts)
                    self.assertIn("🌙 静止时进一步节能（可选）", top_texts)

                    # Pause via board -> 10s elapsed check -> resume
                    fake_now[0] += 10.0
                    plan_win.requestPetAction.emit("pomodoro")
                    self.app.processEvents()
                    self.assertEqual(pet._v21_focus.session.status, "paused")
                    self.assertAlmostEqual(pet._v21_focus.remaining(fake_now[0] + 30.0), 1490.0, delta=0.5)
                    self.assertEqual(plan_win.pomo_btn.text(), "▶️ 恢复专注")

                    tray_menu2 = QMenu()
                    pet.build_menu(target_menu=tray_menu2)
                    actions2 = tray_menu2.actions()
                    self.assertTrue(any("恢复专注计时" in a.text() for a in actions2))

                    # Cancel via focus submenu without awarding minutes
                    focus_act = next(a for a in actions2 if a.text() == "⏳ 专注状态")
                    focus_sub = focus_act.menu()
                    cancel_act = next(a for a in focus_sub.actions() if "取消本次专注" in a.text())
                    cancel_act.trigger()
                    self.app.processEvents()
                    self.assertEqual(pet._v21_focus.session.status, "cancelled")
                    self.assertEqual(int(prof.data.get("study_minutes", 0)), 0)
            finally:
                self._cleanup_pet(pet, plan_win)

    def test_02_interactions_and_physical_fall_during_focus(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            _ps, prof, plan_win, pet = self._spawn_pet(tmp)
            try:
                fake_now = [2000.0]
                with patch("momo_v21.integration.time.monotonic", side_effect=lambda: fake_now[0]):
                    pet._v21_focus.clock = lambda: fake_now[0]
                    pet.toggle_pomodoro()
                    self.app.processEvents()
                    self.assertEqual(pet.state.action, "study")

                    # Pat, feed, shy, manual mug do not cancel focus; return to study
                    pet.trigger_pat()
                    pet.feed_snack("cocoa")
                    pet.trigger_shy()
                    pet.play_manual_action("mug")
                    self.assertEqual(pet._v21_focus.session.status, "running")

                    # Physical fall must not be overwritten by reconcile, then returns to study on landing
                    pet._start_fall()
                    pet._v21_reconcile(fake_now[0])
                    self.assertEqual(pet.state.action, "fall")
                    tb = PlatformSurface(0, 1200, 700, "taskbar", 0, "任务栏")
                    pet._land_on(tb, 400.0)
                    pet._v21_manual = False
                    pet._v21_reconcile(fake_now[0])
                    self.assertEqual(pet.state.action, "study")
                    self.assertEqual(pet._v21_focus.session.status, "running")
            finally:
                self._cleanup_pet(pet, plan_win)

    def test_03_fullscreen_hidden_focus_completion_and_clickthrough(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            _ps, prof, plan_win, pet = self._spawn_pet(tmp)
            pet._frame_timer.stop()
            try:
                fake_now = [30000.0]
                with patch("momo_v21.integration.time.monotonic", side_effect=lambda: fake_now[0]):
                    pet._v21_focus.clock = lambda: fake_now[0]
                    pet.toggle_pomodoro()

                    # Simulate fullscreen occlusion active
                    with patch.object(pet._native, "is_foreground_fullscreen", return_value=True):
                        pet._next_fullscreen_check = 0.0
                        pet._on_tick()
                    self.assertTrue(pet._hidden_by_fullscreen)
                    self.assertFalse(pet.isVisible())
                    self.assertEqual(pet._frame_timer.interval(), 100)

                    # Toggling click-through during fullscreen keeps pet hidden
                    pet.set_click_through(True)
                    self.assertFalse(pet.isVisible())
                    pet.set_click_through(False)
                    self.assertFalse(pet.isVisible())

                    # Complete 25m focus while hidden -> reward written once, no popup overlay
                    fake_now[0] += 1500.0
                    pet._v21_poll(fake_now[0])
                    self.assertEqual(int(prof.data["study_minutes"]), 25)
                    self.assertEqual(int(prof.affection), 30)
                    self.assertFalse(pet._v21_pending_reward)

                    # Poll repeatedly -> idempotent
                    pet._v21_poll(fake_now[0] + 10.0)
                    self.assertEqual(int(prof.data["study_minutes"]), 25)

                    # Clear fullscreen -> pet returns visible
                    with patch.object(pet._native, "is_foreground_fullscreen", return_value=False):
                        pet._next_fullscreen_check = 0.0
                        pet._check_fullscreen(fake_now[0] + 10.0)
                    self.assertFalse(pet._hidden_by_fullscreen)
                    self.assertTrue(pet.isVisible())
            finally:
                self._cleanup_pet(pet, plan_win)

    def test_04_cleanup_pause_recovery_and_disk_failure_retry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # Disk failure rollback on reward save, then clean retry
            _ps, prof, plan_win, pet = self._spawn_pet(tmp)
            pet._frame_timer.stop()
            fake_now = [40000.0]
            with patch("momo_v21.integration.time.monotonic", side_effect=lambda: fake_now[0]):
                pet._v21_focus.clock = lambda: fake_now[0]
                pet.toggle_pomodoro()
                fake_now[0] += 1500.0
                with patch("momo_v21.persistence.os.replace", side_effect=OSError("disk full")):
                    pet._v21_poll(fake_now[0])
                self.assertEqual(pet._v21_focus.session.status, "running")
                self.assertEqual(int(prof.data.get("study_minutes", 0)), 0)

                pet._v21_retry_at = 0.0
                pet._v21_poll(fake_now[0] + 3.0)
                self.assertEqual(pet._v21_focus.session.status, "completed")
                self.assertEqual(int(prof.data["study_minutes"]), 25)

                # Start 2nd session, run 40s (past 30s checkpoint), then clean exit -> paused on disk
                fake_now[0] += 10.0
                pet.toggle_pomodoro()
                fake_now[0] += 40.0
                pet._v21_poll(fake_now[0])
                self._cleanup_pet(pet, plan_win)

            # Fresh instance reloads saved paused state
            _ps2, prof2, plan_win2, pet2 = self._spawn_pet(tmp)
            try:
                self.assertEqual(pet2._v21_focus.session.status, "paused")
                self.assertAlmostEqual(pet2._v21_focus.remaining(), 1460.0, delta=0.5)
                self.assertEqual(int(prof2.data["study_minutes"]), 25)
            finally:
                self._cleanup_pet(pet2, plan_win2)

    def test_05_pinned_quiet_followup_and_json_recovery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            _ps, prof, plan_win, pet = self._spawn_pet(tmp)
            try:
                # Pinned allows explicit manual walk preview, preserves pinned state, and returns to idle
                pet._toggle_pin(True)
                self.assertFalse(pet.roam_enabled)
                pet.play_manual_action("walk")
                self.assertEqual(pet.state.action, "walk")
                self.assertFalse(pet.roam_enabled)
                pet._action_until = time.monotonic() - 1.0
                pet._v21_reconcile(time.monotonic())
                self.assertEqual(pet.state.action, "idle")

                # Quiet mode suppresses unsolicited bubbles/reminders while keeping board functional
                pet._v21_set_mode("dnd")
                pet.bubble.hide()
                pet.say("should be suppressed")
                pet._on_minute_tick()
                self.assertFalse(pet.bubble.isVisible())
                pet.toggle_plan_board()
                self.app.processEvents()
                self.assertTrue(plan_win.isVisible())

                # Host move during slow idle schedules update()
                pet._frame_timer.stop()
                host = QWidget()
                host.resize(300, 200)
                host.move(260, 220)
                host.show()
                self.app.processEvents()
                hwnd = int(host.winId())
                rect = pet.tracker.get_window_logical_rect(hwnd, pet._cached_screens, pet._cached_dpi)
                pet._current_surface = PlatformSurface(rect[0], rect[2], rect[1], "window", hwnd, "Host", rect[3])
                pet.place_feet_at((rect[0] + rect[2]) / 2.0, float(rect[1]))
                with patch.object(pet, "update") as mock_upd:
                    host.move(360, 280)
                    self.app.processEvents()
                    pet._v2_next_follow = 0.0
                    pet._v2_follow(time.monotonic())
                    self.assertTrue(mock_upd.called)
                host.close()
            finally:
                self._cleanup_pet(pet, plan_win)

            # Corrupt primary profile JSON -> recovers previous .v21.bak snapshot & keeps damaged file
            prof_path = Path(tmp) / "pet_profile.json"
            bak_path = Path(tmp) / "pet_profile.json.v21.bak"
            self.assertTrue(prof_path.is_file() and bak_path.is_file())
            expected_bak = json.loads(bak_path.read_text(encoding="utf-8"))
            prof_path.write_bytes(b"{corrupt json")
            recovered = PetProfileStore(tmp)
            self.assertEqual(recovered.data["affection"], expected_bak["affection"])
            self.assertTrue(any(Path(tmp).glob("pet_profile.json.damaged.*")))

            # Corrupt without backup -> fail closed DataError
            with tempfile.TemporaryDirectory() as tmp_bad:
                bad_plan = Path(tmp_bad) / "daily_plans.json"
                bad_plan.write_bytes(b"{broken")
                with self.assertRaises(DataError):
                    DailyPlanStore(tmp_bad)

    def test_06_all_11_actions_locomotion_and_paused_focus_matrix(self) -> None:
        from PySide6.QtGui import QImage, QPainter

        all_menu_actions = (
            "idle", "sleep", "study", "mug", "eat",
            "peek", "walk", "run", "sit", "shy", "happy",
        )
        with tempfile.TemporaryDirectory() as tmp:
            # Reproduce exact user profile condition: leisure mode + paused focus session on disk
            prof_seed = PetProfileStore(tmp)
            prof_seed.data["roam_enabled"] = True
            prof_seed.data["window_climb_enabled"] = True
            prof_seed.data["v21_mode"] = "leisure"
            prof_seed.data["v21_focus"] = {
                "token": "c245ff19f5a545c885ce4df724424e5e",
                "status": "paused",
                "remaining": 1044.625,
            }
            prof_seed.save()

            _ps, _prof, plan_win, pet = self._spawn_pet(tmp)
            pet._frame_timer.stop()
            try:
                # 1. Paused focus must NOT lock _pomodoro_end or block autonomous walk
                self.assertEqual(pet._v21_focus.session.status, "paused")
                self.assertIsNone(pet._pomodoro_end)

                fake_now = [50000.0]
                seen_auto = set()
                with patch("momo_v21.integration.time.monotonic", side_effect=lambda: fake_now[0]), \
                     patch("pet_window.time.monotonic", side_effect=lambda: fake_now[0]):
                    pet._v21_focus.clock = lambda: fake_now[0]
                    pet._last_tick = fake_now[0]
                    pet._next_blink_at = fake_now[0] + 999.0

                    tb = PlatformSurface(100, 1200, 720, "taskbar", 0, "任务栏")
                    pet._surfaces = [tb]
                    pet._current_surface = tb

                    for i in range(45):
                        fake_now[0] += 60.0
                        pet._pick_next_behavior()
                        seen_auto.add(pet.state.action)
                    self.assertIn("walk", seen_auto)
                    self.assertGreater(len(seen_auto), 3)

                    # Force AI pick to expire via real _on_tick path and step walk movement
                    pet.place_feet_at(550.0, float(tb.y))
                    pet.play_manual_action("walk")
                    self.assertEqual(pet.state.action, "walk")
                    fx0 = pet._fx
                    for _ in range(30):
                        fake_now[0] += 0.02
                        pet._on_tick()
                    self.assertGreater(abs(pet._fx - fx0), 6.0)

                    # 2. All 11 menu actions work + walk/run move physically even while paused/pinned/focusing
                    for mode_name in ("leisure_paused", "focus_running", "pinned"):
                        if mode_name == "focus_running":
                            pet.toggle_pomodoro()
                            self.assertEqual(pet._v21_focus.session.status, "running")
                        elif mode_name == "pinned":
                            pet._toggle_pin(True)
                            self.assertFalse(pet.roam_enabled)

                        for act in all_menu_actions:
                            pet.play_manual_action(act)
                            self.assertEqual(pet.state.action, act)
                            if act in ("walk", "run"):
                                x_start = pet._fx
                                for _ in range(25):
                                    fake_now[0] += 0.02
                                    pet._on_tick()
                                self.assertGreater(abs(pet._fx - x_start), 6.0)

                        pet._action_until = fake_now[0] - 1.0
                        pet._v21_reconcile(fake_now[0])
                        if mode_name == "focus_running":
                            self.assertEqual(pet.state.action, "study")
                            pet._v21_cancel_focus()
                        elif mode_name == "pinned":
                            self.assertEqual(pet.state.action, "idle")
                            pet._toggle_pin(False)

                    # 3. Re-clicking sustained action resets Player back to entrance frame 0
                    pet.play_manual_action("shy")
                    s_init = pet.renderer.player.sample_sustained(
                        "shy", now=fake_now[0], seq=pet.state.action_seq
                    )
                    self.assertIsNotNone(s_init)
                    self.assertEqual(s_init[1], 0)
                    s_hold = pet.renderer.player.sample_sustained(
                        "shy", now=fake_now[0] + 1.5, seq=pet.state.action_seq
                    )
                    self.assertEqual(s_hold[2], "sustain")
                    pet.play_manual_action("shy")
                    s_replay = pet.renderer.player.sample_sustained(
                        "shy", now=fake_now[0] + 1.5, seq=pet.state.action_seq
                    )
                    self.assertEqual(s_replay[1], 0)
                    self.assertEqual(s_replay[2], "enter")

                    # 4. Interactions & physical states (pat, feed, shy, climb, dangled, fall->land)
                    pet.trigger_pat()
                    self.assertEqual(pet.state.action, "happy")
                    pet.feed_snack("cocoa")
                    self.assertEqual(pet.state.action, "eat")
                    pet.trigger_shy()
                    self.assertEqual(pet.state.action, "shy")

                    win = PlatformSurface(200, 900, 300, "window", 12345, "Host", 700)
                    pet._surfaces = [win, tb]
                    pet._current_surface = tb
                    pet.place_feet_at(120.0, float(tb.y))
                    self.assertTrue(pet._try_start_climb_screen_edge(-1))
                    self.assertEqual(pet.state.action, "climb")
                    pet._step_climb(0.05, pet._cached_work_area)
                    self.assertLess(pet._fy, float(tb.y))

                    pet._start_fall()
                    self.assertEqual(pet.state.action, "fall")
                    pet._land_on(tb, 420.0)
                    self.assertEqual(pet.state.action, "idle")

                    # 5. Real QImage render check across v2, rig, and v1 backends + sit vs idle pixel diff
                    for backend in ("v2", "rig", "v1"):
                        pet.set_backend_mode(backend)
                        renders = {}
                        for act in all_menu_actions:
                            pet.state.action = act
                            pet.state.t += 0.35
                            img = QImage(360, 360, QImage.Format_ARGB32_Premultiplied)
                            img.fill(0)
                            p = QPainter(img)
                            try:
                                pet.renderer.render(p, pet.state, scale=2.0)
                            finally:
                                p.end()
                            renders[act] = bytes(img.constBits())
                            self.assertTrue(any(renders[act]), f"{backend}:{act} blank")
                        self.assertNotEqual(renders["sit"], renders["idle"], f"{backend}: sit == idle")
                        self.assertNotEqual(renders["study"], renders["idle"], f"{backend}: study == idle")
            finally:
                self._cleanup_pet(pet, plan_win)


if __name__ == "__main__":
    unittest.main()
