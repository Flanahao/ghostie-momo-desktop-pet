"""Upgrade 24-layer Live2D PSD draft with underpainting, overlap padding, and split eye parts."""
from __future__ import annotations

import json
import os
import struct
from pathlib import Path
from typing import List, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

BASE_DIR = Path(__file__).resolve().parents[1]
ART_DIR = BASE_DIR / "live2d" / "artwork"
SRC_LAYERS = ART_DIR / "layers"
RIG_LAYERS = ART_DIR / "rig_layers"
OUT_PSD = ART_DIR / "Momo_rig_ready_v2.psd"


def _dilate_rgba_edges(img: Image.Image, pad_px: int = 8) -> Image.Image:
    """Expand opaque pixels outward by pad_px using nearest-color bleed so joints never show gaps."""
    arr = np.array(img.convert("RGBA"), dtype=np.uint8)
    h, w, _ = arr.shape
    alpha = arr[:, :, 3]
    out = arr.copy()

    for _ in range(pad_px):
        cur_a = out[:, :, 3]
        solid = cur_a > 128
        # Shift 4-neighbors to bleed RGB into newly covered border pixels
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            shifted = np.roll(out, shift=(dy, dx), axis=(0, 1))
            s_solid = np.roll(solid, shift=(dy, dx), axis=(0, 1))
            # Avoid wrap-around at borders
            if dy == -1:
                s_solid[-1, :] = False
            elif dy == 1:
                s_solid[0, :] = False
            if dx == -1:
                s_solid[:, -1] = False
            elif dx == 1:
                s_solid[:, 0] = False
            mask = (out[:, :, 3] < 32) & s_solid
            out[mask, :3] = shifted[mask, :3]
            out[mask, 3] = 220

    # Keep original crisp interior pixels untouched
    orig_solid = alpha > 0
    out[orig_solid] = arr[orig_solid]
    return Image.fromarray(out, "RGBA")


def _inpaint_face_underpaint(face_img: Image.Image, eye_boxes: List[List[int]]) -> Image.Image:
    """Fill occluded skin holes (behind eyes/mouth/bangs) with smooth skin gradient covering full eye zones."""
    arr = np.array(face_img.convert("RGBA"), dtype=np.uint8)
    alpha = arr[:, :, 3]
    ys, xs = np.where(alpha > 180)
    if len(xs) == 0:
        return face_img

    skin_samples = arr[ys, xs, :3]
    bright = skin_samples[skin_samples.mean(axis=1) > 210]
    med = np.median(bright if len(bright) > 20 else skin_samples, axis=0).astype(np.uint8)

    y1, y2 = int(ys.min()), int(ys.max())
    x1, x2 = int(xs.min()), int(xs.max())
    for ex1, ey1, ex2, ey2 in eye_boxes:
        x1 = min(x1, ex1 - 4)
        y1 = min(y1, ey1 - 4)
        x2 = max(x2, ex2 + 4)
        y2 = max(y2, ey2 + 4)

    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
    rx = max(20, (x2 - x1) // 2 + 8)
    ry = max(20, (y2 - y1) // 2 + 10)

    base = Image.new("RGBA", face_img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(base)
    d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(int(med[0]), int(med[1]), int(med[2]), 255))
    base = base.filter(ImageFilter.GaussianBlur(1.5))

    base.paste(face_img, (0, 0), face_img)
    return base


def _split_eye_layers(eye_img: Image.Image) -> Tuple[Image.Image, Image.Image, Image.Image]:
    """Split an Eye viewer PNG into (Sclera, Iris_Pupil, Upper_Eyelid_Lash)."""
    arr = np.array(eye_img.convert("RGBA"), dtype=np.uint8)
    h, w, _ = arr.shape
    a = arr[:, :, 3] > 20
    ys, xs = np.where(a)
    if len(xs) == 0:
        empty = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        return empty, eye_img, empty

    x1, x2 = int(xs.min()), int(xs.max())
    y1, y2 = int(ys.min()), int(ys.max())
    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2

    # Sclera base oval (clean off-white behind iris)
    sclera = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sclera)
    sd.ellipse([x1 + 2, y1 + 4, x2 - 2, y2 - 1], fill=(255, 252, 250, 255))

    # Upper lash line (top 36% dark pixels of eye)
    lash_arr = np.zeros_like(arr)
    lash_cut_y = y1 + int((y2 - y1) * 0.40)
    dark = a & (arr[:, :, :3].mean(axis=2) < 115)
    lash_mask = np.zeros((h, w), dtype=bool)
    lash_mask[y1 : lash_cut_y + 2, :] = dark[y1 : lash_cut_y + 2, :]
    lash_arr[lash_mask] = arr[lash_mask]
    lash = Image.fromarray(lash_arr, "RGBA")

    # Iris + pupil + highlights (everything inside eye minus outer white sclera rim & top lash)
    iris_arr = arr.copy()
    iris_arr[lash_mask, 3] = 0
    # Make bright outer sclera pixels transparent on iris layer so iris moves freely over sclera
    bright_sclera = a & (arr[:, :, 0] > 236) & (arr[:, :, 1] > 228) & (arr[:, :, 2] > 224)
    # Preserve inner specular highlight near pupil center
    yy, xx = np.ogrid[:h, :w]
    inner_zone = ((xx - cx) ** 2 + (yy - cy) ** 2) < ((x2 - x1) * 0.30) ** 2
    iris_arr[bright_sclera & (~inner_zone), 3] = 0
    iris = Image.fromarray(iris_arr, "RGBA")

    return sclera, iris, lash


def _write_psd(layers: List[Tuple[str, Image.Image]], size: Tuple[int, int], out_path: Path) -> None:
    """Write a valid uncompressed Photoshop 8BPS RGBA PSD with named layers."""
    w, h = size

    def pad4(b: bytes) -> bytes:
        rem = len(b) % 4
        return b + (b"\x00" * (4 - rem) if rem else b"")

    def pascal_str(s: str) -> bytes:
        enc = s.encode("ascii", errors="replace")[:250]
        raw = bytes([len(enc)]) + enc
        return pad4(raw)

    # Merged composite image (bottom-to-top alpha blend)
    comp = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for _name, im in layers:  # layers passed bottom-to-top
        comp = Image.alpha_composite(comp, im)

    # Build Layer Records + Channel Image Data (PSD stores bottom-to-top)
    layer_records = bytearray()
    channel_blobs = bytearray()

    for name, im in layers:
        arr = np.array(im, dtype=np.uint8)
        # Tight bounding box for smaller clean PSD
        nz = np.where(arr[:, :, 3] > 0)
        if len(nz[0]) == 0:
            top, left, bottom, right = 0, 0, 1, 1
            sub = np.zeros((1, 1, 4), dtype=np.uint8)
        else:
            top, bottom = int(nz[0].min()), int(nz[0].max()) + 1
            left, right = int(nz[1].min()), int(nz[1].max()) + 1
            sub = arr[top:bottom, left:right]

        ch_len = sub.shape[0] * sub.shape[1] + 2
        # Channel order in layer record: -1 (Alpha), 0 (R), 1 (G), 2 (B)
        layer_records.extend(struct.pack(">iiiiH", top, left, bottom, right, 4))
        for cid in (-1, 0, 1, 2):
            layer_records.extend(struct.pack(">hI", cid, ch_len))
        layer_records.extend(b"8BIMnorm")
        layer_records.extend(struct.pack(">BBBB", 255, 0, 0, 0))
        extra = bytearray()
        extra.extend(struct.pack(">I", 0))  # mask data len
        extra.extend(struct.pack(">I", 0))  # blending ranges len
        extra.extend(pascal_str(name))
        layer_records.extend(struct.pack(">I", len(extra)))
        layer_records.extend(extra)

        # Channel pixel data (raw compression = 0)
        for ch_idx in (3, 0, 1, 2):
            channel_blobs.extend(struct.pack(">H", 0))
            channel_blobs.extend(sub[:, :, ch_idx].tobytes())

    layer_info = bytearray()
    layer_info.extend(struct.pack(">h", len(layers)))
    layer_info.extend(layer_records)
    layer_info.extend(channel_blobs)
    if len(layer_info) % 2:
        layer_info.append(0)

    layer_and_mask = bytearray()
    layer_and_mask.extend(struct.pack(">I", len(layer_info)))
    layer_and_mask.extend(layer_info)
    layer_and_mask.extend(struct.pack(">I", 0))  # global layer mask info

    # Merged composite channel data (R, G, B, A planar raw)
    comp_arr = np.array(comp, dtype=np.uint8)
    merged_blob = bytearray(struct.pack(">H", 0))
    for ch_idx in (0, 1, 2, 3):
        merged_blob.extend(comp_arr[:, :, ch_idx].tobytes())

    with out_path.open("wb") as f:
        # Header: 8BPS, version 1, 6 zero bytes, 4 channels, height, width, 8 bits, RGBA=3
        f.write(struct.pack(">4sH6sHIIHH", b"8BPS", 1, b"\x00" * 6, 4, h, w, 8, 3))
        f.write(struct.pack(">I", 0))  # color mode data
        f.write(struct.pack(">I", 0))  # image resources
        f.write(struct.pack(">I", len(layer_and_mask)))
        f.write(layer_and_mask)
        f.write(merged_blob)


def build_rig_ready_psd() -> None:
    RIG_LAYERS.mkdir(parents=True, exist_ok=True)
    meta = json.loads((ART_DIR / "layers.json").read_text(encoding="utf-8"))
    canvas = tuple(meta["canvas"])

    expand_parts = {
        "Ahoge",
        "Hair_side_L_viewer",
        "Hair_side_R_viewer",
        "Leg_L_viewer",
        "Leg_R_viewer",
        "Slipper_L_viewer",
        "Slipper_R_viewer",
        "Sleeve_L_viewer",
        "Sleeve_R_viewer",
        "Pom_L_viewer",
        "Pom_R_viewer",
        "RibbonTail_L_viewer",
        "RibbonTail_R_viewer",
    }

    top_to_bottom: List[Tuple[str, Image.Image]] = []
    rig_meta_layers = []

    eye_boxes = [
        item["bbox"]
        for item in meta["stack_top_to_bottom"]
        if item["name"] in ("Eye_L_viewer", "Eye_R_viewer")
    ]

    for item in meta["stack_top_to_bottom"]:
        name = item["name"]
        src_path = ART_DIR / item["file"]
        im = Image.open(src_path).convert("RGBA")

        if name == "Face_skin_full" or name == "Face_skin_visible":
            up = _inpaint_face_underpaint(im, eye_boxes)
            out_name = "Face_skin_full.png"
            up.save(RIG_LAYERS / out_name)
            top_to_bottom.append(("Face_skin_full", up))
            ubox = list(up.getbbox() or item["bbox"])
            rig_meta_layers.append({"name": "Face_skin_full", "file": f"rig_layers/{out_name}", "bbox": ubox})

        elif name in ("Eye_L_viewer", "Eye_R_viewer"):
            side = "L" if "_L_" in name else "R"
            sclera, iris, lash = _split_eye_layers(im)
            for suffix, part_img in (("lash", lash), ("iris", iris), ("sclera", sclera)):
                pname = f"Eye_{side}_{suffix}"
                pfile = f"{pname}.png"
                part_img.save(RIG_LAYERS / pfile)
                top_to_bottom.append((pname, part_img))
                pbox = list(part_img.getbbox() or item["bbox"])
                rig_meta_layers.append({"name": pname, "file": f"rig_layers/{pfile}", "bbox": pbox})

        elif name in expand_parts:
            padded = _dilate_rgba_edges(im, pad_px=8)
            pfile = f"{name}.png"
            padded.save(RIG_LAYERS / pfile)
            top_to_bottom.append((name, padded))
            pbox = list(padded.getbbox() or item["bbox"])
            rig_meta_layers.append({"name": name, "file": f"rig_layers/{pfile}", "bbox": pbox})

        else:
            pfile = f"{name}.png"
            im.save(RIG_LAYERS / pfile)
            top_to_bottom.append((name, im))
            rig_meta_layers.append({"name": name, "file": f"rig_layers/{pfile}", "bbox": item["bbox"]})

    # Write rig_layers.json + PSD (PSD layers ordered bottom-to-top)
    (ART_DIR / "rig_layers.json").write_text(
        json.dumps({"canvas": list(canvas), "layers": rig_meta_layers}, indent=2),
        encoding="utf-8",
    )
    _write_psd(list(reversed(top_to_bottom)), canvas, OUT_PSD)
    print(f"RIG_READY_PSD_BUILT: {OUT_PSD} ({len(top_to_bottom)} layers)")


if __name__ == "__main__":
    build_rig_ready_psd()
