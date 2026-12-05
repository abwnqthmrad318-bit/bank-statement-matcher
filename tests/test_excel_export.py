# tests/test_excel_export.py
import io

import pandas as pd

from config import MatchConfig
from core.excel_export import export_to_excel, group_dataframe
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
            "اسم الطالب": ["أحمد", "سارة", "ليلى", "خالد"],
            "الهاتف": ["0911111", "0922222", "0933333", "0944444"],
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


def test_summary_is_per_currency():
    summary = build_summary(build_result())
    assert "العملة" in summary.columns
    assert len(summary) == 2  # عملة واحدة + سطر الإجمالي
    assert summary.iloc[0]["العملة"] == "ليرة سورية (قديمة)"
    assert summary.iloc[0]["✅ دقيق"] == 1
    assert summary.iloc[0]["⚠️ تقريبي"] == 1
    assert summary.iloc[0]["❌ بنك فقط"] == 1
    assert summary.iloc[-1]["العملة"] == "📊 الإجمالي"


def test_group_dataframe_keeps_payer_columns():
    result = build_result()
    group = next(iter(result["groups"].values()))
    data = group_dataframe(group)
    assert "المصدر" in data.columns
    assert "العملة" in data.columns
    assert "اسم الطالب" in data.columns
    assert "الهاتف" in data.columns
    assert set(data["المصدر"]) == {"بنك", "سجل"}
    assert len(data) == 6


def test_excel_has_currency_sheets():
    result = build_result()
    data = export_to_excel(result, build_report(result))
    assert isinstance(data, bytes) and len(data) > 5000

    sheets = pd.read_excel(io.BytesIO(data), sheet_name=None)
    assert {"الملخص", "التقرير الكامل", "الفروقات", "الحالات الخاصة"} <= set(sheets)
    assert "بيانات ليرة سورية (قديمة)" in sheets
    assert "مطابقة ليرة سورية (قديمة)" in sheets
    assert len(sheets["الفروقات"]) == 1
    assert len(sheets["الحالات الخاصة"]) == 1
