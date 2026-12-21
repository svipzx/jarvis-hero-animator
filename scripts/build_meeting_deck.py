import base64
import copy
import datetime
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

import openpyxl
from openpyxl.cell.cell import MergedCell
from openpyxl.styles import PatternFill
import requests


# สีมาตรฐานที่ใช้เฉพาะจุดที่ล็อกไว้ในสเปก 40C เท่านั้น
YELLOW_FILL = PatternFill(start_color="FFFF00", end_color="FFFF00", fill_type="solid")
CLEAR_FILL = PatternFill(fill_type=None)
RED_HEX = "FFFF0000"
DEFAULT_BLACK_HEX = "FF000000"

MONTH_ABBR_EN = [
    "", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]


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
            resp = session.get(
                "https://drive.usercontent.google.com/download",
                params=params,
                stream=True,
                timeout=90,
            )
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
    """คืนเซลล์มุมซ้ายบนกรณีเป็น MergedCell เพื่อไม่ให้เขียนทับ Merge พัง"""
    cell = ws.cell(r, c)
    if isinstance(cell, MergedCell):
        for rng in ws.merged_cells.ranges:
            if rng.min_row <= r <= rng.max_row and rng.min_col <= c <= rng.max_col:
                return ws.cell(rng.min_row, rng.min_col)
    return cell


def resolve_branch_row(ws_e2, default_row: int, code: str) -> int:
    """ยืนยันเลขแถวสาขาจากรหัสสาขาในคอลัมน์ B กันหลงบรรทัด"""
    target_code = str(code or "").strip().upper()
    b_val = str(ws_e2.cell(default_row, 2).value or "").strip().upper()
    if not target_code or b_val == target_code:
        return default_row
    for scan_r in range(58, min(ws_e2.max_row + 1, 105)):
        if str(ws_e2.cell(scan_r, 2).value or "").strip().upper() == target_code:
            return scan_r
    return default_row


def set_font_color_light_touch(cell, hex_color: str):
    """เปลี่ยนเฉพาะสีตัวอักษร โดยคงชื่อฟอนต์ ขนาด ตัวหนา และรูปแบบเดิม 100%"""
    base_font = copy.copy(cell.font)
    base_font.color = hex_color
    cell.font = base_font


def is_red_font(cell) -> bool:
    """เช็กว่าเซลล์เดิมใน Template ถูกย้อมสีแดงค้างมาจากรอบก่อนหรือไม่"""
    try:
        rgb = str(cell.font.color.rgb or "").upper() if (cell.font and cell.font.color) else ""
        return rgb.endswith("FF0000") or rgb.endswith("C00000")
    except Exception:
        return False


def set_month_year_header_light_touch(ws, r: int, c: int, year: int, month: int):
    """อัปเดตหัวคอลัมน์เดือน-ปี (P4, R4, T4) โดยคงชนิดข้อมูลเดิม (Date หรือ Text) และไม่แตะฟอนต์/สี"""
    cell = resolve_writable_cell(ws, r, c)
    if isinstance(cell.value, (datetime.datetime, datetime.date)):
        cell.value = datetime.date(int(year), int(month), 1)
    else:
        mon_txt = MONTH_ABBR_EN[int(month)] if 1 <= int(month) <= 12 else ""
        cell.value = f"{mon_txt}-{str(int(year))[-2:]}"


def update_east2_header_cells(ws_e2, period: dict):
    """
    อัปเดตหัวตารางแท็บ 'ยอดขาย East2' แบบมือเบา 100% (คง Merge / ฟอนต์ / สีเดิม)
    - B2: จำนวนวันเต็มของเดือนนั้น (31/30/28/29) เพื่อผูกสูตร B3 และ I3 = C4/B2
    - C4:D4: วันที่ของยอดขายที่ทำไฟล์ (กลางเดือน = วันที่ทำไฟล์ / ปลายเดือนสั่งต้นเดือนถัดไป = วันสิ้นเดือนก่อนหน้า)
    - P4, R4: เดือน-ปีของปีก่อน (เช่น Dec-25) | T4: เดือน-ปีของปีนี้ (เช่น Dec-26)
    - J4, Q4, U4: ขยับเลขปีอัตโนมัติเมื่อขึ้นปีใหม่ (เช่น Actual'26, MKS 2026 / 2027)
    """
    report_day = int(period["report_day"])
    days_in_month = int(period["days_in_month"])
    cur_year = int(period.get("year", period.get("report_year")))
    prev_year = int(period.get("prev_year", cur_year - 1))
    month_num = int(period.get("month", period.get("report_month")))

    # B2: จำนวนวันเต็มของเดือนนั้น
    resolve_writable_cell(ws_e2, 2, 2).value = days_in_month

    # C4:D4: วันที่ของยอดขายที่ทำไฟล์
    resolve_writable_cell(ws_e2, 4, 3).value = report_day

    # P4 (Col 16), R4 (Col 18) = เดือน-ปีของปีก่อน | T4 (Col 20) = เดือน-ปีของปีนี้
    set_month_year_header_light_touch(ws_e2, 4, 16, prev_year, month_num)
    set_month_year_header_light_touch(ws_e2, 4, 18, prev_year, month_num)
    set_month_year_header_light_touch(ws_e2, 4, 20, cur_year, month_num)

    # กันข้ามปี: อัปเดตเลขปีใน J4 (Actual'XX), Q4 (MKS 20XX), U4 (MKS 20XX) เฉพาะเมื่อตรงรูปแบบเดิม
    c_j4 = resolve_writable_cell(ws_e2, 4, 10)
    if isinstance(c_j4.value, str) and re.search(r"Actual'\d{2}", c_j4.value, re.IGNORECASE):
        c_j4.value = re.sub(r"(Actual')\d{2}", rf"\g<1>{str(prev_year)[-2:]}", c_j4.value, flags=re.IGNORECASE)

    c_q4 = resolve_writable_cell(ws_e2, 4, 17)
    if isinstance(c_q4.value, str) and re.search(r"MKS\s*20\d{2}", c_q4.value, re.IGNORECASE):
        c_q4.value = re.sub(r"(MKS\s*)20\d{2}", rf"\g<1>{prev_year}", c_q4.value, flags=re.IGNORECASE)

    c_u4 = resolve_writable_cell(ws_e2, 4, 21)
    if isinstance(c_u4.value, str) and re.search(r"MKS\s*20\d{2}", c_u4.value, re.IGNORECASE):
        c_u4.value = re.sub(r"(MKS\s*)20\d{2}", rf"\g<1>{cur_year}", c_u4.value, flags=re.IGNORECASE)


def update_east2_columns_e_to_u(ws_e2, branches: list, period_mode: str):
    """
    อัปเดตแท็บ 'ยอดขาย East2' ช่วงคอลัมน์ E - U เฉพาะ 28 แถวสาขาแบบมือเบา 100%
    - ไม่แตะคอลัมน์ C, D และไม่แตะแถวรวม 5 ห้าง (63, 67, 73, 83, 87) + รวมเขต (62)
    - ไม่เขียนทับสูตรเดิมในคอลัมน์สูตร (I, K, Q, U)
    - period_mode: "MID" (กลางเดือน เกณฑ์ < 40%) หรือ "END" (ปลายเดือน เกณฑ์ < 80%)
    """
    ach_red_threshold = 0.40 if str(period_mode).upper() == "MID" else 0.80

    for br in branches:
        r = resolve_branch_row(ws_e2, int(br["row"]), br["code"])

        # คอลัมน์ E (Col 5): Model PC
        model_pc = int(br["model_pc"])
        ws_e2.cell(r, 5).value = model_pc

        # คอลัมน์ F (Col 6): Action PC (PC ประจำ + PX ช่วยยืน)
        cell_f = ws_e2.cell(r, 6)
        action_pc = int(br["action_pc"])
        has_px = bool(int(br.get("px_count", 0)) > 0 or br.get("has_px"))

        cell_f.value = action_pc
        cell_f.number_format = '0"(PX)"' if has_px else '0'
        cell_f.fill = copy.copy(YELLOW_FILL) if (action_pc < model_pc or has_px) else copy.copy(CLEAR_FILL)

        # คอลัมน์ G (Col 7): เป้า Target จริงบริษัท
        target_val = float(br.get("target") or 0)
        ws_e2.cell(r, 7).value = target_val

        # คอลัมน์ H (Col 8): ยอดขายจริง (Actual)
        actual_val = float(br.get("actual") or 0)
        ws_e2.cell(r, 8).value = actual_val

        # คอลัมน์ I (Col 9): %Ach (ห้ามทับสูตร! เปลี่ยนเฉพาะสีแดงเมื่อต่ำกว่าเกณฑ์)
        cell_i = ws_e2.cell(r, 9)
        ach_ratio = (actual_val / target_val) if target_val > 0 else 0.0
        if target_val > 0 and ach_ratio < ach_red_threshold:
            set_font_color_light_touch(cell_i, RED_HEX)
        elif is_red_font(cell_i):
            set_font_color_light_touch(cell_i, DEFAULT_BLACK_HEX)

        # คอลัมน์ J (Col 10): ยอดขายปีที่แล้ว (ยอดเต็มเดือน ห้ามหาร)
        last_year_val = float(br.get("last_year_sales", br.get("actual_25", 0)) or 0)
        ws_e2.cell(r, 10).value = last_year_val

        # คอลัมน์ K (Col 11): %Growth (ห้ามทับสูตร! ติดลบ -> สีแดง, ไม่ติดลบ -> คงสีปกติ)
        cell_k = ws_e2.cell(r, 11)
        is_neg_growth = (last_year_val > 0 and actual_val < last_year_val)
        if is_neg_growth:
            set_font_color_light_touch(cell_k, RED_HEX)
        elif is_red_font(cell_k):
            set_font_color_light_touch(cell_k, DEFAULT_BLACK_HEX)

        # (คอลัมน์ L - O: ข้าม ไม่แตะ 100%)

        # คอลัมน์ P (Col 16): ยอดขายแผนกปีที่แล้ว (DH ใส่เฉพาะ Cap เว้น Pam, ไม่เปลี่ยนสี)
        is_dh_pam = bool(br.get("is_dh_pam")) or str(br.get("code", "")).upper().startswith("P")
        if not is_dh_pam:
            last_year_mks = float(br.get("last_year_mks", br.get("mks_25", 0)) or 0)
            ws_e2.cell(r, 16).value = last_year_mks

        # คอลัมน์ Q (Col 17): แชร์ปีที่แล้ว (ห้ามทับสูตร และห้ามเปลี่ยนสี 100%)

        # (คอลัมน์ R - S: ข้าม ไม่แตะ 100%)

        # คอลัมน์ T (Col 20): ยอดขายแผนกปีนี้ (จาก รวม MKS Col L, DH ใส่เฉพาะ Cap เว้น Pam, ไม่เปลี่ยนสี)
        this_year_mks_val = float(br.get("this_year_mks", br.get("mks_26", 0)) or 0)
        if not is_dh_pam:
            ws_e2.cell(r, 20).value = this_year_mks_val

        # คอลัมน์ U (Col 21): แชร์ปีนี้ (ห้ามทับสูตร! ต่ำกว่า 5.00% -> สีแดง, นอกนั้นคงสีปกติ)
        cell_u = ws_e2.cell(r, 21)
        if cell_u.value is not None and str(cell_u.value).strip() != "":
            if this_year_mks_val > 0:
                share_ratio = actual_val / this_year_mks_val
                if share_ratio < 0.05:
                    set_font_color_light_touch(cell_u, RED_HEX)
                elif is_red_font(cell_u):
                    set_font_color_light_touch(cell_u, DEFAULT_BLACK_HEX)


def update_excel_native_east2_only(xlsx_in: Path, xlsx_out: Path, payload: dict) -> list:
    """โหมดทดสอบมือเบา V2.0: อัปเดตเฉพาะแท็บ 'ยอดขาย East2' เท่านั้น (ไม่แตะแท็บอื่น 100%)"""
    warnings = []
    wb = openpyxl.load_workbook(xlsx_in)
    period = payload["period"]
    branches = payload.get("branches", [])

    ws_e2 = find_sheet(wb, "ยอดขาย East2")
    if ws_e2 is None:
        raise RuntimeError("ไม่พบแท็บ 'ยอดขาย East2' ในไฟล์ Template Excel")

    period_mode = period.get("period_mode") or ("MID" if period.get("is_mid_month", True) else "END")
    update_east2_header_cells(ws_e2, period)
    update_east2_columns_e_to_u(ws_e2, branches, period_mode)

    wb.save(xlsx_out)
    return warnings


def post_callback(url: str, body: dict):
    resp = requests.post(url, json=body, timeout=120)
    print(f"📡 Callback [{body.get('type')}] HTTP {resp.status_code}: {resp.text[:120]}")
    resp.raise_for_status()
    return resp


def main():
    job_id = os.environ["JOB_ID"]
    payload_url = os.environ["PAYLOAD_URL"]
    xlsx_url = os.environ["XLSX_URL"]
    callback_url = os.environ["CALLBACK_URL"]
    secret = os.environ.get("CALLBACK_SECRET") or "EAST2_HERO_2026_OK"

    work_dir = Path(tempfile.mkdtemp(prefix="mtg_east2_"))
    try:
        print(f"🚀 Starting Job {job_id} (Excel-Only Light-Touch V2.0 — Tab ยอดขาย East2)")
        payload_path = download_gdrive(payload_url, work_dir / "payload.json")
        payload = json.loads(payload_path.read_text(encoding="utf-8"))
        xlsx_in = download_gdrive(xlsx_url, work_dir / "template.xlsx")
        print(f"📥 Downloaded template: xlsx={xlsx_in.stat().st_size // 1024}KB")

        period = payload["period"]
        safe_date = re.sub(r"[^0-9A-Za-z\- ]+", "", period["slide_date_short"]).strip()
        out_xlsx_name = f"ไฟล์ประชุม {safe_date} MDT1 East2.xlsx"
        out_xlsx = work_dir / out_xlsx_name

        # อัปเดต Native Excel (.xlsx) แบบมือเบาเฉพาะแท็บ ยอดขาย East2
        warnings = update_excel_native_east2_only(xlsx_in, out_xlsx, payload)
        print(f"📊 Built Excel (East2 Light-Touch): {out_xlsx.stat().st_size // 1024}KB | warnings={warnings}")

        # ส่งเฉพาะไฟล์ .xlsx กลับเข้า Google Drive แบบส่วนตัว 100%
        b64_data = base64.b64encode(out_xlsx.read_bytes()).decode("ascii")
        print(f"📤 Uploading xlsx ({len(b64_data) // 1024} KB base64)...")
        post_callback(callback_url, {
            "type": "JARVIS_MEETING_DECK_UPLOAD_FILE",
            "secret": secret,
            "job_id": job_id,
            "file_kind": "xlsx",
            "filename": out_xlsx_name,
            "b64_data": b64_data,
        })

        post_callback(callback_url, {
            "type": "JARVIS_MEETING_DECK_COMPLETE",
            "secret": secret,
            "job_id": job_id,
            "excel_only": True,
            "warnings": warnings,
        })
        print("✅ Excel-Only (Tab ยอดขาย East2) built and delivered privately to Google Drive.")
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
