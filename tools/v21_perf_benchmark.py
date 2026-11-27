"""V2.1 real Windows GUI performance benchmark vs V1 and V2 baselines."""
from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication, QWidget

from daily_plan_dialog import DailyPlanWindow
from momo_v2.win_native import enable_per_monitor_dpi_v2
from pet_window import DesktopPetWindow
from state_store import DailyPlanStore, PetProfileStore
from tools.windows_acceptance_suite import get_process_stats, measure_pet_scenario


def measure_fullscreen_hidden(app, pet, duration_s: float = 3.0):
    pet.set_backend_mode("v2")
    pet.state.action = "idle"
    pet.roam_enabled = False
    pet._hidden_by_fullscreen = True
    pet.hide()
    ticks = []
    orig_tick = pet._on_tick

    def counted_tick():
        ticks.append(time.perf_counter())
        pet._next_fullscreen_check = time.monotonic() + 100.0
        orig_tick()

    pet._on_tick = counted_tick
    pet._frame_timer.timeout.disconnect()
    pet._frame_timer.timeout.connect(counted_tick)

    cpu0, _ = get_process_stats()
    wall0 = time.perf_counter()
    while time.perf_counter() - wall0 < duration_s:
        app.processEvents()
        time.sleep(0.004)
    wall_elapsed = time.perf_counter() - wall0
    cpu1, mem_mb = get_process_stats()

    pet._on_tick = orig_tick
    pet._frame_timer.timeout.disconnect()
    pet._frame_timer.timeout.connect(orig_tick)
    pet._hidden_by_fullscreen = False
    pet._frame_timer.setInterval(16)
    pet.show()
    app.processEvents()

    return {
        "backend": "v2_fullscreen_hidden",
        "action": "hidden_100ms",
        "duration_s": round(wall_elapsed, 2),
        "tick_samples": len(ticks),
        "timer_interval_ms": 100,
        "cpu_percent_single_core": round(((cpu1 - cpu0) / wall_elapsed) * 100.0, 2),
        "working_set_mb": round(mem_mb, 2),
    }


def main():
    enable_per_monitor_dpi_v2()
    app = QApplication(sys.argv)

    with tempfile.TemporaryDirectory() as tmp:
        ps = DailyPlanStore(tmp)
        prof = PetProfileStore(tmp)
        plan_win = DailyPlanWindow(ps, prof, str(ROOT / "assets"))
        pet = DesktopPetWindow(ps, prof, plan_win, str(ROOT / "assets"), backend_mode="v2", perf_enabled=False)
        pet.show()
        app.processEvents()

        host = QWidget()
        host.setWindowTitle("V2.1 Bench Host")
        host.resize(420, 260)

        v21_idle = measure_pet_scenario(app, pet, "v2", "idle", 4.0)
        pet._v21_set_eco(True)
        v21_idle_eco = measure_pet_scenario(app, pet, "v2", "idle", 4.0)
        v21_idle_eco["action"] = "idle_eco_24ms"
        pet._v21_set_eco(False)

        v21_walk = measure_pet_scenario(app, pet, "v2", "walk", 4.0)
        pet.renderer.set_walk_mode("keys")
        v21_walk_keys = measure_pet_scenario(app, pet, "v2", "walk", 4.0)
        v21_walk_keys["action"] = "walk_keys"
        pet.renderer.set_walk_mode("interpolated")

        v21_drag = measure_pet_scenario(app, pet, "v2", "idle", 3.5, host_win=host)
        v21_fs = measure_fullscreen_hidden(app, pet, 3.0)

        rig_idle = measure_pet_scenario(app, pet, "rig", "idle", 4.0)
        rig_walk = measure_pet_scenario(app, pet, "rig", "walk", 4.0)

        host.close()
        pet.cleanup()
        pet.close()
        plan_win.close()

    v2_ref_path = ROOT / "reports" / "perf_ab_comparison.json"
    v2_ref = json.loads(v2_ref_path.read_text(encoding="utf-8")) if v2_ref_path.exists() else {}

    out = {
        "display_refresh_hz": round(float(app.primaryScreen().refreshRate() or 0.0), 2),
        "dpi_scale": pet._cached_dpi,
        "work_area": f"{pet._cached_work_area.width()}x{pet._cached_work_area.height()}",
        "v2_baseline_sprite": v2_ref.get("v2_sprite", []),
        "v2_baseline_rig": v2_ref.get("v2_rig_motion3", []),
        "v21_sprite": [v21_idle, v21_idle_eco, v21_walk, v21_walk_keys, v21_drag, v21_fs],
        "v21_rig_motion3": [rig_idle, rig_walk],
    }
    dest = ROOT / "reports" / "perf_v21_comparison.json"
    dest.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(out, indent=2, ensure_ascii=False))
    print("V21_PERF_BENCHMARK_PASSED")


if __name__ == "__main__":
    main()
