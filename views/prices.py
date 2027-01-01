"""Market prices: forecast, comparison of governorates, and the usual high and low months."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import app_core as a
from app_core import cr, month, t, words


def show():
    T = words()
    a.html('<p class="hint">' + t("Pick a crop to see its price, the forecast, and where and when it usually sells for more.",
                  "اختر محصولاً لترى سعره وتوقعاته، وأين ومتى يباع عادة بسعر أعلى.") + "</p>")
    order = a.price_crops()
    crop = st.segmented_control(T["crop"], order, default=order[0], format_func=cr, required=True, label_visibility="collapsed") or order[0]
    v = a.price_view(crop)
    last, now, best, low = v["last"], v["now"], v["best"], v["low"]
    items = [("tag.png", t(f"Last real price, {month(last['Date'])}", f"آخر سعر حقيقي، {month(last['Date'])}"),
              f"{last['Price_JOD_per_kg']:.2f} <small>{t('JOD/kg', 'دينار/كغم')}</small>", T["per_kg"], False)]
    if now is not None:
        items.append(("trending-up.png", t(f"Estimate for {month(now['Date'])}", f"تقدير {month(now['Date'])}"), f"{now['Price_JOD_per_kg']:.2f} <small>{t('JOD/kg', 'دينار/كغم')}</small>",
                      t(f"likely {now['Low_80']:.2f} to {now['High_80']:.2f}", f"غالباً بين {now['Low_80']:.2f} و{now['High_80']:.2f}"), False))
    if best is not None:
        items += [("calendar-stats.png", t("Highest month ahead", "أعلى شهر قادم"), month(best["Date"]), T["about"].format(best["Price_JOD_per_kg"]), False),
                  ("chart-line.png", t("Lowest month ahead", "أقل شهر قادم"), month(low["Date"]), T["about"].format(low["Price_JOD_per_kg"]), False)]
    a.kpis(items)

    with st.container(border=True, key="card_fc"):
        a.html(f'<p class="sect">{t(f"{cr(crop)}: last 3 years and forecast", f"{cr(crop)}: آخر 3 سنوات والتوقعات")}</p>')
        act, fut = v["act"], v["fut"]
        s = act[act["Date"] > act["Date"].max() - pd.DateOffset(years=3)]
        fd = pd.concat([act.tail(1), fut])
        fig = go.Figure([
            go.Scatter(x=list(fut["Date"]) + list(fut["Date"][::-1]), y=list(fut["High_80"]) + list(fut["Low_80"][::-1]), fill="toself",
                       fillcolor="rgba(224,138,0,.16)", line=dict(width=0), name=T["range"], hoverinfo="skip"),
            go.Scatter(x=s["Date"], y=s["Price_JOD_per_kg"], name=T["actual"], line=dict(color=a.GREEN, width=2.5),
                       hovertemplate="%{x|%m/%Y}: %{y:.2f}<extra></extra>"),
            go.Scatter(x=fd["Date"], y=fd["Price_JOD_per_kg"], name=T["forecast"], line=dict(color=a.ORANGE, width=2.5, dash="dot"),
                       hovertemplate="%{x|%m/%Y}: %{y:.2f}<extra></extra>")])
        fig.update_layout(xaxis=dict(tickformat="%m/%Y" if a.is_ar() else "%b %Y"), yaxis=dict(title=T["jod_kg"], rangemode="tozero"))
        a.chart(fig, 350)
        acc = a.public("model_accuracy")
        acc = acc[(acc["Crop"] == crop) & (acc["Target"] == "Retail price")]
        if len(acc):
            m, b = acc.iloc[0]["MAPE_model_pct"], acc.iloc[0]["MAPE_simple_baseline_pct"]
            a.note(T["callout"].format(m, T["better"] if m < b else T["not_better"], b))

    with st.container(border=True, key="card_numbers"):
        a.sect(t(f"{cr(crop)}: the real prices, month by month", f"{cr(crop)}: الأسعار الحقيقية شهراً بشهر"),
               t("JOD per kg, average of the governorate markets. Published by WFP. A dash means no price for that month.",
                 "دينار للكغم، متوسط أسواق المحافظات. المصدر: برنامج الأغذية العالمي. الشرطة تعني عدم وجود سعر لذلك الشهر."))
        a.year_table(v["act"][v["act"]["Date"] > v["act"]["Date"].max() - pd.DateOffset(years=5)], "Price_JOD_per_kg", key=f"p_{crop}", average="mean")
        if len(v["ahead"]):
            a.sect(t("The forecast in numbers", "التوقعات بالأرقام"), t("Our estimate, not real prices.", "تقديرنا وليست أسعاراً حقيقية."))
            rows = "".join(f'<tr><td>{month(r.Date)}</td><td><b>{r.Price_JOD_per_kg:.2f}</b></td><td>{r.Low_80:.2f}</td><td>{r.High_80:.2f}</td></tr>' for r in v["ahead"].itertuples())
            a.html(f'<div class="tblwrap"><table class="tbl"><tr><th>{t("Month", "الشهر")}</th><th>{t("Estimate", "التقدير")}</th><th>{t("Likely lowest", "الأدنى المحتمل")}</th><th>{t("Likely highest", "الأعلى المحتمل")}</th></tr>{rows}</table></div>')

    p = a.shown("fact_prices")
    p = p[(p["Crop"] == crop) & (~p["Is_National"].astype(bool))]
    left, right = st.columns(2)
    with left.container(border=True, key="card_mk"):
        newest = p["Date"].max()
        m = p[p["Date"] == newest]
        a.html(f'<p class="sect">{t("Where is it sold for more?", "أين يباع بسعر أعلى؟")}</p><p class="hint">' +
               t(f"Shop price by governorate, {month(newest)}", f"سعر المستهلك حسب المحافظة، {month(newest)}") + "</p>")
        m = m.sort_values("Price_JOD_per_kg", ascending=False)
        a.bars([a.mkt(x) for x in m["Market"]][::-1], m["Price_JOD_per_kg"][::-1], 2, h=420)
    with right.container(border=True, key="card_season"):
        a.html(f'<p class="sect">{t("When is it usually expensive?", "متى يكون السعر مرتفعاً عادة؟")}</p><p class="hint">' +
               t("Average price in each month, last 5 years of real prices. The highest month is orange.",
                 "متوسط السعر في كل شهر، آخر 5 سنوات من الأسعار الحقيقية. أعلى شهر بالبرتقالي.") + "</p>")
        h = v["act"][v["act"]["Date"] > v["act"]["Date"].max() - pd.DateOffset(years=5)]
        avg = h.groupby(h["Date"].dt.month)["Price_JOD_per_kg"].mean()
        top = avg.idxmax()
        names = [month(pd.Timestamp(2026, i, 1), year=False) for i in avg.index]
        a.bars(names[::-1], avg.values[::-1], 2, [a.ORANGE if i == top else a.GREEN for i in avg.index][::-1], h=420)

    share = a.shown("fact_retail_vs_farmgate")
    share = share[share["Crop"] == crop].sort_values("Year")
    if len(share):
        with st.container(border=True, key="card_share"):
            r = share.iloc[-1]
            a.html(f'<p class="sect">{t("What the farmer gets and what the shop charges", "ما يحصل عليه المزارع وما يدفعه المستهلك")}</p><p class="hint">' + t(
                f"In {r['Year']} the farm price was {r['Farm_gate_JOD_per_kg']:.2f} JOD and the shop price {r['Retail_JOD_per_kg']:.2f} JOD per kg, so the farmer got {r['Farm_share_of_retail_pct']:.0f}%. The rest pays for transport, commission and the sellers.",
                f"في {r['Year']} كان سعر المزرعة {r['Farm_gate_JOD_per_kg']:.2f} وسعر المستهلك {r['Retail_JOD_per_kg']:.2f} دينار للكغم، أي أن المزارع حصل على {r['Farm_share_of_retail_pct']:.0f}%. الباقي للنقل والعمولة والبائعين.") + "</p>")
            fig = go.Figure([go.Scatter(x=share["Year"], y=share["Retail_JOD_per_kg"], name=t("Shop price", "سعر المستهلك"), line=dict(color=a.ORANGE, width=2.5), mode="lines+markers"),
                             go.Scatter(x=share["Year"], y=share["Farm_gate_JOD_per_kg"], name=t("Farm price", "سعر المزرعة"), line=dict(color=a.GREEN, width=2.5), mode="lines+markers")])
            fig.update_traces(hovertemplate="%{x}: %{y:.2f}<extra></extra>")
            a.chart(fig.update_layout(yaxis=dict(title=T["jod_kg"], rangemode="tozero"), xaxis=dict(dtick=2)), 280)
            rows = "".join(f"<tr><td>{r.Year}</td><td>{r.Farm_gate_JOD_per_kg:.2f}</td><td>{r.Retail_JOD_per_kg:.2f}</td><td>{r.Farm_share_of_retail_pct:.0f}%</td></tr>" for r in share.iloc[::-1].itertuples())
            a.html(f'<div class="tblwrap"><table class="tbl"><tr><th>{t("Year", "السنة")}</th><th>{t("Farm price", "سعر المزرعة")}</th><th>{t("Shop price", "سعر المستهلك")}</th><th>{t("Farmer gets", "حصة المزارع")}</th></tr>{rows}</table></div>')
    a.html(f'<p class="sect">{t("Take these prices with you", "خذ هذه الأسعار معك")}</p>')
    a.download_row(p.drop(columns="Is_National").sort_values(["Date", "Market"], ascending=[False, True]), f"Prices {crop}".replace("/", "-"), "prices")
