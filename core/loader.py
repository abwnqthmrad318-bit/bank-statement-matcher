# core/loader.py
"""تحميل كشوف البنك والسجلات مع دعم الأعمدة العربية والأرقام العربية."""

from __future__ import annotations

import io
import logging
import re
import warnings

import pandas as pd

from config import COLUMN_ALIASES, normalize_column_name

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = {"date", "amount", "reference"}

# أرقام عربية-هندية وفارسية → أرقام لاتينية
_DIGITS_MAP = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
_PARENS = re.compile(r"^\s*\((.*)\)\s*$")

# خريطة قياسية: مفتاح مُطبَّع → اسم قياسي
_ALIAS_LOOKUP = {normalize_column_name(k): v for k, v in COLUMN_ALIASES.items()}


def _read_file(file) -> pd.DataFrame:
    """قراءة ملف Excel أو CSV بمرونة (ترميزات وفواصل مختلفة)."""
    name = str(getattr(file, "name", "") or "").lower()
    try:
        if name.endswith((".xlsx", ".xlsm", ".xls")):
            return pd.read_excel(file)
        if name.endswith((".csv", ".txt")):
            return _read_csv(file)
        # نوع غير معروف: نحاول Excel ثم CSV
        try:
            return pd.read_excel(file)
        except Exception:
            if hasattr(file, "seek"):
                file.seek(0)
            return _read_csv(file)
    except ValueError:
        raise
    except Exception as exc:  # noqa: BLE001 - نُعيد الخطأ برسالة عربية
        raise ValueError(f"تعذر قراءة الملف: {exc}") from exc


def _read_csv(file) -> pd.DataFrame:
    """قراءة CSV مع تجربة عدة ترميزات وفواصل."""
    raw = file.read() if hasattr(file, "read") else open(file, "rb").read()
    if hasattr(file, "seek"):
        file.seek(0)

    if isinstance(raw, str):
        return pd.read_csv(io.StringIO(raw), sep=None, engine="python")

    last_error: Exception | None = None
    for encoding in ("utf-8-sig", "utf-8", "cp1256", "latin-1"):
        for sep in (None, ",", ";", "\t"):
            try:
                return pd.read_csv(
                    io.BytesIO(raw),
                    encoding=encoding,
                    sep=sep,
                    engine="python",
                )
            except Exception as exc:  # noqa: BLE001
                last_error = exc
    raise ValueError(f"تعذر قراءة ملف CSV: {last_error}")


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """توحيد أسماء الأعمدة العربية/الإنجليزية إلى الأسماء القياسية."""
    df = df.copy()
    df.columns = [str(c).replace("\ufeff", "").strip() for c in df.columns]

    rename_map: dict[str, str] = {}
    for col in df.columns:
        standard = _ALIAS_LOOKUP.get(normalize_column_name(col))
        if standard and standard not in rename_map.values():
            rename_map[col] = standard

    df = df.rename(columns=rename_map)
    # منع تكرار الأعمدة القياسية (نحتفظ بالأول فقط)
    df = df.loc[:, ~df.columns.duplicated()]
    return df


def _parse_amounts(series: pd.Series) -> pd.Series:
    """تحويل المبالغ النصية (فواصل آلاف، أقواس سالبة، عملات، أرقام عربية)."""
    text = series.astype(str).str.translate(_DIGITS_MAP).str.strip()

    # (1,000.00) تعني سالباً
    negative = text.str.match(_PARENS).fillna(False)
    text = text.str.replace(_PARENS, r"\1", regex=True)
    text = text.str.replace(_THOUSANDS, "", regex=True)
    text = text.str.replace(r"[^\d.\-]", "", regex=True)
    text = text.replace("", None)

    values = pd.to_numeric(text, errors="coerce")
    values.loc[negative] = -values.loc[negative].abs()
    return values


def _parse_dates(series: pd.Series) -> pd.Series:
    """تحويل التواريخ مع تجربة الصيغة العالمية والمحلية (يوم/شهر/سنة)."""
    with warnings.catch_warnings():
        # pandas يُحذّر عند اختلاف صيغة التاريخ؛ نحن نجرّب الصيغتين بأنفسنا
        warnings.simplefilter("ignore", UserWarning)
        parsed = pd.to_datetime(series, errors="coerce")
        alternative = pd.to_datetime(series, errors="coerce", dayfirst=True)
    # إذا فهمت الصيغة البديلة صفوفًا أكثر (مثل 15/02/2025) نعتمدها
    if alternative.notna().sum() > parsed.notna().sum():
        logger.info("تم اعتماد صيغة التاريخ يوم/شهر/سنة في هذا الملف")
        return alternative
    return parsed


def load_statement(file) -> pd.DataFrame:
    """تحميل كشف البنك وتنظيفه."""
    df = _read_file(file)
    df = _normalize_columns(df)
    _validate(df)

    df["date"] = _parse_dates(df["date"])
    df["amount"] = _parse_amounts(df["amount"])
    df["reference"] = df["reference"].fillna("").astype(str).str.strip()

    if "description" in df.columns:
        df["description"] = df["description"].fillna("").astype(str).str.strip()

    # هوية الدافع: نص دائمًا (حتى لا يتحول الهاتف/الرقم إلى رقم عشري)
    for identity in ("payer_name", "payer_phone", "payer_id"):
        if identity in df.columns:
            df[identity] = (
                df[identity]
                .fillna("")
                .astype(str)
                .str.replace(r"\.0$", "", regex=True)
                .str.strip()
            )

    before = len(df)
    df = df.dropna(subset=["date", "amount"]).reset_index(drop=True)
    dropped = before - len(df)
    if dropped:
        logger.warning("تم حذف %d صفوف بسبب تاريخ أو مبلغ غير صالح", dropped)

    if df.empty:
        raise ValueError("لم يتبقَّ أي حركة صالحة بعد قراءة الملف — تحقق من عمودي التاريخ والمبلغ.")

    logger.info("تم تحميل %d حركة", len(df))
    return df


def load_ledger(file) -> pd.DataFrame:
    """تحميل سجل المعاملات (نفس قواعد كشف البنك)."""
    return load_statement(file)


def _validate(df: pd.DataFrame) -> None:
    missing = REQUIRED_COLUMNS - set(df.columns)
    if missing:
        missing_ar = {"date": "التاريخ", "amount": "المبلغ", "reference": "المرجع"}
        names = "، ".join(missing_ar[c] for c in sorted(missing))
        available = "، ".join(map(str, df.columns))
        raise ValueError(
            f"أعمدة مفقودة: {names}. "
            f"الأعمدة الموجودة في الملف: {available}. "
            "المطلوب على الأقل: التاريخ، المبلغ، المرجع (أو ما يعادلها بالإنجليزية)."
        )
