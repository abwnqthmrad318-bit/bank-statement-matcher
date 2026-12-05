# core/reporter.py
"""بناء جدول التقرير الموحّد من نتيجة المطابقة (لكل عملة)."""

from __future__ import annotations

import math

import pandas as pd

REPORT_COLUMNS = [
    "الحالة",
    "العملة",
    "الاسم",
    "الهاتف",
    "رقم الطالب",
    "تاريخ البنك",
    "مبلغ البنك",
    "مرجع البنك",
    "بيان البنك",
    "تاريخ السجل",
    "مبلغ السجل",
    "مرجع السجل",
    "بيان السجل",
    "المبلغ بالجديدة",
    "فرق الأيام",
    "فرق المبلغ",
    "ملاحظة",
]

SUMMARY_COLUMNS = [
    "العملة",
    "حركات البنك",
    "حركات السجل",
    "✅ دقيق",
    "⚠️ تقريبي",
    "❌ بنك فقط",
    "❌ سجل فقط",
    "🏦 داخلية",
    "📝 شيكات",
]


def _row(values: dict) -> dict:
    """صف تقرير كامل الأعمدة (الفارغ = None)."""
    row = {col: None for col in REPORT_COLUMNS}
    row.update(values)
    return row


def _num(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(number) else number


def _text(value) -> str:
    """تحويل قيمة الخلية إلى نص آمن (يتعامل مع NaN وNone)."""
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    text = str(value).strip()
    return "" if text.lower() in {"nan", "none", "nat", "—", "-"} else text


def _payer(values: dict) -> dict:
    """أعمدة هوية الدافع: الاسم، الهاتف، رقم الطالب."""
    return {
        "الاسم": _text(values.get("payer_name")),
        "الهاتف": _text(values.get("payer_phone")),
        "رقم الطالب": _text(values.get("payer_id")),
    }


def build_report(result: dict) -> pd.DataFrame:
    """تقرير تفصيلي: مطابقات، فروقات، وحالات خاصة — مع عمود العملة."""
    rows: list[dict] = []

    for stmt_row, led_row, kind in result["matched"]:
        stmt_date = pd.Timestamp(stmt_row["date"])
        led_date = pd.Timestamp(led_row["date"])
        payer = _payer(stmt_row)
        if not payer["الاسم"]:
            payer = _payer(led_row)
        rows.append(
            _row(
                {
                    "الحالة": "✅ مطابق دقيق" if kind == "exact" else "⚠️ مطابق تقريبي",
                    "العملة": _text(stmt_row.get("currency_label")),
                    **payer,
                    "تاريخ البنك": stmt_date,
                    "مبلغ البنك": _num(stmt_row["amount"]),
                    "مرجع البنك": _text(stmt_row.get("reference")),
                    "بيان البنك": _text(stmt_row.get("description")),
                    "تاريخ السجل": led_date,
                    "مبلغ السجل": _num(led_row["amount"]),
                    "مرجع السجل": _text(led_row.get("reference")),
                    "بيان السجل": _text(led_row.get("description")),
                    "المبلغ بالجديدة": _num(stmt_row.get("amount_new")),
                    "فرق الأيام": int((stmt_date - led_date).days),
                    "فرق المبلغ": round(float(stmt_row["amount"]) - float(led_row["amount"]), 2),
                    "ملاحظة": "" if kind == "exact" else "تمت المطابقة ضمن حدود التسامح",
                }
            )
        )

    for _, row in result["unmatched_statement"].iterrows():
        rows.append(
            _row(
                {
                    "الحالة": "❌ في البنك فقط",
                    "العملة": _text(row.get("currency_label")),
                    **_payer(row),
                    "تاريخ البنك": pd.Timestamp(row["date"]),
                    "مبلغ البنك": _num(row["amount"]),
                    "مرجع البنك": _text(row.get("reference")),
                    "بيان البنك": _text(row.get("description")),
                    "المبلغ بالجديدة": _num(row.get("amount_new")),
                    "ملاحظة": "غير موجود في السجل",
                }
            )
        )

    for _, row in result["unmatched_ledger"].iterrows():
        rows.append(
            _row(
                {
                    "الحالة": "❌ في السجل فقط",
                    "العملة": _text(row.get("currency_label")),
                    **_payer(row),
                    "تاريخ السجل": pd.Timestamp(row["date"]),
                    "مبلغ السجل": _num(row["amount"]),
                    "مرجع السجل": _text(row.get("reference")),
                    "بيان السجل": _text(row.get("description")),
                    "المبلغ بالجديدة": _num(row.get("amount_new")),
                    "ملاحظة": "غير موجود في البنك",
                }
            )
        )

    special = result["special_cases"]
    special_groups = [
        ("🏦 تحويل داخلي (بنك)", special["internal_statement"], "بنك"),
        ("🏦 تحويل داخلي (سجل)", special["internal_ledger"], "سجل"),
        ("📝 شيك معلق (بنك)", special["pending_checks_statement"], "بنك"),
        ("📝 شيك معلق (سجل)", special["pending_checks_ledger"], "سجل"),
    ]
    for status, df, source in special_groups:
        is_bank = source == "بنك"
        for _, row in df.iterrows():
            rows.append(
                _row(
                    {
                        "الحالة": status,
                        "العملة": _text(row.get("currency_label")),
                        **_payer(row),
                        "تاريخ البنك" if is_bank else "تاريخ السجل": pd.Timestamp(row["date"]),
                        "مبلغ البنك" if is_bank else "مبلغ السجل": _num(row["amount"]),
                        "مرجع البنك" if is_bank else "مرجع السجل": _text(row.get("reference")),
                        "بيان البنك" if is_bank else "بيان السجل": _text(row.get("description")),
                        "المبلغ بالجديدة": _num(row.get("amount_new")),
                        "ملاحظة": "تم استبعادها من المطابقة",
                    }
                )
            )

    report = pd.DataFrame(rows, columns=REPORT_COLUMNS)
    report["تاريخ البنك"] = pd.to_datetime(report["تاريخ البنك"], errors="coerce")
    report["تاريخ السجل"] = pd.to_datetime(report["تاريخ السجل"], errors="coerce")
    return report


def build_summary(result: dict) -> pd.DataFrame:
    """ملخص لكل مجموعة عملة + سطر إجمالي."""
    groups = result.get("groups") or {}

    rows = []
    for group in groups.values():
        counts = group["counts"]
        rows.append(
            {
                "العملة": group["label"],
                "حركات البنك": counts["statement_rows"],
                "حركات السجل": counts["ledger_rows"],
                "✅ دقيق": counts["exact"],
                "⚠️ تقريبي": counts["fuzzy"],
                "❌ بنك فقط": counts["unmatched_statement"],
                "❌ سجل فقط": counts["unmatched_ledger"],
                "🏦 داخلية": counts["internal_statement"] + counts["internal_ledger"],
                "📝 شيكات": counts["pending_statement"] + counts["pending_ledger"],
            }
        )

    summary = pd.DataFrame(rows, columns=SUMMARY_COLUMNS)
    if summary.empty:
        return summary

    total = {"العملة": "📊 الإجمالي"}
    for column in SUMMARY_COLUMNS[1:]:
        total[column] = int(summary[column].sum())
    return pd.concat([summary, pd.DataFrame([total])], ignore_index=True)


def summary_totals(summary: pd.DataFrame) -> dict:
    """أرقام لوحة المؤشرات العلوية."""
    if summary.empty or len(summary) < 2:
        return {"exact": 0, "fuzzy": 0, "differences": 0, "special": 0, "groups": 0}
    totals = summary.iloc[-1]
    return {
        "exact": int(totals["✅ دقيق"]),
        "fuzzy": int(totals["⚠️ تقريبي"]),
        "differences": int(totals["❌ بنك فقط"] + totals["❌ سجل فقط"]),
        "special": int(totals["🏦 داخلية"] + totals["📝 شيكات"]),
        "groups": len(summary) - 1,
    }
