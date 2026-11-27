"""Dependency-free, monotonic animation, motion3 curve evaluator, and attachment calculations."""
from bisect import bisect_right
from dataclasses import dataclass
from itertools import accumulate
from pathlib import Path
import json
import math
import time
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class Clip:
    name: str
    frames: tuple[str, ...]
    durations_ms: tuple[float, ...]
    loop: bool
    direction: str = "front"

    def __post_init__(self):
        if not self.frames or len(self.frames) != len(self.durations_ms):
            raise ValueError(f"{self.name}: frames/durations mismatch")
        if any(not math.isfinite(d) or d <= 0 for d in self.durations_ms):
            raise ValueError(f"{self.name}: invalid duration")
        object.__setattr__(self, "ends", tuple(accumulate(self.durations_ms)))

    @property
    def length_ms(self):
        return self.ends[-1]

    def index(self, elapsed_s: float):
        if not math.isfinite(elapsed_s):
            raise ValueError("non-finite clock")
        ms = max(0.0, elapsed_s) * 1000.0
        if self.loop:
            ms %= self.length_ms
        return min(len(self.frames) - 1, bisect_right(self.ends, ms))

    def finished(self, elapsed_s):
        return not self.loop and elapsed_s * 1000.0 >= self.length_ms


class Library:
    def __init__(self, root):
        self.root = Path(root).resolve()
        m = json.loads((self.root / "assets/manifest.json").read_text(encoding="utf-8"))
        self.canvas = tuple(m["canvas"])
        self.anchor = tuple(m["anchor"])
        self.logical_scale = float(m["logical_scale"])
        self.aliases = dict(m["aliases"])
        self.clips: Dict[str, Clip] = {}
        for name, c in m["actions"].items():
            for f in c["frames"]:
                p = (self.root / f).resolve()
                if not p.is_relative_to(self.root) or not p.is_file():
                    raise ValueError(f"missing or unsafe path: {f}")
            self.clips[name] = Clip(
                name,
                tuple(c["frames"]),
                tuple(c["durations_ms"]),
                c["loop"],
                c["direction"],
            )

    def resolve(self, name):
        return self.clips.get(self.aliases.get(name, name))


class Player:
    """One time base; action-local playhead, with optional one-shot interruption and sustain support."""

    SUSTAIN_ACTIONS = {"peek", "mug", "shy"}
    LOOP_WHEN_ACTIVE = {"eat", "happy"}

    def __init__(self, library, clock=time.monotonic):
        self.library = library
        self.clock = clock
        self.action = None
        self.seq = None
        self.started = 0.0
        self.interrupt = None
        self.interrupted_at = 0.0

    def sample(self, action, *, blink=False, speed=1.0, now=None, seq=0):
        now = self.clock() if now is None else now
        if action != self.action or seq != self.seq:
            self.action = action
            self.seq = seq
            self.started = now
            self.interrupt = None
        clip = self.library.resolve(action)
        if clip is None:
            return None
        if blink and action in ("idle", "sit", "study") and self.interrupt is None:
            self.interrupt = "blink"
            self.interrupted_at = now
        elif not blink:
            self.interrupt = None
        if self.interrupt:
            b = self.library.clips[self.interrupt]
            if not b.finished(now - self.interrupted_at):
                return b, b.index(now - self.interrupted_at)
        return clip, clip.index((now - self.started) * max(0.0, speed))

    def sample_sustained(
        self,
        action: str,
        *,
        blink: bool = False,
        speed: float = 1.0,
        now: Optional[float] = None,
        seq: int = 0,
    ) -> Optional[Tuple[Clip, int, str]]:
        """Sample clip while holding expressive peak pose on sustained actions instead of freezing on exit."""
        now = self.clock() if now is None else now
        if action != self.action or seq != self.seq:
            self.action = action
            self.seq = seq
            self.started = now
            self.interrupt = None
        clip = self.library.resolve(action)
        if clip is None:
            return None

        if blink and action in ("idle", "sit", "study") and self.interrupt is None:
            self.interrupt = "blink"
            self.interrupted_at = now
        elif not blink:
            self.interrupt = None

        if self.interrupt:
            b = self.library.clips[self.interrupt]
            if not b.finished(now - self.interrupted_at):
                return b, b.index(now - self.interrupted_at), "interrupt"

        elapsed = max(0.0, now - self.started) * max(0.0, speed)
        if action in self.SUSTAIN_ACTIONS and len(clip.frames) >= 3:
            # Enter smoothly through 0 -> 1 -> 2, then sustain on peak frame 2 with gentle breathing
            sustain_end_ms = clip.ends[2]
            if elapsed * 1000.0 >= sustain_end_ms:
                return clip, 2, "sustain"
            return clip, clip.index(elapsed), "enter"

        if action in self.LOOP_WHEN_ACTIVE:
            ms = (elapsed * 1000.0) % clip.length_ms
            idx = min(len(clip.frames) - 1, bisect_right(clip.ends, ms))
            return clip, idx, "loop"

        return clip, clip.index(elapsed), "loop"


def eval_motion3_curve(segments: List[float], t: float) -> float:
    """Evaluate Cubism motion3 Segments array at time t (supports type 0 linear and type 1 cubic Bezier)."""
    if not segments or len(segments) < 2:
        return 0.0
    if t <= segments[0]:
        return float(segments[1])

    idx = 2
    t0 = float(segments[0])
    v0 = float(segments[1])
    n = len(segments)
    while idx < n:
        seg_type = int(segments[idx])
        if seg_type == 0 and idx + 2 < n:
            t1 = float(segments[idx + 1])
            v1 = float(segments[idx + 2])
            if t <= t1:
                dt = max(1e-6, t1 - t0)
                u = max(0.0, min(1.0, (t - t0) / dt))
                return v0 + (v1 - v0) * u
            t0, v0 = t1, v1
            idx += 3
        elif seg_type == 1 and idx + 6 < n:
            ct1, cv1 = float(segments[idx + 1]), float(segments[idx + 2])
            ct2, cv2 = float(segments[idx + 3]), float(segments[idx + 4])
            t1, v1 = float(segments[idx + 5]), float(segments[idx + 6])
            if t <= t1:
                dt = max(1e-6, t1 - t0)
                u = max(0.0, min(1.0, (t - t0) / dt))
                om = 1.0 - u
                # Evaluate value cubic Bezier directly (Cubism standard time-monotone approximation)
                return (
                    (om**3) * v0
                    + 3.0 * (om**2) * u * cv1
                    + 3.0 * om * (u**2) * cv2
                    + (u**3) * v1
                )
            t0, v0 = t1, v1
            idx += 7
        elif seg_type in (2, 3) and idx + 2 < n:
            t1 = float(segments[idx + 1])
            v1 = float(segments[idx + 2])
            if t <= t1:
                return v0 if seg_type == 2 else v1
            t0, v0 = t1, v1
            idx += 3
        else:
            break
    return v0


class MotionCurvePlayer:
    """Loads parameter_contract.json + 15 motion3.json files with cross-fade & spring physics."""

    ACTION_TO_MOTION = {
        "idle": "Idle",
        "blink": "Blink",
        "walk": "Walk",
        "run": "Run",
        "sleep": "Sleep",
        "peek": "Peek",
        "happy": "Happy",
        "shy": "Shy",
        "eat": "Eat",
        "mug": "Mug",
        "study": "Study",
        "sit": "Idle",
        "climb": "Climb",
        "dangled": "Drag",
        "fall": "Fall",
        "land": "Land",
    }

    def __init__(self, live2d_root: Path) -> None:
        self.root = Path(live2d_root).resolve()
        contract = json.loads((self.root / "parameter_contract.json").read_text(encoding="utf-8"))
        self.params: Dict[str, dict] = {p["id"]: p for p in contract["parameters"]}
        self.defaults: Dict[str, float] = {p["id"]: float(p["default"]) for p in contract["parameters"]}
        self.motions: Dict[str, dict] = {}
        for mp in sorted((self.root / "motions").glob("*.motion3.json")):
            key = mp.name.split(".")[0]
            self.motions[key] = json.loads(mp.read_text(encoding="utf-8"))

        self._cur_action: Optional[str] = None
        self._cur_seq: Optional[int] = None
        self._prev_values: Dict[str, float] = dict(self.defaults)
        self._started_at: float = 0.0
        self._fade_duration: float = 0.15

        # Spring physics states (ahoge, cape, poms)
        self._phys_pos: Dict[str, float] = {"ParamAhoge": 0.0, "ParamCapeSway": 0.0, "ParamPomL": 0.0, "ParamPomR": 0.0}
        self._phys_vel: Dict[str, float] = {k: 0.0 for k in self._phys_pos}
        self._last_eval: Optional[float] = None

    def _sample_motion_raw(self, motion_name: str, elapsed: float) -> Dict[str, float]:
        vals = dict(self.defaults)
        m = self.motions.get(motion_name)
        if not m:
            return vals
        meta = m["Meta"]
        dur = max(1e-4, float(meta["Duration"]))
        sustained = motion_name in ("Mug", "Peek", "Shy")
        hold_t = dur * 0.55
        if meta.get("Loop", False) or motion_name in ("Eat", "Happy"):
            t = max(0.0, elapsed) % dur
        elif sustained:
            t = min(hold_t, max(0.0, elapsed))
        else:
            t = min(dur, max(0.0, elapsed))
        for curve in m.get("Curves", []):
            cid = curve["Id"]
            if cid in self.params:
                raw = eval_motion3_curve(curve["Segments"], t)
                p = self.params[cid]
                vals[cid] = max(float(p["min"]), min(float(p["max"]), raw))
        if sustained and elapsed >= hold_t:
            vals["ParamBreath"] = 0.5 + 0.22 * math.sin(elapsed * 2.0)
        return vals

    def evaluate(
        self,
        action: str,
        now: float,
        *,
        eye_dx: float = 0.0,
        eye_dy: float = 0.0,
        drag_vx: float = 0.0,
        blink: bool = False,
        seq: int = 0,
    ) -> Dict[str, float]:
        if self._cur_action is None:
            self._cur_action = action
            self._cur_seq = seq
            self._started_at = now
        elif action != self._cur_action or seq != self._cur_seq:
            self._prev_values = self._sample_motion_raw(
                self.ACTION_TO_MOTION.get(self._cur_action, "Idle"),
                max(0.0, now - self._started_at),
            )
            self._cur_action = action
            self._cur_seq = seq
            self._started_at = now

        motion_name = self.ACTION_TO_MOTION.get(action, "Idle")
        elapsed = max(0.0, now - self._started_at)
        target_vals = self._sample_motion_raw(motion_name, elapsed)

        # Cross-fade from previous motion
        blend = min(1.0, elapsed / self._fade_duration) if self._fade_duration > 0 else 1.0
        vals = {
            k: self._prev_values.get(k, target_vals[k]) * (1.0 - blend) + target_vals[k] * blend
            for k in target_vals
        }

        # Eye tracking & blink overlay
        vals["ParamEyeBallX"] = max(-1.0, min(1.0, eye_dx / 2.5))
        vals["ParamEyeBallY"] = max(-1.0, min(1.0, -eye_dy / 2.0))
        if blink and action not in ("sleep", "eat", "happy"):
            vals["ParamEyeLOpen"] = 0.08
            vals["ParamEyeROpen"] = 0.08

        # Multi-pendulum spring physics for Ahoge, CapeSway, Poms
        dt = 0.016 if self._last_eval is None else max(0.001, min(0.05, now - self._last_eval))
        self._last_eval = now
        ext_impulse = max(-0.85, min(0.85, -drag_vx * 0.028))
        for k, stiffness, damping in (
            ("ParamAhoge", 85.0, 9.5),
            ("ParamCapeSway", 65.0, 8.5),
            ("ParamPomL", 95.0, 10.0),
            ("ParamPomR", 95.0, 10.0),
        ):
            target_k = vals[k] + ext_impulse * (1.2 if k == "ParamAhoge" else 0.9)
            force = (target_k - self._phys_pos[k]) * stiffness - self._phys_vel[k] * damping
            self._phys_vel[k] += force * dt
            self._phys_pos[k] += self._phys_vel[k] * dt
            p = self.params[k]
            vals[k] = max(float(p["min"]), min(float(p["max"]), self._phys_pos[k]))

        return vals


@dataclass(frozen=True)
class Rect:
    left: int
    top: int
    right: int
    bottom: int

    def __post_init__(self):
        if self.right <= self.left or self.bottom <= self.top:
            raise ValueError("invalid rectangle")


def follow_surface(previous, current, fx, fy, margin=10):
    """Translate by the window movement, not by the clipped platform's left edge."""
    if current is None:
        return None
    dx = current.left - previous.left if previous else 0
    target = fx + dx
    if not current.left + margin <= target <= current.right - margin:
        return None
    return target, float(current.top)


def subtract_intervals(left, right, occluders):
    pieces = [(left, right)] if right > left else []
    for a, b in occluders:
        if b <= a:
            continue
        nxt = []
        for x, y in pieces:
            if b <= x or a >= y:
                nxt.append((x, y))
            else:
                if x < a:
                    nxt.append((x, a))
                if b < y:
                    nxt.append((b, y))
        pieces = nxt
    return pieces


class Perf:
    def __init__(self, limit=600):
        from collections import deque

        self.draw = deque(maxlen=limit)
        self.interval = deque(maxlen=limit)
        self.last = None

    def record(self, start, end):
        self.draw.append((end - start) * 1000.0)
        if self.last is not None and start > self.last:
            self.interval.append(start - self.last)
        self.last = start

    def report(self):
        d = sorted(self.draw)
        n = len(d)
        return {
            "samples": n,
            "paint_callback_fps": (len(self.interval) / sum(self.interval) if self.interval else None),
            "mean_paint_ms": sum(d) / n if n else None,
            "p95_paint_ms": d[max(0, math.ceil(n * 0.95) - 1)] if n else None,
            "note": "Qt paint callback cadence, not DWM display present FPS",
        }
