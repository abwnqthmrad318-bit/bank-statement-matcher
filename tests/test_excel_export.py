# tests/test_excel_export.py
import io

import pandas as pd

from config import MatchConfig
from core.excel_export import export_to_excel
from core.matcher import match
from core.reporter import build_report, build_summary


def build_result():
    stmt = pd.DataFrame(
        {
            "date": pd.to_datetime(
                ["2025-01-01", "2025-01-03", "2025-01-07", "2025-01-10"]
            ),
            "amount": [1000, 2500, 450, 999],
            "reference": ["R1", "R2", "R4", "R7"],
            "description": ["دفعة عميل", "دفعة عميل", "شيك معلق", "شراء مواد"],
        }
    )
    led = pd.DataFrame(
        {
            "date": pd.to_datetime(["2025-01-01", "2025-01-04"]),
            "amount": [1000, 2500],
            "reference": ["R1", "R2"],
            "description": ["دفعة عميل", "دفعة عميل"],
        }
    )
    return match(stmt, led, MatchConfig())


def test_report_columns_and_summary():
    report = build_report(build_result())
    assert "الحالة" in report.columns
    assert "فرق الأيام" in report.columns
    summary = build_summary(build_result())
    counts = dict(zip(summary["البند"], summary["العدد"]))
    assert counts["✅ مطابق دقيق"] == 1
    assert counts["⚠️ مطابق تقريبي"] == 1
    assert counts["❌ في البنك فقط"] == 1
    assert counts["📝 شيكات معلقة (بنك)"] == 1


def test_excel_has_expected_sheets():
    result = build_result()
    data = export_to_excel(result, build_report(result))
    assert isinstance(data, bytes) and len(data) > 5000

    sheets = pd.read_excel(io.BytesIO(data), sheet_name=None)
    assert set(sheets) == {"الملخص", "التقرير الكامل", "الفروقات", "الحالات الخاصة"}
    assert len(sheets["الفروقات"]) == 1
    assert len(sheets["الحالات الخاصة"]) == 1
