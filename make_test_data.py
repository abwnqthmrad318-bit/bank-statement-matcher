# make_test_data.py
"""توليد ملفَي اختبار: كشف بنك (أعمدة عربية) وسجل معاملات (أعمدة إنجليزية)."""

import sys

import pandas as pd

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

statement = pd.DataFrame(
    {
        "التاريخ": [
            "2025-01-01",
            "2025-01-03",
            "2025-01-05",
            "2025-01-07",
            "2025-01-09",
        ],
        "المبلغ": [1000, 2500, 700, 450, 3000],
        "المرجع": ["R1", "R2", "R3", "R4", "R5"],
        "البيان": [
            "دفعة عميل",
            "دفعة عميل",
            "شراء مواد",
            "شيك معلق رقم 123",
            "تحويل داخلي بين حسابين",
        ],
    }
)

ledger = pd.DataFrame(
    {
        "date": ["2025-01-01", "2025-01-04", "2025-01-08", "2025-01-09", "2025-01-12"],
        "amount": [1000, 2500, 450, 3000, 900],
        "reference": ["R1", "R2", "R4", "R5", "R9"],
        "description": [
            "دفعة عميل",
            "دفعة عميل",
            "شيك معلق رقم 123",
            "تحويل داخلي بين حسابين",
            "دفعة عميل",
        ],
    }
)

statement.to_excel("statement.xlsx", index=False)
ledger.to_excel("ledger.xlsx", index=False)

print("تم إنشاء statement.xlsx و ledger.xlsx")
print("النتيجة المتوقعة: مطابق دقيق 1 | تقريبي 1 | فروقات 2 | حالات خاصة 4")
