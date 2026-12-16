import base64
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import openpyxl
from openpyxl.cell.cell import MergedCell
from openpyxl.styles import Font, PatternFill
from PIL import Image, ImageChops
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.util import Inches
import requests


YELLOW_FILL = PatternFill(start_color="FFFF00", end_color="FFFF00", fill_type="solid")
CLEAR_FILL = PatternFill(fill_type=None)
RED_RGB = "FF0000"
BLUE_RGB = "0000FF"


def download_gdrive(url: str, dest: Path) -> Path:
    session = requests.Session()
    resp = session.get(url, stream=True, timeout=60)
    resp.raise_for_status()
    ctype = resp.headers.get("Content-Type", "")
    if "text/html" in ctype and "drive.google.com" in url:
        text = resp.text
        m = re.search(r'confirm=([0-9A-Za-z_\-]+)', text)
        m_id = re.search(r'id=([0-9A-Za-z_\-]+)', url)
        if m_id:
            params = {"id": m_id.group(1), "export": "download"}
            params["confirm"] = m.group(1) if m else "t"
            resp = session.get("https://drive.usercontent.google.com/download", params=params, stream=True, timeout=90)
            resp.raise_for_status()
    with open(dest, "wb") as f:
        for chunk in resp.iter_content(chunk_size=32768):
            if chunk:
                f.write(chunk)
    return dest


def find_sheet(wb, target_name: str):
    t = target_name.strip().lower()
    for name in wb.sheetnames:
        if name.strip().lower() == t:
            return wb[name]
    for name in wb.sheetnames:
        if t in name.strip().lower():
            return wb[name]
    return None


def resolve_writable_cell(ws, r: int, c: int):
    cell = ws.cell(r, c)
    if isinstance(cell, MergedCell):
        for rng in ws.merged_cells.ranges:
            if rng.min_row <= r <= rng.max_row and rng.min_col <= c <= rng.max_col:
                return ws.cell(rng.min_row, rng.min_col)
    return cell


def safe_set_value(ws, r: int, c: int, val):
    cell = resolve_writable_cell(ws, r, c)
    if not isinstance(cell, MergedCell):
        cell.value = val
    return cell


def clone_font_with_color(orig_font, rgb_hex: str) -> Font:
    if orig_font is None:
        return Font(color=rgb_hex, bold=True)
    return Font(
        name=orig_font.name,
        size=orig_font.size,
        bold=orig_font.bold,
        italic=orig_font.italic,
        vertAlign=orig_font.vertAlign,
        underline=orig_font.underline,
        strike=orig_font.strike,
        color=rgb_hex,
    )


def apply_ach_color(cell, ach_ratio: float, threshold: float):
    rgb = RED_RGB if ach_ratio < threshold else BLUE_RGB
    cell.font = clone_font_with_color(cell.font, rgb)


def update_excel_native(xlsx_in: Path, xlsx_out: Path, payload: dict) -> list:
    warnings = []
    wb = openpyxl.load_workbook(xlsx_in)
    period = payload["period"]
    threshold = float(period.get("ach_red_threshold", 0.40))
    branches = payload.get("branches", [])

    # 1. Sheet: ยอดขาย East2
    ws_e2 = find_sheet(wb, "ยอดขาย East2")
    if ws_e2 is None:
        raise RuntimeError("ไม่พบแท็บ 'ยอดขาย East2' ในไฟล์ Template Excel")

    for br in branches:
        r = int(br["row"])
        b_cell_val = str(ws_e2.cell(r, 2).value or "").strip()
        if b_cell_val and b_cell_val.upper() != str(br["code"]).upper():
            for scan_r in range(60, 100):
                if str(ws_e2.cell(scan_r, 2).value or "").strip().upper() == str(br["code"]).upper():
                    r = scan_r
                    break

        safe_set_value(ws_e2, r, 5, int(br["model_pc"]))
        f_cell = safe_set_value(ws_e2, r, 6, int(br["action_pc"]))
        if br.get("has_px"):
            f_cell.number_format = '0"(PX)"'
            f_cell.fill = copy.copy(YELLOW_FILL)
        elif br.get("highlight_yellow") or int(br["action_pc"]) < int(br["model_pc"]):
            f_cell.number_format = "0"
            f_cell.fill = copy.copy(YELLOW_FILL)
        else:
            f_cell.number_format = "0"
            f_cell.fill = copy.copy(CLEAR_FILL)

        tgt = float(br["target"] or 0)
        act = float(br["actual"] or 0)
        act25 = float(br["actual_25"] or 0)

        safe_set_value(ws_e2, r, 7, tgt)
        safe_set_value(ws_e2, r, 8, act)
        i_cell = safe_set_value(ws_e2, r, 9, f"=IFERROR(H{r}/G{r},0)")
        apply_ach_color(i_cell, (act / tgt) if tgt > 0 else 0.0, threshold)

        safe_set_value(ws_e2, r, 10, act25)
        safe_set_value(ws_e2, r, 11, f"=IFERROR(H{r}/J{r}-1,0)")

        if br.get("is_dh_pam"):
            safe_set_value(ws_e2, r, 16, None)
            safe_set_value(ws_e2, r, 17, None)
            safe_set_value(ws_e2, r, 20, None)
            safe_set_value(ws_e2, r, 21, None)
        else:
            safe_set_value(ws_e2, r, 16, float(br["mks_25"] or 0))
            safe_set_value(ws_e2, r, 17, f"=IFERROR(J{r}/P{r},0)")
            safe_set_value(ws_e2, r, 20, float(br["mks_26"] or 0))
            safe_set_value(ws_e2, r, 21, f"=IFERROR(H{r}/T{r},0)")

    # ซ่อม/ล็อกสูตรแถวรวมราย 5 ห้าง & แถวรวม East2
    chain_blocks = [
        ("HP",  63, 64, 66),
        ("MGH", 67, 68, 72),
        ("TWD", 73, 74, 82),
        ("GBH", 83, 84, 86),
        ("DH",  87, 88, 95),
    ]
    chain_stats = payload.get("executive_snapshot", {}).get("chain_stats", {})
    for ch_key, tot_r, r1, r2 in chain_blocks:
        for col_let in ["E", "F", "G", "H", "J", "P", "T"]:
            ws_e2[f"{col_let}{tot_r}"].value = f"=SUM({col_let}{r1}:{col_let}{r2})"
        ws_e2[f"I{tot_r}"].value = f"=IFERROR(H{tot_r}/G{tot_r},0)"
        ws_e2[f"K{tot_r}"].value = f"=IFERROR(H{tot_r}/J{tot_r}-1,0)"
        ws_e2[f"Q{tot_r}"].value = f"=IFERROR(J{tot_r}/P{tot_r},0)"
        ws_e2[f"U{tot_r}"].value = f"=IFERROR(H{tot_r}/T{tot_r},0)"
        cs = chain_stats.get(ch_key, {})
        c_ach = (cs.get("actual", 0) / cs.get("target", 1)) if cs.get("target", 0) > 0 else 0.0
        apply_ach_color(ws_e2[f"I{tot_r}"], c_ach, threshold)

    for col_let in ["E", "F", "G", "H", "J", "P", "T"]:
        ws_e2[f"{col_let}62"].value = f"=SUM({col_let}63,{col_let}67,{col_let}73,{col_let}83,{col_let}87)"
    ws_e2["I62"].value = "=IFERROR(H62/G62,0)"
    ws_e2["K62"].value = "=IFERROR(H62/J62-1,0)"
    ws_e2["Q62"].value = "=IFERROR(J62/P62,0)"
    ws_e2["U62"].value = "=IFERROR(H62/T62,0)"
    tot_ach = float(payload.get("executive_snapshot", {}).get("total_ach_pct", 0)) / 100.0
    apply_ach_color(ws_e2["I62"], tot_ach, threshold)

    # 2. Sheet: MDT1 หน้า1 (สไลด์หน้า 3)
    ws_m1 = find_sheet(wb, "MDT1 หน้า1")
    if ws_m1 is not None:
        safe_set_value(ws_m1, 54, 3, f"ยอดขายรายเดือน {period['report_month_full']} {period['report_year']}")
        apply_ach_color(resolve_writable_cell(ws_m1, 57, 8), tot_ach, threshold)
        m1_chain_rows = [("HP", 58), ("MGH", 61), ("TWD", 64), ("GBH", 67), ("DH", 70)]
        for ch_key, m_r in m1_chain_rows:
            cs = chain_stats.get(ch_key, {})
            c_ach = (cs.get("actual", 0) / cs.get("target", 1)) if cs.get("target", 0) > 0 else 0.0
            apply_ach_color(resolve_writable_cell(ws_m1, m_r, 8), c_ach, threshold)

    # 3. Sheet: กำลังพล East2 (สไลด์หน้า 8)
    ws_mp = find_sheet(wb, "กำลังพล East2")
    if ws_mp is not None:
        mp_list = payload.get("manpower_summary", [])
        mp_by_key = {item["chain"].upper(): item for item in mp_list}
        label_aliases = {
            "HP": ["HP", "HOMEPRO", "HOME PRO", "โฮมโปร"],
            "MGH": ["MGH", "MEGAHOME", "MEGA HOME", "เมกาโฮม"],
            "TWD": ["TWD", "CRC", "THAIWATSADU", "ไทวัสดุ"],
            "GBH": ["GBH", "GLOBAL", "โกลบอล"],
            "DH": ["DH", "DOHOME", "DO HOME", "ดูโฮม"],
            "HWH": ["HWH", "HARDWARE", "ฮาร์ดแวร์"],
        }
        col_shop = col_model = col_act = col_diff = col_note = None
        for hdr_r in range(1, 10):
            for c in range(1, 15):
                txt = str(ws_mp.cell(hdr_r, c).value or "").strip()
                if "สาขา" in txt:
                    col_shop = c
                elif ("จำนวน" in txt and "PC" in txt.upper()) or "MODEL" in txt.upper():
                    col_model = c
                elif "ปัจจุบัน" in txt or "ACTION" in txt.upper():
                    col_act = c
                elif "ขาด" in txt:
                    col_diff = c
                elif "หมายเหตุ" in txt:
                    col_note = c

        if col_model and col_act and col_note:
            matched_mp = 0
            for r in range(1, min(ws_mp.max_row + 1, 30)):
                row_label = " ".join(str(ws_mp.cell(r, c).value or "") for c in range(1, col_model)).upper()
                if not row_label.strip():
                    continue
                for key, aliases in label_aliases.items():
                    if any(al in row_label for al in aliases) and key in mp_by_key:
                        item = mp_by_key[key]
                        if col_shop:
                            safe_set_value(ws_mp, r, col_shop, int(item["shops"]))
                        safe_set_value(ws_mp, r, col_model, int(item["model"]))
                        safe_set_value(ws_mp, r, col_act, int(item["action"]))
                        if col_diff:
                            cur_diff_val = resolve_writable_cell(ws_mp, r, col_diff).value
                            if not (isinstance(cur_diff_val, str) and cur_diff_val.startswith("=")):
                                safe_set_value(ws_mp, r, col_diff, int(item["diff"]))
                        safe_set_value(ws_mp, r, col_note, item["note"])
                        matched_mp += 1
                        break
            if matched_mp == 0:
                warnings.append("ไม่พบแถวชื่อห้างในชีต 'กำลังพล East2' (คงข้อมูลเดิมไว้)")
    else:
        warnings.append("ไม่พบแท็บ 'กำลังพล East2' ในไฟล์ Template Excel")

    # 4. Sheet: FC ยอดขาย (สไลด์หน้า 9)
    ws_fc = find_sheet(wb, "FC ยอดขาย")
    if ws_fc is not None:
        safe_set_value(ws_fc, 36, 3, period["fc_title"])
        fc_chains = payload.get("forecast_chains", [])
        sum_fc = sum(float(x["forecast"]) for x in fc_chains)
        sum_a25 = sum(float(x["actual_25"]) for x in fc_chains)
        for item in fc_chains:
            r = int(item["excel_row"])
            safe_set_value(ws_fc, r, 3, float(item["target"]))
            safe_set_value(ws_fc, r, 4, float(item["forecast"]))
            safe_set_value(ws_fc, r, 5, f"=IFERROR(D{r}/C{r},0)")
            safe_set_value(ws_fc, r, 6, float(item["actual_25"]))
            g_cell = safe_set_value(ws_fc, r, 7, f"=IFERROR(D{r}/F{r}-1,0)")
            grw = (float(item["forecast"]) / float(item["actual_25"]) - 1.0) if float(item["actual_25"]) > 0 else 0.0
            g_cell.font = clone_font_with_color(g_cell.font, RED_RGB if grw < 0 else "000000")
        tot_grw = (sum_fc / sum_a25 - 1.0) if sum_a25 > 0 else 0.0
        tot_g_cell = resolve_writable_cell(ws_fc, 39, 7)
        tot_g_cell.font = clone_font_with_color(tot_g_cell.font, RED_RGB if tot_grw < 0 else "000000")

    wb.save(xlsx_out)
    return warnings


def crop_whitespace(img_path: Path, pad: int = 16):
    im = Image.open(img_path).convert("RGB")
    bg = Image.new("RGB", im.size, (255, 255, 255))
    diff = ImageChops.difference(im, bg)
    bbox = diff.getbbox()
    if bbox:
        x0 = max(0, bbox[0] - pad)
        y0 = max(0, bbox[1] - pad)
        x1 = min(im.width, bbox[2] + pad)
        y1 = min(im.height, bbox[3] + pad)
        im = im.crop((x0, y0, x1, y1))
    im.save(img_path, optimize=True)


def render_sheet_block_to_png(
    src_xlsx: Path,
    work_dir: Path,
    tag: str,
    sheet_name: str,
    print_area: str,
    hide_row_ranges: list = None,
) -> Path:
    tmp_xlsx = work_dir / f"render_{tag}.xlsx"
    shutil.copy2(src_xlsx, tmp_xlsx)
    wb = openpyxl.load_workbook(tmp_xlsx)
    target_ws = find_sheet(wb, sheet_name)
    if target_ws is None:
        print(f"⚠️ Sheet '{sheet_name}' not found for {tag}")
        return None

    for ws in wb.worksheets:
        if ws.title != target_ws.title:
            ws.sheet_state = "hidden"

    if hide_row_ranges:
        for r_start, r_end in hide_row_ranges:
            for r in range(r_start, r_end + 1):
                target_ws.row_dimensions[r].hidden = True

    target_ws.print_area = print_area
    target_ws.sheet_properties.pageSetUpPr.fitToPage = True
    target_ws.page_setup.orientation = target_ws.ORIENTATION_LANDSCAPE
    target_ws.page_setup.fitToWidth = 1
    target_ws.page_setup.fitToHeight = 1
    target_ws.page_margins.left = 0.1
    target_ws.page_margins.right = 0.1
    target_ws.page_margins.top = 0.1
    target_ws.page_margins.bottom = 0.1
    target_ws.page_margins.header = 0.0
    target_ws.page_margins.footer = 0.0
    target_ws.views.sheetView[0].showGridLines = False
    wb.save(tmp_xlsx)

    lo_profile = work_dir / f"lo_prof_{tag}"
    subprocess.run(
        [
            "soffice",
            f"-env:UserInstallation=file://{lo_profile}",
            "--headless",
            "--norestore",
            "--convert-to",
            "pdf",
            "--outdir",
            str(work_dir),
            str(tmp_xlsx),
        ],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    pdf_path = work_dir / f"render_{tag}.pdf"
    png_prefix = work_dir / f"img_{tag}"
    subprocess.run(
        ["pdftoppm", "-png", "-r", "220", "-f", "1", "-l", "1", "-singlefile", str(pdf_path), str(png_prefix)],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    png_path = work_dir / f"img_{tag}.png"
    if png_path.exists():
        crop_whitespace(png_path)
        print(f"✅ Rendered {tag} ({png_path.stat().st_size // 1024} KB)")
        return png_path
    return None


def replace_date_in_text(text: str, period: dict, slide_idx: int) -> str:
    if not text:
        return text
    date_full_rx = re.compile(r"\b\d{1,2}\s*-\s*\d{1,2}\s+[A-Za-z]{3,9}\s+20\d{2}\b")
    if slide_idx in (1, 2):
        text = date_full_rx.sub(period["slide_date_full"], text)
    elif slide_idx in (3, 4, 5, 6):
        text = date_full_rx.sub(period["slide_date_short"], text)

    if "กำลังพล" in text:
        text = re.sub(
            r"(เดือน\s+)[A-Za-z]{3,9}\s+20\d{2}",
            rf"\g<1>{period['report_month_full']} {period['report_year']}",
            text,
        )
    if "Forecast" in text or "Est." in text:
        text = re.sub(
            r"(Forecast(?:\s+เดือน)?\s+)[A-Za-z]{3,9}\s+20\d{2}",
            rf"\g<1>{period['fc_month_full']} {period['fc_year']}",
            text,
        )
    return text


def replace_slide_table_picture(slide, png_path: Path):
    if not png_path or not png_path.exists():
        return
    pics = []
    for sh in slide.shapes:
        if sh.shape_type == MSO_SHAPE_TYPE.PICTURE:
            area = int(sh.width) * int(sh.height)
            pics.append((area, sh))
    pics.sort(key=lambda x: x[0], reverse=True)

    box_l, box_t, box_w, box_h = Inches(0.35), Inches(1.15), Inches(12.63), Inches(5.85)
    if pics:
        target_pic = pics[0][1]
        if not (target_pic.width > Inches(13.1) and target_pic.height > Inches(7.2)):
            box_l, box_t, box_w, box_h = target_pic.left, target_pic.top, target_pic.width, target_pic.height
            sp = target_pic._element
            sp.getparent().remove(sp)

    with Image.open(png_path) as im:
        img_w, img_h = im.size
    ratio = img_w / float(img_h)
    box_ratio = float(box_w) / float(box_h)
    if ratio > box_ratio:
        final_w = int(box_w)
        final_h = int(box_w / ratio)
    else:
        final_h = int(box_h)
        final_w = int(box_h * ratio)
    final_l = int(box_l + (box_w - final_w) / 2)
    final_t = int(box_t + (box_h - final_h) / 2)
    slide.shapes.add_picture(str(png_path), final_l, final_t, width=final_w, height=final_h)


def update_pptx_deck(pptx_in: Path, pptx_out: Path, slide_images: dict, period: dict):
    prs = Presentation(str(pptx_in))
    for idx, slide in enumerate(prs.slides, 1):
        if idx == 7 and period.get("skip_slide_7_hwh", True):
            continue

        for sh in slide.shapes:
            if not sh.has_text_frame:
                continue
            for para in sh.text_frame.paragraphs:
                full_p = para.text
                new_p = replace_date_in_text(full_p, period, idx)
                if new_p != full_p and para.runs:
                    para.runs[0].text = new_p
                    for extra_run in para.runs[1:]:
                        extra_run.text = ""

        if idx in slide_images and slide_images[idx]:
            replace_slide_table_picture(slide, slide_images[idx])

    prs.save(str(pptx_out))


def post_callback(url: str, body: dict):
    resp = requests.post(url, json=body, timeout=120)
    print(f"📡 Callback [{body.get('type')}] HTTP {resp.status_code}: {resp.text[:120]}")
    resp.raise_for_status()
    return resp


def main():
    job_id = os.environ["JOB_ID"]
    payload_url = os.environ["PAYLOAD_URL"]
    xlsx_url = os.environ["XLSX_URL"]
    pptx_url = os.environ["PPTX_URL"]
    callback_url = os.environ["CALLBACK_URL"]
    secret = os.environ.get("CALLBACK_SECRET") or "EAST2_HERO_2026_OK"

    work_dir = Path(tempfile.mkdtemp(prefix="mtg_east2_"))
    try:
        print(f"🚀 Starting Job {job_id}")
        payload_path = download_gdrive(payload_url, work_dir / "payload.json")
        payload = json.loads(payload_path.read_text(encoding="utf-8"))
        xlsx_in = download_gdrive(xlsx_url, work_dir / "template.xlsx")
        pptx_in = download_gdrive(pptx_url, work_dir / "template.pptx")
        print(f"📥 Downloaded templates: xlsx={xlsx_in.stat().st_size // 1024}KB, pptx={pptx_in.stat().st_size // 1024}KB")

        period = payload["period"]
        safe_date = re.sub(r"[^0-9A-Za-z\- ]+", "", period["slide_date_short"]).strip()
        out_xlsx_name = f"ไฟล์ประชุม {safe_date} MDT1 East2.xlsx"
        out_pptx_name = f"PA Performance Sale Out {safe_date} East2.pptx"
        out_xlsx = work_dir / out_xlsx_name
        out_pptx = work_dir / out_pptx_name

        # 1. อัปเดต Native Excel (.xlsx) คงสูตรเดิม + ลงสีครบ
        warnings = update_excel_native(xlsx_in, out_xlsx, payload)
        print(f"📊 Built Excel: {out_xlsx.stat().st_size // 1024}KB | warnings={warnings}")

        # 2. เรนเดอร์ 6 ตารางคมชัด 220 DPI (ข้ามหน้า 7 HwH)
        slide_images = {
            3: render_sheet_block_to_png(out_xlsx, work_dir, "s3", "MDT1 หน้า1", "B54:Y71"),
            4: render_sheet_block_to_png(out_xlsx, work_dir, "s4", "ยอดขาย East2", "B3:U72", hide_row_ranges=[(6, 61)]),
            5: render_sheet_block_to_png(out_xlsx, work_dir, "s5", "ยอดขาย East2", "B3:U82", hide_row_ranges=[(6, 72)]),
            6: render_sheet_block_to_png(out_xlsx, work_dir, "s6", "ยอดขาย East2", "B3:U95", hide_row_ranges=[(6, 82)]),
            8: render_sheet_block_to_png(out_xlsx, work_dir, "s8", "กำลังพล East2", "A1:I15"),
            9: render_sheet_block_to_png(out_xlsx, work_dir, "s9", "FC ยอดขาย", "B36:G44"),
        }

        # 3. อัปเดต Native PowerPoint (.pptx)
        update_pptx_deck(pptx_in, out_pptx, slide_images, period)
        print(f"📽️ Built PPTX: {out_pptx.stat().st_size // 1024}KB")

        # 4. ส่งไฟล์ .xlsx และ .pptx กลับเข้า Google Drive ผ่าน Apps Script Callback แบบส่วนตัว 100%
        for kind, fpath, fname in [("xlsx", out_xlsx, out_xlsx_name), ("pptx", out_pptx, out_pptx_name)]:
            b64_data = base64.b64encode(fpath.read_bytes()).decode("ascii")
            print(f"📤 Uploading {kind} ({len(b64_data) // 1024} KB base64)...")
            post_callback(callback_url, {
                "type": "JARVIS_MEETING_DECK_UPLOAD_FILE",
                "secret": secret,
                "job_id": job_id,
                "file_kind": kind,
                "filename": fname,
                "b64_data": b64_data,
            })

        post_callback(callback_url, {
            "type": "JARVIS_MEETING_DECK_COMPLETE",
            "secret": secret,
            "job_id": job_id,
            "warnings": warnings,
        })
        print("✅ Auto Meeting Deck built and delivered privately to Google Drive.")
    except Exception as exc:
        print(f"❌ Error: {exc}", file=sys.stderr)
        try:
            post_callback(callback_url, {
                "type": "JARVIS_MEETING_DECK_ERROR",
                "secret": secret,
                "job_id": job_id,
                "error": str(exc),
            })
        except Exception:
            pass
        raise
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
