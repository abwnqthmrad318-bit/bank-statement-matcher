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
    print("\n📊 الملخص")
    for _, row in summary.iterrows():
        print(f"  {row['البند']}: {row['العدد']}")
    print(f"\n✅ تم حفظ التقرير في: {args.out.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
