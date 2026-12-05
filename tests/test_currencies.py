# tests/test_currencies.py
from datetime import date

import pandas as pd

from config import MatchConfig
from core.currencies import (
    apply_era_overrides,
    classify_currencies,
    find_currency_column,
    parse_currency,
    parse_era,
    to_new_amount,
)
from core.matcher import match


def make_df(rows, columns):
    df = pd.DataFrame(rows, columns=columns)
    df["date"] = pd.to_datetime(df["date"])
    df["amount"] = df["amount"].astype(float)
    return df


def test_parse_currency_values():
    assert parse_currency("ل.س") == "SYP"
    assert parse_currency("ليرة سورية") == "SYP"
    assert parse_currency("SYP") == "SYP"
    assert parse_currency("دولار") == "USD"
    assert parse_currency("$") == "USD"
    assert parse_currency("USD") == "USD"
    assert parse_currency("يورو") == "EUR"
    assert parse_currency("ليرة تركية") == "TRY"
    assert parse_currency("") is None
    assert parse_currency("غير معروف") is None


def test_parse_era_from_currency_text():
    assert parse_era("ل.س قديمة") == "old"
    assert parse_era("ليرة سورية جديدة") == "new"
    assert parse_era("SYP old") == "old"
    assert parse_era("USD") is None


def test_find_currency_column():
    df = pd.DataFrame({"التاريخ": [], "العملة": [], "المبلغ": []})
    assert find_currency_column(df) == "العملة"
    assert find_currency_column(pd.DataFrame({"date": []})) is None


def test_explicit_currency_column_splits_three_groups():
    df = make_df(
        [
            ["2025-01-01", 250000, "R1", "ل.س قديمة"],
            ["2026-01-05", 2500, "R2", "ل.س جديدة"],
            ["2026-01-06", 100, "R3", "دولار"],
        ],
        ["date", "amount", "reference", "العملة"],
    )
    out = classify_currencies(df, MatchConfig())
    assert list(out["currency_code"]) == ["SYP", "SYP", "USD"]
    labels = list(out["currency_label"])
    assert labels[0] == "ليرة سورية (قديمة)"
    assert labels[1] == "ليرة سورية (جديدة)"
    assert labels[2] == "دولار أمريكي (أجنبية)"


def test_old_currency_is_converted_100_to_1():
    df = make_df([["2025-06-01", 250000, "R1"]], ["date", "amount", "reference"])
    out = classify_currencies(df, MatchConfig())
    assert out.loc[0, "currency_era"] == "old"
    assert out.loc[0, "amount_new"] == 2500.0


def test_date_rule_switches_after_redenomination():
    df = make_df(
        [["2025-11-30", 100, "R1"], ["2025-12-01", 100, "R2"]],
        ["date", "amount", "reference"],
    )
    out = classify_currencies(df, MatchConfig(redenomination_date=date(2025, 12, 1)))
    assert list(out["currency_era"]) == ["old", "new"]
    assert out.loc[1, "amount_new"] == 100.0


def test_amount_rule_marks_large_amounts_as_old():
    df = make_df(
        [["2026-01-01", 50000, "R1"], ["2026-01-01", 500, "R2"]],
        ["date", "amount", "reference"],
    )
    cfg = MatchConfig(era_rule="amount", old_amount_threshold=10000)
    out = classify_currencies(df, cfg)
    assert list(out["currency_era"]) == ["old", "new"]


def test_column_rule_leaves_unknown_fraction_separate():
    df = make_df([["2026-01-01", 500, "R1"]], ["date", "amount", "reference"])
    out = classify_currencies(df, MatchConfig(era_rule="column"))
    assert out.loc[0, "currency_era"] == "unknown"
    assert "غير محددة" in out.loc[0, "currency_label"]


def test_foreign_currency_uses_fx_rate_when_available():
    df = make_df([["2026-01-01", 100, "R1", "USD"]], ["date", "amount", "reference", "العملة"])
    assert classify_currencies(df, MatchConfig()).loc[0, "amount_new"] is None
    converted = classify_currencies(df, MatchConfig(fx_rates={"USD": 11000}))
    assert converted.loc[0, "amount_new"] == 1_100_000


def test_no_matching_across_currencies():
    stmt = make_df(
        [["2025-01-01", 100, "R1", "USD"]], ["date", "amount", "reference", "العملة"]
    )
    led = make_df(
        [["2025-01-01", 100, "R1", "ل.س جديدة"]], ["date", "amount", "reference", "العملة"]
    )
    res = match(stmt, led, MatchConfig())
    assert len(res["matched"]) == 0
    assert len(res["groups"]) == 2
    assert len(res["unmatched_statement"]) == 1
    assert len(res["unmatched_ledger"]) == 1


def test_matching_happens_inside_same_currency():
    stmt = make_df(
        [["2025-01-01", 100, "R1", "USD"], ["2025-01-01", 100, "R1", "EUR"]],
        ["date", "amount", "reference", "العملة"],
    )
    led = make_df(
        [["2025-01-01", 100, "R1", "USD"], ["2025-01-01", 100, "R1", "EUR"]],
        ["date", "amount", "reference", "العملة"],
    )
    res = match(stmt, led, MatchConfig())
    assert len(res["matched"]) == 2
    assert {pair[0]["currency_code"] for pair in res["matched"]} == {"USD", "EUR"}


def test_manual_era_override_moves_row_between_tables():
    df = make_df([["2025-06-01", 250000, "R1"]], ["date", "amount", "reference"])
    cfg = MatchConfig()
    out = classify_currencies(df, cfg)
    assert out.loc[0, "currency_era"] == "old"

    fixed = apply_era_overrides(out, {0: "new"}, cfg)
    assert fixed.loc[0, "currency_era"] == "new"
    assert fixed.loc[0, "amount_new"] == 250000.0
    assert "يدوي" in fixed.loc[0, "currency_confidence"]


def test_to_new_amount_rules():
    cfg = MatchConfig(redenomination_ratio=100)
    assert to_new_amount(10000, "SYP", "old", cfg) == 100
    assert to_new_amount(10000, "SYP", "new", cfg) == 10000
    assert to_new_amount(50, "USD", None, cfg) is None
    assert to_new_amount(50, "USD", None, MatchConfig(fx_rates={"USD": 2})) == 100
