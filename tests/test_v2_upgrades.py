import json
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from momo_v2.core import Library, MotionCurvePlayer, Player, eval_motion3_curve
from momo_v2.win_native import phys_to_logical_rect


class V2UpgradeTests(unittest.TestCase):
    def test_sustained_peek_mug_shy_never_freeze_on_retreat(self):
        lib = Library(ROOT)
        t = [0.0]
        p = Player(lib, clock=lambda: t[0])
        for act in ("peek", "mug", "shy"):
            res0 = p.sample_sustained(act, now=0.0)
            self.assertEqual(res0[1], 0)
            res_long = p.sample_sustained(act, now=25.0)
            self.assertEqual(res_long[1], 2, f"{act} should sustain at peak frame 2, not retreat frame 3")
            self.assertEqual(res_long[2], "sustain")

    def test_eat_and_happy_loop_when_active(self):
        lib = Library(ROOT)
        p = Player(lib, clock=lambda: 0.0)
        c = lib.resolve("happy")
        res = p.sample_sustained("happy", now=(c.length_ms / 1000.0) + 0.05)
        self.assertIsNotNone(res)
        self.assertEqual(res[2], "loop")
        self.assertEqual(res[1], 0)

    def test_motion3_curve_evaluator_and_rig_player(self):
        self.assertAlmostEqual(eval_motion3_curve([0.0, 0.0, 0, 1.0, 10.0], 0.5), 5.0)
        # Cubic Bezier segment type 1
        val_b = eval_motion3_curve([0.0, 0.0, 1, 0.25, 0.0, 0.75, 10.0, 1.0, 10.0], 0.5)
        self.assertAlmostEqual(val_b, 5.0, places=3)

        player = MotionCurvePlayer(ROOT / "live2d")
        self.assertEqual(len(player.motions), 15)
        vals = player.evaluate("walk", 0.2, eye_dx=2.0, eye_dy=-1.0, drag_vx=12.0, blink=True)
        self.assertGreater(vals["ParamEyeBallX"], 0.5)
        self.assertLess(vals["ParamEyeLOpen"], 0.2)
        for pid, pmeta in player.params.items():
            self.assertGreaterEqual(vals[pid], pmeta["min"] - 1e-6)
            self.assertLessEqual(vals[pid], pmeta["max"] + 1e-6)

    def test_multi_monitor_negative_coords_and_mixed_dpi(self):
        # Left monitor: physical [-1920, 0, 0, 1080], DPR 1.0, logical (-1920, 0)
        # Primary monitor: physical [0, 0, 2560, 1440], DPR 1.25, logical (0, 0)
        screens = [
            (-1920, 0, 0, 1080, 1.0, -1920, 0),
            (0, 0, 2560, 1440, 1.25, 0, 0),
        ]
        l_rect = phys_to_logical_rect((-1500, 100, -1000, 600), screens)
        self.assertEqual(l_rect, (-1500, 100, -1000, 600))
        p_rect = phys_to_logical_rect((250, 125, 1250, 625), screens)
        self.assertEqual(p_rect, (200, 100, 1000, 500))

    def test_rig_ready_psd_28_layers(self):
        psd = ROOT / "live2d" / "artwork" / "Momo_rig_ready_v2.psd"
        meta = json.loads((ROOT / "live2d" / "artwork" / "rig_layers.json").read_text(encoding="utf-8"))
        self.assertTrue(psd.is_file())
        self.assertEqual(len(meta["layers"]), 28)
        with psd.open("rb") as f:
            head = f.read(26)
            self.assertEqual(head[:6], b"8BPS\x00\x01")
            for _ in range(2):
                n = struct.unpack(">I", f.read(4))[0]
                f.seek(n, 1)
            _len_lam = struct.unpack(">I", f.read(4))[0]
            _len_li = struct.unpack(">I", f.read(4))[0]
            count = abs(struct.unpack(">h", f.read(2))[0])
        self.assertEqual(count, 28)


if __name__ == "__main__":
    unittest.main()
