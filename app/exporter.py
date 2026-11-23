import io
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .db import Day, Entry
from .services import day_dict, entries_of_day, to_local, totals, user_names


def _style_header(ws, widths):
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="E4E9E5")
        cell.alignment = Alignment(vertical="center")
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[chr(64 + i)].width = w
    ws.freeze_panes = "A2"


async def build_xlsx(s: AsyncSession, branch_id: int, start: date, end: date) -> bytes:
    days = list(
        (
            await s.execute(
                select(Day)
                .where(Day.branch_id == branch_id, Day.date >= start, Day.date <= end)
                .order_by(Day.date)
            )
        ).scalars()
    )
    wb = Workbook()
    ws_days = wb.active
    ws_days.title = "Kunlar"
    ws_days.append(
        ["Sana", "Holat", "Kirim", "Chiqim", "Sof natija", "Kutilgan naqd", "Haqiqiy naqd", "Farq", "Farq sababi"]
    )
    ws_e = wb.create_sheet("Yozuvlar")
    ws_e.append(["Sana", "Vaqt", "Turi", "To'lov usuli", "Summa", "Izoh", "Kim yozdi", "Bekor qilingan"])
    for d in days:
        entries = list(reversed(await entries_of_day(s, d.id)))
        t = totals(entries)
        dd = day_dict(d)
        ws_days.append(
            [
                d.date,
                "Yopilgan" if d.status == "closed" else "Ochiq",
                t["kirim"],
                t["chiqim"],
                t["net"],
                dd["expected_cash"],
                dd["actual_cash"],
                dd["diff"],
                dd["diff_note"] or "",
            ]
        )
        names = await user_names(s, {e.created_by for e in entries})
        for e in entries:
            ws_e.append(
                [
                    d.date,
                    to_local(e.created_at).strftime("%H:%M"),
                    "Kirim" if e.kind == "kirim" else "Chiqim",
                    e.method,
                    e.amount,
                    e.note,
                    names.get(e.created_by, ""),
                    ("Ha: " + (e.void_reason or "")) if e.voided else "",
                ]
            )
    for row in ws_days.iter_rows(min_row=2):
        row[0].number_format = "DD.MM.YYYY"
        for c in row[2:8]:
            c.number_format = "#,##0"
    for row in ws_e.iter_rows(min_row=2):
        row[0].number_format = "DD.MM.YYYY"
        row[4].number_format = "#,##0"
    _style_header(ws_days, [13, 11, 14, 14, 14, 16, 16, 12, 34])
    _style_header(ws_e, [13, 9, 10, 14, 14, 34, 16, 24])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
