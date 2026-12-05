# core/matcher.py
"""محرك المطابقة بين كشف البنك وسجل المعاملات."""

from __future__ import annotations

import logging
from collections import defaultdict, deque

import pandas as pd

from config import MatchConfig
from core.special_cases import split_special_cases

logger = logging.getLogger(__name__)


def match(statement: pd.DataFrame, ledger: pd.DataFrame, cfg: MatchConfig) -> dict:
    """مطابقة دقيقة ثم تقريبية، مع استبعاد الحالات الخاصة."""
    stmt_split = split_special_cases(statement, cfg)
    led_split = split_special_cases(ledger, cfg)

    stmt = stmt_split["normal"]
    led = led_split["normal"]

    exact = _match_exact(stmt, led, cfg)
    stmt = stmt.drop(index=exact["stmt_idx"])
    led = led.drop(index=exact["led_idx"])

    fuzzy = _match_fuzzy(stmt, led, cfg)
    stmt = stmt.drop(index=fuzzy["stmt_idx"])
    led = led.drop(index=fuzzy["led_idx"])

    result = {
        "matched": exact["pairs"] + fuzzy["pairs"],
        "unmatched_statement": stmt.reset_index(drop=True),
        "unmatched_ledger": led.reset_index(drop=True),
        "special_cases": {
            "internal_statement": stmt_split["internal"],
            "internal_ledger": led_split["internal"],
            "pending_checks_statement": stmt_split["pending_checks"],
            "pending_checks_ledger": led_split["pending_checks"],
        },
    }

    logger.info(
        "مطابقة: %d دقيق، %d تقريبي، %d غير مطابق (بنك)، %d غير مطابق (سجل)",
        len(exact["pairs"]),
        len(fuzzy["pairs"]),
        len(result["unmatched_statement"]),
        len(result["unmatched_ledger"]),
    )
    return result


def _make_key(date, amount, reference, cfg: MatchConfig) -> tuple:
    rounded = round(float(amount), 2)
    ref = "" if cfg.require_reference is False else str(reference)
    return (pd.Timestamp(date).normalize(), rounded, ref)


def _match_exact(stmt: pd.DataFrame, led: pd.DataFrame, cfg: MatchConfig) -> dict:
    """مطابقة على (التاريخ، المبلغ، المرجع) مع دعم المراجع المكررة."""
    if stmt.empty or led.empty:
        return {"pairs": [], "stmt_idx": [], "led_idx": []}

    buckets: dict[tuple, deque] = defaultdict(deque)
    for idx, row in led.iterrows():
        buckets[_make_key(row["date"], row["amount"], row.get("reference", ""), cfg)].append(idx)

    pairs, s_idx, l_idx = [], [], []
    for i, row in stmt.iterrows():
        key = _make_key(row["date"], row["amount"], row.get("reference", ""), cfg)
        bucket = buckets.get(key)
        if not bucket:
            continue
        j = bucket.popleft()
        pairs.append((row.to_dict(), led.loc[j].to_dict(), "exact"))
        s_idx.append(i)
        l_idx.append(j)

    return {"pairs": pairs, "stmt_idx": s_idx, "led_idx": l_idx}


def _match_fuzzy(stmt: pd.DataFrame, led: pd.DataFrame, cfg: MatchConfig) -> dict:
    """مطابقة تقريبية: مبلغ متساوٍ (بتسامح) وتاريخ ضمن عدد أيام التسامح."""
    if stmt.empty or led.empty:
        return {"pairs": [], "stmt_idx": [], "led_idx": []}

    amount_led = led["amount"].astype(float)
    date_led = pd.to_datetime(led["date"])

    pairs, s_idx, l_idx = [], [], []
    used_led: set = set()

    for i, row in stmt.iterrows():
        day_diff = (date_led - pd.Timestamp(row["date"])).abs().dt.days
        candidates = led[
            (amount_led.sub(float(row["amount"])).abs() <= cfg.amount_tolerance)
            & (day_diff <= cfg.date_tolerance_days)
            & (~led.index.isin(used_led))
        ]
        if candidates.empty:
            continue

        # الأقرب تاريخاً ثم الأقل فرقاً في المبلغ
        order = (
            (pd.to_datetime(candidates["date"]) - pd.Timestamp(row["date"]))
            .abs()
            .sort_values(kind="stable")
            .index
        )
        j = order[0]
        pairs.append((row.to_dict(), led.loc[j].to_dict(), "fuzzy"))
        s_idx.append(i)
        l_idx.append(j)
        used_led.add(j)

    return {"pairs": pairs, "stmt_idx": s_idx, "led_idx": l_idx}
