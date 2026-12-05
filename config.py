# config.py
"""إعدادات وخرائط الأعمدة لأداة المطابقة البنكية."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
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

    # --- إعدادات العملات ---
    # أي 100 وحدة من العملة القديمة = 1 من الجديدة (حذف صفرين)
    redenomination_ratio: float = 100.0
    # تاريخ إصدار العملة الجديدة: ما قبله يُعدّ بالعملة القديمة
    redenomination_date: date = date(2025, 12, 1)
    # قاعدة تحديد الفئة (قديمة/جديدة): date | amount | column | none
    era_rule: str = "date"
    # حدّ المبلغ: ما يساويه أو يزيد يُعدّ قديمًا (يُستخدم مع era_rule="amount")
    old_amount_threshold: float = 10_000.0
    default_currency: str = "SYP"
    # أسعار صرف العملات الأجنبية مقابل الليرة الجديدة (اختياري)
    fx_rates: Dict[str, float] = field(default_factory=dict)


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
    # هوية الدافع (الطالب/العميل)
    "name": "payer_name",
    "student_name": "payer_name",
    "student": "payer_name",
    "customer": "payer_name",
    "client": "payer_name",
    "beneficiary": "payer_name",
    "اسم الطالب": "payer_name",
    "اسم العميل": "payer_name",
    "اسم الدافع": "payer_name",
    "الدافع": "payer_name",
    "اسم المستفيد": "payer_name",
    "الطالب": "payer_name",
    "العميل": "payer_name",
    "الاسم": "payer_name",
    "phone": "payer_phone",
    "mobile": "payer_phone",
    "tel": "payer_phone",
    "الهاتف": "payer_phone",
    "الجوال": "payer_phone",
    "الموبايل": "payer_phone",
    "رقم الهاتف": "payer_phone",
    "رقم الجوال": "payer_phone",
    "رقم الموبايل": "payer_phone",
    "student_no": "payer_id",
    "student_id": "payer_id",
    "customer_id": "payer_id",
    "رقم الطالب": "payer_id",
    "رقم العميل": "payer_id",
    "كود الطالب": "payer_id",
    "معرف الطالب": "payer_id",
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


# ---------------------------------------------------------------------------
# العملات
# ---------------------------------------------------------------------------

# أسماء الأعمدة التي قد تحمل العملة
CURRENCY_COLUMN_ALIASES: List[str] = [
    "العملة",
    "عملة",
    "نوع العملة",
    "العملة الاصلية",
    "العملة النقدية",
    "currency",
    "ccy",
    "curr",
    "currency code",
]

# كلمات تدل على الفئة القديمة / الجديدة
ERA_OLD_WORDS: List[str] = ["قديم", "قديمة", "القديمة", "old", "قبل الحذف", "بدون حذف"]
ERA_NEW_WORDS: List[str] = ["جديد", "جديدة", "الجديدة", "new", "بعد الحذف", "محذوف الصفرين"]

# قيمة عمود العملة (بعد التطبيع) → رمز العملة
CURRENCY_VALUES: Dict[str, str] = {
    "syp": "SYP",
    "ل.س": "SYP",
    "ل س": "SYP",
    "ليره سوريه": "SYP",
    "ليرة سورية": "SYP",
    "ليرة": "SYP",
    "سوري": "SYP",
    "سورية": "SYP",
    "sy": "SYP",
    "sp": "SYP",
    "usd": "USD",
    "دولار": "USD",
    "دولار امريكي": "USD",
    "دولار أمريكي": "USD",
    "امريكي": "USD",
    "$": "USD",
    "us$": "USD",
    "eur": "EUR",
    "يورو": "EUR",
    "€": "EUR",
    "try": "TRY",
    "ليرة تركية": "TRY",
    "ليره تركيه": "TRY",
    "تركي": "TRY",
    "₺": "TRY",
    "sar": "SAR",
    "ريال": "SAR",
    "ريال سعودي": "SAR",
    "sr": "SAR",
    "aed": "AED",
    "درهم": "AED",
    "درهم اماراتي": "AED",
    "jod": "JOD",
    "دينار اردني": "JOD",
    "gbp": "GBP",
    "جنيه": "GBP",
    "جنيه استرليني": "GBP",
    "£": "GBP",
    "kwd": "KWD",
    "دينار كويتي": "KWD",
    "qar": "QAR",
    "ريال قطري": "QAR",
    "omr": "OMR",
    "ريال عماني": "OMR",
    "bhd": "BHD",
    "دينار بحريني": "BHD",
    "egp": "EGP",
    "جنيه مصري": "EGP",
    "دينار": "JOD",
}

# رمز العملة → الاسم العربي
CURRENCY_NAMES: Dict[str, str] = {
    "SYP": "ليرة سورية",
    "USD": "دولار أمريكي",
    "EUR": "يورو",
    "TRY": "ليرة تركية",
    "SAR": "ريال سعودي",
    "AED": "درهم إماراتي",
    "JOD": "دينار أردني",
    "GBP": "جنيه إسترليني",
    "KWD": "دينار كويتي",
    "QAR": "ريال قطري",
    "OMR": "ريال عماني",
    "BHD": "دينار بحريني",
    "EGP": "جنيه مصري",
}

ERA_LABELS: Dict[str, str] = {"old": "قديمة", "new": "جديدة", "unknown": "غير محددة"}


def normalize_currency_text(value) -> str:
    """تطبيع نصّي لقيم العملة (حروف/فراغات/تشكيل/همزات)."""
    text = str(value).replace("\u200f", "").replace("\u200e", "").strip()
    text = _DIACRITICS.sub("", text)
    text = _SPACES.sub(" ", text)
    text = text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي")
    return text.lower()

