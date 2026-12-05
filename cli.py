# cli.py
"""واجهة سطر الأوامر: مطابقة ملفين وإنتاج تقرير Excel دون فتح المتصفح."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from config import MatchConfig
from core.excel_export import export_to_excel
from core.loader import load_ledger, load_statement
from core.matcher import match
from core.reporter import build_report, build_summary


def _force_utf8() -> None:
    """ضمان طباعة العربية بشكل صحيح في طرفية ويندوز."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def _parse_date(text: str):
    """قراءة تاريخ من سطر الأوامر."""
    from datetime import date as date_cls

    try:
        return date_cls.fromisoformat(text)
    except ValueError:
        raise SystemExit(f"تاريخ غير صالح: {text} (المطلوب YYYY-MM-DD)")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="مطابقة كشف البنك مع سجل المعاملات وإخراج تقرير Excel."
    )
    parser.add_argument("statement", type=Path, help="ملف كشف البنك (xlsx/csv)")
    parser.add_argument("ledger", type=Path, help="ملف سجل المعاملات (xlsx/csv)")
    parser.add_argument(
        "-o", "--out", type=Path, default=Path("match_report.xlsx"), help="ملف التقرير الناتج"
    )
    parser.add_argument("--days", type=int, default=3, help="تسامح التاريخ بالأيام")
    parser.add_argument("--amount", type=float, default=0.01, help="تسامح المبلغ")
    parser.add_argument(
        "--era-rule",
        choices=["date", "amount", "column"],
        default="date",
        help="طريقة تحديد الفئة (قديمة/جديدة) عند غياب عمود العملة",
    )
    parser.add_argument(
        "--ratio", type=float, default=100.0, help="نسبة الاستبدال: كم قديم يعادل 1 جديد"
    )
    parser.add_argument(
        "--old-threshold",
        type=float,
        default=10_000.0,
        help="حدّ المبلغ الذي يُعدّ قديمًا (مع --era-rule amount)",
    )
    parser.add_argument(
        "--redenomination-date",
        default="2025-12-01",
        help="تاريخ إصدار العملة الجديدة (YYYY-MM-DD)",
    )
    parser.add_argument(
        "--keep-internal",
        action="store_true",
        help="عدم استبعاد التحويلات الداخلية من المطابقة",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="سجلات مفصّلة")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    _force_utf8()
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )

    cfg = MatchConfig(
        date_tolerance_days=args.days,
        amount_tolerance=args.amount,
        exclude_internal_transfers=not args.keep_internal,
        era_rule=args.era_rule,
        redenomination_ratio=args.ratio,
        old_amount_threshold=args.old_threshold,
        redenomination_date=_parse_date(args.redenomination_date),
    )

    try:
        statement = load_statement(args.statement)
        ledger = load_ledger(args.ledger)
        result = match(statement, ledger, cfg)
        report = build_report(result)
        args.out.write_bytes(export_to_excel(result, report))
    except Exception as exc:  # noqa: BLE001
        print(f"❌ خطأ: {exc}", file=sys.stderr)
        return 1

    summary = build_summary(result)
    print("\n📊 الملخص حسب العملة")
    if summary.empty:
        print("  (لا توجد حركات)")
    else:
        for _, row in summary.iterrows():
            print(
                f"  {row['العملة']}: بنك {row['حركات البنك']} · سجل {row['حركات السجل']} | "
                f"دقيق {row['✅ دقيق']} · تقريبي {row['⚠️ تقريبي']} · "
                f"فروقات {row['❌ بنك فقط'] + row['❌ سجل فقط']} · "
                f"داخلية {row['🏦 داخلية']} · شيكات {row['📝 شيكات']}"
            )
    print(f"\n✅ تم حفظ التقرير في: {args.out.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
