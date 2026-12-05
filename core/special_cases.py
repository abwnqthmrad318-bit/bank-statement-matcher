# core/special_cases.py
"""فصل الحالات الخاصة: التحويلات الداخلية والشيكات المعلقة."""

from __future__ import annotations

import logging

import pandas as pd

from config import MatchConfig

logger = logging.getLogger(__name__)


def _keyword_mask(descriptions: pd.Series, keywords: list[str]) -> pd.Series:
    """قناع منطقي للصفوف التي يحتوي بيانها أي كلمة مفتاحية."""
    normalized = (
        descriptions.fillna("")
        .astype(str)
        .str.lower()
        .str.replace(r"\s+", " ", regex=True)
    )
    mask = pd.Series(False, index=descriptions.index)
    for keyword in keywords:
        if keyword:
            mask |= normalized.str.contains(keyword.lower().strip(), regex=False)
    return mask


def split_special_cases(df: pd.DataFrame, cfg: MatchConfig) -> dict:
    """تقسيم الجدول إلى: عادي / تحويلات داخلية / شيكات معلقة."""
    empty = df.iloc[0:0]

    if "description" not in df.columns:
        logger.warning("لا يوجد عمود وصف — لن يتم فصل الحالات الخاصة")
        return {"normal": df, "internal": empty, "pending_checks": empty}

    descriptions = df["description"]
    internal_mask = _keyword_mask(descriptions, cfg.internal_transfer_keywords)
    pending_mask = _keyword_mask(descriptions, cfg.pending_check_keywords)

    if not cfg.exclude_internal_transfers:
        internal_mask = pd.Series(False, index=df.index)

    return {
        "normal": df[~internal_mask & ~pending_mask].reset_index(drop=True),
        "internal": df[internal_mask].reset_index(drop=True),
        "pending_checks": df[pending_mask & ~internal_mask].reset_index(drop=True),
    }
