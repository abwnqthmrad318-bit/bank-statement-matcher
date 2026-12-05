# core/matcher.py
"""محرك المطابقة بين كشف البنك وسجل المعاملات — لكل عملة على حدة."""

from __future__ import annotations

import logging
from collections import defaultdict, deque

import pandas as pd

from config import MatchConfig
from core.currencies import classify_currencies, label_for_key, ordered_groups
from core.special_cases import split_special_cases

logger = logging.getLogger(__name__)

SPECIAL_KEYS = (
    "internal_statement",
    "internal_ledger",
    "pending_checks_statement",
    "pending_checks_ledger",
)


def match(statement: pd.DataFrame, ledger: pd.DataFrame, cfg: MatchConfig) -> dict:
    """مطابقة دقيقة ثم تقريبية داخل كل مجموعة عملة (قديمة/جديدة/أجنبية)."""
    statement = _ensure_classified(statement, cfg)
    ledger = _ensure_classified(ledger, cfg)

    groups: dict[str, dict] = {}
    matched: list[tuple] = []
    unmatched_statement: list[pd.DataFrame] = []
    unmatched_ledger: list[pd.DataFrame] = []
    special_parts: dict[str, list[pd.DataFrame]] = {key: [] for key in SPECIAL_KEYS}

    for key in ordered_groups(statement, ledger):
        stmt_group = statement[statement["currency_group"] == key].reset_index(drop=True)
        led_group = ledger[ledger["currency_group"] == key].reset_index(drop=True)
        group = _match_group(stmt_group, led_group, cfg)
        group["key"] = key
        group["label"] = label_for_key((statement, ledger), key)
        group["counts"] = _count_group(group, stmt_group, led_group)
        groups[key] = group

        matched.extend(group["matched"])
        unmatched_statement.append(group["unmatched_statement"])
        unmatched_ledger.append(group["unmatched_ledger"])
        for name in SPECIAL_KEYS:
            special_parts[name].append(group["special_cases"][name])

        logger.info(
            "%s — دقيق %d، تقريبي %d، متبقٍ بنك %d، متبقٍ سجل %d",
            group["label"],
            group["counts"]["exact"],
            group["counts"]["fuzzy"],
            group["counts"]["unmatched_statement"],
            group["counts"]["unmatched_ledger"],
        )

    result = {
        "matched": matched,
        "unmatched_statement": _concat(unmatched_statement, statement),
        "unmatched_ledger": _concat(unmatched_ledger, ledger),
        "special_cases": {
            name: _concat(parts, statement if "statement" in name else ledger)
            for name, parts in special_parts.items()
        },
        "groups": groups,
    }

    logger.info(
        "الإجمالي: %d مطابقة على %d مجموعة عملة",
        len(matched),
        len(groups),
    )
    return result


def _ensure_classified(df: pd.DataFrame, cfg: MatchConfig) -> pd.DataFrame:
    if "currency_group" in df.columns:
        return df
    return classify_currencies(df, cfg)


def _concat(frames: list[pd.DataFrame], fallback: pd.DataFrame) -> pd.DataFrame:
    frames = [frame for frame in frames if frame is not None]
    if not frames:
        return fallback.iloc[0:0].reset_index(drop=True)
    return pd.concat(frames, ignore_index=True)


def _count_group(group: dict, stmt: pd.DataFrame, led: pd.DataFrame) -> dict:
    special = group["special_cases"]
    return {
        "statement_rows": len(stmt),
        "ledger_rows": len(led),
        "exact": len([pair for pair in group["matched"] if pair[2] == "exact"]),
        "fuzzy": len([pair for pair in group["matched"] if pair[2] == "fuzzy"]),
        "unmatched_statement": len(group["unmatched_statement"]),
        "unmatched_ledger": len(group["unmatched_ledger"]),
        "internal_statement": len(special["internal_statement"]),
        "internal_ledger": len(special["internal_ledger"]),
        "pending_statement": len(special["pending_checks_statement"]),
        "pending_ledger": len(special["pending_checks_ledger"]),
    }


def _match_group(stmt: pd.DataFrame, led: pd.DataFrame, cfg: MatchConfig) -> dict:
    stmt_split = split_special_cases(stmt, cfg)
    led_split = split_special_cases(led, cfg)

    normal_stmt = stmt_split["normal"]
    normal_led = led_split["normal"]

    exact = _match_exact(normal_stmt, normal_led, cfg)
    normal_stmt = normal_stmt.drop(index=exact["stmt_idx"])
    normal_led = normal_led.drop(index=exact["led_idx"])

    fuzzy = _match_fuzzy(normal_stmt, normal_led, cfg)
    normal_stmt = normal_stmt.drop(index=fuzzy["stmt_idx"])
    normal_led = normal_led.drop(index=fuzzy["led_idx"])

    return {
        "matched": exact["pairs"] + fuzzy["pairs"],
        "unmatched_statement": normal_stmt.reset_index(drop=True),
        "unmatched_ledger": normal_led.reset_index(drop=True),
        "special_cases": {
            "internal_statement": stmt_split["internal"],
            "internal_ledger": led_split["internal"],
            "pending_checks_statement": stmt_split["pending_checks"],
            "pending_checks_ledger": led_split["pending_checks"],
        },
        "statement": stmt,
        "ledger": led,
    }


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
