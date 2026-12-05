# core/reporter.py
"""بناء جدول التقرير الموحّد من نتيجة المطابقة."""

from __future__ import annotations

import pandas as pd

REPORT_COLUMNS = [
    "الحالة",
    "تاريخ البنك",
    "مبلغ البنك",
    "مرجع البنك",
    "بيان البنك",
    "تاريخ السجل",
    "مبلغ السجل",
    "مرجع السجل",
    "بيان السجل",
    "فرق الأيام",
    "فرق المبلغ",
    "ملاحظة",
]


def _row(values: dict) -> dict:
    """صف تقرير كامل الأعمدة (الفارغ = None)."""
    row = {col: None for col in REPORT_COLUMNS}
    row.update(values)
    return row


def build_report(result: dict) -> pd.DataFrame:
    """إنشاء تقرير تفصيلي: مطابقات، فروقات، وحالات خاصة."""
    rows: list[dict] = []

    for stmt_row, led_row, kind in result["matched"]:
        stmt_date = pd.Timestamp(stmt_row["date"])
        led_date = pd.Timestamp(led_row["date"])
        rows.append(
            _row(
                {
                    "الحالة": "✅ مطابق دقيق" if kind == "exact" else "⚠️ مطابق تقريبي",
                    "تاريخ البنك": stmt_date,
                    "مبلغ البنك": float(stmt_row["amount"]),
                    "مرجع البنك": str(stmt_row.get("reference", "") or ""),
                    "بيان البنك": str(stmt_row.get("description", "") or ""),
                    "تاريخ السجل": led_date,
                    "مبلغ السجل": float(led_row["amount"]),
                    "مرجع السجل": str(led_row.get("reference", "") or ""),
                    "بيان السجل": str(led_row.get("description", "") or ""),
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
                    "تاريخ البنك": pd.Timestamp(row["date"]),
                    "مبلغ البنك": float(row["amount"]),
                    "مرجع البنك": str(row.get("reference", "") or ""),
                    "بيان البنك": str(row.get("description", "") or ""),
                    "ملاحظة": "غير موجود في السجل",
                }
            )
        )

    for _, row in result["unmatched_ledger"].iterrows():
        rows.append(
            _row(
                {
                    "الحالة": "❌ في السجل فقط",
                    "تاريخ السجل": pd.Timestamp(row["date"]),
                    "مبلغ السجل": float(row["amount"]),
                    "مرجع السجل": str(row.get("reference", "") or ""),
                    "بيان السجل": str(row.get("description", "") or ""),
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
                        "تاريخ البنك" if is_bank else "تاريخ السجل": pd.Timestamp(row["date"]),
                        "مبلغ البنك" if is_bank else "مبلغ السجل": float(row["amount"]),
                        "مرجع البنك" if is_bank else "مرجع السجل": str(
                            row.get("reference", "") or ""
                        ),
                        "بيان البنك" if is_bank else "بيان السجل": str(
                            row.get("description", "") or ""
                        ),
                        "ملاحظة": "تم استبعادها من المطابقة",
                    }
                )
            )

    report = pd.DataFrame(rows, columns=REPORT_COLUMNS)
    report["تاريخ البنك"] = pd.to_datetime(report["تاريخ البنك"], errors="coerce")
    report["تاريخ السجل"] = pd.to_datetime(report["تاريخ السجل"], errors="coerce")
    return report


def build_summary(result: dict) -> pd.DataFrame:
    """جدول الملخص (الواجهة + ورقة «الملخص» في Excel)."""
    special = result["special_cases"]
    exact = len([p for p in result["matched"] if p[2] == "exact"])
    fuzzy = len([p for p in result["matched"] if p[2] == "fuzzy"])
    stmt_only = len(result["unmatched_statement"])
    led_only = len(result["unmatched_ledger"])
    internal_stmt = len(special["internal_statement"])
    internal_led = len(special["internal_ledger"])
    pending_stmt = len(special["pending_checks_statement"])
    pending_led = len(special["pending_checks_ledger"])

    return pd.DataFrame(
        {
            "البند": [
                "✅ مطابق دقيق",
                "⚠️ مطابق تقريبي",
                "❌ في البنك فقط",
                "❌ في السجل فقط",
                "🏦 تحويلات داخلية (بنك)",
                "🏦 تحويلات داخلية (سجل)",
                "📝 شيكات معلقة (بنك)",
                "📝 شيكات معلقة (سجل)",
                "📊 إجمالي حركات البنك",
                "📊 إجمالي حركات السجل",
            ],
            "العدد": [
                exact,
                fuzzy,
                stmt_only,
                led_only,
                internal_stmt,
                internal_led,
                pending_stmt,
                pending_led,
                exact + fuzzy + stmt_only + internal_stmt + pending_stmt,
                exact + fuzzy + led_only + internal_led + pending_led,
            ],
        }
    )
