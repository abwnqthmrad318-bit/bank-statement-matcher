# core/excel_export.py
"""تصدير نتيجة المطابقة إلى ملف Excel منسّق: ملخص + ورقة لكل عملة + فروقات."""

from __future__ import annotations

import io

import pandas as pd

from core.currencies import find_currency_column
from core.reporter import build_summary

DATE_FORMAT = "yyyy-mm-dd"
MONEY_FORMAT = "#,##0.00;-#,##0.00"

STANDARD_LABELS = {
    "date": "التاريخ",
    "amount": "المبلغ",
    "reference": "المرجع",
    "description": "البيان",
    "amount_new": "المبلغ بالجديدة",
    "currency_label": "العملة",
    "currency_confidence": "درجة التأكيد",
    "payer_name": "اسم الطالب/العميل",
    "payer_phone": "الهاتف",
    "payer_id": "رقم الطالب/العميل",
}
INTERNAL_COLUMNS = {"currency_code", "currency_era", "currency_group", "amount_original"}


def group_dataframe(group: dict) -> pd.DataFrame:
    """جدول موحّد لكل عملة يجمع حركات البنك والسجل مع أسماء وأرقام الدافعين."""
    frames = []
    for source, key in (("بنك", "statement"), ("سجل", "ledger")):
        df = group.get(key)
        if df is None or df.empty:
            continue
        frame = df.copy()
        currency_column = find_currency_column(frame)
        if currency_column:
            frame = frame.drop(columns=[currency_column])
        frame.insert(0, "المصدر", source)
        frames.append(frame)

    if not frames:
        return pd.DataFrame()

    combined = pd.concat(frames, ignore_index=True, sort=False)
    combined = combined.drop(columns=[c for c in combined.columns if c in INTERNAL_COLUMNS])

    front = [
        "المصدر",
        "العملة",
        "اسم الطالب/العميل",
        "الهاتف",
        "رقم الطالب/العميل",
        "التاريخ",
        "المبلغ",
        "المرجع",
        "البيان",
        "المبلغ بالجديدة",
    ]
    renamed = combined.rename(columns=STANDARD_LABELS)
    renamed = renamed.loc[:, ~renamed.columns.duplicated()]
    front = [c for c in front if c in renamed.columns]
    extras = [c for c in renamed.columns if c not in front and c != "درجة التأكيد"]
    trailing = ["درجة التأكيد"] if "درجة التأكيد" in renamed.columns else []
    return renamed[front + extras + trailing]


def export_to_excel(result: dict, report: pd.DataFrame) -> bytes:
    """إنشاء ملف Excel في الذاكرة وإرجاعه كبايتات."""
    buffer = io.BytesIO()
    summary = build_summary(result)
    differences = report[report["الحالة"].str.startswith("❌")].reset_index(drop=True)
    special = report[report["ملاحظة"] == "تم استبعادها من المطابقة"].reset_index(drop=True)

    sheets: dict[str, pd.DataFrame] = {
        "الملخص": summary,
        "التقرير الكامل": report,
        "الفروقات": differences,
        "الحالات الخاصة": special,
    }

    for group in (result.get("groups") or {}).values():
        label = group["label"]
        data = group_dataframe(group)
        if not data.empty:
            sheets[_unique_name(sheets, f"بيانات {label}")] = data
        matched = report[report["العملة"] == label].reset_index(drop=True)
        if not matched.empty:
            sheets[_unique_name(sheets, f"مطابقة {label}")] = matched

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


def _unique_name(sheets: dict[str, pd.DataFrame], base: str) -> str:
    """اسم ورقة صالح (≤31 حرفًا) وغير مكرر."""
    name = base[:31]
    counter = 2
    while name in sheets:
        suffix = f" ({counter})"
        name = base[: 31 - len(suffix)] + suffix
        counter += 1
    return name


def _style_sheet(worksheet, df: pd.DataFrame, header_fmt, wrap_fmt, date_fmt, money_fmt) -> None:
    """تنسيق ورقة: عرض الأعمدة، تثبيت الرأس، فلتر، وأرقام/تواريخ."""
    for idx, col in enumerate(df.columns):
        name = str(col)
        series = df.iloc[:, idx] if not df.empty else pd.Series(dtype=object)

        if "تاريخ" in name:
            width, cell_fmt = 14, date_fmt
        elif "مبلغ" in name:
            width, cell_fmt = 16, money_fmt
        else:
            longest = series.astype(str).str.len().max() if not df.empty else 14
            longest = 14 if pd.isna(longest) else int(longest)
            width, cell_fmt = max(14, min(45, longest + 2)), wrap_fmt

        worksheet.set_column(idx, idx, width, cell_fmt)

    worksheet.set_row(0, 24, header_fmt)
    worksheet.freeze_panes(1, 0)
    if len(df.columns):
        worksheet.autofilter(0, 0, max(len(df), 1), len(df.columns) - 1)
