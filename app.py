# app.py
"""واجهة Streamlit لأداة المطابقة البنكية."""

from __future__ import annotations

import logging
import sys

import pandas as pd
import streamlit as st

from config import MatchConfig
from core.excel_export import export_to_excel
from core.loader import load_ledger, load_statement
from core.matcher import match
from core.reporter import build_report, build_summary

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
st.caption("ارفع كشف البنك وسجل المعاملات — واحصل على الفروقات في ثوانٍ")

col1, col2 = st.columns(2)
with col1:
    stmt_file = st.file_uploader("كشف البنك (Excel أو CSV)", type=["xlsx", "xlsm", "xls", "csv"])
with col2:
    led_file = st.file_uploader("سجل المعاملات (Excel أو CSV)", type=["xlsx", "xlsm", "xls", "csv"])

with st.expander("⚙️ إعدادات المطابقة", expanded=False):
    days = st.slider("تسامح التاريخ (أيام)", 0, 7, 3)
    amount = st.number_input("تسامح المبلغ", min_value=0.0, max_value=100.0, value=0.01, step=0.01)
    exclude_internal = st.checkbox("استبعاد التحويلات الداخلية من المطابقة", value=True)
    require_reference = st.checkbox("اشترط تطابق المرجع في المطابقة الدقيقة", value=True)

if stmt_file and led_file and st.button("🚀 ابدأ المطابقة", type="primary", use_container_width=True):
    try:
        with st.spinner("جارٍ قراءة الملفات والمطابقة..."):
            cfg = MatchConfig(
                date_tolerance_days=days,
                amount_tolerance=amount,
                require_reference=require_reference,
                exclude_internal_transfers=exclude_internal,
            )
            statement = load_statement(stmt_file)
            ledger = load_ledger(led_file)
            result = match(statement, ledger, cfg)
            report = build_report(result)

        st.session_state["result"] = result
        st.session_state["report"] = report
        st.session_state["excel"] = export_to_excel(result, report)
    except Exception as exc:  # noqa: BLE001
        logger.exception("فشل المطابقة")
        st.session_state.pop("result", None)
        st.session_state.pop("report", None)
        st.session_state.pop("excel", None)
        st.error(f"تعذر إكمال المطابقة: {exc}")

if "report" in st.session_state:
    result = st.session_state["result"]
    report: pd.DataFrame = st.session_state["report"]
    summary = build_summary(result)

    exact = int(summary.loc[0, "العدد"])
    fuzzy = int(summary.loc[1, "العدد"])
    diffs = int(summary.loc[2, "العدد"]) + int(summary.loc[3, "العدد"])
    special_count = int(summary.loc[4:7, "العدد"].sum())

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("✅ مطابق دقيق", f"{exact:,}")
    c2.metric("⚠️ مطابق تقريبي", f"{fuzzy:,}")
    c3.metric("❌ فروقات", f"{diffs:,}")
    c4.metric("🔖 حالات خاصة", f"{special_count:,}")

    tab_report, tab_summary, tab_special = st.tabs(
        ["📋 التقرير الكامل", "📊 الملخص", "🔖 الحالات الخاصة"]
    )

    with tab_report:
        st.dataframe(report, use_container_width=True, hide_index=True)

    with tab_summary:
        st.dataframe(summary, use_container_width=True, hide_index=True)

    with tab_special:
        special = report[report["ملاحظة"] == "تم استبعادها من المطابقة"]
        if special.empty:
            st.info("لا توجد تحويلات داخلية أو شيكات معلقة في الملفين.")
        else:
            st.dataframe(special, use_container_width=True, hide_index=True)

    st.download_button(
        "⬇️ تحميل التقرير (Excel)",
        data=st.session_state["excel"],
        file_name="match_report.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )
else:
    st.info("👆 ارفع الملفين ثم اضغط «ابدأ المطابقة».")

with st.sidebar:
    st.header("ℹ️ كيف يعمل؟")
    st.markdown(
        """
        1. **مطابقة دقيقة**: التاريخ + المبلغ + المرجع.
        2. **مطابقة تقريبية**: المبلغ مع تسامح، والتاريخ ضمن عدد الأيام المسموح.
        3. **الحالات الخاصة**: التحويلات الداخلية والشيكات المعلقة تُستبعد من المطابقة وتُعرض منفصلة.
        4. **النتيجة**: تقرير Excel بأوراق: الملخص — التقرير الكامل — الفروقات — الحالات الخاصة.
        """
    )
    st.divider()
    st.caption("الأعمدة المدعومة: التاريخ/date — المبلغ/amount — المرجع/reference — البيان/الوصف/التفاصيل/الشرح")
