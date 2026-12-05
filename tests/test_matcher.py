# tests/test_matcher.py
import pandas as pd
import pytest

from config import MatchConfig
from core.matcher import match


def make_df(rows, cols=("date", "amount", "reference")):
    """جدول اختبار بأنواع صحيحة (تاريخ فعلي ومبلغ رقمي)."""
    df = pd.DataFrame(rows, columns=cols)
    if not df.empty:
        df["date"] = pd.to_datetime(df["date"])
        df["amount"] = df["amount"].astype(float)
    return df


def test_exact_match():
    stmt = make_df([["2025-01-01", 1000, "R1"]])
    led = make_df([["2025-01-01", 1000, "R1"]])
    res = match(stmt, led, MatchConfig())
    assert len(res["matched"]) == 1
    assert res["matched"][0][2] == "exact"
    assert len(res["unmatched_statement"]) == 0
    assert len(res["unmatched_ledger"]) == 0


def test_fuzzy_date_tolerance():
    stmt = make_df([["2025-01-01", 1000, "R1"]])
    led = make_df([["2025-01-03", 1000, "R1"]])
    res = match(stmt, led, MatchConfig(date_tolerance_days=3))
    assert len(res["matched"]) == 1
    assert res["matched"][0][2] == "fuzzy"


def test_no_match_beyond_tolerance():
    stmt = make_df([["2025-01-01", 1000, "R1"]])
    led = make_df([["2025-01-10", 1000, "R1"]])
    res = match(stmt, led, MatchConfig(date_tolerance_days=3))
    assert len(res["matched"]) == 0
    assert len(res["unmatched_statement"]) == 1
    assert len(res["unmatched_ledger"]) == 1


def test_amount_mismatch():
    stmt = make_df([["2025-01-01", 1000, "R1"]])
    led = make_df([["2025-01-01", 1000.5, "R1"]])
    res = match(stmt, led, MatchConfig(amount_tolerance=0.01))
    assert len(res["matched"]) == 0


def test_amount_tolerance_allows_small_difference():
    stmt = make_df([["2025-01-01", 1000.0, "R1"]])
    led = make_df([["2025-01-01", 1000.5, "R1"]])
    res = match(stmt, led, MatchConfig(amount_tolerance=1.0))
    assert len(res["matched"]) == 1


def test_duplicate_references_are_matched_one_to_one():
    stmt = make_df([["2025-01-01", 1000, "R1"], ["2025-01-01", 1000, "R1"]])
    led = make_df([["2025-01-01", 1000, "R1"], ["2025-01-01", 1000, "R1"]])
    res = match(stmt, led, MatchConfig())
    assert len(res["matched"]) == 2
    assert len(res["unmatched_statement"]) == 0
    assert len(res["unmatched_ledger"]) == 0


def test_reference_can_be_ignored():
    stmt = make_df([["2025-01-01", 1000, "R1"]])
    led = make_df([["2025-01-01", 1000, "R9"]])
    res = match(stmt, led, MatchConfig(require_reference=False))
    assert len(res["matched"]) == 1
    assert res["matched"][0][2] == "exact"


def test_empty_input():
    stmt = make_df([])
    led = make_df([])
    res = match(stmt, led, MatchConfig())
    assert len(res["matched"]) == 0
    assert len(res["unmatched_statement"]) == 0
    assert len(res["unmatched_ledger"]) == 0


@pytest.mark.parametrize("amount", [2500, 2500.0])
def test_internal_transfers_are_excluded(amount):
    stmt = pd.DataFrame(
        {
            "date": pd.to_datetime(["2025-01-01"]),
            "amount": [amount],
            "reference": ["R1"],
            "description": ["تحويل داخلي بين حسابين"],
        }
    )
    led = stmt.copy()
    res = match(stmt, led, MatchConfig())
    assert len(res["matched"]) == 0
    assert len(res["special_cases"]["internal_statement"]) == 1
    assert len(res["special_cases"]["internal_ledger"]) == 1


def test_internal_transfers_included_when_flag_off():
    stmt = pd.DataFrame(
        {
            "date": pd.to_datetime(["2025-01-01"]),
            "amount": [2500],
            "reference": ["R1"],
            "description": ["تحويل داخلي بين حسابين"],
        }
    )
    led = stmt.copy()
    res = match(stmt, led, MatchConfig(exclude_internal_transfers=False))
    assert len(res["matched"]) == 1
    assert len(res["special_cases"]["internal_statement"]) == 0
