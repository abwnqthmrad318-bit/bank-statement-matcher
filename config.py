# config.py
"""إعدادات وخرائط الأعمدة لأداة المطابقة البنكية."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List


@dataclass
class MatchConfig:
    """إعدادات المطابقة القابلة للتعديل من الواجهة."""

    date_tolerance_days: int = 3
    amount_tolerance: float = 0.01
    require_reference: bool = False
    internal_transfer_keywords: List[str] = field(
        default_factory=lambda: [
            "تحويل داخلي",
            "internal transfer",
            "تحويل بين حسابين",
            "transfer between",
            "حوالة داخلية",
            "حواله داخليه",
        ]
    )
    pending_check_keywords: List[str] = field(
        default_factory=lambda: [
            "شيك",
            "cheque",
            "check",
            "شيك معلق",
            "شيك برسم التحصيل",
            "under collection",
        ]
    )
    exclude_internal_transfers: bool = True


# خرائط أسماء الأعمدة العربية/الإنجليزية → الاسم القياسي
COLUMN_ALIASES: Dict[str, str] = {
    # التاريخ
    "date": "date",
    "التاريخ": "date",
    "تاريخ": "date",
    "تاريخ العملية": "date",
    "تاريخ العمليه": "date",
    "تاريخ القيد": "date",
    # المبلغ
    "amount": "amount",
    "المبلغ": "amount",
    "مبلغ": "amount",
    "القيمة": "amount",
    "قيمة العملية": "amount",
    "مدين/دائن": "amount",
    "credit": "amount",
    "debit": "amount",
    # المرجع
    "reference": "reference",
    "ref": "reference",
    "المرجع": "reference",
    "مرجع": "reference",
    "رقم المرجع": "reference",
    "رقم العملية": "reference",
    "رقم العمليه": "reference",
    "الرقم": "reference",
    "رقم المستند": "reference",
    # الوصف
    "description": "description",
    "desc": "description",
    "details": "description",
    "narration": "description",
    "البيان": "description",
    "الوصف": "description",
    "التفاصيل": "description",
    "الشرح": "description",
    "ملاحظات": "description",
    "بيان العملية": "description",
}

# العلامات التشكيلية والتطويل التي تختلف بين ملفات العملاء
_DIACRITICS = re.compile(r"[\u064B-\u0652\u0670\u0640]")
_SPACES = re.compile(r"\s+")


def normalize_column_name(name: str) -> str:
    """تطبيع اسم عمود: إزالة الفراغات الزائدة والتشكيل وتوحيد الألف/الياء."""
    text = str(name).replace("\u200f", "").replace("\u200e", "").strip()
    text = _DIACRITICS.sub("", text)
    text = _SPACES.sub(" ", text)
    text = text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي")
    return text.lower()
