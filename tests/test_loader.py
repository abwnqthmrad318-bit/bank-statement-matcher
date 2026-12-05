# tests/test_loader.py
import io

import pandas as pd
import pytest

from core.loader import load_statement


class FakeUpload(io.BytesIO):
    """محاكاة ملف Streamlit المرفوع (له اسم)."""

    def __init__(self, data: bytes, name: str):
        super().__init__(data)
        self.name = name


def csv_file(text: str, name: str = "statement.csv") -> FakeUpload:
    return FakeUpload(text.encode("utf-8-sig"), name)


def test_arabic_columns_are_normalized():
    file = csv_file(
        "التاريخ,المبلغ,المرجع,البيان\n"
        "2025-01-01,1000,R1,دفعة عميل\n"
    )
    df = load_statement(file)
    assert list(df.columns) == ["date", "amount", "reference", "description"]
    assert df.loc[0, "amount"] == 1000


def test_description_aliases():
    for alias in ["البيان", "الوصف", "التفاصيل", "الشرح", "description"]:
        file = csv_file(f"التاريخ,المبلغ,المرجع,{alias}\n2025-01-01,10,R1,نص\n")
        df = load_statement(file)
        assert "description" in df.columns, alias
        assert df.loc[0, "description"] == "نص"


def test_arabic_digits_and_thousands_separator():
    file = csv_file(
        "التاريخ,المبلغ,المرجع\n"
        "2025-01-01,\"١٢٬٥٠٠٫٥٠\",R1\n".replace("٬", ",").replace("٫", ".")
    )
    df = load_statement(file)
    assert df.loc[0, "amount"] == 12500.5


def test_parentheses_mean_negative():
    file = csv_file('التاريخ,المبلغ,المرجع\n2025-01-01,"(1,250.00)",R1\n')
    df = load_statement(file)
    assert df.loc[0, "amount"] == -1250.0


def test_day_first_dates_are_detected():
    file = csv_file("التاريخ,المبلغ,المرجع\n13/02/2025,100,R1\n15/02/2025,200,R2\n")
    df = load_statement(file)
    assert df.loc[0, "date"] == pd.Timestamp("2025-02-13")
    assert df.loc[1, "date"] == pd.Timestamp("2025-02-15")


def test_invalid_rows_are_dropped():
    file = csv_file(
        "التاريخ,المبلغ,المرجع\n"
        "2025-01-01,100,R1\n"
        "ليس تاريخ,200,R2\n"
    )
    df = load_statement(file)
    assert len(df) == 1
    assert df.loc[0, "reference"] == "R1"


def test_missing_columns_raises_arabic_error():
    file = csv_file("التاريخ,ملاحظة\n2025-01-01,نص\n")
    with pytest.raises(ValueError) as excinfo:
        load_statement(file)
    assert "أعمدة مفقودة" in str(excinfo.value)


def test_unsupported_extension_falls_back_to_excel(tmp_path):
    path = tmp_path / "data.xlsx"
    pd.DataFrame(
        {"date": ["2025-01-01"], "amount": [500], "reference": ["R1"]}
    ).to_excel(path, index=False)

    with open(path, "rb") as handle:
        df = load_statement(FakeUpload(handle.read(), "data.xlsx"))
    assert len(df) == 1
    assert df.loc[0, "amount"] == 500
