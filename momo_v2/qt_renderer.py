"""Qt sprite + 2.5D motion3 rig + optional Live2D FBO renderer."""
from __future__ import annotations

import math
from pathlib import Path
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QPixmap

from .core import Library, Player
from .rig_engine import LayeredRigRenderer


def renderer_class(legacy, package_root, walk_mode="interpolated", model_path=None, backend_mode="v2"):
    class V2Renderer(legacy):
        def __init__(self):
            super().__init__()
            self.library = Library(package_root)
            self.player = Player(self.library)
            self.walk_mode = walk_mode
            self.backend_mode = backend_mode  # "v2" | "rig" | "v1" | "live2d"
            self.pixmaps = {}
            self.owner = None
            self.live = None
            self.live_error = None
            self.rig = LayeredRigRenderer(package_root)

            # Pre-decode once outside paint path
            for clip in self.library.clips.values():
                for name in clip.frames:
                    if name not in self.pixmaps:
                        image = QImage(str(Path(package_root) / name))
                        if image.isNull():
                            raise RuntimeError(f"Cannot decode {name}")
                        self.pixmaps[name] = QPixmap.fromImage(
                            image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
                        )

            if model_path:
                try:
                    from .live2d_backend import Live2DBackend

                    self.live = Live2DBackend(model_path)
                    if self.backend_mode == "v2":
                        self.backend_mode = "live2d"
                except Exception as e:
                    self.live_error = str(e)
                    print("Live2D disabled; using PNG backend:", e, flush=True)

        def set_backend_mode(self, mode: str) -> None:
            if mode in ("v2", "rig", "v1", "live2d"):
                self.backend_mode = mode

        def set_walk_mode(self, mode: str) -> None:
            if mode in ("interpolated", "keys"):
                self.walk_mode = mode

        def render(self, painter, state, scale=1.0):
            action = state.action

            # 1. Optional real Cubism Live2D model path
            if (
                self.backend_mode == "live2d"
                and self.live
                and self.live.supports(action)
                and action not in ("climb", "dangled", "fall", "peek")
                and getattr(state, "hat", "none") == "none"
            ):
                try:
                    image = self.live.frame(state)
                    painter.save()
                    try:
                        painter.scale(scale, scale)
                        x, y, w, h = self.live.destination
                        painter.drawImage(QRectF(x + state.sub_x, y + state.sub_y, w, h), image)
                    finally:
                        painter.restore()
                    return
                except Exception as e:
                    self.live_error = str(e)
                    self.live.close()
                    self.live = None
                    print("Live2D frame failed; using PNG backend:", e, flush=True)

            # 2. Legacy V1 original sprite renderer (explicit opt-in fallback)
            if self.backend_mode == "v1":
                return super().render(painter, state, scale)

            # 3. 2.5D Parametric Rig driven by 28 upgraded PSD layers + 15 motion3.json curves
            if self.backend_mode == "rig":
                self.rig.render(painter, state, scale=scale, owner=self)
                return

            # 4. V2 Unified 384x384 Animated Sprite Backend (zero mixed V1/V2 style!)
            clip_action = action
            extra_rot = 0.0
            extra_dy = 0.0
            pivot_top = False

            if self.walk_mode == "keys" and action in ("walk", "run"):
                clip_action = "walk_key"
            elif action == "dangled":
                clip_action = "happy"
                pivot_top = True
                extra_rot = max(-24.0, min(24.0, -state.drag_vx * 1.15)) + math.sin(state.t * 5.5) * 3.0
            elif action == "fall":
                clip_action = "happy"
                extra_rot = math.sin(state.t * 6.0) * 4.0
            elif action == "climb":
                clip_action = "walk_key" if self.walk_mode == "keys" else "walk"
                extra_rot = -10.0 * state.facing + math.sin(state.t * 5.5) * 3.5
            elif action == "study":
                extra_rot = math.sin(state.t * 1.1) * 1.1
                extra_dy = 1.5
            elif action == "sit":
                extra_rot = -3.0 + math.sin(state.t * 1.3) * 1.4
                extra_dy = 1.2

            speed = 1.55 if action == "run" else 1.0
            if action in ("dangled", "fall"):
                clip = self.library.resolve(clip_action)
                index = 2 if action == "dangled" else 1
                phase = "sustain"
            else:
                sample = self.player.sample_sustained(
                    clip_action,
                    blink=bool(getattr(state, "blink", False)),
                    speed=speed,
                    seq=int(getattr(state, "action_seq", 0)),
                )
                if sample is None:
                    return super().render(painter, state, scale)
                clip, index, phase = sample

            if getattr(state, "frame_override", None) is not None:
                index = int(state.frame_override) % len(clip.frames)

            px = self.pixmaps[clip.frames[index]]
            unit = self.library.logical_scale
            ax, ay = self.library.anchor
            cx = 90.0 + state.sub_x
            cy = 160.0 + state.sub_y

            painter.save()
            try:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
                painter.scale(scale, scale)

                if action == "study":
                    painter.save()
                    painter.translate(cx, cy)
                    self._draw_study_desk_back(painter)
                    painter.restore()
                elif action == "sit":
                    painter.save()
                    painter.translate(cx, cy)
                    self._draw_sit_cushion(painter)
                    painter.restore()

                # Continuous subtle breathing when holding peak frame of peek/mug/shy
                sustain_sy = 1.0
                sustain_sx = 1.0
                if phase == "sustain" and action in ("peek", "mug", "shy"):
                    b = math.sin(state.t * 2.0)
                    sustain_sy = 1.0 + 0.015 * b
                    sustain_sx = 1.0 - 0.008 * b

                painter.save()
                if pivot_top:
                    painter.translate(cx, cy - 118.0)
                    painter.rotate(extra_rot)
                    painter.translate(0.0, 118.0)
                else:
                    painter.translate(cx, cy + extra_dy)
                    if abs(extra_rot) > 1e-3:
                        painter.rotate(extra_rot)

                sx = max(0.85, min(1.15, getattr(state, "squash_x", 1.0))) * sustain_sx
                sy = max(0.82, min(1.12, getattr(state, "squash_y", 1.0))) * sustain_sy
                painter.scale(sx, sy)
                if clip.direction == "right" and state.facing < 0:
                    painter.scale(-1.0, 1.0)

                painter.drawPixmap(
                    QRectF(-ax * unit, -ay * unit, px.width() * unit, px.height() * unit),
                    px,
                    QRectF(px.rect()),
                )

                hat = getattr(state, "hat", "none")
                if hat != "none":
                    offsets = {
                        "sleep": (-26, -86),
                        "mug": (22, -112),
                        "peek": (0, -79),
                        "walk": (0, -111),
                        "run": (0, -111),
                    }
                    hx, hy = offsets.get(action, (0, -116))
                    self._draw_hat(painter, hat, hx, hy)
                painter.restore()

                if action == "study":
                    painter.save()
                    painter.translate(cx, cy)
                    self._draw_study_desk_front(painter, state.t)
                    painter.restore()
                elif action == "sit":
                    painter.save()
                    painter.translate(cx, cy)
                    self._draw_daydream_bubble(painter, state.t)
                    painter.restore()
            finally:
                painter.restore()

            painter.save()
            try:
                painter.scale(scale, scale)
                self._draw_particles(painter, state, cx, cy)
            finally:
                painter.restore()

    return V2Renderer
