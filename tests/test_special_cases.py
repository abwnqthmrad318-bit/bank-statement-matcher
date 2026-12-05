# tests/test_special_cases.py
import pandas as pd

from config import MatchConfig
from core.special_cases import split_special_cases


def test_internal_transfer_split():
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2025-01-01", "2025-01-02"]),
            "amount": [1000, 500],
            "reference": ["R1", "R2"],
            "description": ["تحويل داخلي بين حسابين", "دفعة عميل"],
        }
    )
    res = split_special_cases(df, MatchConfig())
    assert len(res["internal"]) == 1
    assert len(res["normal"]) == 1
    assert res["internal"].iloc[0]["reference"] == "R1"


def test_pending_check_split():
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2025-01-01"]),
            "amount": [300],
            "reference": ["R3"],
            "description": ["شيك معلق رقم 123"],
        }
    )
    res = split_special_cases(df, MatchConfig())
    assert len(res["pending_checks"]) == 1
    assert len(res["normal"]) == 0


def test_english_keywords_and_case_insensitive():
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2025-01-01", "2025-01-02"]),
            "amount": [100, 200],
            "reference": ["R1", "R2"],
            "description": ["INTERNAL TRANSFER to savings", "Under Collection Cheque"],
        }
    )
    res = split_special_cases(df, MatchConfig())
    assert len(res["internal"]) == 1
    assert len(res["pending_checks"]) == 1
    assert len(res["normal"]) == 0


def test_no_description_column():
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2025-01-01"]),
            "amount": [100],
            "reference": ["R1"],
        }
    )
    res = split_special_cases(df, MatchConfig())
    assert len(res["normal"]) == 1
    assert len(res["internal"]) == 0
    assert len(res["pending_checks"]) == 0
