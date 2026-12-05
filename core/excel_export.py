# core/excel_export.py
"""تصدير نتيجة المطابقة إلى ملف Excel منسّق متعدد الأوراق."""

from __future__ import annotations

import io

import pandas as pd

from core.reporter import build_summary

DATE_FORMAT = "yyyy-mm-dd"
MONEY_FORMAT = "#,##0.00;-#,##0.00"


def export_to_excel(result: dict, report: pd.DataFrame) -> bytes:
    """إنشاء ملف Excel في الذاكرة وإرجاعه كبايتات."""
    buffer = io.BytesIO()
    summary = build_summary(result)
    differences = report[report["الحالة"].str.startswith("❌")].reset_index(drop=True)
    special = report[report["ملاحظة"] == "تم استبعادها من المطابقة"].reset_index(drop=True)

    with pd.ExcelWriter(buffer, engine="xlsxwriter", datetime_format=DATE_FORMAT) as writer:
        workbook = writer.book
        header_fmt = workbook.add_format(
            {
                "bold": True,
                "bg_color": "#1F4E78",
                "font_color": "white",
                "border": 1,
                "align": "center",
                "valign": "vcenter",
                "text_wrap": True,
            }
        )
        date_fmt = workbook.add_format({"num_format": DATE_FORMAT, "align": "center"})
        money_fmt = workbook.add_format({"num_format": MONEY_FORMAT})
        wrap_fmt = workbook.add_format({"text_wrap": True, "valign": "top"})

        sheets = {
            "الملخص": summary,
            "التقرير الكامل": report,
            "الفروقات": differences,
            "الحالات الخاصة": special,
        }

        for name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=name, index=False)
            _style_sheet(
                worksheet=writer.sheets[name],
                df=frame,
                header_fmt=header_fmt,
                wrap_fmt=wrap_fmt,
                date_fmt=date_fmt,
                money_fmt=money_fmt,
            )

    return buffer.getvalue()


def _style_sheet(worksheet, df: pd.DataFrame, header_fmt, wrap_fmt, date_fmt, money_fmt) -> None:
    """تنسيق ورقة: عرض الأعمدة، تثبيت الرأس، فلتر، وأرقام/تواريخ."""
    for idx, col in enumerate(df.columns):
        name = str(col)
        series = df[col] if not df.empty else pd.Series(dtype=object)

        if "تاريخ" in name:
            width, cell_fmt = 14, date_fmt
        elif "مبلغ" in name:
            width, cell_fmt = 14, money_fmt
        else:
            longest = series.astype(str).str.len().max() if not df.empty else 14
            longest = 14 if pd.isna(longest) else int(longest)
            width, cell_fmt = max(14, min(45, longest + 2)), wrap_fmt

        worksheet.set_column(idx, idx, width, cell_fmt)

    worksheet.set_row(0, 24, header_fmt)
    worksheet.freeze_panes(1, 0)
    if len(df.columns):
        worksheet.autofilter(0, 0, max(len(df), 1), len(df.columns) - 1)
