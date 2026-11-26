from __future__ import annotations

import math
import os
from collections import deque
from typing import Dict, Tuple

from PIL import Image, ImageDraw, ImageFilter

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
SPRITES_DIR = os.path.join(ASSETS_DIR, "sprites")
SHEET_PATH = os.path.join(ASSETS_DIR, "ghostie_momo_sheet.jpg")

BG_R, BG_G, BG_B = 253, 247, 246
OUTLINE_R, OUTLINE_G, OUTLINE_B = 108, 91, 96

CROPS: Dict[str, Tuple[int, int, int, int]] = {
    "peek": (6, 168, 182, 308),
    "sleep": (6, 348, 205, 493),
    "sit_3q": (30, 520, 187, 701),
    "waddle": (633, 150, 783, 305),
    "cling_mug": (642, 345, 811, 504),
    "shy": (632, 555, 812, 716),
    "hero_sit": (172, 60, 664, 723),
    "turn_front": (14, 775, 118, 906),
    "turn_side_l": (118, 775, 206, 906),
    "turn_back": (208, 790, 300, 906),
    "turn_side_r": (298, 788, 388, 906),
}


def _preprocess_neighbors(name: str, sub: Image.Image) -> None:
    d = ImageDraw.Draw(sub)
    sw, sh = sub.size
    bg = (254, 248, 248, 255)
    barrier = (120, 110, 112, 255)
    if name == "peek":
        d.rectangle([168, 0, sw, 98], fill=bg)
    elif name == "sleep":
        d.polygon([(172, 0), (sw, 0), (sw, 112), (188, 112)], fill=bg)
    elif name == "cling_mug":
        d.rectangle([0, 0, 14, 55], fill=bg)
        d.line([(41, 96), (41, 144), (124, 144), (126, 96)], fill=barrier, width=3)
        d.arc([8, 102, 42, 138], 90, 270, fill=barrier, width=3)
    elif name == "shy":
        d.rectangle([0, 75, 11, 148], fill=bg)
        d.line([(50, 154), (132, 154)], fill=barrier, width=3)
    elif name == "turn_front":
        d.line([(28, 126), (78, 126)], fill=barrier, width=3)
    elif name == "hero_sit":
        d.polygon([(0, 0), (40, 0), (23, 195), (20, 250), (0, 250)], fill=bg)
        d.rectangle([0, 368, 34, 438], fill=bg)
        d.polygon([(492, 285), (492, 455), (470, 455), (486, 335)], fill=bg)
        d.rectangle([466, 495, 492, 570], fill=bg)


def _extract_solid_with_closing(orig: Image.Image, masked: Image.Image) -> Image.Image:
    """Seal 1-4px hand-drawn lineart gaps via morphological closing, remove exterior bg, restore original RGB."""
    sw, sh = masked.size
    pad = 6
    bw, bh = sw + pad * 2, sh + pad * 2

    barrier = Image.new("L", (bw, bh), 0)
    bpx = barrier.load()
    mpx = masked.load()
    for y in range(sh):
        for x in range(sw):
            r, g, b, _ = mpx[x, y]
            if abs(r - BG_R) + abs(g - BG_G) + abs(b - BG_B) > 20:
                bpx[x + pad, y + pad] = 255

    # Seal bottom-most outline bridge between leftmost and rightmost bottom dark pixels
    bot_xs = [
        x for x in range(sw) for y in range(max(0, sh - 10), sh) if bpx[x + pad, y + pad] == 255
    ]
    if bot_xs:
        lx, rx = min(bot_xs), max(bot_xs)
        for x in range(lx, rx + 1):
            for yy in range(sh - 3, sh):
                bpx[x + pad, yy + pad] = 255

    # Morphological closing bridges small hand-drawn outline breaks without dilating outer edges
    closed = barrier.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))
    cpx = closed.load()

    # Exterior floodfill from (0, 0) on closed barrier mask
    ext = bytearray(bw * bh)
    q = deque([(0, 0)])
    ext[0] = 1
    while q:
        x, y = q.popleft()
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if 0 <= nx < bw and 0 <= ny < bh and not ext[ny * bw + nx] and cpx[nx, ny] == 0:
                ext[ny * bw + nx] = 1
                q.append((nx, ny))

    # Restore exact original RGB pixels inside the non-exterior silhouette
    out = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    opx = orig.load()
    out_px = out.load()
    for y in range(sh):
        for x in range(sw):
            if not ext[(y + pad) * bw + (x + pad)]:
                r, g, b, _ = opx[x, y]
                out_px[x, y] = (r, g, b, 255)
    return out


def _keep_main_component(sub: Image.Image) -> None:
    sw, sh = sub.size
    px = sub.load()
    start = None
    cx0, cy0 = sw // 2, int(sh * 0.56)
    for radius in range(0, 40, 2):
        for dx in range(-radius, radius + 1, 2):
            for dy in range(-radius, radius + 1, 2):
                x, y = cx0 + dx, cy0 + dy
                if 0 <= x < sw and 0 <= y < sh and px[x, y][3] > 0:
                    start = (x, y)
                    break
            if start:
                break
        if start:
            break
    if not start:
        return

    vis = bytearray(sw * sh)
    q = deque([start])
    vis[start[1] * sw + start[0]] = 1
    neighbors = ((-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1))
    while q:
        x, y = q.popleft()
        for nx_d, ny_d in neighbors:
            nx, ny = x + nx_d, y + ny_d
            if 0 <= nx < sw and 0 <= ny < sh and not vis[ny * sw + nx] and px[nx, ny][3] > 0:
                vis[ny * sw + nx] = 1
                q.append((nx, ny))

    for y in range(sh):
        row_off = y * sw
        for x in range(sw):
            if not vis[row_off + x]:
                px[x, y] = (0, 0, 0, 0)


def _trim_ground_whiskers(sub: Image.Image) -> Image.Image:
    bbox = sub.getbbox()
    if not bbox:
        return sub
    sub = sub.crop(bbox)
    sw, sh = sub.size
    px = sub.load()
    for x in range(sw):
        ys = [y for y in range(sh) if px[x, y][3] > 0]
        if not ys:
            continue
        min_y, max_y = ys[0], ys[-1]
        if (max_y - min_y <= 5) and (min_y >= sh - 9):
            for y in range(min_y, max_y + 1):
                px[x, y] = (0, 0, 0, 0)

    bbox2 = sub.getbbox()
    if bbox2:
        sub = sub.crop(bbox2)
    padded = Image.new("RGBA", (sub.width + 4, sub.height + 4), (0, 0, 0, 0))
    padded.paste(sub, (2, 2))
    return padded


def _decontaminate_edges(sub: Image.Image) -> None:
    sw, sh = sub.size
    px = sub.load()
    is_edge = bytearray(sw * sh)
    for y in range(sh):
        for x in range(sw):
            if px[x, y][3] == 0:
                continue
            near_trans = False
            for dy in range(-2, 3):
                ny = y + dy
                if ny < 0 or ny >= sh:
                    near_trans = True
                    break
                for dx in range(-2, 3):
                    nx = x + dx
                    if nx < 0 or nx >= sw or px[nx, ny][3] == 0:
                        near_trans = True
                        break
                if near_trans:
                    break
            if near_trans:
                is_edge[y * sw + x] = 1

    for y in range(sh):
        row_off = y * sw
        for x in range(sw):
            if not is_edge[row_off + x]:
                continue
            r, g, b, a = px[x, y]
            dist = math.sqrt((r - BG_R) ** 2 + (g - BG_G) ** 2 + (b - BG_B) ** 2)
            if dist < 54.0:
                factor = max(0.0, min(1.0, (dist - 12.0) / 42.0))
                new_a = int(round(a * factor))
                if new_a <= 4:
                    px[x, y] = (0, 0, 0, 0)
                else:
                    blend = min(1.0, (54.0 - dist) / 38.0) * 0.72
                    nr = int(round(r * (1.0 - blend) + OUTLINE_R * blend))
                    ng = int(round(g * (1.0 - blend) + OUTLINE_G * blend))
                    nb = int(round(b * (1.0 - blend) + OUTLINE_B * blend))
                    px[x, y] = (nr, ng, nb, new_a)


def extract_all() -> None:
    os.makedirs(SPRITES_DIR, exist_ok=True)
    sheet = Image.open(SHEET_PATH).convert("RGBA")

    for name, box in CROPS.items():
        orig = sheet.crop(box)
        masked = orig.copy()
        _preprocess_neighbors(name, masked)

        sub = _extract_solid_with_closing(orig, masked)
        _keep_main_component(sub)
        sub = _trim_ground_whiskers(sub)
        _decontaminate_edges(sub)

        out_path = os.path.join(SPRITES_DIR, f"{name}.png")
        sub.save(out_path)
        print(f"EXTRACTED {name:12s}: {sub.size} -> {out_path}")

    # Generate V1 Ghostie Momo ICO + circular avatar & tray icon directly from clean hero_sit!
    hero = Image.open(os.path.join(SPRITES_DIR, "hero_sit.png")).convert("RGBA")
    hw, hh = hero.size
    head_sq = hero.crop((max(0, int(hw * 0.06)), 0, min(hw, int(hw * 0.94)), min(hh, int(hw * 0.88))))
    sq_size = max(head_sq.size)
    padded_sq = Image.new("RGBA", (sq_size, sq_size), (0, 0, 0, 0))
    padded_sq.paste(head_sq, ((sq_size - head_sq.width) // 2, (sq_size - head_sq.height) // 2), head_sq)
    padded_sq.save(
        os.path.join(ASSETS_DIR, "ghostie_momo.ico"),
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )

    im128 = padded_sq.resize((128, 128), Image.Resampling.LANCZOS)
    circle_bg = Image.new("RGBA", (128, 128), (253, 248, 244, 255))
    circle_bg.paste(im128, (0, 0), im128)
    mask = Image.new("L", (128, 128), 0)
    ImageDraw.Draw(mask).ellipse((2, 2, 126, 126), fill=255)
    masked_avatar = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
    masked_avatar.paste(circle_bg, (0, 0), mask)
    ImageDraw.Draw(masked_avatar).ellipse((2, 2, 126, 126), outline=(234, 218, 214, 255), width=4)
    masked_avatar.save(os.path.join(ASSETS_DIR, "avatar_circle.png"))
    masked_avatar.resize((64, 64), Image.Resampling.LANCZOS).save(os.path.join(ASSETS_DIR, "tray_icon.png"))
    print("V1_ICO_AND_AVATAR_GENERATED")


if __name__ == "__main__":
    extract_all()
