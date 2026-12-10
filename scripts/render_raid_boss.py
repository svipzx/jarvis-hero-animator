#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
J.A.R.V.I.S. EAST II — DAILY BOSS RAID BATTLE RENDERER (1280x720 HD, 5.0s, 24 FPS)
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


def draw_text_outline(draw, xy, text, font, fill, outline=(0, 0, 0, 235), stroke=3, anchor="lt"):
    x, y = xy
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    if anchor == "mm":
        x -= tw / 2
        y -= th / 2
    elif anchor == "rm":
        x -= tw
        y -= th / 2
    elif anchor == "lm":
        y -= th / 2
    elif anchor == "mt":
        x -= tw / 2
    draw.text((x, y), text, font=font, fill=fill, stroke_width=stroke, stroke_fill=outline)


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

    f_badge = load_font(args.font_bold, 22)
    f_dmg_big = load_font(args.font_bold, 72)
    f_crit = load_font(args.font_bold, 28)
    f_counter = load_font(args.font_bold, 34)
    f_hp_main = load_font(args.font_bold, 28)
    f_hp_sub = load_font(args.font_reg, 20)
    f_top3 = load_font(args.font_bold, 21)

    with tempfile.TemporaryDirectory() as tmpdir:
        bg_path = os.path.join(tmpdir, "bg_src")
        base_img = download_bg(args.bg_url, bg_path)
        zw, zh = int(W * 1.08), int(H * 1.08)
        base_zoom = base_img.resize((zw, zh), Image.Resampling.LANCZOS)

        rng_global = random.Random(42)
        sparks = []
        for _ in range(70):
            ang = rng_global.uniform(0, math.tau)
            spd = rng_global.uniform(180, 620)
            col = rng_global.choice([
                (56, 189, 248),
                (250, 204, 21),
                (255, 255, 255),
                (244, 63, 94),
                (192, 132, 252),
            ])
            sz = rng_global.randint(3, 8)
            sparks.append((ang, spd, col, sz))

        boss_cx, boss_cy = 640, 290
        frames_dir = os.path.join(tmpdir, "frames")
        os.makedirs(frames_dir, exist_ok=True)

        for idx in range(TOTAL_FRAMES):
            t = idx / FPS
            rng = random.Random(idx * 97 + 13)

            zoom_factor = 1.0 + 0.03 * math.sin(t * math.pi * 0.6)
            shake_x, shake_y = 0, 0
            if 1.15 <= t <= 2.25:
                intensity = 18 * (1.0 - (t - 1.15) / 1.10)
                shake_x = int(rng.uniform(-intensity, intensity))
                shake_y = int(rng.uniform(-intensity, intensity))
            elif 2.35 <= t <= 3.30:
                intensity = 14 if not is_defeated else 24
                decay = 1.0 - (t - 2.35) / 0.95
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
                if idx % 3 == 0:
                    frame_rgb = apply_rgb_glitch(frame_rgb, shift_px=11, seed=idx)
            elif is_defeated and t >= 2.30:
                p_v = min(1.0, (t - 2.30) / 1.2)
                frame_rgb = ImageEnhance.Brightness(frame_rgb).enhance(1.0 + 0.8 * math.sin(p_v * math.pi))

            frame = frame_rgb.convert("RGBA")
            ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(ov)

            for y_i in range(0, 115):
                a = int(195 * (1.0 - y_i / 115.0))
                d.line([(0, y_i), (W, y_i)], fill=(4, 8, 20, a))
            for y_i in range(H - 220, H):
                a = int(235 * ((y_i - (H - 220)) / 220.0))
                d.line([(0, y_i), (W, y_i)], fill=(4, 8, 20, a))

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
                    r_ring = int(30 + ease_out_cubic(ip) * 420)
                    a_ring = int(230 * (1.0 - ip))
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

                    pop_y = int(boss_cy - 55 - ease_out_cubic(ip) * 75)
                    dmg_alpha = int(255 * (1.0 if ip < 0.75 else max(0.0, 1.0 - (ip - 0.75) / 0.25)))
                    dmg_txt = f"-{fmt_baht(damage)} DMG!" if damage > 0 else "RAID SYNCED!"
                    draw_text_outline(d, (boss_cx, pop_y - 46), "EAST II CRITICAL STRIKE!", f_crit, fill=(56, 189, 248, dmg_alpha), outline=(0, 0, 0, dmg_alpha), stroke=4, anchor="mm")
                    draw_text_outline(d, (boss_cx, pop_y + 8), dmg_txt, f_dmg_big, fill=(250, 204, 21, dmg_alpha), outline=(127, 29, 29, dmg_alpha), stroke=6, anchor="mm")

            if 2.3 <= t <= 3.6:
                cp = (t - 2.3) / 1.3
                if not is_defeated:
                    v_alpha = int(125 * math.sin(cp * math.pi))
                    d.rectangle((0, 0, W, H), outline=(239, 68, 68, v_alpha + 60), width=26)
                    r_c = int(40 + ease_out_cubic(cp) * 780)
                    a_c = int(235 * (1.0 - cp))
                    if a_c > 5:
                        d.ellipse((boss_cx - r_c, boss_cy - r_c, boss_cx + r_c, boss_cy + r_c), outline=(239, 68, 68, a_c), width=18)
                        d.ellipse((boss_cx - int(r_c * 0.8), boss_cy - int(r_c * 0.8), boss_cx + int(r_c * 0.8), boss_cy + int(r_c * 0.8)), outline=(217, 70, 239, a_c), width=8)
                    if cp < 0.8:
                        for corner in [(60, 120), (W - 60, 120), (80, H - 190), (W - 80, H - 190)]:
                            draw_lightning(d, (boss_cx, boss_cy), corner, (244, 63, 94, int(235 * (1.0 - cp))), segments=10, spread=42, width=4, rng=rng)

                    ba = int(255 * math.sin(min(1.0, cp * 1.15) * math.pi))
                    if ba > 15:
                        d.rounded_rectangle((240, 118, W - 240, 186), radius=12, fill=(127, 29, 29, int(ba * 0.82)), outline=(248, 113, 113, ba), width=3)
                        counter_msg = (
                            "WARNING: BOSS RAGE OVERDRIVE!"
                            if new_hp_ratio <= 0.25
                            else ("WARNING: ARMOR CRACKED • COUNTER!" if new_hp_ratio <= 0.55 else args.counter_msg)
                        )
                        draw_text_outline(d, (W // 2, 152), counter_msg, f_counter, fill=(254, 240, 138, ba), outline=(0, 0, 0, ba), stroke=4, anchor="mm")
                else:
                    r_v = int(50 + ease_out_cubic(cp) * 850)
                    a_v = int(245 * (1.0 - cp * 0.6))
                    d.ellipse((boss_cx - r_v, boss_cy - r_v, boss_cx + r_v, boss_cy + r_v), outline=(250, 204, 21, a_v), width=24)
                    for ang, spd, scol, ssz in sparks:
                        dist = spd * cp * 1.3
                        px = boss_cx + math.cos(ang) * dist
                        py = boss_cy + math.sin(ang) * dist
                        if 0 <= px <= W and 0 <= py <= H:
                            d.ellipse((px - ssz, py - ssz, px + ssz, py + ssz), fill=(250, 204, 21, 240))
                    draw_text_outline(d, (W // 2, 260), "VICTORY! BOSS DEFEATED!", f_dmg_big, fill=(250, 204, 21, 255), outline=(120, 53, 15, 255), stroke=7, anchor="mm")
                    draw_text_outline(d, (W // 2, 332), "ปลดล็อกรางวัลตีบอสแตกทั้งเขต EAST II!", f_counter, fill=(255, 255, 255, 255), outline=(0, 0, 0, 255), stroke=5, anchor="mm")

            d.rounded_rectangle((36, 22, 480, 74), radius=10, fill=(10, 15, 32, 210), outline=(250, 204, 21, 220), width=2)
            draw_text_outline(d, (54, 48), f"GUILD RAID • {args.boss_name}", f_badge, fill=(250, 204, 21, 255), stroke=2, anchor="lm")

            d.rounded_rectangle((W - 320, 22, W - 36, 74), radius=10, fill=(10, 15, 32, 210), outline=(56, 189, 248, 220), width=2)
            draw_text_outline(d, (W - 178, 48), f"EAST II • {args.day_label}", f_badge, fill=(186, 230, 253, 255), stroke=2, anchor="mm")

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
                border_col = (248, 113, 113, 255)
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

            panel_x0, panel_y0, panel_x1, panel_y1 = 44, 528, W - 44, 696
            d.rounded_rectangle((panel_x0, panel_y0, panel_x1, panel_y1), radius=16, fill=(7, 11, 24, 225), outline=border_col, width=3)

            hp_left_txt = f"BOSS HP: {fmt_baht(cur_hp)} / {fmt_baht(max_hp)} บ."
            draw_text_outline(d, (panel_x0 + 22, panel_y0 + 28), hp_left_txt, f_hp_main, fill=(255, 255, 255, 255), stroke=3, anchor="lm")

            dmg_badge_txt = f"ดาเมจเมื่อวาน -{fmt_baht(damage)} บ.  |  คืบหน้า {done_pct:.1f}%"
            draw_text_outline(d, (panel_x1 - 22, panel_y0 + 28), dmg_badge_txt, f_hp_sub, fill=(250, 204, 21, 255), stroke=2, anchor="rm")

            bx0, by0, bx1, by1 = panel_x0 + 22, panel_y0 + 54, panel_x1 - 22, panel_y0 + 96
            bw = bx1 - bx0
            d.rounded_rectangle((bx0, by0, bx1, by1), radius=10, fill=(22, 28, 46, 255), outline=(148, 163, 184, 180), width=2)

            if ghost_ratio > 0.002:
                gx1 = bx0 + max(14, int(bw * ghost_ratio))
                d.rounded_rectangle((bx0 + 3, by0 + 3, gx1 - 3, by1 - 3), radius=8, fill=(254, 240, 138, 220))

            if cur_ratio > 0.002:
                fx1 = bx0 + max(14, int(bw * cur_ratio))
                d.rounded_rectangle((bx0 + 3, by0 + 3, fx1 - 3, by1 - 3), radius=8, fill=bar_col)
                d.rounded_rectangle((bx0 + 5, by0 + 5, fx1 - 5, by0 + 16), radius=4, fill=(255, 255, 255, 75))

            for seg in range(1, 10):
                sx = bx0 + int(bw * (seg / 10.0))
                d.line([(sx, by0 + 3), (sx, by1 - 3)], fill=(10, 15, 30, 150), width=2)

            if is_defeated and t >= 2.30:
                bar_mid_txt = "0% — BOSS DEFEATED! ทะลุเป้าทั้งเขตแล้ว!"
            else:
                bar_mid_txt = f"เหลือเลือดอีก {fmt_m(cur_hp)} ({cur_ratio * 100:.1f}%) — ลุยต่อให้บอสแตก! [{phase_tag}]"
            draw_text_outline(d, ((bx0 + bx1) // 2, (by0 + by1) // 2), bar_mid_txt, f_hp_sub, fill=(255, 255, 255, 255), stroke=3, anchor="mm")

            d.rounded_rectangle((bx0, panel_y0 + 108, bx1, panel_y1 - 14), radius=10, fill=(15, 23, 42, 235), outline=(56, 189, 248, 170), width=2)
            top3_line = f"TOP DAMAGE เมื่อวาน:  {args.top3}"
            draw_text_outline(d, ((bx0 + bx1) // 2, panel_y0 + 131), top3_line, f_top3, fill=(125, 211, 252, 255), stroke=2, anchor="mm")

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
