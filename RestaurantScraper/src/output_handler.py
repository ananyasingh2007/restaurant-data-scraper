"""
output_handler.py
-----------------
Writes output Excel files matching the reference template exactly.

Sheet 1 (Menu):           Shop Name | Shop Code | Name | Description | Price
Sheet 2 (External Links): Shop Name | Shop Code | Uber Eats Link | DoorDash Link
Missing Report: 3 sheets — Menu Not Found | Ordering Links Not Found | Processing Errors
"""
import os
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from src.logger_setup import setup_logger

logger = setup_logger(__name__)

MENU_COLS  = ["Shop Name", "Shop Code", "Name", "Description", "Price"]
LINKS_COLS = ["Shop Name", "Shop Code", "Uber Eats Link", "DoorDash Link"]
MISS_COLS  = ["Shop Name", "Shop Code", "Place ID", "Failure Reason"]


def _header(ws, cols):
    font = Font(bold=True, color="FFFFFF", size=11)
    fill = PatternFill(fill_type="solid", fgColor="1A3C5E")
    aln  = Alignment(horizontal="center", vertical="center", wrap_text=True)
    bdr  = Border(*[Side(style="thin", color="CCCCCC")]*4)
    for i, c in enumerate(cols, 1):
        cell = ws.cell(row=1, column=i, value=c)
        cell.font, cell.fill, cell.alignment, cell.border = font, fill, aln, bdr


def _row(ws, row_idx, cols, data: dict):
    bdr = Border(*[Side(style="thin", color="CCCCCC")]*4)
    fill = PatternFill(fill_type="solid", fgColor="F0F4F8") if row_idx % 2 == 0 else None
    for i, col in enumerate(cols, 1):
        val = data.get(col, "")
        cell = ws.cell(row=row_idx, column=i, value=val)
        cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=(col in ("Description",)))
        cell.border = bdr
        if fill:
            cell.fill = fill


def _widths(ws, cols):
    for i, col in enumerate(cols, 1):
        max_len = len(col)
        for row in ws.iter_rows(min_row=2, min_col=i, max_col=i):
            for cell in row:
                if cell.value:
                    max_len = max(max_len, min(len(str(cell.value)), 80))
        ws.column_dimensions[get_column_letter(i)].width = min(max_len + 4, 60)


def write_main_output(menu_items: list[dict], link_records: list[dict], output_path: str):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    wb = Workbook()

    # --- Menu sheet ---
    ws_menu = wb.active
    ws_menu.title = "Menu"
    ws_menu.freeze_panes = "A2"
    _header(ws_menu, MENU_COLS)
    for idx, item in enumerate(menu_items, 2):
        _row(ws_menu, idx, MENU_COLS, item)
    _widths(ws_menu, MENU_COLS)

    # --- External Shop Links sheet ---
    ws_links = wb.create_sheet("External Shop Links")
    ws_links.freeze_panes = "A2"
    _header(ws_links, LINKS_COLS)
    for idx, rec in enumerate(link_records, 2):
        _row(ws_links, idx, LINKS_COLS, rec)
    _widths(ws_links, LINKS_COLS)

    wb.save(output_path)
    logger.info(f"Main output saved: {output_path} | Menu: {len(menu_items)} | Links: {len(link_records)}")


def write_missing_report(errors: list[dict], output_path: str):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    wb = Workbook()

    def make_sheet(title, rows):
        ws = wb.create_sheet(title)
        _header(ws, MISS_COLS)
        for idx, row in enumerate(rows, 2):
            _row(ws, idx, MISS_COLS, row)
        _widths(ws, MISS_COLS)

    wb.remove(wb.active)

    make_sheet("Menu Not Found",
               [e for e in errors if "menu" in e.get("Failure Reason", "").lower()])
    make_sheet("Ordering Links Not Found",
               [e for e in errors if "link" in e.get("Failure Reason", "").lower()
                or "platform" in e.get("Failure Reason", "").lower()])
    make_sheet("Processing Errors",
               [e for e in errors if "error" in e.get("Failure Reason", "").lower()
                or "failed" in e.get("Failure Reason", "").lower()])

    wb.save(output_path)
    logger.info(f"Missing report saved: {output_path} | {len(errors)} entries")
