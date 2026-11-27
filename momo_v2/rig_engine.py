"""2.5D Parametric Layered Rig Renderer driven by parameter_contract.json & 15 motion3.json curves."""
from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Dict, List, Tuple

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QPainterPath, QPixmap

from .core import MotionCurvePlayer


class LayeredRigRenderer:
    """Renders 28 tight-cropped underpainted PSD layers articulated by real Cubism motion3 curves."""

    CANVAS = 627.0
    ANCHOR_X = 330.0
    ANCHOR_Y = 588.0
    LOGICAL_SCALE = 136.0 / 530.0
    PRESCALE = 0.50  # Pre-scale 627x627 -> ~313px max & tight-crop for >20x lower fill rate!

    PIVOTS: Dict[str, Tuple[float, float]] = {
        "Ahoge": (338.0, 92.0),
        "Bangs_and_front_hair": (328.0, 175.0),
        "Hair_side_L_viewer": (420.0, 210.0),
        "Hair_side_R_viewer": (236.0, 215.0),
        "Hood_front": (325.0, 185.0),
        "Face_skin_full": (322.0, 260.0),
        "Mouth": (331.0, 308.0),
        "Blush_L_viewer": (382.0, 299.0),
        "Blush_R_viewer": (276.0, 300.0),
        "GhostCharm": (333.0, 360.0),
        "RibbonBow": (335.0, 370.0),
        "RibbonTail_L_viewer": (346.0, 385.0),
        "RibbonTail_R_viewer": (322.0, 385.0),
        "Pom_L_viewer": (356.0, 442.0),
        "Pom_R_viewer": (314.0, 442.0),
        "Sleeve_L_viewer": (385.0, 330.0),
        "Sleeve_R_viewer": (275.0, 330.0),
        "Leg_L_viewer": (360.0, 475.0),
        "Leg_R_viewer": (292.0, 475.0),
        "Slipper_L_viewer": (368.0, 540.0),
        "Slipper_R_viewer": (290.0, 540.0),
        "Cape_and_remaining_base": (325.0, 380.0),
    }

    HEAD_GROUP = {
        "Ahoge",
        "Eye_L_lash",
        "Eye_L_iris",
        "Eye_L_sclera",
        "Eye_R_lash",
        "Eye_R_iris",
        "Eye_R_sclera",
        "Mouth",
        "Blush_L_viewer",
        "Blush_R_viewer",
        "Bangs_and_front_hair",
        "Face_skin_full",
        "Hair_side_L_viewer",
        "Hair_side_R_viewer",
        "Hood_front",
    }

    def __init__(self, package_root: Path) -> None:
        self.root = Path(package_root).resolve()
        self.live2d_dir = self.root / "live2d"
        self.player = MotionCurvePlayer(self.live2d_dir)

        art_dir = self.live2d_dir / "artwork"
        rig_meta = json.loads((art_dir / "rig_layers.json").read_text(encoding="utf-8"))
        # Store (name, pre-scaled tight QPixmap, dest_rect in 627x627 space)
        self.stack: List[Tuple[str, QPixmap, QRectF]] = []
        for item in reversed(rig_meta["layers"]):
            img = QImage(str(art_dir / item["file"]))
            if img.isNull():
                continue
            x1, y1, x2, y2 = item["bbox"]
            # Pad slightly around bbox to include expanded overlap zones
            bx1 = max(0, x1 - 14)
            by1 = max(0, y1 - 14)
            bx2 = min(img.width(), x2 + 14)
            by2 = min(img.height(), y2 + 14)
            cropped = img.copy(bx1, by1, max(1, bx2 - bx1), max(1, by2 - by1))
            sw = max(1, int(round(cropped.width() * self.PRESCALE)))
            sh = max(1, int(round(cropped.height() * self.PRESCALE)))
            scaled = cropped.scaled(sw, sh, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
            pix = QPixmap.fromImage(scaled.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied))
            self.stack.append((item["name"], pix, QRectF(float(bx1), float(by1), float(bx2 - bx1), float(by2 - by1))))

        self.eye_centers: Dict[str, Tuple[float, float, float, float]] = {}
        for item in rig_meta["layers"]:
            if item["name"] in ("Eye_L_sclera", "Eye_R_sclera"):
                x1, y1, x2, y2 = item["bbox"]
                self.eye_centers[item["name"][:5]] = (
                    (x1 + x2) / 2.0,
                    (y1 + y2) / 2.0,
                    float(x2 - x1),
                    float(y2 - y1),
                )

    def _draw_part(
        self,
        painter: QPainter,
        name: str,
        pix: QPixmap,
        dest: QRectF,
        dx: float = 0.0,
        dy: float = 0.0,
        rot: float = 0.0,
        sx: float = 1.0,
        sy: float = 1.0,
        opacity: float = 1.0,
    ) -> None:
        if opacity <= 0.01:
            return
        px, py = self.PIVOTS.get(name, (self.ANCHOR_X, self.ANCHOR_Y))
        transformed = abs(dx) > 1e-3 or abs(dy) > 1e-3 or abs(rot) > 1e-3 or abs(sx - 1.0) > 1e-4 or abs(sy - 1.0) > 1e-4 or opacity < 0.999
        if not transformed:
            painter.drawPixmap(dest, pix, QRectF(pix.rect()))
            return
        painter.save()
        if opacity < 0.999:
            painter.setOpacity(painter.opacity() * opacity)
        painter.translate(px + dx, py + dy)
        if abs(rot) > 1e-4:
            painter.rotate(rot)
        if abs(sx - 1.0) > 1e-4 or abs(sy - 1.0) > 1e-4:
            painter.scale(sx, sy)
        painter.translate(-px, -py)
        painter.drawPixmap(dest, pix, QRectF(pix.rect()))
        painter.restore()

    def render(self, painter: QPainter, state, scale: float = 1.0, owner=None) -> None:
        now = time.monotonic()
        params = self.player.evaluate(
            state.action,
            now,
            eye_dx=float(getattr(state, "eye_dx", 0.0)),
            eye_dy=float(getattr(state, "eye_dy", 0.0)),
            drag_vx=float(getattr(state, "drag_vx", 0.0)),
            blink=bool(getattr(state, "blink", False)),
            seq=int(getattr(state, "action_seq", 0)),
        )

        cx = 90.0 + float(getattr(state, "sub_x", 0.0))
        cy = 160.0 + float(getattr(state, "sub_y", 0.0))

        body_x = params["ParamBodyAngleX"]
        body_z = params["ParamBodyAngleZ"]
        head_x = params["ParamAngleX"]
        head_y = params["ParamAngleY"]
        head_z = params["ParamAngleZ"]
        if state.action == "sit":
            head_z += -3.5 + math.sin(float(getattr(state, "t", 0.0)) * 1.3) * 1.6
        breath = params["ParamBreath"] - 0.5
        jump = params["ParamJump"]
        squash = params["ParamSquash"] + (float(getattr(state, "squash_x", 1.0)) - 1.0) * 1.5
        ahoge = params["ParamAhoge"]
        cape = params["ParamCapeSway"]
        pom_l = params["ParamPomL"]
        pom_r = params["ParamPomR"]
        leg_l = params["ParamLegL"]
        leg_r = params["ParamLegR"]
        knee_l = params["ParamKneeL"]
        knee_r = params["ParamKneeR"]
        sleeve_l = params["ParamSleeveL"]
        sleeve_r = params["ParamSleeveR"]
        eyeball_x = params["ParamEyeBallX"]
        eyeball_y = params["ParamEyeBallY"]
        eye_open_l = params["ParamEyeLOpen"]
        eye_open_r = params["ParamEyeROpen"]
        blush = params["ParamBlush"]
        peek = params["ParamPeek"]
        sleep_p = params["ParamSleep"]
        shy_p = params["ParamShy"]

        painter.save()
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            painter.scale(scale, scale)
            if state.action == "study" and owner is not None:
                painter.save()
                painter.translate(cx, cy)
                owner._draw_study_desk_back(painter)
                painter.restore()
            elif state.action == "sit" and owner is not None:
                painter.save()
                painter.translate(cx, cy)
                owner._draw_sit_cushion(painter)
                painter.restore()
            painter.translate(cx, cy - jump * 14.0 + peek * 46.0 + sleep_p * 26.0)
            painter.scale(1.0 + squash * 0.09, 1.0 - squash * 0.09)
            if state.facing < 0 and state.action in ("walk", "run", "climb"):
                painter.scale(-1.0, 1.0)
            painter.scale(self.LOGICAL_SCALE, self.LOGICAL_SCALE)
            painter.translate(0.0, -self.ANCHOR_Y)
            painter.translate(body_x * 1.6, breath * -8.0)
            painter.rotate(body_z * 1.1)
            painter.translate(-self.ANCHOR_X, 0.0)

            hx_piv, hy_piv = 328.0, 290.0
            head_pushed = False

            for name, pix, dest in self.stack:
                if name in self.HEAD_GROUP:
                    painter.save()
                    painter.translate(hx_piv + head_x * 0.8, hy_piv + head_y * 0.65 + breath * -4.0)
                    painter.rotate(head_z * 0.85)
                    painter.translate(-hx_piv, -hy_piv)

                    if name == "Ahoge":
                        self._draw_part(painter, name, pix, dest, rot=ahoge * 14.0)
                    elif name in ("Hair_side_L_viewer", "Hair_side_R_viewer"):
                        self._draw_part(painter, name, pix, dest, dx=head_x * 0.25 + cape * 6.0, rot=cape * 4.5)
                    elif name == "Hood_front":
                        self._draw_part(painter, name, pix, dest, dx=head_x * 0.15, sy=1.0 + breath * 0.015)
                    elif name in ("Blush_L_viewer", "Blush_R_viewer"):
                        self._draw_part(painter, name, pix, dest, opacity=0.75 + 0.25 * blush)
                    elif name.startswith("Eye_"):
                        side = name[:5]
                        ex, ey, ew, eh = self.eye_centers.get(side, (320.0, 265.0, 55.0, 55.0))
                        open_v = eye_open_l if side == "Eye_L" else eye_open_r
                        if sleep_p > 0.5:
                            open_v = min(open_v, 0.08)

                        if name.endswith("_sclera"):
                            painter.save()
                            painter.translate(ex, ey)
                            painter.scale(1.0, max(0.08, open_v))
                            painter.translate(-ex, -ey)
                            painter.drawPixmap(dest, pix, QRectF(pix.rect()))
                            painter.restore()
                        elif name.endswith("_iris"):
                            if open_v > 0.18:
                                painter.save()
                                clip_path = QPainterPath()
                                clip_path.addEllipse(QRectF(ex - ew * 0.45, ey - eh * 0.42 * open_v, ew * 0.90, eh * 0.84 * open_v))
                                painter.setClipPath(clip_path)
                                painter.translate(eyeball_x * 7.5, -eyeball_y * 6.0)
                                painter.drawPixmap(dest, pix, QRectF(pix.rect()))
                                painter.restore()
                        elif name.endswith("_lash"):
                            painter.save()
                            painter.translate(ex, ey)
                            painter.scale(1.0, max(0.25, 0.45 + 0.55 * open_v))
                            painter.translate(-ex, -ey)
                            painter.drawPixmap(dest, pix, QRectF(pix.rect()))
                            painter.restore()
                    elif name == "Mouth":
                        m_open = params.get("ParamMouthOpenY", 0.0)
                        self._draw_part(painter, name, pix, dest, sy=1.0 + m_open * 0.8)
                    else:
                        self._draw_part(painter, name, pix, dest)

                    painter.restore()

                elif name == "Cape_and_remaining_base":
                    self._draw_part(painter, name, pix, dest, dx=cape * 9.0, sx=1.0 + cape * 0.025, sy=1.0 + breath * 0.025)
                elif name == "Leg_L_viewer":
                    self._draw_part(painter, name, pix, dest, dy=-knee_l * 16.0, rot=leg_l * 10.0)
                elif name == "Leg_R_viewer":
                    self._draw_part(painter, name, pix, dest, dy=-knee_r * 16.0, rot=leg_r * 10.0)
                elif name == "Slipper_L_viewer":
                    self._draw_part(painter, name, pix, dest, dx=leg_l * 12.0, dy=-knee_l * 24.0, rot=leg_l * 8.0)
                elif name == "Slipper_R_viewer":
                    self._draw_part(painter, name, pix, dest, dx=leg_r * 12.0, dy=-knee_r * 24.0, rot=leg_r * 8.0)
                elif name == "Sleeve_L_viewer":
                    self._draw_part(painter, name, pix, dest, dy=-shy_p * 26.0, rot=-sleeve_l * 11.0 - shy_p * 14.0)
                elif name == "Sleeve_R_viewer":
                    self._draw_part(painter, name, pix, dest, dy=-shy_p * 26.0, rot=sleeve_r * 11.0 + shy_p * 14.0)
                elif name == "Pom_L_viewer":
                    self._draw_part(painter, name, pix, dest, dx=pom_l * 10.0, rot=pom_l * 12.0)
                elif name == "Pom_R_viewer":
                    self._draw_part(painter, name, pix, dest, dx=pom_r * 10.0, rot=pom_r * 12.0)
                elif name == "RibbonTail_L_viewer":
                    self._draw_part(painter, name, pix, dest, rot=pom_l * 8.0)
                elif name == "RibbonTail_R_viewer":
                    self._draw_part(painter, name, pix, dest, rot=pom_r * 8.0)
                else:
                    self._draw_part(painter, name, pix, dest)

            painter.restore()
            painter.save()
            painter.scale(scale, scale)
            if state.action == "study" and owner is not None:
                painter.save()
                painter.translate(cx, cy)
                owner._draw_study_desk_front(painter, state.t)
                painter.restore()
            elif state.action == "sit" and owner is not None:
                painter.save()
                painter.translate(cx, cy)
                owner._draw_daydream_bubble(painter, state.t)
                painter.restore()
            painter.translate(cx, cy - jump * 14.0 + peek * 46.0)
            if owner is not None:
                hat = getattr(state, "hat", "none")
                if hat != "none":
                    owner._draw_hat(painter, hat, head_x * 0.4, -116.0 + head_y * 0.3)
                owner._draw_particles(painter, state, 0.0, 0.0)
        finally:
            painter.restore()
