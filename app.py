# app.py
"""واجهة Streamlit: مطابقة بنكية + فرز العملات (قديمة / جديدة / أجنبية)."""

from __future__ import annotations

import logging
import sys

import pandas as pd
import streamlit as st

from config import CURRENCY_NAMES, MatchConfig
from core.currencies import apply_era_overrides, classify_currencies
from core.excel_export import export_to_excel, group_dataframe
from core.loader import load_ledger, load_statement
from core.matcher import match
from core.reporter import build_report, build_summary, summary_totals

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    handlers=[
        logging.FileHandler("matcher.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("matcher.app")

st.set_page_config(page_title="أداة المطابقة البنكية", page_icon="🔍", layout="wide")

st.markdown(
    """
    <style>
      .block-container {padding-top: 2rem;}
      div[data-testid="stMarkdownContainer"] p, div[data-testid="stMarkdownContainer"] h1,
      div[data-testid="stMarkdownContainer"] h2, div[data-testid="stMarkdownContainer"] h3 {
        direction: rtl; text-align: right;
      }
      div[data-testid="stMetricLabel"] {direction: rtl; text-align: right;}
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("🔍 أداة المطابقة البنكية")
st.caption(
    "كشف البنك + سجل المعاملات → مطابقة لكل عملة على حدة: "
    "ليرة قديمة · ليرة جديدة · عملات أجنبية"
)

col1, col2 = st.columns(2)
with col1:
    stmt_file = st.file_uploader("كشف البنك (Excel أو CSV)", type=["xlsx", "xlsm", "xls", "csv"])
with col2:
    led_file = st.file_uploader("سجل المعاملات (Excel أو CSV)", type=["xlsx", "xlsm", "xls", "csv"])

with st.expander("⚙️ إعدادات المطابقة والعملات", expanded=False):
    c1, c2, c3 = st.columns(3)
    with c1:
        days = st.slider("تسامح التاريخ (أيام)", 0, 7, 3)
        amount = st.number_input(
            "تسامح المبلغ", min_value=0.0, max_value=100.0, value=0.01, step=0.01
        )
    with c2:
        era_rule_label = st.selectbox(
            "طريقة تحديد الفئة (قديمة/جديدة)",
            ["حسب التاريخ", "حسب قيمة المبلغ", "من عمود العملة فقط"],
            help="تُستخدم فقط عندما لا يوجد عمود عملة صريح في الملف.",
        )
        religion_date = st.date_input(
            "تاريخ إصدار العملة الجديدة", value=MatchConfig().redenomination_date
        )
    with c3:
        threshold = st.number_input(
            "حدّ المبلغ للعملة القديمة",
            min_value=100.0,
            value=10_000.0,
            step=1_000.0,
            help="ما يساويه المبلغ أو يزيد عليه يُعدّ بالعملة القديمة (عند اختيار قاعدة المبلغ).",
        )
        ratio = st.number_input(
            "نسبة الاستبدال (قديم لكل جديد)",
            min_value=1.0,
            value=100.0,
            step=10.0,
            help="حذف صفرين: 100 قديم = 1 جديد.",
        )

    with st.expander("💱 أسعار صرف اختيارية مقابل الليرة الجديدة", expanded=False):
        fx_cols = st.columns(4)
        fx_rates: dict[str, float] = {}
        for column, code in zip(fx_cols, ["USD", "EUR", "TRY", "SAR"]):
            with column:
                value = st.number_input(
                    CURRENCY_NAMES[code], min_value=0.0, value=0.0, step=100.0, key=f"fx_{code}"
                )
                if value:
                    fx_rates[code] = float(value)

    c4, c5 = st.columns(2)
    with c4:
        exclude_internal = st.checkbox("استبعاد التحويلات الداخلية من المطابقة", value=True)
    with c5:
        require_reference = st.checkbox("اشترط تطابق المرجع في المطابقة الدقيقة", value=True)

ERA_RULES = {
    "حسب التاريخ": "date",
    "حسب قيمة المبلغ": "amount",
    "من عمود العملة فقط": "column",
}

cfg = MatchConfig(
    date_tolerance_days=days,
    amount_tolerance=amount,
    require_reference=require_reference,
    exclude_internal_transfers=exclude_internal,
    era_rule=ERA_RULES[era_rule_label],
    redenomination_date=religion_date,
    old_amount_threshold=float(threshold),
    redenomination_ratio=float(ratio),
    fx_rates=fx_rates,
)


def _render_era_editor(statement: pd.DataFrame, ledger: pd.DataFrame) -> dict[str, dict[int, str]]:
    """جدول مراجعة يدوية لفئة الليرة السورية — يضمن نسبة خطأ صفر."""
    rows = []
    for source, df in (("بنك", statement), ("سجل", ledger)):
        if df.empty:
            continue
        syrian = df[df["currency_code"].astype(str) == "SYP"]
        for idx, row in syrian.iterrows():
            era = row.get("currency_era") or "unknown"
            rows.append(
                {
                    "المصدر": source,
                    "الرقم": int(idx),
                    "التاريخ": row.get("date"),
                    "المبلغ": float(row.get("amount") or 0),
                    "المرجع": str(row.get("reference", "") or ""),
                    "البيان": str(row.get("description", "") or ""),
                    "الفئة": "قديمة" if era == "old" else "جديدة",
                }
            )

    if not rows:
        return {"بنك": {}, "سجل": {}}

    review = pd.DataFrame(rows)
    st.caption(
        "راجع الفئة لكل حركة بالليرة السورية. أي تعديل هنا يُعيد المطابقة فورًا ويُسجَّل كتصحيح يدوي."
    )
    edited = st.data_editor(
        review,
        key=(
            f"era_editor_{cfg.era_rule}_{cfg.redenomination_date}_"
            f"{cfg.old_amount_threshold}_{len(review)}"
        ),
        hide_index=True,
        width="stretch",
        disabled=["المصدر", "الرقم", "التاريخ", "المبلغ", "المرجع", "البيان"],
        column_config={
            "الفئة": st.column_config.SelectboxColumn(options=["قديمة", "جديدة"], required=True)
        },
    )

    overrides: dict[str, dict[int, str]] = {"بنك": {}, "سجل": {}}
    for position in range(len(review)):
        original = review.at[position, "الفئة"]
        chosen = edited.at[position, "الفئة"]
        if chosen != original:
            source = review.at[position, "المصدر"]
            row_id = int(review.at[position, "الرقم"])
            overrides[source][row_id] = "old" if chosen == "قديمة" else "new"
    return overrides


def _render_group(group: dict, report: pd.DataFrame) -> None:
    data = group_dataframe(group)
    matching = report[report["العملة"] == group["label"]]

    st.subheader(group["label"])
    counts = group["counts"]
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("✅ دقيق", counts["exact"])
    m2.metric("⚠️ تقريبي", counts["fuzzy"])
    m3.metric("❌ فروقات", counts["unmatched_statement"] + counts["unmatched_ledger"])
    m4.metric("🔖 حالات خاصة", counts["internal_statement"] + counts["pending_statement"])

    tab_data, tab_match = st.tabs(["📄 بيانات العملة (المصدر)", "🔗 نتيجة المطابقة"])
    with tab_data:
        if data.empty:
            st.info("لا توجد حركات في هذه العملة.")
        else:
            st.dataframe(data, width="stretch", hide_index=True)
    with tab_match:
        if matching.empty:
            st.info("لا توجد مطابقات أو فروقات لهذه العملة.")
        else:
            st.dataframe(matching, width="stretch", hide_index=True)


if stmt_file and led_file and st.button("🚀 ابدأ المطابقة", type="primary", width="stretch"):
    try:
        with st.spinner("جارٍ قراءة الملفات وتصنيف العملات..."):
            st.session_state["raw_statement"] = load_statement(stmt_file)
            st.session_state["raw_ledger"] = load_ledger(led_file)
    except Exception as exc:  # noqa: BLE001
        logger.exception("فشل تحميل الملفات")
        st.session_state.pop("raw_statement", None)
        st.session_state.pop("raw_ledger", None)
        st.error(f"تعذر قراءة الملفات: {exc}")

if "raw_statement" in st.session_state:
    try:
        statement = classify_currencies(st.session_state["raw_statement"], cfg)
        ledger = classify_currencies(st.session_state["raw_ledger"], cfg)

        with st.expander("🧭 مراجعة تصنيف العملة (نسبة خطأ صفر)", expanded=False):
            overrides = _render_era_editor(statement, ledger)
        statement = apply_era_overrides(statement, overrides["بنك"], cfg)
        ledger = apply_era_overrides(ledger, overrides["سجل"], cfg)

        result = match(statement, ledger, cfg)
        report = build_report(result)
        summary = build_summary(result)
        totals = summary_totals(summary)

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("✅ مطابق دقيق", totals["exact"])
        c2.metric("⚠️ مطابق تقريبي", totals["fuzzy"])
        c3.metric("❌ فروقات", totals["differences"])
        c4.metric("💱 مجموعات العملات", totals["groups"])

        st.markdown("#### 📊 الملخص حسب العملة")
        st.dataframe(summary, width="stretch", hide_index=True)

        with st.expander("🔍 تفاصيل التصنيف (درجة التأكيد)", expanded=False):
            preview = pd.concat(
                [
                    statement.assign(المصدر="بنك"),
                    ledger.assign(المصدر="سجل"),
                ],
                ignore_index=True,
            )
            preview = preview[
                [
                    "المصدر",
                    "date",
                    "amount",
                    "reference",
                    "description",
                    "currency_label",
                    "currency_confidence",
                    "amount_new",
                ]
            ].rename(
                columns={
                    "date": "التاريخ",
                    "amount": "المبلغ",
                    "reference": "المرجع",
                    "description": "البيان",
                    "currency_label": "العملة",
                    "currency_confidence": "درجة التأكيد",
                    "amount_new": "المبلغ بالجديدة",
                }
            )
            st.dataframe(preview, width="stretch", hide_index=True)

        group_items = list((result.get("groups") or {}).items())
        if group_items:
            labels = [group["label"] for _, group in group_items]
            chosen = st.radio("اختر العملة للعرض", labels, horizontal=True)
            for _, group in group_items:
                if group["label"] == chosen:
                    _render_group(group, report)
        else:
            st.info("لم يتم العثور على حركات قابلة للمطابقة.")

        st.download_button(
            "⬇️ تحميل التقرير الكامل (Excel)",
            data=export_to_excel(result, report),
            file_name="match_report.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            width="stretch",
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("فشل المطابقة")
        st.error(f"تعذر إكمال المطابقة: {exc}")
else:
    st.info("👆 ارفع الملفين ثم اضغط «ابدأ المطابقة».")

with st.sidebar:
    st.header("ℹ️ كيف يعمل؟")
    st.markdown(
        """
        1. **تصنيف العملة**: من عمود العملة إن وُجد، وإلا حسب التاريخ أو حدّ المبلغ (قابل للتعديل).
        2. **الليرة القديمة**: تُحوَّل تلقائيًا إلى الجديدة بنسبة **100 : 1**.
        3. **المطابقة**: دقيقة (تاريخ + مبلغ + مرجع) ثم تقريبية — داخل كل عملة على حدة.
        4. **الحالات الخاصة**: التحويلات الداخلية والشيكات المعلقة تُفصل ولا تخلط بالأرقام.
        5. **التقرير**: ورقة لكل عملة (بيانات + مطابقة) + الملخص + الفروقات.
        """
    )
    st.divider()
    st.caption("الأعمدة: التاريخ/date · المبلغ/amount · المرجع/reference · البيان/الوصف · العملة/currency")
