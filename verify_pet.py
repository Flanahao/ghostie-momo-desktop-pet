from __future__ import annotations

import os
import sys
import tempfile
import time
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import QApplication

from camp14_plan import get_sprint_day_badge, get_study_date
from daily_plan_dialog import DailyPlanWindow
from pet_renderer import CANVAS_SIZE, GROUND_Y, ChibiRenderer, PetRenderState
from state_store import DailyPlanStore, PetProfileStore, today_str
from window_tracker import WindowTracker

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BASE_DIR, "assets")


def test_stores() -> None:
    late_night = datetime(2026, 11, 28, 0, 25)
    assert get_study_date(late_night).isoformat() == "2026-11-27"
    assert "Day 1/14" in get_sprint_day_badge("2026-11-27")

    with tempfile.TemporaryDirectory() as tmp:
        ps = DailyPlanStore(tmp)
        d1_items = ps.get_day_items("2026-11-27")
        assert len(d1_items) == 13, f"Expected 13 sprint blocks on Day 1, got {len(d1_items)}"

        active_late = ps.get_current_active_item(late_night)
        assert active_late is not None and "851核心公式" in active_late["title"]

        active_am = ps.get_current_active_item(datetime(2026, 11, 27, 9, 30))
        assert active_am is not None and "考场3h" in active_am["title"]

        d = today_str()
        added = ps.add_item(d, "15:00-16:00", "数学", "验证测试任务")
        assert ps.update_item(d, added["id"], "15:00-16:30", "数学", "更新后的测试任务")
        assert ps.toggle_item(d, added["id"]) is True
        assert ps.delete_item(d, added["id"]) is True
        assert os.path.exists(ps.md_path), "daily_plans.md should be exported"

        prof = PetProfileStore(tmp)
        assert prof.add_affection(10) == 35
        assert prof.add_hunger(-20) == 65.0
    print("STORE_AND_CAMP14_TESTS_PASSED")


def test_window_tracker(app: QApplication) -> None:
    tracker = WindowTracker()
    dpi = tracker.get_dpi_scale()
    work = tracker.get_work_area()
    surfaces = tracker.get_surfaces(work, dpi)
    assert dpi > 0
    assert work.width() > 300 and work.height() > 200
    assert any(s.kind == "taskbar" for s in surfaces), "Taskbar surface missing"
    print(f"WINDOW_TRACKER_OK: dpi={dpi:.2f}, work={work.width()}x{work.height()}, surfaces={len(surfaces)}")


def benchmark_renderer() -> None:
    renderer = ChibiRenderer()
    img = QImage(CANVAS_SIZE, CANVAS_SIZE, QImage.Format_ARGB32_Premultiplied)
    st = PetRenderState(action="run", facing=1, t=0.0)
    t0 = time.perf_counter()
    p = QPainter(img)
    for i in range(200):
        img.fill(0)
        st.t = i * 0.012
        st.sub_x = (i % 10) * 0.1
        renderer.render(p, st, scale=1.0)
    p.end()
    elapsed_ms = (time.perf_counter() - t0) * 1000.0 / 200.0
    assert elapsed_ms < 4.0, f"Renderer too slow: {elapsed_ms:.2f}ms/frame"
    print(f"RENDER_BENCHMARK_OK: {elapsed_ms:.3f} ms/frame (capable of {1000.0/max(0.01, elapsed_ms):.0f} FPS)")


def render_pose_preview() -> str:
    poses = [
        ("idle (原画正坐)", PetRenderState(action="idle", t=0.4)),
        ("walk (侧面慢走)", PetRenderState(action="walk", t=0.35, facing=1)),
        ("run (等比例小跑)", PetRenderState(action="run", t=0.25, facing=1)),
        ("peek (扒边探头)", PetRenderState(action="peek", t=0.5)),
        ("sit (实心斗篷侧坐)", PetRenderState(action="sit", t=0.7)),
        ("study (安静看书)", PetRenderState(action="study", t=0.5, hat="grad_cap")),
        ("eat (捧杯眨眼)", PetRenderState(action="eat", t=0.4)),
        ("shy (害羞捂脸)", PetRenderState(action="shy", t=0.4)),
        ("sleep (慢慢睡懒觉)", PetRenderState(action="sleep", t=0.8)),
        ("climb (背面爬窗)", PetRenderState(action="climb", t=0.35)),
        ("dangled (拎起晃动)", PetRenderState(action="dangled", t=0.3, drag_vx=12.0)),
        ("happy (开心轻跳)", PetRenderState(action="happy", t=0.4, hat="crown", affection_fx=1.0)),
    ]

    cols, rows = 4, 3
    cell_w, cell_h = 200, 215
    img = QImage(cols * cell_w, rows * cell_h, QImage.Format_ARGB32)
    img.fill(QColor("#f5eff2"))

    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing, True)
    renderer = ChibiRenderer()
    font = QFont("Microsoft YaHei UI", 10, QFont.Bold)

    for idx, (label, st) in enumerate(poses):
        c = idx % cols
        r = idx // cols
        ox = c * cell_w
        oy = r * cell_h

        p.setPen(QPen(QColor("#e1d5d8"), 1.5))
        p.setBrush(QColor("#fffcf9"))
        p.drawRoundedRect(ox + 6, oy + 6, cell_w - 12, cell_h - 12, 12, 12)

        p.save()
        p.setClipRect(ox + 7, oy + 7, cell_w - 14, cell_h - 46)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#23222b"))
        p.drawRect(ox + cell_w // 2, oy + 7, cell_w // 2 - 7, cell_h - 52)
        p.restore()

        gy = oy + 12 + GROUND_Y
        p.setPen(QPen(QColor("#dfb8c2"), 1.2, Qt.DashLine))
        p.drawLine(ox + 14, gy, ox + cell_w - 14, gy)

        p.save()
        p.translate(ox + 10, oy + 12)
        renderer.render(p, st, scale=1.0)
        p.restore()

        p.setPen(QColor("#5c4d51"))
        p.setFont(font)
        p.drawText(ox + 8, oy + cell_h - 32, cell_w - 16, 22, Qt.AlignCenter, label)

    p.end()
    out_path = os.path.join(ASSETS_DIR, "preview_poses.png")
    img.save(out_path)
    print(f"PREVIEW_POSES_SAVED: {out_path}")
    return out_path


def render_plan_ui_preview(app: QApplication) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        ps = DailyPlanStore(tmp)
        prof = PetProfileStore(tmp)
        win = DailyPlanWindow(ps, prof, ASSETS_DIR)
        win.current_date = "2026-11-27"
        win.refresh()
        win.adjustSize()
        win.show()
        app.processEvents()
        pix = win.grab()
        out_path = os.path.join(ASSETS_DIR, "preview_plan_ui.png")
        pix.save(out_path)
        win.close()
    print(f"PREVIEW_UI_SAVED: {out_path}")
    return out_path


def main() -> int:
    app = QApplication(sys.argv)
    test_stores()
    test_window_tracker(app)
    benchmark_renderer()
    render_pose_preview()
    render_plan_ui_preview(app)
    print("ALL_VERIFICATIONS_PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
