import os
import sys
import math
import subprocess
import requests
import numpy as np
import cv2
from PIL import Image

def download_png(url, dest_path):
    r = requests.get(url, timeout=60)
    r.raise_for_status()
    with open(dest_path, "wb") as f:
        f.write(r.content)

def render_animations(input_png, out_mp4, out_gif):
    base_orig = Image.open(input_png).convert("RGB")

    # ==========================================================
    # 1. เรนเดอร์เฟรมแสงขยับ 720x720 (40 เฟรม = 2.0 วินาที/ลูป)
    # ==========================================================
    SIZE = 720
    base_im = base_orig.resize((SIZE, SIZE), Image.LANCZOS)
    base = np.array(base_im, dtype=np.float32)
    H, W, _ = base.shape
    scale = SIZE / 1024.0
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

    def sc(v):
        return v * scale

    R, G, B = base[:, :, 0], base[:, :, 1], base[:, :, 2]
    lum = 0.299 * R + 0.587 * G + 0.114 * B

    # Mask A: หัวข้อทอง 3D "HERO OF THE WEEK"
    title_roi = np.zeros((H, W), dtype=np.float32)
    title_roi[int(sc(195)):int(sc(306)), int(sc(145)):int(sc(895))] = 1.0
    gold_title_mask = title_roi * np.clip((R - 120.0) / 75.0, 0.0, 1.0) * np.clip((R - B - 30.0) / 48.0, 0.0, 1.0)
    gold_title_mask = cv2.GaussianBlur(gold_title_mask, (5, 5), 0.9)

    # Mask B: โลโก้ Captain + ช่อชัยพฤกษ์ด้านบน
    cap_dist = np.sqrt((xx - sc(512)) ** 2 + (yy - sc(112)) ** 2)
    cap_roi = np.clip((sc(126) - cap_dist) / sc(26), 0.0, 1.0)
    cap_gold_mask = cap_roi * np.clip((R - 125.0) / 75.0, 0.0, 1.0) * np.clip((R - B - 35.0) / 55.0, 0.0, 1.0)
    cap_gold_mask = cv2.GaussianBlur(cap_gold_mask, (5, 5), 0.9)

    # Mask C: EAST II ออร่าฟ้า-เขียวด้านล่าง
    east_roi = np.zeros((H, W), dtype=np.float32)
    east_roi[int(sc(860)):int(sc(982)), int(sc(315)):int(sc(705))] = 1.0
    east_roi = cv2.GaussianBlur(east_roi, (21, 21), 5.5)
    east_aura_mask = east_roi * np.clip((np.maximum(G, B) - 65.0) / 105.0, 0.0, 1.0)
    east_glow_halo = cv2.GaussianBlur(east_aura_mask, (29, 29), 9.0)
    east_core_mask = east_roi * np.clip((lum - 110.0) / 85.0, 0.0, 1.0)

    # Mask D: มงกุฎทองแท่นกลาง
    crown_dist = np.sqrt((xx - sc(512)) ** 2 + (yy - sc(678)) ** 2)
    crown_mask = np.clip((sc(42) - crown_dist) / sc(15), 0.0, 1.0) * np.clip((R - 135.0) / 75.0, 0.0, 1.0)

    # โคนแสงสปอตไลต์ 3 สี
    def make_cone_mask(x_top, x_bot, y_top, y_bot, w_top, w_bot):
        u = np.clip((yy - y_top) / max(1.0, (y_bot - y_top)), 0.0, 1.0)
        cx = x_top + (x_bot - x_top) * u
        half_w = w_top + (w_bot - w_top) * u
        dx = np.abs(xx - cx) / np.maximum(half_w, 1.0)
        horiz = np.exp(-2.1 * dx * dx)
        v_top = np.clip((yy - (y_top - sc(18))) / sc(65), 0.0, 1.0)
        v_bot = np.clip(((y_bot + sc(22)) - yy) / sc(46), 0.0, 1.0)
        return horiz * v_top * v_bot, (xx - cx) / np.maximum(half_w, 1.0), u

    cone_L, nx_L, u_L = make_cone_mask(sc(228), sc(222), sc(60), sc(732), sc(58), sc(128))
    cone_C, nx_C, u_C = make_cone_mask(sc(512), sc(512), sc(285), sc(676), sc(80), sc(148))
    cone_R, nx_R, u_R = make_cone_mask(sc(790), sc(792), sc(60), sc(758), sc(58), sc(128))

    # โซนป้องกันความคมชัด: แคปซูลรอบสัปดาห์ + จอป้ายชื่อ 3 แท่น + เบาแสงบริเวณหน้าอวาตาร์เพื่อให้หน้าคมกริบ
    protect = np.ones((H, W), dtype=np.float32)

    # ป้องกันแคปซูลบนและจอชื่อ 3 แท่น 100%
    hard_boxes = [
        (int(sc(228)), int(sc(308)), int(sc(796)), int(sc(380))),  # แคปซูลรอบสัปดาห์
        (int(sc(126)), int(sc(806)), int(sc(312)), int(sc(890))),  # จอซ้าย TOP SALES
        (int(sc(405)), int(sc(778)), int(sc(619)), int(sc(880))),  # จอกลาง WEEKLY MVP
        (int(sc(712)), int(sc(832)), int(sc(896)), int(sc(904))),  # จอขวา TOP OT
    ]
    hard_mask = np.zeros((H, W), dtype=np.float32)
    for x0, y0, x1, y1 in hard_boxes:
        hard_mask[y0:y1, x0:x1] = 1.0
    hard_mask = cv2.GaussianBlur(hard_mask, (13, 13), 3.5)

    # เบาแสงบริเวณใบหน้าอวาตาร์ 3 คนลง 60% เพื่อไม่ให้หน้าขาวจ้าเกินไป
    face_dim = np.zeros((H, W), dtype=np.float32)
    for fx, fy, rx, ry in [
        (sc(222), sc(565), sc(82), sc(105)),  # หน้าอวาตาร์ซ้าย
        (sc(512), sc(510), sc(98), sc(125)),  # หน้าอวาตาร์กลาง
        (sc(796), sc(590), sc(82), sc(105)),  # หน้าอวาตาร์ขวา
    ]:
        ell = np.exp(-(((xx - fx) / rx) ** 2 + ((yy - fy) / ry) ** 2) * 1.4)
        face_dim = np.maximum(face_dim, ell * 0.62)

    title_protect = np.zeros((H, W), dtype=np.float32)
    title_protect[int(sc(195)):int(sc(302)), int(sc(148)):int(sc(890))] = 0.72
    title_protect = cv2.GaussianBlur(title_protect, (13, 13), 3.5)

    stage_protect = np.clip(1.0 - np.maximum.reduce([hard_mask * 0.96, title_protect, face_dim]), 0.05, 1.0)
    cone_L *= stage_protect
    cone_C *= stage_protect
    cone_R *= stage_protect

    # ละอองประกายไฟลอยขึ้นจากทั้ง 3 แท่น
    rng = np.random.default_rng(2026)
    particles = []
    streams = [
        (28, sc(222), sc(85), sc(730), sc(360), np.array([200, 240, 255], dtype=np.float32), (1.4, 3.4), [1, 1, 2]),
        (42, sc(512), sc(105), sc(678), sc(365), np.array([255, 228, 125], dtype=np.float32), (1.6, 3.9), [1, 1, 2]),
        (28, sc(792), sc(85), sc(755), sc(375), np.array([255, 180, 90], dtype=np.float32), (1.4, 3.4), [1, 1, 2]),
        (16, sc(512), sc(375), sc(410), sc(75), np.array([255, 228, 145], dtype=np.float32), (1.3, 2.8), [1]),
    ]
    for count, xc, xs, y0, y1, col, sz_r, spds in streams:
        for _ in range(count):
            particles.append({
                "x0": xc + rng.normal(0, xs * 0.48),
                "y_start": y0 + rng.uniform(-sc(10), sc(14)),
                "y_end": y1 + rng.uniform(-sc(24), sc(32)),
                "phase": rng.uniform(0, 1.0),
                "speed": int(rng.choice(spds)),
                "drift_amp": rng.uniform(sc(4), sc(16)),
                "drift_freq": int(rng.choice([1, 2])),
                "drift_phi": rng.uniform(0, 2 * math.pi),
                "twinkle_freq": int(rng.choice([2, 3, 4])),
                "twinkle_phi": rng.uniform(0, 2 * math.pi),
                "size": rng.uniform(sz_r[0], sz_r[1]),
                "color": col * rng.uniform(0.88, 1.0),
                "intensity": rng.uniform(0.65, 1.0),
            })

    glints = [
        (sc(512), sc(666), np.array([255, 248, 195], dtype=np.float32), sc(28), 0.12),
        (sc(446), sc(62), np.array([255, 248, 205], dtype=np.float32), sc(22), 0.35),
        (sc(578), sc(62), np.array([255, 248, 205], dtype=np.float32), sc(22), 0.68),
        (sc(228), sc(215), np.array([255, 242, 185], dtype=np.float32), sc(26), 0.22),
        (sc(760), sc(215), np.array([255, 242, 185], dtype=np.float32), sc(26), 0.56),
        (sc(222), sc(716), np.array([215, 245, 255], dtype=np.float32), sc(22), 0.45),
        (sc(792), sc(742), np.array([255, 205, 135], dtype=np.float32), sc(22), 0.80),
        (sc(512), sc(915), np.array([135, 255, 245], dtype=np.float32), sc(25), 0.50),
    ]

    def draw_star_glint(layer, cx, cy, col, radius, strength):
        if strength <= 0.02:
            return
        r_int = int(math.ceil(radius * 1.3))
        x0, x1 = max(0, int(cx) - r_int), min(W, int(cx) + r_int + 1)
        y0, y1 = max(0, int(cy) - r_int), min(H, int(cy) + r_int + 1)
        if x1 <= x0 or y1 <= y0:
            return
        dx = (xx[y0:y1, x0:x1] - cx) / max(radius, 1.0)
        dy = (yy[y0:y1, x0:x1] - cy) / max(radius, 1.0)
        d2 = dx * dx + dy * dy
        core = np.exp(-d2 * 18.0)
        h_ray = np.exp(-np.abs(dx) * 3.6) * np.exp(-np.abs(dy) * 23.0)
        v_ray = np.exp(-np.abs(dy) * 3.6) * np.exp(-np.abs(dx) * 23.0)
        halo = np.exp(-d2 * 4.2) * 0.38
        g = np.clip((core + (h_ray + v_ray) * 0.90 + halo) * strength, 0.0, 1.25)
        layer[y0:y1, x0:x1] += g[:, :, None] * col[None, None, :]

    N_FRAMES = 40
    frames_rgb = []
    active_mask_accum = np.zeros((H, W), dtype=np.float32)

    for fi in range(N_FRAMES):
        t = fi / float(N_FRAMES)
        ang = 2.0 * math.pi * t
        add_layer = np.zeros((H, W, 3), dtype=np.float32)

        # A. ลำแสงสปอตไลต์ 3 สีพริ้วไหว
        ray_L = 0.50 + 0.50 * np.sin(nx_L * 5.2 - ang + 0.4 * u_L) * np.cos(nx_L * 2.5 + ang)
        ray_C = 0.50 + 0.50 * np.sin(nx_C * 5.6 + ang - 0.5 * u_C) * np.cos(nx_C * 2.8 - ang)
        ray_R = 0.50 + 0.50 * np.sin(nx_R * 5.2 + ang + 0.4 * u_R) * np.cos(nx_R * 2.5 - ang)

        pulse_L = 0.16 + 0.16 * (0.5 + 0.5 * math.sin(ang + 2.1))
        pulse_C = 0.20 + 0.18 * (0.5 + 0.5 * math.sin(ang))
        pulse_R = 0.16 + 0.16 * (0.5 + 0.5 * math.sin(ang + 4.2))

        add_layer += (cone_L * ray_L * pulse_L)[:, :, None] * np.array([155, 220, 255], dtype=np.float32)
        add_layer += (cone_C * ray_C * pulse_C)[:, :, None] * np.array([255, 215, 105], dtype=np.float32)
        add_layer += (cone_R * ray_R * pulse_R)[:, :, None] * np.array([255, 150, 70], dtype=np.float32)

        # B. แสงเรืองบนขอบแท่นโพเดียม
        for px_c, py_c, rx, ry, col_p, ph_p in [
            (sc(222), sc(725), sc(92), sc(18), np.array([170, 230, 255], dtype=np.float32), 2.1),
            (sc(512), sc(676), sc(115), sc(20), np.array([255, 225, 115], dtype=np.float32), 0.0),
            (sc(792), sc(750), sc(92), sc(18), np.array([255, 165, 80], dtype=np.float32), 4.2),
        ]:
            p_ell = np.exp(-(((xx - px_c) / rx) ** 2 + ((yy - py_c) / ry) ** 2) * 1.8)
            p_str = 0.16 + 0.22 * (0.5 + 0.5 * math.sin(ang + ph_p))
            add_layer += (p_ell * p_str)[:, :, None] * col_p

        # C. แสงแวบโลหะพาดผ่าน HERO OF THE WEEK & โลโก้ Captain & มงกุฎ
        sweep_pos = sc(-120) + (t / 0.70) * sc(1300) if t < 0.70 else sc(-500)
        diag_coord = xx - (yy - sc(250)) * 0.55
        sweep_band = np.exp(-((diag_coord - sweep_pos) / sc(54.0)) ** 2)
        add_layer += (gold_title_mask * sweep_band * 0.75)[:, :, None] * np.array([255, 250, 225], dtype=np.float32)
        title_breath = 0.06 + 0.07 * (0.5 + 0.5 * math.sin(ang - 0.8))
        add_layer += (gold_title_mask * title_breath)[:, :, None] * np.array([255, 228, 135], dtype=np.float32)

        cap_t = (t + 0.35) % 1.0
        cap_sweep_pos = sc(320) + (cap_t / 0.45) * sc(420) if cap_t < 0.45 else sc(-500)
        cap_band = np.exp(-(((xx - (yy - sc(112)) * 0.5) - cap_sweep_pos) / sc(32.0)) ** 2)
        add_layer += (cap_gold_mask * cap_band * 0.60)[:, :, None] * np.array([255, 252, 225], dtype=np.float32)

        crown_pulse = 0.18 + 0.32 * (0.5 + 0.5 * math.sin(ang * 2.0))
        add_layer += (crown_mask * crown_pulse)[:, :, None] * np.array([255, 244, 180], dtype=np.float32)

        # D. ออร่าไฟฟ้านีออน EAST II (ฟ้า-เขียว)
        east_pulse = 0.26 + 0.40 * (0.5 + 0.5 * math.sin(ang))
        mix_ec = 0.5 + 0.5 * math.sin(ang + 1.2)
        east_col = (1.0 - mix_ec) * np.array([40, 238, 255], dtype=np.float32) + mix_ec * np.array([40, 255, 175], dtype=np.float32)
        add_layer += (east_glow_halo * east_pulse * 0.80)[:, :, None] * east_col
        e_wave_x = sc(325) + ((t + 0.15) % 1.0) * sc(385)
        e_wave = np.exp(-((xx - e_wave_x) / sc(46.0)) ** 2)
        add_layer += (east_core_mask * (0.16 + 0.55 * e_wave))[:, :, None] * np.array([165, 255, 248], dtype=np.float32)

        # E. ละอองประกายไฟลอย
        for p in particles:
            u_p = (p["phase"] + t * p["speed"]) % 1.0
            py = p["y_start"] + (p["y_end"] - p["y_start"]) * u_p
            px = p["x0"] + p["drift_amp"] * math.sin(ang * p["drift_freq"] + p["drift_phi"])
            env = math.sin(math.pi * u_p) ** 0.85
            tw = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(ang * p["twinkle_freq"] + p["twinkle_phi"]))
            val = p["intensity"] * env * tw
            if val < 0.04:
                continue
            r = p["size"]
            rad = int(math.ceil(r * 2.6))
            x0, x1 = max(0, int(px) - rad), min(W, int(px) + rad + 1)
            y0, y1 = max(0, int(py) - rad), min(H, int(py) + rad + 1)
            if x1 <= x0 or y1 <= y0:
                continue
            d2 = ((xx[y0:y1, x0:x1] - px) ** 2 + (yy[y0:y1, x0:x1] - py) ** 2) / max(r * r, 0.5)
            dot = np.exp(-d2 * 1.55) + 0.45 * np.exp(-d2 * 0.42)
            # ไม่ให้สปาร์กทับข้อความในแคปซูลหรือจอป้ายชื่อ
            mask_p = np.clip(1.0 - hard_mask[y0:y1, x0:x1] * 0.98, 0.0, 1.0)
            add_layer[y0:y1, x0:x1] += (dot * val * mask_p)[:, :, None] * p["color"]

        # F. ประกายดาว 4 แฉก
        for gx, gy, gcol, grad, gphase in glints:
            dt = abs(((t - gphase + 0.5) % 1.0) - 0.5)
            g_str = math.exp(-((dt / 0.11) ** 2)) * 1.0
            draw_star_glint(add_layer, gx, gy, gcol, grad, g_str)

        # ล็อกจอป้ายชื่อให้คมกริบ 100%
        add_layer *= np.clip(1.0 - hard_mask * 0.98, 0.02, 1.0)[:, :, None]

        mag = np.max(add_layer, axis=2)
        clean_gate = np.clip((mag - 1.8) / 4.0, 0.0, 1.0)
        add_layer *= clean_gate[:, :, None]
        active_mask_accum = np.maximum(active_mask_accum, clean_gate)

        add_clamped = np.clip(add_layer, 0.0, 255.0)
        out = 255.0 - ((255.0 - base) * (255.0 - add_clamped)) / 255.0
        frames_rgb.append(np.clip(out, 0.0, 255.0).astype(np.uint8))

    # ==========================================================
    # 2. ส่งออก MP4 (ยาว 10 วินาที = 5 ลูป, 20 FPS, สีเต็มคมกริบสำหรับ LINE)
    # ==========================================================
    os.makedirs(os.path.dirname(out_mp4), exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", "20",
        "-i", "-",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-profile:v", "baseline", "-level", "3.1",
        "-crf", "24", "-preset", "medium",
        "-movflags", "+faststart",
        out_mp4
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for _ in range(8):  # 8 ลูป x 2 วินาที = 16 วินาที
        for f_arr in frames_rgb:
            proc.stdin.write(f_arr.tobytes())
    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed with exit code {proc.returncode}")

    # ==========================================================
    # 3. ส่งออก GIF สำรอง (600x600, 32 เฟรม, ล็อกขอบนิ่งไม่กระพริบ)
    # ==========================================================
    gif_size = 600
    gif_idx = np.linspace(0, N_FRAMES - 1, 32, dtype=int)
    gif_rgb = [np.array(Image.fromarray(frames_rgb[i]).resize((gif_size, gif_size), Image.LANCZOS)) for i in gif_idx]
    static_small = np.array(Image.fromarray((active_mask_accum < 0.05).astype(np.uint8) * 255).resize((gif_size, gif_size), Image.NEAREST)) > 128

    sample_idx = np.linspace(0, len(gif_rgb) - 1, 8, dtype=int)
    mosaic = np.concatenate([gif_rgb[i] for i in sample_idx], axis=0)
    pal_img = Image.fromarray(mosaic, mode="RGB").quantize(colors=255, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)

    base_q_arr = np.array(Image.fromarray(gif_rgb[0], mode="RGB").quantize(palette=pal_img, dither=Image.Dither.FLOYDSTEINBERG))
    gif_frames = []
    for fi, f_arr in enumerate(gif_rgb):
        q_im = Image.fromarray(f_arr, mode="RGB").quantize(palette=pal_img, dither=Image.Dither.FLOYDSTEINBERG)
        if fi > 0:
            q_arr = np.array(q_im)
            q_arr[static_small] = base_q_arr[static_small]
            q_im = Image.fromarray(q_arr, mode="P")
            q_im.putpalette(pal_img.getpalette())
        gif_frames.append(q_im)

    gif_frames[0].save(
        out_gif,
        save_all=True,
        append_images=gif_frames[1:],
        duration=60,
        loop=0,
        optimize=True,
        disposal=1
    )
    print(f"Done! MP4={os.path.getsize(out_mp4)/1e6:.2f}MB, GIF={os.path.getsize(out_gif)/1e6:.2f}MB")

if __name__ == "__main__":
    png_url = os.environ["PNG_URL"]
    job_id = os.environ["JOB_ID"]
    out_dir = "output"
    os.makedirs(out_dir, exist_ok=True)
    raw_png = "input_poster.png"
    download_png(png_url, raw_png)
    render_animations(raw_png, f"{out_dir}/{job_id}.mp4", f"{out_dir}/{job_id}.gif")
