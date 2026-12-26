#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
J.A.R.V.I.S. EAST II — DAILY BOSS RAID BATTLE RENDERER V3.1 (1280x720 HD, 24 FPS)
Upgrades V3.0 (Slim Glass HUD, Climax Preservation & Endgame End-Card):
- Slim Glass HUD: compact translucent 114px bottom HP panel & sleek top badges, higher damage popup to keep combat clear
- Endgame DEFEATED_CINEMA: HUD fades out after HP reaches 0% (~6.2s) leaving climax unobstructed, followed by +2.5s blurred slow-zoom End-Card with BOSS SLAIN / LAST HIT HERO + padded audio
- Dynamic Cue Sync for 8s Dual-Video Act 3 (DUO15_AWAKEN) & Act 2 (DUO20_AWAKEN) so awakening banner & damage match actual White Vision / Duo clash timing
- Updated pacing labels & HP bar markers to 50% / 75% / 85% / 100% (50% / 25% / 15% HP remaining) & improved 5s preview thumbnail frame (54% mark)
- Preserved 5x HTTP 503 download retry backoff & full multi-channel audio master pipeline
- Added DOCTOR STRANGE / STRANGE SUPREME dialogue pools (DIALOGUE_DUO20_STRANGE, DIALOGUE_DUO15_STRANGE) & mystic purple-gold HUD/ember/banner theme for DORMAMMU×STRANGE
"""

import argparse
import glob
import math
import os
import random
import re
import subprocess
import tempfile
import time
import urllib.request
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter

W, H = 1280, 720
FPS = 24
BATTLE_DURATION = 5.0
BATTLE_FRAMES = int(FPS * BATTLE_DURATION)
INTRO_DURATION = 2.2
INTRO_FRAMES = int(FPS * INTRO_DURATION)
ENDCARD_DURATION = 2.5
ENDCARD_FRAMES = int(FPS * ENDCARD_DURATION)

DIALOGUE_VISION25 = [
    ("รับสัญญาณพลังสูงสุดจาก {TOP1} แล้วครับ", "J.A.R.V.I.S. เข้าสู่สนามรบ... เริ่มการโจมตี!"),
    ("เกราะบอสเริ่มร้าวแล้ว เหลือเลือดแค่ {REMAIN}", "ส่งพลังยอดขาย East II อัดซ้ำให้เต็มแรง!"),
    ("ดาเมจเมื่อวาน -{DMG} สะเทือนถึงแกนกลาง {BOSS}", "จังหวะนี้แหละ... รุมกระหน่ำอย่าให้บอสตั้งตัว!"),
    ("{TOP1} เปิดทางทะลวงเกราะให้แล้วครับทุกสาขา", "ถึงคิวทั้งเขตผนึกกำลัง... ปิดเกมบอสตัวนี้กัน!"),
    ("ระบบอาวุธออนไลน์ 100% — เป้าหมาย: {BOSS}", "โค้งสุดท้ายแล้ว East II... ลุยให้สุด!"),
]

DIALOGUE_VISION15 = [
    ("แรงต้านเกินขีดจำกัด... ปลดล็อกร่าง OVERDRIVE!", "เหลือแค่ {REMAIN} ปิดฉากรับตั๋วกาชาทั้งเขต!"),
    ("พลัง {TOP1} ปลุกร่างขาวตื่นเต็มพิกัด!", "สาขาไหนจะเป็นผู้ยิงนัดปิดเกม (Last Hit) เดือนนี้!"),
    ("{BOSS} กำลังจนมุม เหลือเลือดอีกแค่ {REMAIN}!", "ใส่ให้หมดหน้าตัก... ปิดบัญชีมันวันนี้เลย!"),
    ("สวนกลับแค่นี้หยุด East II ไม่ได้หรอกครับ!", "รับพลังปิดฉากเต็มกำลัง... บอสแตกแน่เดือนนี้!"),
    ("ขีดจำกัดถูกทำลายแล้ว — WHITE VISION ออนไลน์!", "อีก {REMAIN} เท่านั้น... ตั๋วกาชาทั้งเขตอยู่ตรงหน้า!"),
]

DIALOGUE_DUO20 = [
    ("กำลังเสริมระดับเทพ {HERO} พุ่งลงสนามช่วย {TOP1} แล้ว!", "ศึก 2 รุม 1 เริ่มขึ้นแล้ว... เหลือเลือดอีกแค่ {REMAIN}!"),
    ("สายฟ้าคำราม! {HERO} ผนึกกำลัง J.A.R.V.I.S. ทุบ {BOSS}!", "ดาเมจเมื่อวาน -{DMG} สะเทือนฟ้า... รุมกระหน่ำต่อเลย East II!"),
    ("สัญญาณเสริมทัพจาก {TOP1} เปิดประตูมิติเรียก {HERO} ลงศึก!", "เกราะ {BOSS} ร้าวหนักแล้ว... อัดซ้ำให้พังไปข้าง!"),
    ("{HERO} เข้าประจำตำแหน่งข้าง VISION แล้วครับทุกสาขา!", "เหลือเลือดอีก {REMAIN} เท่านั้น... ลุยโค้งสุดท้ายไปด้วยกัน!"),
]

DIALOGUE_DUO15 = [
    ("ปลุกพลังร่างเทพคู่! WHITE VISION + {HERO} ตื่นเต็มพิกัด!", "เหลืออีกแค่ {REMAIN} ปิดเกมรับตั๋วกาชาทั้งเขต East II!"),
    ("พลังยอดขายจาก {TOP1} จุดชนวนร่างเทพเจ้าสูงสุด!", "สาขาไหนจะปิดบัญชี {BOSS} คว้า LAST HIT เดือนนี้!"),
    ("ขีดจำกัดพังทลาย — คู่เทพสุริยะและอัสนีพร้อมปิดฉาก {BOSS}!", "อีก {REMAIN} เท่านั้น... ใส่ให้สุดหน้าตักวันนี้เลย!"),
    ("ความมืดหยุด East II ไม่ได้แล้ว! {HERO} เบิกเนตรเต็มพลัง!", "ร่วมปิดเป้า 100% ปลดล็อกฉากจบ Endgame + ตั๋วกาชาทั้งเขต!"),
]

DIALOGUE_DUO20_WANDA = [
    ("รอยแยกมิติสีแดงเปิดออก! {HERO} พุ่งลงสนามช่วย {TOP1} แล้ว!", "ศึก 2 รุม 1 เริ่มขึ้นแล้ว... เหลือเลือดอีกแค่ {REMAIN}!"),
    ("พลัง Chaos Magic ปะทุ! {HERO} ผนึกกำลัง J.A.R.V.I.S. ต้าน {BOSS}!", "ดาเมจเมื่อวาน -{DMG} สะเทือนเกราะ... รุมกระหน่ำต่อเลย East II!"),
    ("สัญญาณยอดขายจาก {TOP1} ฉีกมิติเรียก {HERO} ลงศึกแล้ว!", "เกราะ {BOSS} ร้าวหนักแล้ว... อัดซ้ำให้พังไปข้าง!"),
    ("{HERO} เปิดวงเวทรูนแดงเคียงข้าง VISION แล้วครับทุกสาขา!", "เหลือเลือดอีก {REMAIN} เท่านั้น... ลุยโค้งสุดท้ายไปด้วยกัน!"),
]

DIALOGUE_DUO15_WANDA = [
    ("ปลุกพลังร่างเทพคู่! WHITE VISION + {HERO} ตื่นเต็มพิกัด!", "เหลืออีกแค่ {REMAIN} ปิดเกมรับตั๋วกาชาทั้งเขต East II!"),
    ("พลังยอดขายจาก {TOP1} จุดชนวนเวท {HERO} เต็มกำลัง!", "สาขาไหนจะปิดบัญชี {BOSS} คว้า LAST HIT เดือนนี้!"),
    ("ขีดจำกัดพังทลาย — คู่พลังลำแสงสุริยะและเวทแดงพร้อมปิดฉาก {BOSS}!", "อีก {REMAIN} เท่านั้น... ใส่ให้สุดหน้าตักวันนี้เลย!"),
    ("ไม่มีใครหยุด East II ได้แล้ว! {HERO} ปลดปล่อยพลังเต็มรูปแบบ!", "ร่วมปิดเป้า 100% ปลดล็อกฉากจบ Endgame + ตั๋วกาชาทั้งเขต!"),
]

DIALOGUE_DUO20_STRANGE = [
    ("ประตูมิติวงเวทสีทองเปิดออก! {HERO} พุ่งลงสนามช่วย {TOP1} แล้ว!", "ศึก 2 รุม 1 เริ่มขึ้นแล้ว... เหลือเลือดอีกแค่ {REMAIN}!"),
    ("พลังจอมเวทสูงสุดปะทุ! {HERO} ผนึกกำลัง J.A.R.V.I.S. ต้าน {BOSS}!", "ดาเมจเมื่อวาน -{DMG} สะเทือนมิติมืด... รุมกระหน่ำต่อเลย East II!"),
    ("สัญญาณยอดขายจาก {TOP1} เปิดประตูมิติเรียก {HERO} ลงศึกแล้ว!", "เกราะ {BOSS} ร้าวหนักแล้ว... อัดซ้ำให้พังไปข้าง!"),
    ("{HERO} กางวงเวทสีทองเคียงข้าง VISION แล้วครับทุกสาขา!", "เหลือเลือดอีก {REMAIN} เท่านั้น... ลุยโค้งสุดท้ายไปด้วยกัน!"),
]

DIALOGUE_DUO15_STRANGE = [
    ("ปลุกพลังร่างเทพคู่! WHITE VISION + {HERO} อัญเชิญมังกรเงาเต็มพิกัด!", "เหลืออีกแค่ {REMAIN} ปิดเกมรับตั๋วกาชาทั้งเขต East II!"),
    ("พลังยอดขายจาก {TOP1} จุดชนวนเวทมืด {HERO} ตื่นเต็มร่าง!", "สาขาไหนจะปิดบัญชี {BOSS} คว้า LAST HIT เดือนนี้!"),
    ("ขีดจำกัดพังทลาย — คู่พลังแสงสุริยะและมังกรเงาพร้อมปิดฉาก {BOSS}!", "อีก {REMAIN} เท่านั้น... ใส่ให้สุดหน้าตักวันนี้เลย!"),
    ("มิติมืดหยุด East II ไม่ได้แล้ว! {HERO} ปลดปล่อยพลังต้องห้ามเต็มพิกัด!", "ร่วมปิดเป้า 100% ปลดล็อกฉากจบ Endgame + ตั๋วกาชาทั้งเขต!"),
]


def extract_top1_branch(top3_str):
    if not top3_str or top3_str.strip() == "EAST II SQUAD":
        return "ทีม East II"
    first = top3_str.split("•")[0].strip()
    if first.startswith("1."):
        first = first[2:].strip()
    if "(" in first:
        first = first.split("(")[0].strip()
    return first or "ทีม East II"


def short_label(name, fallback="BOSS"):
    if not name:
        return fallback
    return name.split("•")[0].strip() or fallback


def fit_font(draw, text, font_path, max_width, start_size=30, min_size=18):
    for sz in range(start_size, min_size - 1, -1):
        f = load_font(font_path, sz)
        bbox = draw.textbbox((0, 0), text, font=f)
        if (bbox[2] - bbox[0]) <= max_width:
            return f
    return load_font(font_path, min_size)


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


def apply_layer_alpha(layer_rgba, factor):
    f = max(0.0, min(1.0, float(factor)))
    if f >= 0.995:
        return layer_rgba
    r, g, b, a = layer_rgba.split()
    a = a.point(lambda p: int(p * f))
    return Image.merge("RGBA", (r, g, b, a))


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


def download_media(bg_url, dest_path):
    urls = [bg_url]
    m_id = re.search(r"[?&]id=([A-Za-z0-9_-]+)", bg_url)
    if m_id and "drive.google.com" in bg_url:
        fid = m_id.group(1)
        urls = [
            f"https://drive.usercontent.google.com/download?id={fid}&export=download&confirm=t",
            bg_url,
            f"https://drive.google.com/uc?export=download&confirm=t&id={fid}",
        ]
    last_err = None
    for attempt in range(5):
        target_url = urls[attempt % len(urls)]
        try:
            req = urllib.request.Request(
                target_url,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                    "Accept": "*/*",
                },
            )
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = resp.read()
            if data and not data[:256].lstrip().lower().startswith((b"<!doctype html", b"<html")):
                with open(dest_path, "wb") as f:
                    f.write(data)
                return
            last_err = RuntimeError(f"Received HTML interstitial instead of media from {target_url}")
        except Exception as e:
            last_err = e
        wait_s = min(15, 2 * (attempt + 1))
        print(f"[WARN] download_media attempt {attempt + 1}/5 failed ({last_err}); retrying in {wait_s}s...")
        time.sleep(wait_s)
    raise last_err


def is_video_file(path):
    try:
        with open(path, "rb") as f:
            header = f.read(16)
            if len(header) >= 8 and header[4:8] in [b"ftyp", b"moov", b"wide"]:
                return True
            if header.startswith(b"\x1a\x45\xdf\xa3"):
                return True
    except Exception:
        pass
    return False


def load_bg_image(dest_path, bias_y=0.5):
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
        top = max(0, min(ih - nh, int((ih - nh) * bias_y)))
        img = img.crop((0, top, iw, top + nh))
    return img.resize((W, H), Image.Resampling.LANCZOS)


def extract_video_frames(video_path, out_dir, max_sec=16.0):
    os.makedirs(out_dir, exist_ok=True)
    subprocess.run([
        "ffmpeg", "-y", "-i", video_path, "-t", f"{max_sec:.1f}",
        "-vf", "fps=24,scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720",
        os.path.join(out_dir, "v_%04d.png"),
    ], capture_output=True)
    return sorted(glob.glob(os.path.join(out_dir, "v_*.png")))


def has_audio_stream(video_path):
    try:
        res = subprocess.run([
            "ffprobe", "-v", "error",
            "-select_streams", "a:0",
            "-show_entries", "stream=codec_name",
            "-of", "default=noprint_wrappers=1:nokey=1",
            video_path,
        ], capture_output=True, text=True)
        return bool(res.stdout.strip())
    except Exception:
        return False


def pick_dialogue(pool_kind, top3_str, damage, new_hp, boss_name, hero_short="THOR"):
    is_wanda = ("WANDA" in str(hero_short).upper()) or ("SCARLET" in str(hero_short).upper())
    is_strange = ("STRANGE" in str(hero_short).upper()) or ("SUPREME" in str(hero_short).upper())
    if pool_kind == "DUO15":
        pool = DIALOGUE_DUO15_STRANGE if is_strange else (DIALOGUE_DUO15_WANDA if is_wanda else DIALOGUE_DUO15)
    elif pool_kind == "DUO20":
        pool = DIALOGUE_DUO20_STRANGE if is_strange else (DIALOGUE_DUO20_WANDA if is_wanda else DIALOGUE_DUO20)
    elif pool_kind == "VISION15":
        pool = DIALOGUE_VISION15
    else:
        pool = DIALOGUE_VISION25
    raw_d1, raw_d2 = random.SystemRandom().choice(pool)
    fmt_dict = {
        "TOP1": extract_top1_branch(top3_str),
        "DMG": fmt_baht(damage) + " บ.",
        "REMAIN": fmt_m(new_hp) + " บ.",
        "BOSS": short_label(boss_name, "BOSS"),
        "HERO": hero_short,
    }
    return raw_d1.format(**fmt_dict), raw_d2.format(**fmt_dict)


def draw_movie_subtitle(d, d1_text, d2_text, speaker, font_bold, f_micro, acc_rgb, l2_rgb, sub_a):
    ia = int(255 * max(0.0, min(1.0, sub_a)))
    if ia <= 8:
        return
    max_sub_w = W - 220
    f_sub1 = fit_font(d, d1_text, font_bold, max_sub_w, start_size=28, min_size=18)
    f_sub2 = fit_font(d, d2_text, font_bold, max_sub_w, start_size=26, min_size=17)
    w1, _, _ = measure_text(d, d1_text, f_sub1)
    w2, _, _ = measure_text(d, d2_text, f_sub2)
    pill_w = min(W - 120, max(w1, w2) + 88)
    px0 = (W - pill_w) // 2
    px1 = px0 + pill_w
    py0, py1 = 576, 682
    acc_col = (acc_rgb[0], acc_rgb[1], acc_rgb[2], ia)
    draw_chamfer_box(
        d, px0, py0, px1, py1, cut=12,
        fill=(6, 10, 24, int(198 * sub_a)),
        outline=acc_col, width=2,
        glow_color=(acc_rgb[0], acc_rgb[1], acc_rgb[2], int(65 * sub_a))
    )
    draw_text_outline(d, (W // 2, py0 + 18), speaker, f_micro, fill=(56, 189, 248, ia), outline=(0, 0, 0, ia), stroke=2, anchor="mm")
    draw_text_outline(d, (W // 2, py0 + 48), d1_text, f_sub1, fill=(255, 255, 255, ia), outline=(0, 0, 0, ia), stroke=3, anchor="mm")
    draw_text_outline(d, (W // 2, py0 + 82), d2_text, f_sub2, fill=(l2_rgb[0], l2_rgb[1], l2_rgb[2], ia), outline=(0, 0, 0, ia), stroke=3, anchor="mm")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bg-url", required=True)
    ap.add_argument("--intro-url", default="")
    ap.add_argument("--hero-name", default="")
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
    ap.add_argument("--media-mode", default="NORMAL")
    ap.add_argument("--out-mp4", required=True)
    ap.add_argument("--out-preview", required=True)
    args = ap.parse_args()

    media_mode = (args.media_mode or "NORMAL").strip().upper()
    is_awaken25_cinema = (media_mode == "AWAKEN25_CINEMA")
    is_awaken15_cinema = (media_mode == "AWAKEN15_CINEMA")
    is_duo20_awaken = (media_mode == "DUO20_AWAKEN")
    is_duo15_awaken = (media_mode == "DUO15_AWAKEN")
    is_duo20 = media_mode in ("DUO20", "DUO20_AWAKEN")
    is_duo15 = media_mode in ("DUO15", "DUO15_AWAKEN")
    is_duo_mode = is_duo20 or is_duo15
    is_duo_awaken = is_duo20_awaken or is_duo15_awaken
    is_defeated_cinema = (media_mode == "DEFEATED_CINEMA")
    is_cinema_awaken = is_awaken25_cinema or is_awaken15_cinema
    is_pure_cinema = is_cinema_awaken or is_duo_awaken or is_defeated_cinema

    is_vision25 = media_mode in ("VISION25", "VISION25_INTRO", "AWAKEN25_CINEMA")
    is_vision15 = media_mode in ("VISION15", "VISION15_INTRO", "AWAKEN15_CINEMA", "DEFEATED_CINEMA")
    is_vision_mode = is_vision25 or is_vision15 or is_duo_mode

    raw_hero = (args.hero_name or "").strip()
    if not raw_hero:
        raw_hero = "RUNE KING THOR" if is_duo15 else ("THOR • GOD OF THUNDER" if is_duo20 else "")
    hero_short = short_label(raw_hero, "RUNE KING THOR" if is_duo15 else "THOR")
    is_wanda_hero = ("WANDA" in raw_hero.upper()) or ("SCARLET" in raw_hero.upper())
    is_strange_hero = ("STRANGE" in raw_hero.upper()) or ("SUPREME" in raw_hero.upper())

    has_intro_arg = bool((args.intro_url or "").strip())
    want_static_intro = media_mode in ("VISION25_INTRO", "VISION15_INTRO") and has_intro_arg
    want_video_intro = is_duo_awaken and has_intro_arg

    max_hp = max(1.0, args.max_hp)
    prev_hp = max(0.0, min(max_hp, args.prev_hp))
    new_hp = max(0.0, min(max_hp, args.new_hp))
    damage = max(0.0, args.damage)
    is_defeated = (new_hp <= 0.5) or is_defeated_cinema
    new_hp_ratio = new_hp / max_hp
    done_pct = min(999.9, ((max_hp - new_hp) / max_hp) * 100.0)
    is_cracked = (not is_defeated and new_hp_ratio <= 0.50)
    is_critical = (not is_defeated and new_hp_ratio <= 0.25)
    top1_branch = extract_top1_branch(args.top3)

    f_micro = load_font(args.font_bold, 12)
    f_badge = load_font(args.font_bold, 20)
    f_dmg_big = load_font(args.font_bold, 60)
    f_crit = load_font(args.font_bold, 25)
    f_counter = load_font(args.font_bold, 26)
    f_hp_main = load_font(args.font_bold, 22)
    f_hp_sub = load_font(args.font_reg, 17)
    f_top3 = load_font(args.font_bold, 18)

    with tempfile.TemporaryDirectory() as tmpdir:
        bg_path = os.path.join(tmpdir, "bg_src")
        download_media(args.bg_url, bg_path)

        has_static_intro = False
        has_video_intro = False
        intro_path = os.path.join(tmpdir, "intro_src")
        intro_zoom = None
        intro_vframes = []
        dialogue_pair = None

        if want_video_intro:
            try:
                download_media(args.intro_url, intro_path)
                if is_video_file(intro_path):
                    intro_vframes = extract_video_frames(intro_path, os.path.join(tmpdir, "ivframes"), max_sec=10.0)
                    if len(intro_vframes) >= 12:
                        has_video_intro = True
                else:
                    intro_base = load_bg_image(intro_path, bias_y=0.25)
                    intro_zoom = intro_base.resize((int(W * 1.12), int(H * 1.12)), Image.Resampling.LANCZOS)
                    has_static_intro = True
                dialogue_pair = pick_dialogue("DUO15" if is_duo15_awaken else "DUO20", args.top3, damage, new_hp, args.boss_name, hero_short)
            except Exception as e:
                print(f"[WARN] Failed to load duo intro ({e}), falling back to single battle clip.")
                dialogue_pair = pick_dialogue("DUO15" if is_duo15_awaken else "DUO20", args.top3, damage, new_hp, args.boss_name, hero_short)
        elif want_static_intro:
            try:
                download_media(args.intro_url, intro_path)
                intro_base = load_bg_image(intro_path, bias_y=0.28)
                intro_zoom = intro_base.resize((int(W * 1.12), int(H * 1.12)), Image.Resampling.LANCZOS)
                dialogue_pair = pick_dialogue("VISION15" if is_vision15 else "VISION25", args.top3, damage, new_hp, args.boss_name, hero_short)
                has_static_intro = True
            except Exception as e:
                print(f"[WARN] Failed to load intro image ({e}), falling back to single battle mode.")
                has_static_intro = False
        elif is_cinema_awaken:
            dialogue_pair = pick_dialogue("VISION15" if is_awaken15_cinema else "VISION25", args.top3, damage, new_hp, args.boss_name, hero_short)
        elif is_duo_awaken:
            dialogue_pair = pick_dialogue("DUO15" if is_duo15_awaken else "DUO20", args.top3, damage, new_hp, args.boss_name, hero_short)

        is_video_bg = False
        src_video_frames = []
        if is_video_file(bg_path):
            src_video_frames = extract_video_frames(bg_path, os.path.join(tmpdir, "vframes"), max_sec=16.0)
            if len(src_video_frames) >= 12:
                is_video_bg = True

        if is_video_bg:
            battle_frames = max(BATTLE_FRAMES, len(src_video_frames))
            battle_duration_sec = battle_frames / float(FPS)
            base_zoom = None
            zw, zh = W, H
        else:
            base_img = load_bg_image(bg_path)
            zw, zh = int(W * 1.08), int(H * 1.08)
            base_zoom = base_img.resize((zw, zh), Image.Resampling.LANCZOS)
            battle_frames = BATTLE_FRAMES
            battle_duration_sec = BATTLE_DURATION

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
            if is_duo15 and is_strange_hero:
                ecol = rng_global.choice([(168, 85, 247), (192, 132, 252), (250, 204, 21), (255, 255, 255)])
            elif is_duo20 and is_strange_hero:
                ecol = rng_global.choice([(250, 204, 21), (249, 115, 22), (168, 85, 247)])
            elif is_duo15 and is_wanda_hero:
                ecol = rng_global.choice([(239, 68, 68), (244, 63, 94), (56, 189, 248), (255, 255, 255)])
            elif is_duo20 and is_wanda_hero:
                ecol = rng_global.choice([(239, 68, 68), (244, 63, 94), (250, 204, 21)])
            elif is_vision15 or is_duo15:
                ecol = rng_global.choice([(255, 255, 255), (250, 204, 21), (56, 189, 248), (224, 242, 254)])
            elif is_duo20:
                ecol = rng_global.choice([(56, 189, 248), (250, 204, 21), (224, 242, 254)])
            elif is_vision25:
                ecol = rng_global.choice([(250, 204, 21), (249, 115, 22), (56, 189, 248)])
            elif is_cracked or is_critical:
                ecol = rng_global.choice([(239, 68, 68), (250, 204, 21), (249, 115, 22)])
            else:
                ecol = rng_global.choice([(192, 132, 252), (56, 189, 248), (244, 63, 94)])
            embers.append((ex0, ey0, espd, ewob, esz, ecol))

        boss_cx, boss_cy = 640, 290
        frames_dir = os.path.join(tmpdir, "frames")
        os.makedirs(frames_dir, exist_ok=True)
        frame_out_idx = 0
        intro_offset_sec = 0.0

        # --- PHASE 1A: DUAL-VIDEO HERO CINEMA INTRO (DYNAMIC HERO POOL) ---
        if has_video_intro:
            intro_vcount = len(intro_vframes)
            intro_offset_sec = intro_vcount / float(FPS)
            d1_text, d2_text = dialogue_pair
            for idx_in in range(intro_vcount):
                t_in = idx_in / float(FPS)
                in_rgb = Image.open(intro_vframes[idx_in]).convert("RGB")
                if t_in >= intro_offset_sec - 0.24:
                    p_flash = (t_in - (intro_offset_sec - 0.24)) / 0.24
                    in_rgb = ImageEnhance.Brightness(in_rgb).enhance(1.0 + 1.45 * max(0.0, min(1.0, p_flash)))

                in_frame = in_rgb.convert("RGBA")
                in_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                d_in = ImageDraw.Draw(in_ov)

                for y_i in range(0, 95):
                    a = int(155 * (1.0 - y_i / 95.0))
                    d_in.line([(0, y_i), (W, y_i)], fill=(4, 8, 20, a))
                for y_i in range(H - 165, H):
                    a = int(185 * ((y_i - (H - 165)) / 165.0))
                    d_in.line([(0, y_i), (W, y_i)], fill=(4, 8, 20, a))

                in_badge_sub = "ACT 3 • DUAL GOD AWAKENING" if is_duo15_awaken else "ACT 2 • ALLY REINFORCEMENT"
                in_badge_title = raw_hero or ("RUNE KING THOR" if is_duo15_awaken else "THOR • GOD OF THUNDER")
                tw_it, _, _ = measure_text(d_in, in_badge_title, f_badge)
                tw_is, _, _ = measure_text(d_in, in_badge_sub, f_micro)
                it_w = max(tw_it, tw_is) + 56
                if is_strange_hero:
                    accent_top = (192, 132, 252, 245) if is_duo15_awaken else (250, 204, 21, 245)
                elif is_wanda_hero:
                    accent_top = (239, 68, 68, 245) if is_duo15_awaken else (244, 63, 94, 245)
                else:
                    accent_top = (250, 204, 21, 245) if is_duo15_awaken else (56, 189, 248, 245)
                draw_chamfer_box(d_in, 34, 16, 34 + it_w, 62, cut=10, fill=(8, 13, 28, 178), outline=accent_top, width=2, glow_color=(accent_top[0], accent_top[1], accent_top[2], 55))
                d_in.rectangle((44, 23, 49, 55), fill=accent_top)
                draw_text_outline(d_in, (58, 28), in_badge_sub, f_micro, fill=(125, 211, 252, 255), stroke=2, anchor="lm")
                draw_text_outline(d_in, (58, 46), in_badge_title, f_badge, fill=(254, 240, 138, 255), stroke=2, anchor="lm")

                tr_txt = f"EAST II  •  {args.day_label}"
                tw_r, _, _ = measure_text(d_in, tr_txt, f_badge)
                tr_w = tw_r + 64
                tr_x0 = W - 34 - tr_w
                draw_chamfer_box(d_in, tr_x0, 16, W - 34, 62, cut=10, fill=(8, 13, 28, 178), outline=(56, 189, 248, 220), width=2, glow_color=(56, 189, 248, 55))
                dot_a = int(145 + 110 * math.sin(t_in * 9.0))
                d_in.ellipse((tr_x0 + 16, 34, tr_x0 + 26, 44), fill=(239, 68, 68, dot_a), outline=(254, 202, 202, dot_a), width=2)
                draw_text_outline(d_in, (tr_x0 + 36, 39), tr_txt, f_badge, fill=(224, 242, 254, 255), stroke=2, anchor="lm")

                sub_start = 0.45
                sub_end = max(sub_start + 0.8, intro_offset_sec - 0.35)
                if sub_start <= t_in <= sub_end:
                    sub_in = max(0.0, min(1.0, (t_in - sub_start) / 0.35))
                    sub_out = max(0.0, min(1.0, (sub_end - t_in) / 0.35))
                    sub_a = min(sub_in, sub_out)
                    spk = f"J.A.R.V.I.S. // {hero_short} OVERDRIVE" if is_duo15_awaken else f"J.A.R.V.I.S. // ALLY DETECTED: {hero_short}"
                    acc_rgb = ((192, 132, 252) if is_duo15_awaken else (250, 204, 21)) if is_strange_hero else ((244, 63, 94) if is_wanda_hero else ((255, 255, 255) if is_duo15_awaken else (56, 189, 248)))
                    l2_rgb = (254, 240, 138) if (is_strange_hero or is_wanda_hero or is_duo15_awaken) else (250, 204, 21)
                    draw_movie_subtitle(d_in, d1_text, d2_text, spk, args.font_bold, f_micro, acc_rgb, l2_rgb, sub_a)

                comp_in = Image.alpha_composite(in_frame, in_ov).convert("RGB")
                comp_in.save(os.path.join(frames_dir, f"frame_{frame_out_idx:04d}.png"), "PNG")
                frame_out_idx += 1

        # --- PHASE 1B: LEGACY HYBRID STATIC INTRO (AUTO-FALLBACK) ---
        elif has_static_intro:
            intro_offset_sec = INTRO_DURATION
            d1_text, d2_text = dialogue_pair
            izw, izh = int(W * 1.12), int(H * 1.12)
            for idx_in in range(INTRO_FRAMES):
                t_in = idx_in / FPS
                progress = t_in / INTRO_DURATION
                current_zoom = 1.00 + 0.10 * ease_out_cubic(progress)
                icw = int(W / current_zoom)
                ich = int(H / current_zoom)
                icx = max(0, min(izw - icw, (izw - icw) // 2))
                icy = max(0, min(izh - ich, int((izh - ich) * 0.28)))
                in_rgb = intro_zoom.crop((icx, icy, icx + icw, icy + ich)).resize((W, H), Image.Resampling.BILINEAR)

                if t_in >= 1.92:
                    p_flash = (t_in - 1.92) / (INTRO_DURATION - 1.92)
                    in_rgb = ImageEnhance.Brightness(in_rgb).enhance(1.0 + 1.8 * p_flash)

                in_frame = in_rgb.convert("RGBA")
                in_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                d_in = ImageDraw.Draw(in_ov)

                for ex0, ey0, espd, ewob, esz, ecol in embers[:24]:
                    py = (ey0 - t_in * espd) % (H - 120) + 60
                    px = ex0 + math.sin(t_in * 3.0 + ewob) * 18
                    ea = int(140 * (0.5 + 0.5 * math.sin(t_in * 5.0 + ewob)))
                    d_in.ellipse((px - esz, py - esz, px + esz, py + esz), fill=(ecol[0], ecol[1], ecol[2], ea))

                if not is_duo_awaken:
                    stone_cx, stone_cy = W // 2, int(H * 0.21)
                    ret_r = int(20 + 5 * math.sin(t_in * 8.0))
                    flare_alpha = min(255, int(160 + 85 * (t_in / INTRO_DURATION)))
                    ret_col = (255, 255, 255, flare_alpha) if is_vision15 else (250, 204, 21, flare_alpha)
                    d_in.ellipse((stone_cx - ret_r, stone_cy - ret_r, stone_cx + ret_r, stone_cy + ret_r), outline=ret_col, width=2)
                    ret_r2 = int(ret_r * 1.55)
                    d_in.arc((stone_cx - ret_r2, stone_cy - ret_r2, stone_cx + ret_r2, stone_cy + ret_r2), start=30, end=150, fill=ret_col, width=2)
                    d_in.arc((stone_cx - ret_r2, stone_cy - ret_r2, stone_cx + ret_r2, stone_cy + ret_r2), start=210, end=330, fill=ret_col, width=2)
                    flare_sz = int(22 + 16 * progress)
                    d_in.line([(stone_cx - flare_sz * 3, stone_cy), (stone_cx + flare_sz * 3, stone_cy)], fill=ret_col, width=2)
                    d_in.line([(stone_cx, stone_cy - flare_sz), (stone_cx, stone_cy + flare_sz)], fill=ret_col, width=2)

                for y_i in range(0, 110):
                    a = int(185 * (1.0 - y_i / 110.0))
                    d_in.line([(0, y_i), (W, y_i)], fill=(4, 8, 20, a))
                for y_i in range(H - 220, H):
                    a = int(235 * ((y_i - (H - 220)) / 220.0))
                    d_in.line([(0, y_i), (W, y_i)], fill=(4, 8, 20, a))

                if is_duo15_awaken:
                    in_badge_sub = "ACT 3 • DUAL GOD AWAKENING"
                    in_badge_title = raw_hero or "RUNE KING THOR"
                elif is_duo20_awaken:
                    in_badge_sub = "ACT 2 • ALLY REINFORCEMENT"
                    in_badge_title = raw_hero or "THOR • GOD OF THUNDER"
                else:
                    in_badge_sub = "ACT 2 • OVERDRIVE AWAKENED" if is_vision15 else "ACT 1 • FINAL PHASE REINFORCEMENT"
                    in_badge_title = "WHITE VISION • OVERDRIVE" if is_vision15 else "J.A.R.V.I.S. • VISION"

                tw_it, _, _ = measure_text(d_in, in_badge_title, f_badge)
                tw_is, _, _ = measure_text(d_in, in_badge_sub, f_micro)
                it_w = max(tw_it, tw_is) + 56
                draw_chamfer_box(d_in, 34, 18, 34 + it_w, 72, cut=12, fill=(8, 13, 28, 228), outline=(250, 204, 21, 245), width=2, glow_color=(250, 204, 21, 70))
                d_in.rectangle((46, 26, 52, 64), fill=(250, 204, 21, 255))
                draw_text_outline(d_in, (62, 32), in_badge_sub, f_micro, fill=(56, 189, 248, 255), stroke=2, anchor="lm")
                draw_text_outline(d_in, (62, 54), in_badge_title, f_badge, fill=(254, 240, 138, 255), stroke=2, anchor="lm")

                tr_txt = f"EAST II  •  {args.day_label}"
                tw_r, _, _ = measure_text(d_in, tr_txt, f_badge)
                tr_w = tw_r + 64
                tr_x0 = W - 34 - tr_w
                draw_chamfer_box(d_in, tr_x0, 18, W - 34, 72, cut=12, fill=(8, 13, 28, 228), outline=(56, 189, 248, 245), width=2, glow_color=(56, 189, 248, 70))
                dot_a = int(145 + 110 * math.sin(t_in * 9.0))
                d_in.ellipse((tr_x0 + 18, 39, tr_x0 + 30, 51), fill=(239, 68, 68, dot_a), outline=(254, 202, 202, dot_a), width=2)
                draw_text_outline(d_in, (tr_x0 + 40, 45), tr_txt, f_badge, fill=(224, 242, 254, 255), stroke=2, anchor="lm")

                dx0, dy0, dx1, dy1 = 70, 528, W - 70, 684
                box_outline = (255, 255, 255, 245) if (is_vision15 or is_duo15_awaken) else (250, 204, 21, 245)
                glow_col = (255, 255, 255, 75) if (is_vision15 or is_duo15_awaken) else (250, 204, 21, 75)
                draw_chamfer_box(d_in, dx0, dy0, dx1, dy1, cut=14, fill=(8, 14, 30, 235), outline=box_outline, width=3, glow_color=glow_col)
                d_in.rectangle((dx0 + 20, dy0 + 18, dx0 + 25, dy0 + 44), fill=box_outline)

                speaker_txt = "J.A.R.V.I.S. // WHITE VISION OVERDRIVE" if is_vision15 else (f"J.A.R.V.I.S. // {hero_short}" if is_duo_awaken else "J.A.R.V.I.S. // VISION SYSTEM")
                draw_text_outline(d_in, (dx0 + 34, dy0 + 31), speaker_txt, f_micro, fill=(56, 189, 248, 255), stroke=2, anchor="lm")

                max_dia_w = (dx1 - dx0) - 70
                f_dia1 = fit_font(d_in, d1_text, args.font_bold, max_dia_w, start_size=28, min_size=18)
                f_dia2 = fit_font(d_in, d2_text, args.font_bold, max_dia_w, start_size=26, min_size=17)

                a_d1 = int(255 * max(0.0, min(1.0, (t_in - 0.10) / 0.22)))
                a_d2 = int(255 * max(0.0, min(1.0, (t_in - 0.38) / 0.24)))

                if a_d1 > 5:
                    draw_text_outline(d_in, (dx0 + 34, dy0 + 72), d1_text, f_dia1, fill=(255, 255, 255, a_d1), outline=(0, 0, 0, a_d1), stroke=3, anchor="lm")
                if a_d2 > 5:
                    line2_fill = (254, 240, 138, a_d2) if (is_vision15 or is_duo15_awaken) else (250, 204, 21, a_d2)
                    draw_text_outline(d_in, (dx0 + 34, dy0 + 118), d2_text, f_dia2, fill=line2_fill, outline=(0, 0, 0, a_d2), stroke=3, anchor="lm")

                comp_in = Image.alpha_composite(in_frame, in_ov).convert("RGB")
                comp_in.save(os.path.join(frames_dir, f"frame_{frame_out_idx:04d}.png"), "PNG")
                frame_out_idx += 1

        # --- TIMING SCHEDULE (ADAPTIVE FOR DUAL-VIDEO DUO, PURE CINEMA, AND 5S COMBAT) ---
        show_battle_subtitles = False
        hud_fade_out_start = 999.0
        want_endcard = False
        if is_duo15_awaken and (has_video_intro or has_static_intro) and battle_duration_sec >= 7.0:
            cinema_end = 4.55
            hp_start = 4.95
            hp_end = 6.35
            ghost_start = 5.25
            ghost_end = 6.65
            dmg_start = 4.85
            dmg_end = 6.75
            ban_start = 3.35
            ban_end = min(battle_duration_sec - 0.15, 5.45)
            vic_start = 999.0
            preview_idx = min(battle_frames - 6, int(battle_frames * 0.78))
        elif is_duo20_awaken and (has_video_intro or has_static_intro) and battle_duration_sec >= 7.0:
            cinema_end = 2.60
            hp_start = 3.10
            hp_end = 4.45
            ghost_start = 3.45
            ghost_end = 4.80
            dmg_start = 3.00
            dmg_end = 4.85
            ban_start = 2.35
            ban_end = min(battle_duration_sec - 0.15, 4.45)
            vic_start = 999.0
            preview_idx = min(battle_frames - 6, int(battle_frames * 0.72))
        elif is_cinema_awaken or is_duo_awaken:
            show_battle_subtitles = True
            cinema_end = max(1.9, battle_duration_sec * 0.46)
            hp_start = cinema_end + 0.50
            hp_end = hp_start + 1.30
            ghost_start = hp_start + 0.35
            ghost_end = ghost_start + 1.30
            dmg_start = cinema_end + 0.40
            dmg_end = dmg_start + 1.75
            ban_start = cinema_end + 1.75
            ban_end = min(battle_duration_sec - 0.08, ban_start + 1.80)
            vic_start = 999.0
            preview_idx = min(battle_frames - 4, int(battle_frames * 0.74))
        elif is_defeated_cinema:
            cinema_end = max(1.8, battle_duration_sec * 0.34)
            hp_start = cinema_end + 0.35
            hp_end = hp_start + 1.15
            ghost_start = hp_start + 0.25
            ghost_end = ghost_start + 1.15
            dmg_start = cinema_end + 0.25
            dmg_end = dmg_start + 1.50
            hud_fade_out_start = hp_end + 0.90
            vic_start = 999.0
            want_endcard = True
            ban_start, ban_end = -1.0, -1.0
            preview_idx = max(0, battle_frames - 8)
        else:
            cinema_end = 0.0
            hp_start, hp_end = 1.20, 2.30
            ghost_start, ghost_end = 1.55, 2.65
            dmg_start, dmg_end = (1.60, 3.10) if (is_vision_mode and is_video_bg) else (1.00, 2.30)
            ban_start, ban_end = 2.30, 3.60
            vic_start = 2.30
            preview_idx = int(battle_frames * 0.54) if is_video_bg else max(0, battle_frames - 8)

        # --- PHASE 2: BATTLE / PURE CINEMA FRAME RENDERING ---
        for idx in range(battle_frames):
            t = idx / FPS
            rng = random.Random(idx * 97 + 13)
            shake_mult = 1.5 if is_critical else (1.2 if is_cracked else 1.0)

            if is_video_bg:
                vframe_path = src_video_frames[min(idx, len(src_video_frames) - 1)]
                frame_rgb = Image.open(vframe_path).convert("RGB")
                if not is_pure_cinema:
                    if 1.85 <= t <= 2.05:
                        frame_rgb = ImageEnhance.Brightness(frame_rgb).enhance(1.30)
                    elif is_defeated and t >= 2.30:
                        p_v = min(1.0, (t - 2.30) / 1.2)
                        frame_rgb = ImageEnhance.Brightness(frame_rgb).enhance(1.0 + 0.85 * math.sin(p_v * math.pi))
            else:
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

            if (has_static_intro or has_video_intro) and t <= 0.25:
                fade_post = 1.0 - (t / 0.25)
                frame_rgb = ImageEnhance.Brightness(frame_rgb).enhance(1.0 + 1.15 * fade_post)

            frame = frame_rgb.convert("RGBA")
            ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(ov)

            if is_pure_cinema:
                fade_in = max(0.0, min(1.0, (t - cinema_end) / 0.42))
                fade_out = 1.0 if t < hud_fade_out_start else max(0.0, 1.0 - (t - hud_fade_out_start) / 0.45)
                hud_alpha = fade_in * fade_out
            else:
                hud_alpha = 1.0

            if not is_pure_cinema:
                for ex0, ey0, espd, ewob, esz, ecol in embers:
                    py = (ey0 - t * espd) % (H - 120) + 60
                    px = ex0 + math.sin(t * 3.0 + ewob) * 18
                    ea = int(175 * (0.5 + 0.5 * math.sin(t * 5.0 + ewob)))
                    d.ellipse((px - esz, py - esz, px + esz, py + esz), fill=(ecol[0], ecol[1], ecol[2], ea))

                if not is_vision_mode and (is_cracked or is_critical):
                    draw_armor_cracks(d, boss_cx, boss_cy, 1.0 if is_critical else 0.55, t)

                if is_critical or is_vision15 or is_duo15:
                    crit_a = int(55 + 50 * math.sin(t * 8.0))
                    d.rectangle((0, 0, W, H), outline=(239, 68, 68, crit_a), width=16)

            top_grad_h = 78 if is_pure_cinema else 88
            top_grad_a = 125 if is_pure_cinema else 145
            for y_i in range(0, top_grad_h):
                a = int(top_grad_a * (1.0 - y_i / float(top_grad_h)))
                d.line([(0, y_i), (W, y_i)], fill=(4, 8, 20, a))

            bot_grad_h = 110 if (is_pure_cinema and hud_alpha < 0.05) else 152
            bot_grad_a = 120 if (is_pure_cinema and hud_alpha < 0.05) else 175
            for y_i in range(H - bot_grad_h, H):
                a = int(bot_grad_a * ((y_i - (H - bot_grad_h)) / float(bot_grad_h)))
                d.line([(0, y_i), (W, y_i)], fill=(4, 8, 20, a))

            # --- PURE CINEMA MOVIE SUBTITLES (FOR SINGLE-CLIP AWAKEN MODES) ---
            if show_battle_subtitles and dialogue_pair and (0.55 <= t <= cinema_end - 0.05):
                d1_text, d2_text = dialogue_pair
                sub_in = max(0.0, min(1.0, (t - 0.55) / 0.35))
                sub_out = max(0.0, min(1.0, ((cinema_end - 0.05) - t) / 0.35))
                sub_a = min(sub_in, sub_out)
                if is_duo15_awaken:
                    spk = f"J.A.R.V.I.S. // WHITE VISION + {hero_short}"
                    acc_rgb, l2_rgb = ((192, 132, 252), (254, 240, 138)) if is_strange_hero else (((244, 63, 94), (254, 240, 138)) if is_wanda_hero else ((255, 255, 255), (254, 240, 138)))
                elif is_duo20_awaken:
                    spk = f"J.A.R.V.I.S. // ALLY REINFORCEMENT: {hero_short}"
                    acc_rgb, l2_rgb = ((250, 204, 21), (254, 240, 138)) if is_strange_hero else (((244, 63, 94), (250, 204, 21)) if is_wanda_hero else ((56, 189, 248), (250, 204, 21)))
                elif is_awaken15_cinema:
                    spk = "J.A.R.V.I.S. // WHITE VISION OVERDRIVE"
                    acc_rgb, l2_rgb = (255, 255, 255), (254, 240, 138)
                else:
                    spk = "J.A.R.V.I.S. // VISION REINFORCEMENT"
                    acc_rgb, l2_rgb = (250, 204, 21), (250, 204, 21)
                draw_movie_subtitle(d, d1_text, d2_text, spk, args.font_bold, f_micro, acc_rgb, l2_rgb, sub_a)

            # --- DAMAGE POPUPS & SYNTHETIC EFFECTS ---
            dmg_txt = f"-{fmt_baht(damage)} DMG!" if damage > 0 else "RAID SYNCED!"
            if not is_vision_mode and not is_pure_cinema:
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
                        draw_text_outline(d, (boss_cx, pop_y - 46), "EAST II CRITICAL STRIKE!", f_crit, fill=(56, 189, 248, dmg_alpha), outline=(0, 0, 0, dmg_alpha), stroke=4, anchor="mm")
                        draw_text_outline(d, (boss_cx, pop_y + 10), dmg_txt, f_dmg_big, fill=(250, 204, 21, dmg_alpha), outline=(127, 29, 29, dmg_alpha), stroke=6, anchor="mm")
            elif is_vision_mode and not is_video_bg:
                if 1.0 <= t <= 2.3:
                    p = (t - 1.0) / 1.3
                    vx, vy = 435, 195
                    bx, by = 850, 295
                    if p < 0.65:
                        bp = min(1.0, p / 0.22)
                        fade = 1.0 if p < 0.35 else max(0.0, 1.0 - (p - 0.35) / 0.30)
                        ex = vx + (bx - vx) * bp
                        ey = vy + (by - vy) * bp
                        beam_col = (255, 255, 255, int(255 * fade)) if (is_vision15 or is_duo15) else (250, 204, 21, int(245 * fade))
                        glow_col = (56, 189, 248, int(240 * fade)) if (is_vision15 or is_duo15 or is_duo20) else (249, 115, 22, int(230 * fade))
                        draw_glow_beam(d, (vx, vy), (ex, ey), beam_col, glow_col, width=int(18 * fade) + 3)
                        if bp >= 0.95:
                            draw_lightning(d, (vx, vy), (bx, by), glow_col, segments=10, spread=24, width=4, rng=rng)

                    if p >= 0.16:
                        ip = (p - 0.16) / 0.84
                        r_ring = int(35 + ease_out_cubic(ip) * 440)
                        a_ring = int(240 * (1.0 - ip))
                        if a_ring > 5:
                            d.ellipse((bx - r_ring, by - r_ring, bx + r_ring, by + r_ring), outline=((255, 255, 255, a_ring) if (is_vision15 or is_duo15) else (250, 204, 21, a_ring)), width=12)
                        for ang, spd, scol, ssz in sparks:
                            dist = spd * ip * 0.85
                            px = bx + math.cos(ang) * dist
                            py = by + math.sin(ang) * dist + (ip * ip * 80)
                            sa = int(255 * max(0.0, 1.0 - ip * 1.15))
                            if sa > 10 and 0 <= px <= W and 0 <= py <= H:
                                d.ellipse((px - ssz, py - ssz, px + ssz, py + ssz), fill=(scol[0], scol[1], scol[2], sa))

                        pop_y = int(240 - ease_out_cubic(ip) * 70)
                        dmg_alpha = int(255 * (1.0 if ip < 0.75 else max(0.0, 1.0 - (ip - 0.75) / 0.25)))
                        if is_duo15:
                            title_txt, title_col = f"DUAL GOD OVERDRIVE • {hero_short}!", (255, 255, 255, dmg_alpha)
                        elif is_duo20:
                            title_txt, title_col = f"DUO STRIKE • VISION + {hero_short}!", (125, 211, 252, dmg_alpha)
                        elif is_vision15:
                            title_txt, title_col = "WHITE VISION OVERDRIVE!", (255, 255, 255, dmg_alpha)
                        else:
                            title_txt, title_col = "VISION COSMIC STRIKE!", (56, 189, 248, dmg_alpha)
                        draw_text_outline(d, (W // 2, pop_y - 46), title_txt, f_crit, fill=title_col, outline=(0, 0, 0, dmg_alpha), stroke=4, anchor="mm")
                        draw_text_outline(d, (W // 2, pop_y + 10), dmg_txt, f_dmg_big, fill=(250, 204, 21, dmg_alpha), outline=(127, 29, 29, dmg_alpha), stroke=6, anchor="mm")
            elif is_video_bg and (dmg_start <= t <= dmg_end):
                ip = (t - dmg_start) / max(0.1, (dmg_end - dmg_start))
                pop_y = int(175 - ease_out_cubic(ip) * 42)
                dmg_alpha = int(255 * (1.0 if ip < 0.72 else max(0.0, 1.0 - (ip - 0.72) / 0.28)))
                if is_defeated_cinema:
                    title_txt, title_col = (f"DUO FINAL EXECUTION • {hero_short}!" if raw_hero else "FINAL EXECUTION BLOW!"), (254, 240, 138, dmg_alpha)
                elif is_duo15:
                    title_txt, title_col = f"DUAL GOD OVERDRIVE • {hero_short}!", (255, 255, 255, dmg_alpha)
                elif is_duo20:
                    title_txt, title_col = f"DUO STRIKE • VISION + {hero_short}!", (125, 211, 252, dmg_alpha)
                elif is_vision15:
                    title_txt, title_col = "WHITE VISION OVERDRIVE!", (255, 255, 255, dmg_alpha)
                else:
                    title_txt, title_col = "VISION COSMIC STRIKE!", (56, 189, 248, dmg_alpha)
                f_title_pop = fit_font(d, title_txt, args.font_bold, W - 180, start_size=28, min_size=20)
                draw_text_outline(d, (W // 2, pop_y - 38), title_txt, f_title_pop, fill=title_col, outline=(0, 0, 0, dmg_alpha), stroke=4, anchor="mm")
                draw_text_outline(d, (W // 2, pop_y + 12), dmg_txt, f_dmg_big, fill=(250, 204, 21, dmg_alpha), outline=(127, 29, 29, dmg_alpha), stroke=6, anchor="mm")

            # --- COUNTER BANNER OR VICTORY BANNER ---
            if is_defeated_cinema and t >= vic_start:
                va = max(0.0, min(1.0, (t - vic_start) / 0.50))
                if va > 0.03:
                    vic_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                    dv = ImageDraw.Draw(vic_ov)
                    draw_chamfer_box(dv, 175, 168, W - 175, 392, cut=24, fill=(10, 14, 30, 210), outline=(250, 204, 21, 255), width=4, glow_color=(250, 204, 21, 110))
                    draw_text_outline(dv, (W // 2, 220), "BOSS SLAIN • 100% MISSION COMPLETE!", f_crit, fill=(56, 189, 248, 255), outline=(0, 0, 0, 255), stroke=4, anchor="mm")
                    f_lh = fit_font(dv, f"LAST HIT HERO: {top1_branch}", args.font_bold, W - 430, start_size=44, min_size=24)
                    draw_text_outline(dv, (W // 2, 286), f"LAST HIT HERO: {top1_branch}", f_lh, fill=(250, 204, 21, 255), outline=(120, 53, 15, 255), stroke=6, anchor="mm")
                    draw_text_outline(dv, (W // 2, 350), "ปลดล็อกรางวัล +1 ตั๋วกาชาทั้งเขต EAST II!", f_counter, fill=(255, 255, 255, 255), outline=(0, 0, 0, 255), stroke=4, anchor="mm")
                    vic_ov = apply_layer_alpha(vic_ov, va)
                    ov = Image.alpha_composite(ov, vic_ov)
                    d = ImageDraw.Draw(ov)
            elif ban_start <= t <= ban_end:
                cp = (t - ban_start) / max(0.1, (ban_end - ban_start))
                if not is_defeated:
                    if not is_pure_cinema:
                        v_alpha = int((155 if is_critical else 120) * math.sin(cp * math.pi))
                        d.rectangle((0, 0, W, H), outline=(239, 68, 68, min(255, v_alpha + 60)), width=26)
                        if not is_vision_mode:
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
                        elif not is_video_bg:
                            r_c = int(35 + ease_out_cubic(cp) * 520)
                            a_c = int(220 * (1.0 - cp))
                            if a_c > 5:
                                d.ellipse((850 - r_c, 295 - r_c, 850 + r_c, 295 + r_c), outline=(239, 68, 68, a_c), width=14)
                            if cp < 0.80:
                                draw_lightning(d, (850, 295), (435, 295), (244, 63, 94, int(240 * (1.0 - cp))), segments=12, spread=36, width=4, rng=rng)
                                sh_a = int(220 * math.sin(min(1.0, cp / 0.80) * math.pi))
                                sh_col = (255, 255, 255, sh_a) if (is_vision15 or is_duo15) else (250, 204, 21, sh_a)
                                d.arc((340, 165, 510, 425), start=295, end=65, fill=sh_col, width=8)

                    ba = int(255 * math.sin(min(1.0, cp * 1.15) * math.pi))
                    if ba > 15:
                        if is_duo15_awaken:
                            counter_msg = f"DUAL GODS AWAKENED • {hero_short} + WHITE VISION!"
                        elif is_duo20_awaken:
                            counter_msg = f"ALLY JOINED: {hero_short} ENTERED THE BATTLE!"
                        elif is_duo15:
                            counter_msg = "DUAL GODS OVERDRIVE • CHASE LAST HIT!"
                        elif is_duo20:
                            counter_msg = f"DUO ASSAULT • {hero_short} + VISION (75%+)!"
                        elif is_awaken15_cinema:
                            counter_msg = "WHITE VISION OVERDRIVE • CHASE LAST HIT!"
                        elif is_awaken25_cinema:
                            counter_msg = "ACT 1: VISION ENTERED THE BATTLE!"
                        elif new_hp_ratio <= 0.15:
                            counter_msg = "WHITE VISION AWAKENED • BOSS CRITICAL!"
                        elif new_hp_ratio <= 0.25:
                            counter_msg = "WARNING: BOSS COUNTER • 75%+ CRITICAL!"
                        elif new_hp_ratio <= 0.50:
                            counter_msg = "WARNING: ARMOR CRACKED • 50%+ COUNTER!"
                        else:
                            counter_msg = args.counter_msg

                        f_ban = fit_font(d, counter_msg, args.font_bold, 790, start_size=30, min_size=19)
                        tw_c, _, _ = measure_text(d, counter_msg, f_ban)
                        cw_box = max(500, min(980, tw_c + 150))
                        wx0, wx1 = int((W - cw_box) / 2), int((W + cw_box) / 2)
                        wy0, wy1 = 80, 134
                        if is_duo15 and is_strange_hero:
                            ban_fill = (44, 14, 68, int(ba * 0.92))
                            ban_out = (192, 132, 252, ba)
                        elif is_duo20 and is_strange_hero:
                            ban_fill = (52, 24, 12, int(ba * 0.90))
                            ban_out = (250, 204, 21, ba)
                        elif is_duo15 and is_wanda_hero:
                            ban_fill = (60, 10, 22, int(ba * 0.92))
                            ban_out = (251, 113, 133, ba)
                        elif is_duo20 and is_wanda_hero:
                            ban_fill = (68, 12, 24, int(ba * 0.90))
                            ban_out = (244, 63, 94, ba)
                        elif is_duo20:
                            ban_fill = (14, 34, 68, int(ba * 0.90))
                            ban_out = (56, 189, 248, ba)
                        elif is_duo15:
                            ban_fill = (52, 28, 8, int(ba * 0.90))
                            ban_out = (250, 204, 21, ba)
                        else:
                            ban_fill = (95, 14, 24, int(ba * 0.88))
                            ban_out = (251, 113, 133, ba)
                        draw_chamfer_box(
                            d, wx0, wy0, wx1, wy1, cut=14,
                            fill=ban_fill, outline=ban_out, width=3,
                            glow_color=(ban_out[0], ban_out[1], ban_out[2], int(ba * 0.45))
                        )
                        draw_hazard_chevrons(d, wx0 + 18, wy0 + 10, wx0 + 56, wy1 - 10, (250, 204, 21, int(ba * 0.85)))
                        draw_hazard_chevrons(d, wx1 - 56, wy0 + 10, wx1 - 18, wy1 - 10, (250, 204, 21, int(ba * 0.85)))
                        draw_text_outline(d, (W // 2, (wy0 + wy1) // 2), counter_msg, f_ban, fill=(254, 249, 195, ba), outline=(20, 10, 10, ba), stroke=4, anchor="mm")
                else:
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

            # --- TOP HEADER BADGES ---
            if is_defeated_cinema:
                sub_label = f"FINAL ACT • DUO ENDGAME ({hero_short})" if raw_hero else "FINAL ACT • ENDGAME EXECUTION"
            elif is_duo15_awaken:
                sub_label = f"ACT 3 • DUAL GODS ({hero_short})"
            elif is_duo20_awaken:
                sub_label = f"ACT 2 • DUO REINFORCEMENT ({hero_short})"
            elif is_duo15:
                sub_label = "ACT 3 • DUAL OVERDRIVE (85%+)"
            elif is_duo20:
                sub_label = f"ACT 2 • DUO ASSAULT ({hero_short}) • 75%+"
            elif is_awaken15_cinema:
                sub_label = "ACT 2 • WHITE VISION AWAKENING"
            elif is_awaken25_cinema:
                sub_label = "ACT 1 • REINFORCEMENT ARRIVED"
            elif is_vision15:
                sub_label = "AWAKENED WHITE VISION • 85%+"
            elif is_vision25:
                sub_label = "PHASE 2 • VISION STRIKE (50%+)"
            else:
                sub_label = "GUILD BOSS RAID"

            tw_b, _, _ = measure_text(d, args.boss_name, f_badge)
            tw_m, _, _ = measure_text(d, sub_label, f_micro)
            tl_w = max(tw_b, tw_m) + 56
            draw_chamfer_box(d, 34, 16, 34 + tl_w, 62, cut=10, fill=(8, 13, 28, 178), outline=(250, 204, 21, 230), width=2, glow_color=(250, 204, 21, 55))
            d.rectangle((44, 23, 49, 55), fill=(250, 204, 21, 255))
            draw_text_outline(d, (58, 28), sub_label, f_micro, fill=(56, 189, 248, 255), stroke=2, anchor="lm")
            draw_text_outline(d, (58, 46), args.boss_name, f_badge, fill=(254, 240, 138, 255), stroke=2, anchor="lm")

            tr_txt = f"EAST II  •  {args.day_label}"
            tw_r, _, _ = measure_text(d, tr_txt, f_badge)
            tr_w = tw_r + 64
            tr_x0 = W - 34 - tr_w
            draw_chamfer_box(d, tr_x0, 16, W - 34, 62, cut=10, fill=(8, 13, 28, 178), outline=(56, 189, 248, 220), width=2, glow_color=(56, 189, 248, 55))
            dot_a = int(145 + 110 * math.sin(t * 9.0))
            d.ellipse((tr_x0 + 16, 34, tr_x0 + 26, 44), fill=(239, 68, 68, dot_a), outline=(254, 202, 202, dot_a), width=2)
            draw_text_outline(d, (tr_x0 + 36, 39), tr_txt, f_badge, fill=(224, 242, 254, 255), stroke=2, anchor="lm")

            # --- BOTTOM BOSS HP PANEL ---
            if hud_alpha > 0.01:
                if t < hp_start:
                    cur_hp = prev_hp
                    ghost_hp = prev_hp
                elif t <= hp_end:
                    dp = ease_out_cubic((t - hp_start) / max(0.1, (hp_end - hp_start)))
                    cur_hp = prev_hp - (prev_hp - new_hp) * dp
                    gp = ease_in_out_quad(max(0.0, (t - ghost_start) / max(0.1, (ghost_end - ghost_start))))
                    ghost_hp = prev_hp - (prev_hp - new_hp) * gp
                elif t <= ghost_end:
                    cur_hp = new_hp
                    gp = ease_in_out_quad(min(1.0, (t - ghost_start) / max(0.1, (ghost_end - ghost_start))))
                    ghost_hp = prev_hp - (prev_hp - new_hp) * gp
                else:
                    cur_hp = new_hp
                    ghost_hp = new_hp

                cur_ratio = max(0.0, min(1.0, cur_hp / max_hp))
                ghost_ratio = max(0.0, min(1.0, ghost_hp / max_hp))

                if is_duo15:
                    bar_col = (239, 68, 68, 255)
                    if is_strange_hero:
                        border_col = (192, 132, 252, 255) if int(t * 8) % 2 == 0 else (250, 204, 21, 255)
                    elif is_wanda_hero:
                        border_col = (239, 68, 68, 255) if int(t * 8) % 2 == 0 else (255, 255, 255, 255)
                    else:
                        border_col = (255, 255, 255, 255) if int(t * 8) % 2 == 0 else (250, 204, 21, 255)
                    phase_tag = "DUAL GODS • ≤15%"
                elif is_duo20:
                    bar_col = (239, 68, 68, 255)
                    if is_strange_hero:
                        border_col = (250, 204, 21, 255) if int(t * 8) % 2 == 0 else (192, 132, 252, 255)
                    elif is_wanda_hero:
                        border_col = (244, 63, 94, 255) if int(t * 8) % 2 == 0 else (250, 204, 21, 255)
                    else:
                        border_col = (56, 189, 248, 255) if int(t * 8) % 2 == 0 else (250, 204, 21, 255)
                    phase_tag = "DUO STRIKE • ≤25%"
                elif cur_ratio < 0.15:
                    bar_col = (239, 68, 68, 255)
                    border_col = (255, 255, 255, 255) if int(t * 8) % 2 == 0 else (250, 204, 21, 255)
                    phase_tag = "WHITE VISION • ≤15%"
                elif cur_ratio < 0.25:
                    bar_col = (239, 68, 68, 255)
                    border_col = (248, 113, 113, 255) if int(t * 8) % 2 == 0 else (250, 204, 21, 255)
                    phase_tag = "VISION STRIKE • ≤50%"
                elif cur_ratio <= 0.50:
                    bar_col = (249, 115, 22, 255)
                    border_col = (251, 191, 36, 255)
                    phase_tag = "ARMOR CRACKED"
                else:
                    bar_col = (220, 38, 38, 255)
                    border_col = (250, 204, 21, 255)
                    phase_tag = "RAID ACTIVE"
                if is_defeated and t >= hp_end:
                    phase_tag = "DEFEATED!"
                    border_col = (250, 204, 21, 255)

                use_sub_layer = (hud_alpha < 0.99)
                hud_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0)) if use_sub_layer else ov
                dh = ImageDraw.Draw(hud_layer) if use_sub_layer else d

                panel_x0, panel_y0, panel_x1, panel_y1 = 44, 592, W - 44, 706
                draw_chamfer_box(dh, panel_x0, panel_y0, panel_x1, panel_y1, cut=14, fill=(7, 11, 24, 162), outline=border_col, width=2, glow_color=(border_col[0], border_col[1], border_col[2], 55))

                hp_left_txt = f"BOSS HP: {fmt_baht(cur_hp)} / {fmt_baht(max_hp)} บ."
                draw_text_outline(dh, (panel_x0 + 24, panel_y0 + 21), hp_left_txt, f_hp_main, fill=(255, 255, 255, 255), stroke=3, anchor="lm")

                dmg_badge_txt = f"ดาเมจเมื่อวาน -{fmt_baht(damage)} บ.  |  คืบหน้า {done_pct:.1f}%"
                draw_text_outline(dh, (panel_x1 - 24, panel_y0 + 21), dmg_badge_txt, f_hp_sub, fill=(250, 204, 21, 255), stroke=2, anchor="rm")

                bx0, by0, bx1, by1 = panel_x0 + 24, panel_y0 + 42, panel_x1 - 24, panel_y0 + 72
                bw = bx1 - bx0
                dh.rounded_rectangle((bx0, by0, bx1, by1), radius=8, fill=(15, 22, 38, 210), outline=(148, 163, 184, 180), width=2)

                if ghost_ratio > 0.002:
                    gx1 = bx0 + max(14, int(bw * ghost_ratio))
                    dh.rounded_rectangle((bx0 + 3, by0 + 3, gx1 - 3, by1 - 3), radius=6, fill=(254, 240, 138, 225))

                if cur_ratio > 0.002:
                    fx1 = bx0 + max(14, int(bw * cur_ratio))
                    dh.rounded_rectangle((bx0 + 3, by0 + 3, fx1 - 3, by1 - 3), radius=6, fill=bar_col)
                    dh.rounded_rectangle((bx0 + 5, by0 + 5, fx1 - 5, by0 + 16), radius=4, fill=(255, 255, 255, 80))

                for seg in range(1, 10):
                    sx = bx0 + int(bw * (seg / 10.0))
                    if seg == 5:
                        dh.line([(sx, by0 + 1), (sx, by1 - 1)], fill=(250, 204, 21, 230), width=3)
                    else:
                        dh.line([(sx, by0 + 3), (sx, by1 - 3)], fill=(10, 15, 30, 150), width=2)

                crit_col = (192, 132, 252, 245) if is_strange_hero else ((244, 63, 94, 245) if is_wanda_hero else (56, 189, 248, 245))
                markers = [
                    (0.50, (250, 204, 21, 240)),
                    (0.25, crit_col),
                    (0.20, (249, 115, 22, 220)),
                    (0.15, (255, 255, 255, 245)),
                ]
                for m_pct, m_col in markers:
                    mx = bx0 + int(bw * m_pct)
                    dh.line([(mx, by0 + 1), (mx, by1 - 1)], fill=m_col, width=3)

                if is_defeated and t >= hp_end:
                    bar_mid_txt = "0% — BOSS DEFEATED! ทะลุเป้าทั้งเขตแล้ว!"
                else:
                    bar_mid_txt = f"เหลือเลือดอีก {fmt_m(cur_hp)} ({cur_ratio * 100:.1f}%) — ลุยต่อให้บอสแตก! [{phase_tag}]"
                draw_text_outline(dh, ((bx0 + bx1) // 2, (by0 + by1) // 2), bar_mid_txt, f_hp_sub, fill=(255, 255, 255, 255), stroke=3, anchor="mm")

                dh.line([(bx0, panel_y0 + 79), (bx1, panel_y0 + 79)], fill=(56, 189, 248, 70), width=1)
                top3_line = f"TOP DAMAGE เมื่อวาน:  {args.top3}"
                draw_text_outline(dh, ((bx0 + bx1) // 2, panel_y0 + 91), top3_line, f_top3, fill=(125, 211, 252, 255), stroke=2, anchor="mm")

                if use_sub_layer:
                    hud_layer = apply_layer_alpha(hud_layer, hud_alpha)
                    ov = Image.alpha_composite(ov, hud_layer)

            comp = Image.alpha_composite(frame, ov).convert("RGB")
            comp.save(os.path.join(frames_dir, f"frame_{frame_out_idx:04d}.png"), "PNG")
            if idx == preview_idx:
                comp.save(args.out_preview, "JPEG", quality=92, optimize=True)
            if idx == battle_frames - 1:
                last_raw_rgb = frame_rgb.copy()
            frame_out_idx += 1

        # --- PHASE 3: CINEMATIC END-CARD (+2.5S FOR DEFEATED CINEMA) ---
        endcard_sec = 0.0
        if want_endcard:
            endcard_sec = ENDCARD_DURATION
            ec_src = last_raw_rgb
            ec_zoom = ec_src.resize((int(W * 1.08), int(H * 1.08)), Image.Resampling.LANCZOS)
            ezw, ezh = ec_zoom.size
            for ec_idx in range(ENDCARD_FRAMES):
                t_ec = ec_idx / float(FPS)
                p_ec = t_ec / ENDCARD_DURATION
                ec_scale = 1.00 + 0.05 * ease_out_cubic(p_ec)
                ec_w = int(W / ec_scale)
                ec_h = int(H / ec_scale)
                ec_x = max(0, min(ezw - ec_w, (ezw - ec_w) // 2))
                ec_y = max(0, min(ezh - ec_h, (ezh - ec_h) // 2))
                base_ec = ec_zoom.crop((ec_x, ec_y, ec_x + ec_w, ec_y + ec_h)).resize((W, H), Image.Resampling.BILINEAR)
                blur_rad = 2.2 * min(1.0, p_ec / 0.35)
                if blur_rad > 0.1:
                    base_ec = base_ec.filter(ImageFilter.GaussianBlur(radius=blur_rad))
                dim_mult = 1.0 - 0.38 * min(1.0, p_ec / 0.35)
                base_ec = ImageEnhance.Brightness(base_ec).enhance(dim_mult)
                ec_frame = base_ec.convert("RGBA")
                ec_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                d_ec = ImageDraw.Draw(ec_ov)
                for ex0, ey0, espd, ewob, esz, ecol in embers[:28]:
                    py = (ey0 - (battle_duration_sec + t_ec) * espd * 0.6) % (H - 120) + 60
                    px = ex0 + math.sin((battle_duration_sec + t_ec) * 3.0 + ewob) * 14
                    ea = int(160 * (0.5 + 0.5 * math.sin((battle_duration_sec + t_ec) * 5.0 + ewob)))
                    d_ec.ellipse((px - esz, py - esz, px + esz, py + esz), fill=(250, 204, 21, ea))
                draw_chamfer_box(d_ec, 34, 16, 34 + tl_w, 62, cut=10, fill=(8, 13, 28, 178), outline=(250, 204, 21, 230), width=2, glow_color=(250, 204, 21, 55))
                d_ec.rectangle((44, 23, 49, 55), fill=(250, 204, 21, 255))
                draw_text_outline(d_ec, (58, 28), "FINAL ACT • ENDGAME VICTORY", f_micro, fill=(56, 189, 248, 255), stroke=2, anchor="lm")
                draw_text_outline(d_ec, (58, 46), args.boss_name, f_badge, fill=(254, 240, 138, 255), stroke=2, anchor="lm")
                draw_chamfer_box(d_ec, tr_x0, 16, W - 34, 62, cut=10, fill=(8, 13, 28, 178), outline=(56, 189, 248, 220), width=2, glow_color=(56, 189, 248, 55))
                d_ec.ellipse((tr_x0 + 16, 34, tr_x0 + 26, 44), fill=(239, 68, 68, 240), outline=(254, 202, 202, 240), width=2)
                draw_text_outline(d_ec, (tr_x0 + 36, 39), tr_txt, f_badge, fill=(224, 242, 254, 255), stroke=2, anchor="lm")
                card_a = max(0.0, min(1.0, p_ec / 0.30))
                if card_a > 0.02:
                    card_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                    dc = ImageDraw.Draw(card_ov)
                    draw_chamfer_box(dc, 170, 210, W - 170, 445, cut=22, fill=(10, 14, 30, 225), outline=(250, 204, 21, 255), width=3, glow_color=(250, 204, 21, 100))
                    draw_text_outline(dc, (W // 2, 252), "BOSS SLAIN • 100% MISSION COMPLETE!", f_crit, fill=(56, 189, 248, 255), outline=(0, 0, 0, 255), stroke=4, anchor="mm")
                    f_lh_ec = fit_font(dc, f"LAST HIT HERO: {top1_branch}", args.font_bold, W - 430, start_size=42, min_size=24)
                    draw_text_outline(dc, (W // 2, 314), f"LAST HIT HERO: {top1_branch}", f_lh_ec, fill=(250, 204, 21, 255), outline=(120, 53, 15, 255), stroke=6, anchor="mm")
                    draw_text_outline(dc, (W // 2, 372), "ปลดล็อกรางวัล +1 ตั๋วกาชาทั้งเขต EAST II!", f_counter, fill=(255, 255, 255, 255), outline=(0, 0, 0, 255), stroke=4, anchor="mm")
                    draw_chamfer_box(dc, 280, 404, W - 280, 434, cut=8, fill=(18, 28, 54, 230), outline=(56, 189, 248, 190), width=1)
                    draw_text_outline(dc, (W // 2, 419), f"FINAL EXECUTION • 100% TARGET CLEARED ({fmt_baht(max_hp)} บ.)", f_micro, fill=(125, 211, 252, 255), stroke=2, anchor="mm")
                    card_ov = apply_layer_alpha(card_ov, card_a)
                    ec_ov = Image.alpha_composite(ec_ov, card_ov)
                comp_ec = Image.alpha_composite(ec_frame, ec_ov).convert("RGB")
                comp_ec.save(os.path.join(frames_dir, f"frame_{frame_out_idx:04d}.png"), "PNG")
                if ec_idx == int(ENDCARD_FRAMES * 0.70):
                    comp_ec.save(args.out_preview, "JPEG", quality=92, optimize=True)
                frame_out_idx += 1
        # --- SMART AUDIO MASTER & MP4 ENCODING (SINGLE VIDEO, DUAL VIDEO, HYBRID, FALLBACK) ---
        total_duration_sec = intro_offset_sec + battle_duration_sec + endcard_sec
        crf_val = "22" if total_duration_sec > 8.5 else "21"

        expr_parts = []
        if has_static_intro:
            expr_parts.append(f"if(between(t,0,{intro_offset_sec:.2f}), 0.22*sin(2*PI*(220+80*t)*t)*exp(-0.25*t), 0)")
        expr_parts.append(f"if(gte(t,{intro_offset_sec:.2f}), 0.18*sin(2*PI*55*(t-{intro_offset_sec:.2f}))*exp(-0.5*(t-{intro_offset_sec:.2f})), 0)")
        expr_parts.append(f"if(between(t,{intro_offset_sec + 1.0:.2f},{intro_offset_sec + 1.55:.2f}), 0.35*sin(2*PI*(880-620*(t-{intro_offset_sec + 1.0:.2f}))*(t-{intro_offset_sec + 1.0:.2f}))*exp(-4*(t-{intro_offset_sec + 1.0:.2f})), 0)")
        expr_parts.append(f"if(between(t,{intro_offset_sec + 1.18:.2f},{intro_offset_sec + 2.2:.2f}), 0.55*sin(2*PI*62*(t-{intro_offset_sec + 1.18:.2f}))*exp(-3.2*(t-{intro_offset_sec + 1.18:.2f})), 0)")
        expr_parts.append(f"if(between(t,{intro_offset_sec + 2.30:.2f},{intro_offset_sec + 3.4:.2f}), 0.32*sin(2*PI*(140+90*sin(18*(t-{intro_offset_sec + 2.30:.2f})))*(t-{intro_offset_sec + 2.30:.2f}))*exp(-2.2*(t-{intro_offset_sec + 2.30:.2f})), 0)")
        audio_expr = " + ".join(expr_parts)
        audio_filter = f"aevalsrc=exprs='{audio_expr}':s=44100:d={total_duration_sec:.2f}"

        encoded_ok = False
        src_has_audio = is_video_bg and has_audio_stream(bg_path)
        intro_has_audio = has_video_intro and has_audio_stream(intro_path)

        # Case 1A: Dual-Video Cinema Stitching (Hero Intro MP4 + Battle MP4) -> seamless dual-audio concat
        if has_video_intro and (intro_has_audio or src_has_audio):
            if intro_has_audio and src_has_audio:
                fc = (
                    f"[1:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,"
                    f"atrim=0:{intro_offset_sec:.3f},asetpts=PTS-STARTPTS,apad=whole_dur={intro_offset_sec:.3f}[a0];"
                    f"[2:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,"
                    f"atrim=0:{battle_duration_sec:.3f},asetpts=PTS-STARTPTS,apad=whole_dur={battle_duration_sec:.3f}[a1];"
                    f"[a0][a1]concat=n=2:v=0:a=1[aout]"
                )
                cmd_dual = [
                    "ffmpeg", "-y", "-framerate", str(FPS),
                    "-i", os.path.join(frames_dir, "frame_%04d.png"),
                    "-i", intro_path, "-i", bg_path,
                    "-filter_complex", fc,
                    "-map", "0:v:0", "-map", "[aout]",
                    "-c:v", "libx264", "-preset", "fast", "-crf", crf_val,
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                    "-shortest", "-movflags", "+faststart", args.out_mp4,
                ]
            elif src_has_audio:
                delay_ms = int(round(intro_offset_sec * 1000))
                cmd_dual = [
                    "ffmpeg", "-y", "-framerate", str(FPS),
                    "-i", os.path.join(frames_dir, "frame_%04d.png"),
                    "-i", bg_path,
                    "-filter_complex", f"[1:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,adelay={delay_ms}|{delay_ms}[aout]",
                    "-map", "0:v:0", "-map", "[aout]",
                    "-c:v", "libx264", "-preset", "fast", "-crf", crf_val,
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                    "-shortest", "-movflags", "+faststart", args.out_mp4,
                ]
            else:
                cmd_dual = [
                    "ffmpeg", "-y", "-framerate", str(FPS),
                    "-i", os.path.join(frames_dir, "frame_%04d.png"),
                    "-i", intro_path,
                    "-filter_complex", f"[1:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,apad=whole_dur={total_duration_sec:.3f}[aout]",
                    "-map", "0:v:0", "-map", "[aout]",
                    "-c:v", "libx264", "-preset", "fast", "-crf", crf_val,
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                    "-shortest", "-movflags", "+faststart", args.out_mp4,
                ]
            res_dual = subprocess.run(cmd_dual, capture_output=True, text=True)
            if res_dual.returncode == 0:
                encoded_ok = True

        # Case 1B: Pure single video mode (5s combat, 8-9s Pure Cinema) -> preserve original audio
        if not encoded_ok and src_has_audio and not has_static_intro and not has_video_intro:
            if endcard_sec > 0.01:
                fade_st = max(0.0, battle_duration_sec - 0.65)
                fc_ec = (
                    f"[1:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,"
                    f"afade=t=out:st={fade_st:.3f}:d=0.65,apad=whole_dur={total_duration_sec:.3f}[aout]"
                )
                cmd_src_audio = [
                    "ffmpeg", "-y", "-framerate", str(FPS),
                    "-i", os.path.join(frames_dir, "frame_%04d.png"),
                    "-i", bg_path,
                    "-filter_complex", fc_ec,
                    "-map", "0:v:0", "-map", "[aout]",
                    "-c:v", "libx264", "-preset", "fast", "-crf", crf_val,
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                    "-t", f"{total_duration_sec:.3f}", "-movflags", "+faststart", args.out_mp4,
                ]
            else:
                cmd_src_audio = [
                    "ffmpeg", "-y", "-framerate", str(FPS),
                    "-i", os.path.join(frames_dir, "frame_%04d.png"),
                    "-i", bg_path,
                    "-map", "0:v:0", "-map", "1:a:0",
                    "-c:v", "libx264", "-preset", "fast", "-crf", crf_val,
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                    "-shortest", "-movflags", "+faststart", args.out_mp4,
                ]
            res_audio = subprocess.run(cmd_src_audio, capture_output=True, text=True)
            if res_audio.returncode == 0:
                encoded_ok = True

        # Case 2: Hybrid fallback (2.2s static intro + 5s video)
        if not encoded_ok and src_has_audio and has_static_intro:
            delay_ms = int(round(intro_offset_sec * 1000))
            intro_hum = f"aevalsrc=exprs='if(between(t,0,{intro_offset_sec:.2f}),0.22*sin(2*PI*(220+80*t)*t)*exp(-0.25*t),0)':s=44100:d={total_duration_sec:.2f}"
            cmd_hybrid_audio = [
                "ffmpeg", "-y", "-framerate", str(FPS),
                "-i", os.path.join(frames_dir, "frame_%04d.png"),
                "-i", bg_path,
                "-f", "lavfi", "-i", intro_hum,
                "-filter_complex", f"[1:a]adelay={delay_ms}|{delay_ms}[a1];[2:a][a1]amix=inputs=2:duration=first:dropout_transition=0[aout]",
                "-map", "0:v:0", "-map", "[aout]",
                "-c:v", "libx264", "-preset", "fast", "-crf", crf_val,
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                "-shortest", "-movflags", "+faststart", args.out_mp4,
            ]
            res_hyb = subprocess.run(cmd_hybrid_audio, capture_output=True, text=True)
            if res_hyb.returncode == 0:
                encoded_ok = True

        # Case 3: Static image fallback -> synthetic sci-fi audio
        if not encoded_ok:
            cmd_synth = [
                "ffmpeg", "-y", "-framerate", str(FPS),
                "-i", os.path.join(frames_dir, "frame_%04d.png"),
                "-f", "lavfi", "-i", audio_filter,
                "-c:v", "libx264", "-preset", "fast", "-crf", crf_val,
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                "-shortest", "-movflags", "+faststart", args.out_mp4,
            ]
            res_synth = subprocess.run(cmd_synth, capture_output=True, text=True)
            if res_synth.returncode == 0:
                encoded_ok = True

        # Case 4: Ultimate Zero-Crash silent fallback
        if not encoded_ok:
            subprocess.run([
                "ffmpeg", "-y", "-framerate", str(FPS),
                "-i", os.path.join(frames_dir, "frame_%04d.png"),
                "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
                "-c:v", "libx264", "-preset", "fast", "-crf", crf_val,
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                "-movflags", "+faststart", args.out_mp4,
            ], check=True)

        print("RENDER_DONE:", args.out_mp4, os.path.getsize(args.out_mp4), "bytes")


if __name__ == "__main__":
    main()

