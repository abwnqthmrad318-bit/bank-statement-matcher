# core/currencies.py
"""تصنيف العملات: قديمة / جديدة / أجنبية، وتحويل القديمة إلى الجديدة."""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Iterable

import pandas as pd

from config import (
    CURRENCY_COLUMN_ALIASES,
    CURRENCY_NAMES,
    CURRENCY_VALUES,
    ERA_LABELS,
    ERA_NEW_WORDS,
    ERA_OLD_WORDS,
    MatchConfig,
    normalize_column_name,
    normalize_currency_text,
)

logger = logging.getLogger(__name__)

# ترتيب المفاتيح من الأطول للأقصر حتى تُفضَّل العبارات المركّبة
_CURRENCY_LOOKUP = sorted(CURRENCY_VALUES.items(), key=lambda item: len(item[0]), reverse=True)

CONFIDENCE_EXPLICIT = "مؤكد (عمود العملة)"
CONFIDENCE_DATE = "مستنتج (التاريخ)"
CONFIDENCE_AMOUNT = "مستنتج (المبلغ)"
CONFIDENCE_UNKNOWN = "يحتاج مراجعة"


def find_currency_column(df: pd.DataFrame) -> str | None:
    """إيجاد عمود العملة إن وُجد."""
    aliases = {normalize_column_name(a) for a in CURRENCY_COLUMN_ALIASES}
    for column in df.columns:
        if normalize_column_name(column) in aliases:
            return column
    return None


def parse_currency(value) -> str | None:
    """تحويل قيمة عمود العملة إلى رمز (SYP/USD/...)."""
    text = normalize_currency_text(value)
    if not text or text in {"nan", "none", "nat", "-", "—"}:
        return None

    for word in ERA_OLD_WORDS + ERA_NEW_WORDS:
        if word in text:
            text = text.replace(word, " ")
    text = " ".join(text.split()).strip(" -_/()[].,")

    if not text:
        return None

    for key, code in _CURRENCY_LOOKUP:
        if text == key:
            return code
    for key, code in _CURRENCY_LOOKUP:
        if len(key) >= 2 and key in text:
            return code
    return None


def parse_era(value) -> str | None:
    """استخراج الفئة (قديمة/جديدة) من نصّ عمود العملة إن ذُكرت صراحةً."""
    text = normalize_currency_text(value)
    if not text:
        return None
    if any(word in text for word in ERA_OLD_WORDS):
        return "old"
    if any(word in text for word in ERA_NEW_WORDS):
        return "new"
    return None


def currency_label(code: str, era: str | None) -> str:
    """اسم عربي واضح للمجموعة، يُستخدم في الجداول وأسماء أوراق Excel."""
    name = CURRENCY_NAMES.get(code, code)
    if code == "SYP":
        return f"{name} ({ERA_LABELS.get(era or 'unknown', 'غير محددة')})"
    return f"{name} (أجنبية)"


def group_key(code: str, era: str | None) -> str:
    return f"{code}|{era or ''}"


def lookup_group_label(df: pd.DataFrame | None) -> str | None:
    if df is None or df.empty or "currency_label" not in df.columns:
        return None
    return str(df["currency_label"].iloc[0])


def _as_date(value) -> date | None:
    if isinstance(value, (datetime, date)):
        return value.date() if isinstance(value, datetime) else value
    try:
        return pd.Timestamp(value).date()
    except Exception:  # noqa: BLE001
        return None


def classify_currencies(df: pd.DataFrame, cfg: MatchConfig) -> pd.DataFrame:
    """إضافة أعمدة العملة والفئة والمبلغ مقابل العملة الجديدة.

    الأولوية:
    1) عمود عملة صريح (وتُقرأ منه الفئة أيضًا إن ذُكرت).
    2) قاعدة التاريخ أو المبلغ حسب `cfg.era_rule`.
    3) وإلا تُترك الفئة "غير محددة" وتُوسم للمراجعة اليدوية.
    """
    if df.empty:
        out = df.copy()
        for column in ("currency_code", "currency_era", "currency_label", "currency_group", "currency_confidence"):
            out[column] = pd.Series(dtype="object")
        out["amount_new"] = pd.Series(dtype="float")
        out["amount_original"] = pd.Series(dtype="float")
        return out

    out = df.copy()
    currency_column = find_currency_column(out)
    if currency_column:
        logger.info("عمود العملة المكتشف: %s", currency_column)
    else:
        logger.info("لا يوجد عمود عملة — سيتم الاعتماد على القاعدة: %s", cfg.era_rule)

    codes: list[str] = []
    eras: list[str] = []
    confidences: list[str] = []

    for _, row in out.iterrows():
        raw_currency = row[currency_column] if currency_column else None
        code = parse_currency(raw_currency) if currency_column else None
        era = parse_era(raw_currency) if currency_column else None
        confidence = CONFIDENCE_EXPLICIT if code else ""

        if not code:
            code = cfg.default_currency or "SYP"
            confidence = ""

        if code == "SYP":
            if not era:
                if cfg.era_rule == "date":
                    row_date = _as_date(row.get("date"))
                    if row_date is not None:
                        era = "old" if row_date < cfg.redenomination_date else "new"
                        confidence = confidence or CONFIDENCE_DATE
                elif cfg.era_rule == "amount":
                    try:
                        amount = float(row.get("amount"))
                    except (TypeError, ValueError):
                        amount = None
                    if amount is not None:
                        era = "old" if abs(amount) >= cfg.old_amount_threshold else "new"
                        confidence = confidence or CONFIDENCE_AMOUNT
                if not era:
                    era = "unknown"
                    confidence = CONFIDENCE_UNKNOWN
            else:
                confidence = confidence or CONFIDENCE_EXPLICIT

        codes.append(code)
        eras.append(era or "")
        confidences.append(confidence)

    out["currency_code"] = codes
    out["currency_era"] = eras
    out["currency_confidence"] = confidences
    out["currency_label"] = [currency_label(c, e) for c, e in zip(codes, eras)]
    out["currency_group"] = [group_key(c, e) for c, e in zip(codes, eras)]
    out["amount_original"] = out["amount"].astype(float)
    out["amount_new"] = [
        to_new_amount(amount, code, era, cfg)
        for amount, code, era in zip(out["amount"].astype(float), codes, eras)
    ]

    counts = out["currency_label"].value_counts(dropna=False)
    for label, count in counts.items():
        logger.info("العملة %s: %d حركة", label, int(count))
    return out


def to_new_amount(amount: float, code: str, era: str | None, cfg: MatchConfig) -> float | None:
    """تحويل المبلغ إلى مكافئه بالليرة الجديدة (أو بالعملة نفسها للأجنبي)."""
    if code == "SYP":
        if era == "old":
            return round(float(amount) / cfg.redenomination_ratio, 4)
        return round(float(amount), 4)

    rate = (cfg.fx_rates or {}).get(code)
    if rate:
        return round(float(amount) * float(rate), 4)
    return None


def apply_era_overrides(df: pd.DataFrame, overrides: dict[int, str], cfg: MatchConfig) -> pd.DataFrame:
    """تطبيق تصحيح يدوي لفئة العملة على صفوف محددة (بفهرسة الصف)."""
    if not overrides or df.empty:
        return df

    out = df.copy()
    eras = list(out["currency_era"])
    for idx, era in overrides.items():
        if 0 <= idx < len(eras):
            eras[idx] = era

    codes = list(out["currency_code"])
    out["currency_era"] = eras
    out["currency_confidence"] = [
        "يدوي (مراجعة)" if idx in overrides else conf
        for idx, conf in enumerate(out["currency_confidence"])
    ]
    out["currency_label"] = [currency_label(c, e) for c, e in zip(codes, eras)]
    out["currency_group"] = [group_key(c, e) for c, e in zip(codes, eras)]
    out["amount_new"] = [
        to_new_amount(amount, code, era, cfg)
        for amount, code, era in zip(out["amount"].astype(float), codes, eras)
    ]
    return out


def ordered_groups(*frames: pd.DataFrame) -> list[str]:
    """مفاتيح المجموعات بترتيب الظهور (قديم ثم جديد ثم أجنبي ثم غير محدد)."""
    keys: list[str] = []
    for frame in frames:
        if frame is None or frame.empty or "currency_group" not in frame.columns:
            continue
        for key in frame["currency_group"]:
            if key not in keys:
                keys.append(key)

    def sort_key(key: str) -> tuple:
        code, era = key.split("|", 1)
        if code == "SYP":
            order = {"old": 0, "new": 1, "unknown": 2}.get(era, 3)
            return (0, order, code)
        return (1, 0, code)

    return sorted(keys, key=sort_key)


def label_for_key(frames: Iterable[pd.DataFrame], key: str) -> str:
    for frame in frames:
        if frame is None or frame.empty or "currency_group" not in frame.columns:
            continue
        match = frame[frame["currency_group"] == key]
        if not match.empty:
            return str(match["currency_label"].iloc[0])
    code, era = key.split("|", 1)
    return currency_label(code, era or None)
