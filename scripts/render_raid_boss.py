#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
J.A.R.V.I.S. EAST II — DAILY BOSS RAID BATTLE RENDERER V2.0 (1280x720 HD, 5.0s, 24 FPS)
"""

import argparse
import math
import os
import random
import subprocess
import tempfile
import urllib.request
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

W, H = 1280, 720
FPS = 24
DURATION = 5.0
TOTAL_FRAMES = int(FPS * DURATION)


def ease_out_cubic(t):
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def ease_in_out_quad(t):
    t = max(0.0, min(1.0, t))
    return 2 * t * t if t < 0.5 else 1.0 - ((-2 * t + 2) ** 2) / 2.0


def fmt_baht(val):
    return f"{int(round(max(0, val))):,}"


def fmt_m(val):
    v = max(0.0, float(val))
    if v >= 1_000_000:
        return f"{v / 1_000_000:.2f}M"
    if v >= 1_000:
        return f"{v / 1_000:.0f}K"
    return f"{int(v)}"


def load_font(font_path, size):
    try:
        if font_path and os.path.exists(font_path):
            return ImageFont.truetype(font_path, size)
    except Exception:
        pass
    for fallback in [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]:
        if os.path.exists(fallback):
            return ImageFont.truetype(fallback, size)
    return ImageFont.load_default()


def measure_text(draw, text, font):
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[2] - bbox[0], bbox[3] - bbox[1], bbox


def draw_text_outline(draw, xy, text, font, fill, outline=(0, 0, 0, 235), stroke=3, anchor="lt"):
    x, y = xy
    bbox = draw.textbbox((0, 0), text, font=font)
    cx = (bbox[0] + bbox[2]) / 2.0
    cy = (bbox[1] + bbox[3]) / 2.0
    if anchor == "mm":
        dx, dy = x - cx, y - cy
    elif anchor == "rm":
        dx, dy = x - bbox[2], y - cy
    elif anchor == "lm":
        dx, dy = x - bbox[0], y - cy
    elif anchor == "mt":
        dx, dy = x - cx, y - bbox[1]
    else:
        dx, dy = x - bbox[0], y - bbox[1]
    draw.text((dx, dy), text, font=font, fill=fill, stroke_width=stroke, stroke_fill=outline)


def chamfer_pts(x0, y0, x1, y1, cut=12):
    c = min(cut, max(2.0, (x1 - x0) / 3.0), max(2.0, (y1 - y0) / 3.0))
    return [
        (x0 + c, y0), (x1 - c, y0),
        (x1, y0 + c), (x1, y1 - c),
        (x1 - c, y1), (x0 + c, y1),
        (x0, y1 - c), (x0, y0 + c),
    ]


def draw_chamfer_box(draw, x0, y0, x1, y1, cut=12, fill=(8, 13, 28, 225), outline=(250, 204, 21, 240), width=2, glow_color=None):
    pts = chamfer_pts(x0, y0, x1, y1, cut)
    if glow_color and glow_color[3] > 2:
        outer = chamfer_pts(x0 - 2, y0 - 2, x1 + 2, y1 + 2, cut + 2)
        draw.line(outer + [outer[0]], fill=glow_color, width=width + 4, joint="curve")
    draw.polygon(pts, fill=fill)
    draw.line(pts + [pts[0]], fill=outline, width=width, joint="curve")
    if x1 - x0 > cut * 2 + 12:
        draw.line([(x0 + cut + 4, y0 + 2), (x1 - cut - 4, y0 + 2)], fill=(255, 255, 255, 65), width=1)


def draw_hazard_chevrons(draw, x0, y0, x1, y1, color, step=13, slant=9, width=4):
    if color[3] <= 2:
        return
    x = x0
    while x < x1 - 4:
        draw.line([(x, y1), (min(x1, x + slant), y0)], fill=color, width=width)
        x += step


def draw_glow_beam(draw, p1, p2, core_col, glow_col, width=10):
    draw.line([p1, p2], fill=(glow_col[0], glow_col[1], glow_col[2], int(glow_col[3] * 0.35)), width=int(width * 3.8))
    draw.line([p1, p2], fill=glow_col, width=int(width * 2.0))
    draw.line([p1, p2], fill=core_col, width=max(2, width))


def draw_lightning(draw, p1, p2, color, segments=11, spread=34, width=4, rng=None):
    rng = rng or random
    pts = [p1]
    for i in range(1, segments):
        f = i / segments
        px = p1[0] + (p2[0] - p1[0]) * f + rng.uniform(-spread, spread)
        py = p1[1] + (p2[1] - p1[1]) * f + rng.uniform(-spread, spread)
        pts.append((px, py))
    pts.append(p2)
    glow = (color[0], color[1], color[2], min(255, int(color[3] * 0.45)))
    for i in range(len(pts) - 1):
        draw.line([pts[i], pts[i + 1]], fill=glow, width=width * 3)
        draw.line([pts[i], pts[i + 1]], fill=color, width=width)


def draw_armor_cracks(draw, cx, cy, intensity, t):
    pulse = 0.72 + 0.28 * math.sin(t * 10.0)
    alpha = int((150 + 95 * intensity) * pulse)
    crack_paths = [
        [(cx - 6, cy - 18), (cx - 26, cy - 42), (cx - 52, cy - 30), (cx - 72, cy - 54)],
        [(cx + 12, cy - 8), (cx + 42, cy - 22), (cx + 68, cy - 6), (cx + 95, cy - 26)],
        [(cx - 18, cy + 16), (cx - 48, cy + 38), (cx - 36, cy + 68), (cx - 64, cy + 92)],
        [(cx + 22, cy + 20), (cx + 50, cy + 44), (cx + 78, cy + 36), (cx + 98, cy + 66)],
    ]
    num = 4 if intensity >= 0.6 else 3
    for path in crack_paths[:num]:
        for i in range(len(path) - 1):
            draw.line([path[i], path[i + 1]], fill=(249, 115, 22, int(alpha * 0.48)), width=10)
            draw.line([path[i], path[i + 1]], fill=(254, 240, 138, min(255, alpha)), width=3)


def apply_rgb_glitch(img_rgb, shift_px=12, seed=0):
    rng = random.Random(seed)
    r, g, b = img_rgb.split()
    r = r.transform(img_rgb.size, Image.Transform.AFFINE, (1, 0, shift_px, 0, 1, 0))
    b = b.transform(img_rgb.size, Image.Transform.AFFINE, (1, 0, -shift_px, 0, 1, 0))
    out = Image.merge("RGB", (r, g, b))
    for _ in range(5):
        y0 = rng.randint(40, H - 100)
        sh = rng.randint(6, 22)
        dx = rng.randint(-28, 28)
        strip = out.crop((0, y0, W, min(H, y0 + sh)))
        out.paste(strip, (dx, y0))
    return out


def download_bg(bg_url, dest_path):
    req = urllib.request.Request(bg_url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=45) as resp:
        data = resp.read()
    with open(dest_path, "wb") as f:
        f.write(data)
    img = Image.open(dest_path).convert("RGB")
    iw, ih = img.size
    target_ratio = W / H
    cur_ratio = iw / ih
    if cur_ratio > target_ratio:
        nw = int(ih * target_ratio)
        left = (iw - nw) // 2
        img = img.crop((left, 0, left + nw, ih))
    elif cur_ratio < target_ratio:
        nh = int(iw / target_ratio)
        top = (ih - nh) // 2
        img = img.crop((0, top, iw, top + nh))
    return img.resize((W, H), Image.Resampling.LANCZOS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bg-url", required=True)
    ap.add_argument("--font-bold", required=True)
    ap.add_argument("--font-reg", required=True)
    ap.add_argument("--boss-name", default="INFINITY ULTRON")
    ap.add_argument("--counter-msg", default="BOSS COUNTER: SHIELD SHOCKWAVE!")
    ap.add_argument("--day-label", default="DAY 10")
    ap.add_argument("--max-hp", type=float, required=True)
    ap.add_argument("--prev-hp", type=float, required=True)
    ap.add_argument("--damage", type=float, required=True)
    ap.add_argument("--new-hp", type=float, required=True)
    ap.add_argument("--top3", default="EAST II SQUAD")
    ap.add_argument("--out-mp4", required=True)
    ap.add_argument("--out-preview", required=True)
    args = ap.parse_args()

    max_hp = max(1.0, args.max_hp)
    prev_hp = max(0.0, min(max_hp, args.prev_hp))
    new_hp = max(0.0, min(max_hp, args.new_hp))
    damage = max(0.0, args.damage)
    is_defeated = (new_hp <= 0.5)
    new_hp_ratio = new_hp / max_hp
    done_pct = min(999.9, ((max_hp - new_hp) / max_hp) * 100.0)
    is_cracked = (not is_defeated and new_hp_ratio <= 0.50)
    is_critical = (not is_defeated and new_hp_ratio <= 0.20)

    f_micro = load_font(args.font_bold, 13)
    f_badge = load_font(args.font_bold, 22)
    f_dmg_big = load_font(args.font_bold, 72)
    f_crit = load_font(args.font_bold, 28)
    f_counter = load_font(args.font_bold, 30)
    f_hp_main = load_font(args.font_bold, 27)
    f_hp_sub = load_font(args.font_reg, 20)
    f_top3 = load_font(args.font_bold, 21)

    with tempfile.TemporaryDirectory() as tmpdir:
        bg_path = os.path.join(tmpdir, "bg_src")
        base_img = download_bg(args.bg_url, bg_path)
        zw, zh = int(W * 1.08), int(H * 1.08)
        base_zoom = base_img.resize((zw, zh), Image.Resampling.LANCZOS)

        rng_global = random.Random(42)
        sparks = []
        for _ in range(85):
            ang = rng_global.uniform(0, math.tau)
            spd = rng_global.uniform(180, 650)
            col = rng_global.choice([
                (56, 189, 248),
                (250, 204, 21),
                (255, 255, 255),
                (244, 63, 94),
                (192, 132, 252),
            ])
            sz = rng_global.randint(3, 8)
            sparks.append((ang, spd, col, sz))

        ember_count = 68 if is_critical else (46 if is_cracked else 24)
        embers = []
        for _ in range(ember_count):
            ex0 = rng_global.uniform(25, W - 25)
            ey0 = rng_global.uniform(100, H - 80)
            espd = rng_global.uniform(45, 140)
            ewob = rng_global.uniform(0, math.tau)
            esz = rng_global.randint(2, 5 if (is_cracked or is_critical) else 4)
            ecol = rng_global.choice(
                [(239, 68, 68), (250, 204, 21), (249, 115, 22)] if (is_cracked or is_critical)
                else [(192, 132, 252), (56, 189, 248), (244, 63, 94)]
            )
            embers.append((ex0, ey0, espd, ewob, esz, ecol))

        boss_cx, boss_cy = 640, 290
        frames_dir = os.path.join(tmpdir, "frames")
        os.makedirs(frames_dir, exist_ok=True)

        for idx in range(TOTAL_FRAMES):
            t = idx / FPS
            rng = random.Random(idx * 97 + 13)
            shake_mult = 1.5 if is_critical else (1.2 if is_cracked else 1.0)

            zoom_factor = 1.0 + 0.03 * math.sin(t * math.pi * 0.6)
            shake_x, shake_y = 0, 0
            if 1.15 <= t <= 2.25:
                intensity = 18 * shake_mult * (1.0 - (t - 1.15) / 1.10)
                shake_x = int(rng.uniform(-intensity, intensity))
                shake_y = int(rng.uniform(-intensity, intensity))
            elif 2.35 <= t <= 3.35:
                intensity = (15 * shake_mult) if not is_defeated else 26
                decay = 1.0 - (t - 2.35) / 1.00
                shake_x = int(rng.uniform(-intensity * decay, intensity * decay))
                shake_y = int(rng.uniform(-intensity * decay, intensity * decay))

            cw = int(W / zoom_factor)
            ch = int(H / zoom_factor)
            cx = max(0, min(zw - cw, (zw - cw) // 2 + shake_x))
            cy = max(0, min(zh - ch, (zh - ch) // 2 + shake_y))
            frame_rgb = base_zoom.crop((cx, cy, cx + cw, cy + ch)).resize((W, H), Image.Resampling.BILINEAR)

            if 1.18 <= t <= 1.38:
                frame_rgb = ImageEnhance.Brightness(frame_rgb).enhance(1.55)
            elif 2.30 <= t <= 3.45 and not is_defeated:
                if idx % (2 if is_critical else 3) == 0:
                    frame_rgb = apply_rgb_glitch(frame_rgb, shift_px=14 if is_critical else 10, seed=idx)
            elif is_defeated and t >= 2.30:
                p_v = min(1.0, (t - 2.30) / 1.2)
                frame_rgb = ImageEnhance.Brightness(frame_rgb).enhance(1.0 + 0.85 * math.sin(p_v * math.pi))

            frame = frame_rgb.convert("RGBA")
            ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(ov)

            # 1) Ambient rising embers / cosmic particles across entire clip
            for ex0, ey0, espd, ewob, esz, ecol in embers:
                py = (ey0 - t * espd) % (H - 120) + 60
                px = ex0 + math.sin(t * 3.0 + ewob) * 18
                ea = int(175 * (0.5 + 0.5 * math.sin(t * 5.0 + ewob)))
                d.ellipse((px - esz, py - esz, px + esz, py + esz), fill=(ecol[0], ecol[1], ecol[2], ea))

            # 2) Molten armor cracks when HP <= 50%
            if is_cracked or is_critical:
                draw_armor_cracks(d, boss_cx, boss_cy, 1.0 if is_critical else 0.55, t)

            # 3) Persistent crimson alert vignette when CRITICAL (HP <= 20%)
            if is_critical:
                crit_a = int(60 + 55 * math.sin(t * 8.0))
                d.rectangle((0, 0, W, H), outline=(239, 68, 68, crit_a), width=18)

            # Cinema gradient bands top & bottom
            for y_i in range(0, 110):
                a = int(185 * (1.0 - y_i / 110.0))
                d.line([(0, y_i), (W, y_i)], fill=(4, 8, 20, a))
            for y_i in range(H - 220, H):
                a = int(235 * ((y_i - (H - 220)) / 220.0))
                d.line([(0, y_i), (W, y_i)], fill=(4, 8, 20, a))

            # 4) PHASE 1.0 - 2.3s : EAST II SQUAD MULTI-LASER STRIKE!
            if 1.0 <= t <= 2.3:
                p = (t - 1.0) / 1.3
                if p < 0.65:
                    bp = min(1.0, p / 0.22)
                    sources = [
                        ((90, H - 150), (56, 189, 248, 235)),
                        ((640, H - 140), (250, 204, 21, 245)),
                        ((1190, H - 150), (168, 85, 247, 235)),
                    ]
                    fade = 1.0 if p < 0.35 else max(0.0, 1.0 - (p - 0.35) / 0.30)
                    for (sx, sy), col in sources:
                        ex = sx + (boss_cx - sx) * bp
                        ey = sy + (boss_cy - sy) * bp
                        c_a = (col[0], col[1], col[2], int(col[3] * fade))
                        core_a = (255, 255, 255, int(255 * fade))
                        draw_glow_beam(d, (sx, sy), (ex, ey), core_a, c_a, width=int(12 * fade) + 2)
                        if bp >= 0.95:
                            draw_lightning(d, (sx, sy), (boss_cx, boss_cy), c_a, segments=9, spread=22, width=3, rng=rng)

                if p >= 0.16:
                    ip = (p - 0.16) / 0.84
                    r_ring = int(30 + ease_out_cubic(ip) * 430)
                    a_ring = int(235 * (1.0 - ip))
                    if a_ring > 5:
                        d.ellipse((boss_cx - r_ring, boss_cy - r_ring, boss_cx + r_ring, boss_cy + r_ring), outline=(56, 189, 248, a_ring), width=12)
                        r_in = int(r_ring * 0.72)
                        d.ellipse((boss_cx - r_in, boss_cy - r_in, boss_cx + r_in, boss_cy + r_in), outline=(250, 204, 21, a_ring), width=6)
                    for ang, spd, scol, ssz in sparks:
                        dist = spd * ip * 0.85
                        px = boss_cx + math.cos(ang) * dist
                        py = boss_cy + math.sin(ang) * dist + (ip * ip * 90)
                        sa = int(255 * max(0.0, 1.0 - ip * 1.15))
                        if sa > 10 and 0 <= px <= W and 0 <= py <= H:
                            d.ellipse((px - ssz, py - ssz, px + ssz, py + ssz), fill=(scol[0], scol[1], scol[2], sa))

                    pop_y = int(boss_cy - 50 - ease_out_cubic(ip) * 72)
                    dmg_alpha = int(255 * (1.0 if ip < 0.75 else max(0.0, 1.0 - (ip - 0.75) / 0.25)))
                    dmg_txt = f"-{fmt_baht(damage)} DMG!" if damage > 0 else "RAID SYNCED!"
                    draw_text_outline(d, (boss_cx, pop_y - 46), "EAST II CRITICAL STRIKE!", f_crit, fill=(56, 189, 248, dmg_alpha), outline=(0, 0, 0, dmg_alpha), stroke=4, anchor="mm")
                    draw_text_outline(d, (boss_cx, pop_y + 10), dmg_txt, f_dmg_big, fill=(250, 204, 21, dmg_alpha), outline=(127, 29, 29, dmg_alpha), stroke=6, anchor="mm")

            # 5) PHASE 2.3 - 3.6s : BOSS RAGE COUNTER OR VICTORY SUPERNOVA!
            if 2.3 <= t <= 3.6:
                cp = (t - 2.3) / 1.3
                if not is_defeated:
                    v_alpha = int((155 if is_critical else 120) * math.sin(cp * math.pi))
                    d.rectangle((0, 0, W, H), outline=(239, 68, 68, min(255, v_alpha + 60)), width=26)
                    r_c = int(40 + ease_out_cubic(cp) * 780)
                    a_c = int(235 * (1.0 - cp))
                    if a_c > 5:
                        d.ellipse((boss_cx - r_c, boss_cy - r_c, boss_cx + r_c, boss_cy + r_c), outline=(239, 68, 68, a_c), width=18)
                        d.ellipse((boss_cx - int(r_c * 0.78), boss_cy - int(r_c * 0.78), boss_cx + int(r_c * 0.78), boss_cy + int(r_c * 0.78)), outline=(217, 70, 239, a_c), width=8)
                    if is_critical and cp > 0.22:
                        cp2 = (cp - 0.22) / 0.78
                        r_c2 = int(30 + ease_out_cubic(cp2) * 720)
                        a_c2 = int(225 * (1.0 - cp2))
                        if a_c2 > 5:
                            d.ellipse((boss_cx - r_c2, boss_cy - r_c2, boss_cx + r_c2, boss_cy + r_c2), outline=(250, 204, 21, a_c2), width=12)

                    if cp < 0.82:
                        corners = [(60, 120), (W - 60, 120), (80, H - 190), (W - 80, H - 190)]
                        if is_cracked or is_critical:
                            corners += [(40, H // 2), (W - 40, H // 2)]
                        if is_critical:
                            corners += [(320, 80), (W - 320, 80)]
                        for corner in corners:
                            draw_lightning(d, (boss_cx, boss_cy), corner, (244, 63, 94, int(235 * (1.0 - cp))), segments=10, spread=42, width=4, rng=rng)

                    # Redesigned Centered Auto-Fit Counter Warning HUD (y=80..134 — never covers boss eyes!)
                    ba = int(255 * math.sin(min(1.0, cp * 1.15) * math.pi))
                    if ba > 15:
                        counter_msg = (
                            "WARNING: BOSS RAGE OVERDRIVE!"
                            if new_hp_ratio <= 0.20
                            else ("WARNING: ARMOR CRACKED • COUNTER!" if new_hp_ratio <= 0.50 else args.counter_msg)
                        )
                        tw_c, _, _ = measure_text(d, counter_msg, f_counter)
                        cw_box = max(500, min(940, tw_c + 150))
                        wx0, wx1 = int((W - cw_box) / 2), int((W + cw_box) / 2)
                        wy0, wy1 = 80, 134
                        draw_chamfer_box(
                            d, wx0, wy0, wx1, wy1, cut=14,
                            fill=(95, 14, 24, int(ba * 0.88)),
                            outline=(251, 113, 133, ba), width=3,
                            glow_color=(239, 68, 68, int(ba * 0.45))
                        )
                        draw_hazard_chevrons(d, wx0 + 18, wy0 + 10, wx0 + 56, wy1 - 10, (250, 204, 21, int(ba * 0.85)))
                        draw_hazard_chevrons(d, wx1 - 56, wy0 + 10, wx1 - 18, wy1 - 10, (250, 204, 21, int(ba * 0.85)))
                        draw_text_outline(d, (W // 2, (wy0 + wy1) // 2), counter_msg, f_counter, fill=(254, 249, 195, ba), outline=(69, 10, 10, ba), stroke=4, anchor="mm")
                else:
                    # BOSS DEFEATED GOLDEN SUPERNOVA!
                    r_v = int(50 + ease_out_cubic(cp) * 860)
                    a_v = int(245 * (1.0 - cp * 0.55))
                    d.ellipse((boss_cx - r_v, boss_cy - r_v, boss_cx + r_v, boss_cy + r_v), outline=(250, 204, 21, a_v), width=24)
                    for r_idx in range(12):
                        ang = r_idx * (math.tau / 12.0) + cp * 0.4
                        rx = boss_cx + math.cos(ang) * 780
                        ry = boss_cy + math.sin(ang) * 780
                        d.line([(boss_cx, boss_cy), (rx, ry)], fill=(250, 204, 21, int(90 * (1.0 - cp * 0.5))), width=14)
                    for ang, spd, scol, ssz in sparks:
                        dist = spd * cp * 1.35
                        px = boss_cx + math.cos(ang) * dist
                        py = boss_cy + math.sin(ang) * dist
                        if 0 <= px <= W and 0 <= py <= H:
                            d.ellipse((px - ssz, py - ssz, px + ssz, py + ssz), fill=(250, 204, 21, 245))
                    draw_chamfer_box(d, 210, 205, W - 210, 375, cut=22, fill=(15, 12, 28, 215), outline=(250, 204, 21, 255), width=4, glow_color=(250, 204, 21, 95))
                    draw_text_outline(d, (W // 2, 265), "VICTORY! BOSS DEFEATED!", f_dmg_big, fill=(250, 204, 21, 255), outline=(120, 53, 15, 255), stroke=7, anchor="mm")
                    draw_text_outline(d, (W // 2, 336), "ปลดล็อกรางวัลตีบอสแตกทั้งเขต EAST II!", f_counter, fill=(255, 255, 255, 255), outline=(0, 0, 0, 255), stroke=4, anchor="mm")

            # 6) TOP HUD PLATES (Auto-Fit 45-Deg Sci-Fi Chamfered, Pixel-Perfect Centered)
            tw_b, _, _ = measure_text(d, args.boss_name, f_badge)
            tw_m, _, _ = measure_text(d, "GUILD BOSS RAID", f_micro)
            tl_w = max(tw_b, tw_m) + 56
            draw_chamfer_box(d, 34, 18, 34 + tl_w, 72, cut=12, fill=(8, 13, 28, 228), outline=(250, 204, 21, 245), width=2, glow_color=(250, 204, 21, 70))
            d.rectangle((46, 26, 52, 64), fill=(250, 204, 21, 255))
            draw_text_outline(d, (62, 32), "GUILD BOSS RAID", f_micro, fill=(56, 189, 248, 255), stroke=2, anchor="lm")
            draw_text_outline(d, (62, 54), args.boss_name, f_badge, fill=(254, 240, 138, 255), stroke=2, anchor="lm")

            tr_txt = f"EAST II  •  {args.day_label}"
            tw_r, _, _ = measure_text(d, tr_txt, f_badge)
            tr_w = tw_r + 64
            tr_x0 = W - 34 - tr_w
            draw_chamfer_box(d, tr_x0, 18, W - 34, 72, cut=12, fill=(8, 13, 28, 228), outline=(56, 189, 248, 245), width=2, glow_color=(56, 189, 248, 70))
            dot_a = int(145 + 110 * math.sin(t * 9.0))
            d.ellipse((tr_x0 + 18, 39, tr_x0 + 30, 51), fill=(239, 68, 68, dot_a), outline=(254, 202, 202, dot_a), width=2)
            draw_text_outline(d, (tr_x0 + 40, 45), tr_txt, f_badge, fill=(224, 242, 254, 255), stroke=2, anchor="lm")

            # 7) ANIMATED BOSS HP BAR HUD (Chamfered Bottom Panel)
            if t < 1.20:
                cur_hp = prev_hp
                ghost_hp = prev_hp
            elif t <= 2.30:
                dp = ease_out_cubic((t - 1.20) / 1.10)
                cur_hp = prev_hp - (prev_hp - new_hp) * dp
                gp = ease_in_out_quad(max(0.0, (t - 1.55) / 1.10))
                ghost_hp = prev_hp - (prev_hp - new_hp) * gp
            elif t <= 2.75:
                cur_hp = new_hp
                gp = ease_in_out_quad(min(1.0, (t - 1.55) / 1.10))
                ghost_hp = prev_hp - (prev_hp - new_hp) * gp
            else:
                cur_hp = new_hp
                ghost_hp = new_hp

            cur_ratio = max(0.0, min(1.0, cur_hp / max_hp))
            ghost_ratio = max(0.0, min(1.0, ghost_hp / max_hp))

            if cur_ratio <= 0.20:
                bar_col = (239, 68, 68, 255)
                border_col = (248, 113, 113, 255) if int(t * 8) % 2 == 0 else (250, 204, 21, 255)
                phase_tag = "CRITICAL"
            elif cur_ratio <= 0.50:
                bar_col = (249, 115, 22, 255)
                border_col = (251, 191, 36, 255)
                phase_tag = "ARMOR CRACKED"
            else:
                bar_col = (220, 38, 38, 255)
                border_col = (250, 204, 21, 255)
                phase_tag = "RAID ACTIVE"
            if is_defeated and t >= 2.30:
                phase_tag = "DEFEATED!"
                border_col = (250, 204, 21, 255)

            panel_x0, panel_y0, panel_x1, panel_y1 = 44, 526, W - 44, 696
            draw_chamfer_box(d, panel_x0, panel_y0, panel_x1, panel_y1, cut=16, fill=(7, 11, 24, 232), outline=border_col, width=3, glow_color=(border_col[0], border_col[1], border_col[2], 70))

            hp_left_txt = f"BOSS HP: {fmt_baht(cur_hp)} / {fmt_baht(max_hp)} บ."
            draw_text_outline(d, (panel_x0 + 24, panel_y0 + 28), hp_left_txt, f_hp_main, fill=(255, 255, 255, 255), stroke=3, anchor="lm")

            dmg_badge_txt = f"ดาเมจเมื่อวาน -{fmt_baht(damage)} บ.  |  คืบหน้า {done_pct:.1f}%"
            draw_text_outline(d, (panel_x1 - 24, panel_y0 + 28), dmg_badge_txt, f_hp_sub, fill=(250, 204, 21, 255), stroke=2, anchor="rm")

            bx0, by0, bx1, by1 = panel_x0 + 24, panel_y0 + 54, panel_x1 - 24, panel_y0 + 96
            bw = bx1 - bx0
            d.rounded_rectangle((bx0, by0, bx1, by1), radius=8, fill=(20, 26, 44, 255), outline=(148, 163, 184, 190), width=2)

            if ghost_ratio > 0.002:
                gx1 = bx0 + max(14, int(bw * ghost_ratio))
                d.rounded_rectangle((bx0 + 3, by0 + 3, gx1 - 3, by1 - 3), radius=6, fill=(254, 240, 138, 225))

            if cur_ratio > 0.002:
                fx1 = bx0 + max(14, int(bw * cur_ratio))
                d.rounded_rectangle((bx0 + 3, by0 + 3, fx1 - 3, by1 - 3), radius=6, fill=bar_col)
                d.rounded_rectangle((bx0 + 5, by0 + 5, fx1 - 5, by0 + 16), radius=4, fill=(255, 255, 255, 80))

            for seg in range(1, 10):
                sx = bx0 + int(bw * (seg / 10.0))
                if seg in (2, 5):
                    d.line([(sx, by0 + 1), (sx, by1 - 1)], fill=(250, 204, 21, 230), width=3)
                else:
                    d.line([(sx, by0 + 3), (sx, by1 - 3)], fill=(10, 15, 30, 150), width=2)

            if is_defeated and t >= 2.30:
                bar_mid_txt = "0% — BOSS DEFEATED! ทะลุเป้าทั้งเขตแล้ว!"
            else:
                bar_mid_txt = f"เหลือเลือดอีก {fmt_m(cur_hp)} ({cur_ratio * 100:.1f}%) — ลุยต่อให้บอสแตก! [{phase_tag}]"
            draw_text_outline(d, ((bx0 + bx1) // 2, (by0 + by1) // 2), bar_mid_txt, f_hp_sub, fill=(255, 255, 255, 255), stroke=3, anchor="mm")

            draw_chamfer_box(d, bx0, panel_y0 + 108, bx1, panel_y1 - 14, cut=10, fill=(14, 22, 42, 238), outline=(56, 189, 248, 185), width=2)
            top3_line = f"TOP DAMAGE เมื่อวาน:  {args.top3}"
            draw_text_outline(d, ((bx0 + bx1) // 2, (panel_y0 + 108 + panel_y1 - 14) // 2), top3_line, f_top3, fill=(125, 211, 252, 255), stroke=2, anchor="mm")

            comp = Image.alpha_composite(frame, ov).convert("RGB")
            comp.save(os.path.join(frames_dir, f"frame_{idx:04d}.png"), "PNG")
            if idx == TOTAL_FRAMES - 8:
                comp.save(args.out_preview, "JPEG", quality=92, optimize=True)

        audio_filter = (
            "aevalsrc=exprs="
            "'0.18*sin(2*PI*55*t)*exp(-0.5*t)"
            " + if(between(t,1.0,1.55), 0.35*sin(2*PI*(880-620*(t-1.0))*t)*exp(-4*(t-1.0)), 0)"
            " + if(between(t,1.18,2.2), 0.55*sin(2*PI*62*t)*exp(-3.2*(t-1.18)), 0)"
            " + if(between(t,2.30,3.4), 0.32*sin(2*PI*(140+90*sin(18*t))*t)*exp(-2.2*(t-2.30)), 0)'"
            ":s=44100:d=5.0"
        )
        cmd = [
            "ffmpeg", "-y", "-framerate", str(FPS),
            "-i", os.path.join(frames_dir, "frame_%04d.png"),
            "-f", "lavfi", "-i", audio_filter,
            "-c:v", "libx264", "-preset", "fast", "-crf", "21",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
            "-shortest", "-movflags", "+faststart", args.out_mp4,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            subprocess.run([
                "ffmpeg", "-y", "-framerate", str(FPS),
                "-i", os.path.join(frames_dir, "frame_%04d.png"),
                "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
                "-c:v", "libx264", "-preset", "fast", "-crf", "21",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                "-movflags", "+faststart", args.out_mp4,
            ], check=True)
        print("RENDER_DONE:", args.out_mp4, os.path.getsize(args.out_mp4), "bytes")


if __name__ == "__main__":
    main()
