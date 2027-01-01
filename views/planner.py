"""Crop planner: what could a dunum bring in, and what price covers the costs?"""
import streamlit as st

import app_core as a
from app_core import cr, jod, t


def table():
    p = a.public("fact_production")[["Crop", "Year", "Yield_kg_per_ha"]].merge(
        a.public("fact_farm_gate_price")[["Crop", "Year", "Farm_gate_JOD_per_kg"]], on=["Crop", "Year"]).dropna()
    p["kg"] = p["Yield_kg_per_ha"] / 10  # 1 hectare = 10 dunum
    p["sales"] = p["kg"] * p["Farm_gate_JOD_per_kg"]
    top = p["Year"].max()
    g = p[p["Year"] > top - 3].groupby("Crop")[["kg", "Farm_gate_JOD_per_kg", "sales"]].mean()
    ten = p[p["Year"] > top - 10].groupby("Crop")["sales"].agg(["min", "max"])
    return g.join(ten).sort_values("sales"), top


def show():
    a.html('<p class="hint">' + t("Compare crops before you plant: what a dunum usually produces, what it sells for, and what price you need to cover your costs.",
                  "قارن المحاصيل قبل الزراعة: إنتاج الدونم المعتاد، وقيمة بيعه، والسعر الذي يغطي تكاليفك.") + "</p>")
    g, top = table()
    span = f"{top - 2}-{top}"
    with st.container(border=True, key="card_plan"):
        c = st.columns(3)
        names = [x for x in a.crops() if x in g.index]
        crop = c[0].selectbox(t("Crop", "المحصول"), names, format_func=cr)
        area = c[1].number_input(t("Area (dunum)", "المساحة (دونم)"), 0.5, 10000.0, 10.0, 0.5)
        cost = c[2].number_input(t("Your costs per dunum (JOD)", "تكاليفك للدونم (دينار)"), 0.0, 20000.0, 0.0, 50.0,
                                 help=t("Seeds, fertilizer, water, workers, transport and rent.", "البذور والسماد والماء والعمال والنقل والإيجار."))
        r = g.loc[crop]
        items = [("seeding.png", t("Expected harvest", "الحصاد المتوقع"), f"{r['kg'] * area:,.0f} {t('kg', 'كغم')}", t(f"{r['kg']:,.0f} kg per dunum", f"{r['kg']:,.0f} كغم للدونم"), False),
                 ("cash.png", t("Expected sales", "المبيعات المتوقعة"), jod(r["sales"] * area), t(f"at {r['Farm_gate_JOD_per_kg']:.2f} JOD/kg farm price", f"بسعر مزرعة {r['Farm_gate_JOD_per_kg']:.2f} دينار/كغم"), False)]
        if cost:
            profit = (r["sales"] - cost) * area
            items += [("pig-money.png", t("Expected profit", "الربح المتوقع"), jod(profit), t("sales minus your costs", "المبيعات ناقص تكاليفك"), profit < 0),
                      ("tag.png", t("Price that covers your costs", "السعر الذي يغطي تكاليفك"), f"{cost / r['kg']:.2f} <small>{t('JOD/kg', 'دينار/كغم')}</small>",
                       t("below this you lose money", "أقل من هذا تخسر"), cost / r["kg"] > r["Farm_gate_JOD_per_kg"])]
        a.kpis(items)
        a.note(t(f"In the last 10 years a dunum of {cr(crop)} brought in between <b>{r['min']:,.0f}</b> and <b>{r['max']:,.0f} JOD</b>. Plan for the low end too."
                 + ("" if cost else " Enter your costs to see the profit."),
                 f"خلال آخر 10 سنوات كانت مبيعات دونم {cr(crop)} بين <b>{r['min']:,.0f}</b> و<b>{r['max']:,.0f} دينار</b>. خطط للحد الأدنى أيضاً."
                 + ("" if cost else " أدخل تكاليفك لترى الربح.")))
    with st.container(border=True, key="card_rank"):
        a.html(f'<p class="sect">{t("Sales per dunum, all crops", "مبيعات الدونم لكل المحاصيل")}</p><p class="hint">' + t(
            f"Average of {span}, in JOD, before costs. Your crop is orange.", f"متوسط {span} بالدينار قبل التكاليف. محصولك بالبرتقالي.") + "</p>")
        a.bars([cr(x) for x in g.index], g["sales"], 0, [a.ORANGE if x == crop else a.GREEN for x in g.index], h=470)
        a.html('<p class="hint">' + t(
            "High sales do not mean high profit: costs differ a lot between crops. These are averages for all of Jordan, open field and greenhouse together. Source: FAOSTAT. Garlic is missing because FAOSTAT has no Jordan yield for it.",
            "المبيعات العالية لا تعني ربحاً عالياً لأن التكاليف تختلف كثيراً. هذه متوسطات الأردن كله، المكشوف والمحمي معاً. المصدر: FAOSTAT. الثوم غير موجود لعدم توفر إنتاجيته في FAOSTAT.") + "</p>")
    out = g.sort_values("sales", ascending=False).reset_index().set_axis(
        ["Crop", "Yield_kg_per_dunum", "Farm_price_JOD_per_kg", "Sales_JOD_per_dunum", "Lowest_10_years", "Highest_10_years"], axis=1).round(3)
    a.download_row(out, "Crop planner", "planner")
