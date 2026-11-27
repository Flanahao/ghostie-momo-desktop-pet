from __future__ import annotations

import math
import os
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)

CANVAS_SIZE = 180
GROUND_Y = 160

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SPRITES_DIR = os.path.join(BASE_DIR, "assets", "sprites")

OUTLINE = QColor("#6d5a5e")
PASTEL_GOLD = QColor("#f5cb75")
PASTEL_PINK = QColor("#f2a6b3")
PASTEL_BLUE = QColor("#8ea5c0")


@dataclass
class PetRenderState:
    action: str = "idle"
    facing: int = 1  # 1 = right, -1 = left
    t: float = 0.0
    sub_x: float = 0.0
    sub_y: float = 0.0
    frame_override: Optional[int] = None
    eye_dx: float = 0.0
    eye_dy: float = 0.0
    ahoge_angle: float = 0.0
    drag_vx: float = 0.0
    squash_x: float = 1.0
    squash_y: float = 1.0
    ghost_dx: float = 0.0
    ghost_dy: float = 0.0
    hat: str = "none"
    snack: str = "cocoa"
    blink: bool = False
    affection_fx: float = 0.0
    action_seq: int = 0


class ChibiRenderer:
    """Unified V1 Ghostie Momo renderer with pre-scaled QPixmap cache & 83FPS smooth interpolation."""

    # Precomputed target logical size (target_w, target_h) per sprite for consistent head-to-body ratio
    PRESCALE_FACTOR = 2.5

    def __init__(self) -> None:
        self._pixmaps: Dict[str, QPixmap] = {}
        self._logical_sizes: Dict[str, Tuple[float, float]] = {}

        names = [
            "hero_sit",
            "peek",
            "sleep",
            "sit_3q",
            "waddle",
            "cling_mug",
            "shy",
            "turn_front",
            "turn_side_l",
            "turn_back",
            "turn_side_r",
        ]
        # Target heights calibrated so head width (~74px) stays uniform across idle, walk, run, sit, etc.
        target_specs = {
            "hero_sit": (None, 128.0),
            "turn_side_r": (None, 116.0),
            "turn_side_l": (None, 116.0),
            "waddle": (None, 98.0),  # Calibrated to match idle/walk head size without looking fat!
            "peek": (126.0, None),
            "sit_3q": (None, 118.0),
            "cling_mug": (None, 116.0),
            "shy": (None, 116.0),
            "sleep": (136.0, None),
            "turn_back": (None, 114.0),
            "turn_front": (None, 118.0),
        }

        for name in names:
            path = os.path.join(SPRITES_DIR, f"{name}.png")
            if not os.path.exists(path):
                continue
            img = QImage(path)
            if img.isNull():
                continue
            iw, ih = float(img.width()), float(img.height())
            tw, th = target_specs.get(name, (None, 118.0))
            if tw is not None:
                lw = tw
                lh = tw * (ih / iw)
            else:
                lh = th or 118.0
                lw = lh * (iw / ih)
            self._logical_sizes[name] = (lw, lh)
            pw = max(1, int(round(lw * self.PRESCALE_FACTOR)))
            ph = max(1, int(round(lh * self.PRESCALE_FACTOR)))
            scaled = img.scaled(pw, ph, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self._pixmaps[name] = QPixmap.fromImage(scaled)

    def render(self, painter: QPainter, state: PetRenderState, scale: float = 1.0) -> None:
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        painter.scale(scale, scale)

        action = state.action
        t = state.t
        cx = 90.0 + state.sub_x
        base_y = float(GROUND_Y) + state.sub_y

        sprite_key = "hero_sit"
        flip_x = False
        dx = 0.0
        dy = 0.0
        rot_deg = 0.0
        pivot_top = False
        sx_extra = 1.0
        sy_extra = 1.0
        hat_offset = (0.0, -118.0)

        if action == "idle":
            sprite_key = "hero_sit"
            breath = math.sin(t * 2.0)
            sy_extra = 1.0 + 0.018 * breath
            sx_extra = 1.0 - 0.011 * breath
            rot_deg = math.sin(t * 1.0) * 1.0
            hat_offset = (0.0, -118.0)

        elif action == "walk":
            sprite_key = "turn_side_r"
            flip_x = state.facing < 0
            phase = t * 5.2
            dy = -abs(math.sin(phase)) * 2.8
            rot_deg = math.sin(phase) * 2.4
            bounce = math.cos(phase * 2.0)
            sy_extra = 1.0 - 0.018 * bounce
            sx_extra = 1.0 + 0.014 * bounce
            hat_offset = (-3.0 * state.facing, -108.0)

        elif action == "run":
            sprite_key = "waddle"
            flip_x = state.facing < 0
            phase = t * 8.5
            dy = -abs(math.sin(phase)) * 4.8
            rot_deg = 3.0 * state.facing + math.sin(phase) * 3.0
            bounce = math.cos(phase * 2.0)
            sy_extra = 1.0 - 0.025 * bounce
            sx_extra = 1.0 + 0.020 * bounce
            hat_offset = (-2.0 * state.facing, -92.0)

        elif action == "peek":
            sprite_key = "peek"
            dy = 1.5 + math.sin(t * 1.8) * 1.5
            hat_offset = (6.0, -74.0)

        elif action == "sit":
            sprite_key = "sit_3q"
            flip_x = state.facing < 0
            breath = math.sin(t * 1.8)
            sy_extra = 1.0 + 0.015 * breath
            sx_extra = 1.0 - 0.008 * breath
            hat_offset = (4.0 * state.facing, -108.0)

        elif action == "study":
            sprite_key = "hero_sit"
            breath = math.sin(t * 1.6)
            sy_extra = 1.0 + 0.012 * breath
            rot_deg = math.sin(t * 1.1) * 1.1
            dy = 1.5
            hat_offset = (0.0, -118.0)

        elif action in ("eat", "mug"):
            sprite_key = "cling_mug"
            breath = math.sin(t * 2.2)
            sy_extra = 1.0 + 0.016 * breath
            sx_extra = 1.0 - 0.009 * breath
            hat_offset = (3.0, -106.0)

        elif action == "happy":
            sprite_key = "cling_mug"
            jump = abs(math.sin(t * 6.5))
            dy = -jump * 11.0
            rot_deg = math.sin(t * 6.5) * 3.5
            hat_offset = (3.0, -106.0)

        elif action == "shy":
            sprite_key = "shy"
            dx = math.sin(t * 18.0) * 0.85
            breath = math.sin(t * 2.6)
            sy_extra = 1.0 + 0.014 * breath
            hat_offset = (0.0, -106.0)

        elif action == "sleep":
            sprite_key = "sleep"
            breath = math.sin(t * 1.5)
            sy_extra = 1.0 + 0.018 * breath
            sx_extra = 1.0 - 0.008 * breath
            hat_offset = (10.0, -80.0)

        elif action == "climb":
            sprite_key = "turn_back"
            rot_deg = math.sin(t * 5.2) * 3.8
            dy = math.sin(t * 10.4) * 1.5
            hat_offset = (0.0, -106.0)

        elif action == "dangled":
            sprite_key = "turn_front"
            pivot_top = True
            rot_deg = max(-25.0, min(25.0, -state.drag_vx * 1.2)) + math.sin(t * 6.0) * 3.5
            hat_offset = (0.0, -108.0)

        elif action == "fall":
            sprite_key = "turn_front"
            rot_deg = math.sin(t * 6.5) * 4.5
            hat_offset = (0.0, -108.0)

        pix = self._pixmaps.get(sprite_key) or self._pixmaps.get("hero_sit")
        if pix is not None:
            draw_w, draw_h = self._logical_sizes.get(sprite_key, (120.0, 120.0))

            # Ultra-subtle contact shadow only (no hard grey disc!)
            if action not in ("fall", "dangled", "climb", "peek"):
                painter.save()
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(80, 64, 70, 20))
                painter.drawEllipse(QPointF(cx + dx, base_y + 1.0), max(28.0, draw_w * 0.36), 3.4)
                painter.restore()

            # Soft gentle cushion backrest behind Momo while studying, or pastel floor cushion while sitting
            if action == "study":
                painter.save()
                painter.translate(cx, base_y)
                self._draw_study_desk_back(painter)
                painter.restore()
            elif action == "sit":
                painter.save()
                painter.translate(cx, base_y)
                self._draw_sit_cushion(painter)
                painter.restore()

            painter.save()
            anchor_y = (base_y - draw_h * 0.85) if pivot_top else base_y
            painter.translate(cx + dx, anchor_y + dy)
            painter.rotate(rot_deg)
            painter.scale(state.squash_x * sx_extra, state.squash_y * sy_extra)
            if flip_x:
                painter.scale(-1.0, 1.0)

            dest_y = -draw_h * 0.15 if pivot_top else -draw_h
            dest = QRectF(-draw_w / 2.0, dest_y, draw_w, draw_h)
            painter.drawPixmap(dest.toRect(), pix) if False else painter.drawPixmap(
                dest, pix, QRectF(pix.rect())
            )

            # Soft gentle blink overlay for idle when blinking
            if action in ("idle", "study") and state.blink:
                painter.setPen(QPen(QColor("#5b464a"), 2.4, Qt.SolidLine, Qt.RoundCap))
                painter.drawArc(QRectF(-22.0, -64.0, 14.0, 7.0), 195 * 16, 150 * 16)
                painter.drawArc(QRectF(8.0, -64.0, 14.0, 7.0), 195 * 16, 150 * 16)

            if state.hat != "none":
                hx, hy = hat_offset
                if flip_x:
                    hx = -hx
                self._draw_hat(painter, state.hat, hx, hy)

            painter.restore()

            if action == "study":
                painter.save()
                painter.translate(cx, base_y)
                self._draw_study_desk_front(painter, t)
                painter.restore()
            elif action == "sit":
                painter.save()
                painter.translate(cx, base_y)
                self._draw_daydream_bubble(painter, t)
                painter.restore()

        self._draw_particles(painter, state, cx, base_y)
        painter.restore()

    def _draw_sit_cushion(self, p: QPainter) -> None:
        """Draw a soft pastel floor cushion under Momo when sitting/daydreaming."""
        p.save()
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(80, 64, 70, 22))
        p.drawEllipse(QPointF(0.0, 2.0), 50.0, 4.2)
        p.setPen(QPen(OUTLINE, 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(QColor("#fbe4e9"))
        p.drawEllipse(QPointF(0.0, -3.5), 46.0, 10.5)
        p.setPen(QPen(QColor("#e7b7c2"), 1.1, Qt.DashLine))
        p.setBrush(QColor("#fff6f7"))
        p.drawEllipse(QPointF(0.0, -5.0), 37.5, 6.8)
        p.restore()

    def _draw_daydream_bubble(self, p: QPainter, t: float) -> None:
        """Draw floating '...' daydream thought bubble next to Momo's hood."""
        p.save()
        p.setRenderHint(QPainter.Antialiasing, True)
        bob = math.sin(t * 2.0) * 1.8
        p.setPen(QPen(OUTLINE, 1.35))
        p.setBrush(QColor("#fffaf7"))
        p.drawEllipse(QPointF(31.0, -82.0 + bob * 0.4), 2.3, 2.3)
        p.drawEllipse(QPointF(37.5, -90.0 + bob * 0.7), 3.6, 3.6)
        p.drawEllipse(QPointF(52.0, -105.0 + bob), 16.5, 11.0)
        p.setPen(Qt.NoPen)
        for i, dx in enumerate((-5.2, 0.0, 5.2)):
            pulse = 0.55 + 0.45 * max(0.0, math.sin(t * 3.0 - i * 0.9))
            p.setBrush(QColor(122, 102, 108, int(130 + 115 * pulse)))
            p.drawEllipse(QPointF(52.0 + dx, -105.0 + bob), 1.6, 1.6)
        p.restore()

    def _draw_study_desk_back(self, p: QPainter) -> None:
        """Draw floor contact shadow and cozy chair backrest behind Momo."""
        p.save()
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(80, 64, 70, 24))
        p.drawEllipse(QPointF(0.0, 1.2), 52.0, 3.8)
        p.setPen(QPen(OUTLINE, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(QColor("#d9b99b"))
        p.drawRoundedRect(QRectF(-34.0, -50.0, 68.0, 24.0), 6.0, 6.0)
        p.setPen(QPen(QColor("#c7a485"), 1.0))
        p.setBrush(QColor("#fdf3e7"))
        p.drawRoundedRect(QRectF(-29.0, -47.0, 58.0, 18.0), 4.5, 4.5)
        p.restore()

    def _draw_study_desk_front(self, p: QPainter, t: float) -> None:
        """Draw chibi wooden study desk with open textbook, notebook stack, and ghost pen cup."""
        p.save()
        p.setRenderHint(QPainter.Antialiasing, True)

        # Under-desk shading (leaves Momo's white ghost slippers peeking cleanly at y=-11..0)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(88, 68, 72, 36))
        p.drawRoundedRect(QRectF(-41.0, -23.0, 82.0, 11.5), 3.0, 3.0)

        # Back inner legs + front wooden legs
        p.setPen(QPen(OUTLINE, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(QColor("#c5a282"))
        p.drawRoundedRect(QRectF(-39.5, -23.0, 5.0, 19.5), 1.8, 1.8)
        p.drawRoundedRect(QRectF(34.5, -23.0, 5.0, 19.5), 1.8, 1.8)
        p.setBrush(QColor("#dfb995"))
        p.drawRoundedRect(QRectF(-48.5, -24.0, 6.8, 24.5), 2.2, 2.2)
        p.drawRoundedRect(QRectF(41.7, -24.0, 6.8, 24.5), 2.2, 2.2)

        # Tabletop in warm honey oak
        top_path = QPainterPath()
        top_path.moveTo(-50.0, -37.5)
        top_path.lineTo(50.0, -37.5)
        top_path.lineTo(56.0, -28.0)
        top_path.lineTo(-56.0, -28.0)
        top_path.closeSubpath()
        p.setBrush(QColor("#f4e1cb"))
        p.drawPath(top_path)

        p.setPen(QPen(QColor("#fbf0e2"), 1.2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(-48.5, -36.3), QPointF(48.5, -36.3))

        # Front desk apron & subtle center drawer groove
        p.setPen(QPen(OUTLINE, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(QColor("#e2c1a0"))
        p.drawRoundedRect(QRectF(-56.0, -29.0, 112.0, 6.8), 2.8, 2.8)
        p.setPen(QPen(QColor("#b89578"), 1.1))
        p.setBrush(QColor("#ebd0b3"))
        p.drawRoundedRect(QRectF(-14.0, -27.2, 28.0, 3.4), 1.4, 1.4)
        p.setPen(Qt.NoPen)
        p.setBrush(OUTLINE)
        p.drawEllipse(QPointF(0.0, -25.5), 1.1, 1.1)

        # Left prop: stacked pastel notebooks
        p.setPen(QPen(OUTLINE, 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(QColor("#b8d4c8"))
        p.drawRoundedRect(QRectF(-47.0, -35.0, 20.0, 4.2), 1.4, 1.4)
        p.setBrush(QColor("#f2bac4"))
        p.drawRoundedRect(QRectF(-45.5, -38.6, 18.5, 4.0), 1.4, 1.4)
        p.setPen(QPen(QColor("#fffaf0"), 1.1))
        p.drawLine(QPointF(-44.0, -36.6), QPointF(-29.0, -36.6))

        # Right prop: cream ghost pencil cup + highlighter & blue pen
        p.save()
        p.translate(36.0, -36.5)
        p.setPen(QPen(OUTLINE, 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(PASTEL_GOLD)
        p.save()
        p.translate(-2.0, -6.0)
        p.rotate(-10.0)
        p.drawRoundedRect(QRectF(-1.4, -6.5, 2.8, 7.5), 1.0, 1.0)
        p.restore()
        p.setBrush(PASTEL_BLUE)
        p.save()
        p.translate(2.0, -6.0)
        p.rotate(12.0)
        p.drawRoundedRect(QRectF(-1.2, -5.8, 2.4, 6.8), 1.0, 1.0)
        p.restore()
        p.setBrush(QColor("#fff9f2"))
        p.drawRoundedRect(QRectF(-5.5, -6.5, 11.5, 11.0), 3.0, 3.0)
        p.setPen(Qt.NoPen)
        p.setBrush(OUTLINE)
        p.drawEllipse(QPointF(-1.8, -1.5), 1.0, 1.0)
        p.drawEllipse(QPointF(2.3, -1.5), 1.0, 1.0)
        p.restore()

        # Center prop: open textbook lying flat on desk with gentle page flutter/turn
        p.save()
        p.setPen(QPen(OUTLINE, 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(PASTEL_BLUE)
        p.drawRoundedRect(QRectF(-21.0, -39.5, 42.0, 10.5), 2.4, 2.4)
        p.setBrush(QColor("#fffaf0"))
        p.drawRoundedRect(QRectF(-19.2, -41.0, 18.8, 10.5), 1.8, 1.8)
        p.drawRoundedRect(QRectF(0.4, -41.0, 18.8, 10.5), 1.8, 1.8)

        # Pink ribbon bookmark overhanging the front desk edge slightly
        p.setPen(QPen(OUTLINE, 1.2))
        p.setBrush(PASTEL_PINK)
        p.drawRoundedRect(QRectF(2.0, -30.5, 3.2, 5.5), 1.0, 1.0)

        # Text lines & highlight bar on left/right pages
        p.setPen(QPen(QColor("#cbb8b0"), 1.0, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(-16.0, -37.8), QPointF(-3.8, -37.8))
        p.drawLine(QPointF(-16.0, -34.8), QPointF(-4.2, -34.8))
        p.drawLine(QPointF(-16.0, -32.2), QPointF(-6.0, -32.2))
        p.setPen(QPen(QColor("#f4c2cc"), 1.5, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(-15.5, -36.3), QPointF(-6.5, -36.3))

        flip = math.sin(t * 1.6) * 0.7
        p.setPen(QPen(QColor("#cbb8b0"), 1.0, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(3.6, -37.8 + flip), QPointF(15.6, -37.8))
        p.drawLine(QPointF(3.6, -34.8), QPointF(15.6, -34.8 + flip * 0.6))
        p.drawLine(QPointF(3.6, -32.2), QPointF(13.8, -32.2))

        # Periodic page-turn flutter arc
        cycle = t % 6.0
        if cycle < 1.1:
            u = cycle / 1.1
            arc_x = 16.0 * (1.0 - 2.0 * u)
            arc_y = -41.0 - math.sin(u * math.pi) * 6.5
            turn = QPainterPath()
            turn.moveTo(0.0, -40.5)
            turn.quadTo(arc_x * 0.5, arc_y, arc_x, -36.0)
            turn.lineTo(0.0, -31.0)
            turn.closeSubpath()
            p.setPen(QPen(OUTLINE, 1.1))
            p.setBrush(QColor(255, 250, 240, 220))
            p.drawPath(turn)
        p.restore()

        p.restore()

    def _draw_mini_book(self, p: QPainter, x: float, y: float, t: float) -> None:
        p.save()
        p.translate(x, y)
        p.rotate(-6.0)
        p.setPen(QPen(OUTLINE, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(PASTEL_BLUE)
        p.drawRoundedRect(QRectF(-15.0, -3.0, 30.0, 13.0), 2.5, 2.5)
        p.setBrush(QColor("#fffaf0"))
        p.drawRoundedRect(QRectF(-13.5, -5.0, 13.0, 12.0), 2.0, 2.0)
        p.drawRoundedRect(QRectF(0.5, -5.0, 13.0, 12.0), 2.0, 2.0)
        flip = math.sin(t * 1.4) * 1.0
        p.setPen(QPen(QColor("#cbb8b0"), 1.0))
        p.drawLine(QPointF(-10.0, -1.0), QPointF(-3.0, -1.0))
        p.drawLine(QPointF(-10.0, 2.5), QPointF(-3.0, 2.5))
        p.drawLine(QPointF(3.5, -1.0 + flip), QPointF(10.5, -1.0))
        p.drawLine(QPointF(3.5, 2.5), QPointF(10.5, 2.5))
        p.restore()

    def _draw_hat(self, p: QPainter, hat: str, x: float, y: float) -> None:
        p.save()
        p.translate(x, y)
        p.setPen(QPen(OUTLINE, 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))

        if hat == "crown":
            crown = QPainterPath()
            crown.moveTo(-12.0, 2.0)
            crown.lineTo(-14.0, -10.0)
            crown.lineTo(-5.0, -4.0)
            crown.lineTo(0.0, -13.0)
            crown.lineTo(5.0, -4.0)
            crown.lineTo(14.0, -10.0)
            crown.lineTo(12.0, 2.0)
            crown.closeSubpath()
            p.setBrush(PASTEL_GOLD)
            p.drawPath(crown)
            p.setBrush(PASTEL_PINK)
            p.drawEllipse(QPointF(0.0, -4.0), 2.2, 2.2)

        elif hat == "bunny":
            p.setPen(QPen(PASTEL_PINK, 3.0, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawArc(QRectF(-24.0, -3.0, 48.0, 20.0), 25 * 16, 130 * 16)
            p.setPen(QPen(OUTLINE, 1.7))
            for sx, ang in ((-12.0, -10.0), (12.0, 10.0)):
                p.save()
                p.translate(sx, -1.0)
                p.rotate(ang)
                p.setBrush(QColor("#fffcf9"))
                p.drawEllipse(QPointF(0.0, -11.0), 5.6, 13.0)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#f9c9d2"))
                p.drawEllipse(QPointF(0.0, -10.0), 3.0, 8.5)
                p.restore()

        elif hat == "grad_cap":
            p.setBrush(QColor("#696270"))
            board = QPainterPath()
            board.moveTo(0.0, -13.0)
            board.lineTo(21.0, -5.0)
            board.lineTo(0.0, 2.0)
            board.lineTo(-21.0, -5.0)
            board.closeSubpath()
            p.drawPath(board)
            p.drawRect(QRectF(-9.5, -3.0, 19.0, 5.5))
            p.setPen(QPen(PASTEL_GOLD, 2.0, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(0.0, -5.0), QPointF(15.0, -2.0))
            p.drawLine(QPointF(15.0, -2.0), QPointF(16.0, 8.0))

        elif hat == "witch":
            p.setBrush(QColor("#827899"))
            p.drawEllipse(QPointF(0.0, 1.0), 22.0, 5.0)
            cone = QPainterPath()
            cone.moveTo(-13.0, 0.0)
            cone.cubicTo(-9.0, -13.0, 4.0, -22.0, 11.0, -20.0)
            cone.cubicTo(7.0, -11.0, 11.0, -4.0, 13.0, 0.0)
            cone.closeSubpath()
            p.drawPath(cone)
            p.setPen(Qt.NoPen)
            p.setBrush(PASTEL_GOLD)
            p.drawEllipse(QPointF(0.0, -7.5), 2.4, 2.4)

        elif hat == "flower":
            p.save()
            p.translate(-17.0, 3.0)
            p.setBrush(QColor("#fffcf9"))
            for i in range(6):
                a = math.radians(i * 60)
                p.drawEllipse(QPointF(math.cos(a) * 4.8, math.sin(a) * 4.8), 3.2, 3.2)
            p.setBrush(PASTEL_GOLD)
            p.drawEllipse(QPointF(0.0, 0.0), 3.1, 3.1)
            p.restore()

        p.restore()

    def _draw_particles(self, p: QPainter, st: PetRenderState, cx: float, base_y: float) -> None:
        t = st.t

        if st.action == "run":
            p.setPen(Qt.NoPen)
            for i in range(3):
                phase = (t * 2.0 + i * 0.33) % 1.0
                dx = -st.facing * (18.0 + phase * 18.0)
                dy = base_y - 4.0 - phase * 9.0
                alpha = int((1.0 - phase) * 135)
                p.setBrush(QColor(246, 232, 235, alpha))
                p.drawEllipse(QPointF(cx + dx, dy), 4.0 + phase * 2.5, 2.8 + phase * 1.8)

            p.setPen(QColor(135, 115, 122, 200))
            p.setFont(QFont("Microsoft YaHei UI", 11, QFont.Bold))
            ny = 44.0 + math.sin(t * 3.5) * 3.0
            p.drawText(QPointF(cx + st.facing * 42.0, ny), "♪")

        if st.action in ("eat", "mug"):
            p.setPen(QPen(QColor(255, 250, 246, 175), 1.8, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            for sx in (cx - 8.0, cx + 6.0):
                phase = (t * 0.65 + sx * 0.03) % 1.0
                steam = QPainterPath()
                sy0 = base_y - 54.0 - phase * 14.0
                steam.moveTo(sx, sy0)
                steam.cubicTo(sx - 3.5, sy0 - 5.0, sx + 3.5, sy0 - 10.0, sx, sy0 - 15.0)
                p.drawPath(steam)

        if st.action == "shy":
            p.setPen(QColor(232, 130, 148, 220))
            p.setFont(QFont("Microsoft YaHei UI", 10, QFont.Bold))
            p.drawText(QPointF(cx + 42.0, 46.0 + math.sin(t * 7.0) * 2.0), "///")

        if st.action == "sleep":
            p.setFont(QFont("Microsoft YaHei UI", 10, QFont.Bold))
            for i in range(3):
                phase = (t * 0.35 + i * 0.33) % 1.0
                alpha = int((1.0 - phase) * 205)
                p.setPen(QColor(142, 165, 192, alpha))
                p.drawText(
                    QPointF(cx - 58.0 + i * 8.0 + math.sin(phase * 3.5) * 2.5, 78.0 - phase * 22.0),
                    "z" if i == 0 else "Z",
                )

        if st.action in ("happy", "study", "eat") or st.affection_fx > 0.0:
            p.setPen(Qt.NoPen)
            for i in range(3):
                phase = (t * 0.9 + i * 0.33) % 1.0
                hx = cx - 42.0 + i * 42.0 + math.sin(t * 2.5 + i) * 3.5
                hy = 40.0 - phase * 20.0
                alpha = int((1.0 - phase) * 225)
                if st.action == "study" or i == 1:
                    p.setBrush(QColor(245, 203, 117, alpha))
                    self._draw_sparkle(p, hx, hy, 5.0)
                else:
                    p.setBrush(QColor(242, 148, 168, alpha))
                    self._draw_heart(p, hx, hy, 4.5)

    def _draw_heart(self, p: QPainter, x: float, y: float, r: float) -> None:
        h = QPainterPath()
        h.moveTo(x, y + r * 0.6)
        h.cubicTo(x - r * 1.2, y - r * 0.2, x - r * 0.6, y - r * 1.1, x, y - r * 0.4)
        h.cubicTo(x + r * 0.6, y - r * 1.1, x + r * 1.2, y - r * 0.2, x, y + r * 0.6)
        p.drawPath(h)

    def _draw_sparkle(self, p: QPainter, x: float, y: float, r: float) -> None:
        s = QPainterPath()
        s.moveTo(x, y - r)
        s.quadTo(x, y, x + r, y)
        s.quadTo(x, y, x, y + r)
        s.quadTo(x, y, x - r, y)
        s.quadTo(x, y, x, y - r)
        s.closeSubpath()
        p.drawPath(s)
