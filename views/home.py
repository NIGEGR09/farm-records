"""First page: public prices, live weather and the farm's alerts, before the visitor enters anything."""
import streamlit as st

import app_core as a
from app_core import cr, jod, month, t


def price_cards():
    html = ""
    for c in a.price_crops():
        v = a.price_view(c)
        y = v["year"]
        change = "" if y is None else (f'<span class="{"up" if y > 0 else "down"}">{"▲" if y > 0 else "▼"} {abs(y):.0%}</span> '
                                       + t("from a year earlier", "عن السنة السابقة"))
        now = f"<b>{v['now']['Price_JOD_per_kg']:.2f}</b>" if v["now"] is not None else "-"
        best = f"<b>{month(v['best']['Date'])}</b>" if v["best"] is not None else "-"
        html += (f'<div class="tile crop"><div class="n">{cr(c)}</div><div class="v">{v["last"]["Price_JOD_per_kg"]:.2f} '
                 f'<small>{t("JOD/kg", "دينار/كغم")}</small></div><div class="s">{change}</div>'
                 f'<div class="row"><span>{t("Estimate for this month", "تقدير هذا الشهر")}</span>{now}</div>'
                 f'<div class="row"><span>{t("Highest month ahead", "أعلى شهر قادم")}</span>{best}</div></div>')
    a.html(f'<div class="tiles">{html}</div>')


def show():
    with st.container(border=True, key="card_hello"):
        a.html(f'''<p class="lead">{t("Know the price, the weather and your stock before you decide", "اعرف السعر والطقس ومخزونك قبل أن تقرر")}</p><p class="hint">{t(
            "For vegetable farms in Jordan: what the market pays, how much water your crop needs, what is left in the warehouse, and whether the season made money.",
            "لمزارع الخضار في الأردن: أسعار السوق، وحاجة محصولك من الماء، وما بقي في المستودع، وهل ربح الموسم أم خسر.")}</p>''')

    last = max(a.price_view(c)["last"]["Date"] for c in a.price_crops())
    with st.container(border=True, key="card_prices"):
        a.sect(t("Vegetable prices in Jordan", "أسعار الخضار في الأردن"), t(
            f"Shop price per kg, average of the governorate markets. The latest published prices are for {month(last)}; later months are forecasts.",
            f"سعر المستهلك للكغم، متوسط أسواق المحافظات. آخر أسعار منشورة هي لشهر {month(last)}، وما بعده توقعات."))
        price_cards()
        a.link(t("Compare markets and see the forecast", "قارن الأسواق وشاهد التوقعات"), "prices")

    with st.container(border=True, key="card_week"):
        a.sect(t("Weather for the next 7 days", "الطقس للأيام السبعة القادمة"))
        where = st.selectbox(t("Your area", "منطقتك"), list(a.PLACES), format_func=a.place, key=f"area_{a.is_ar()}")
        d = a.forecast(where)
        if d is None:
            a.note(t("The live forecast is not answering right now. Past weather is still on the weather page.",
                     "التوقعات المباشرة لا تستجيب الآن. الطقس السابق متوفر في صفحة الطقس."), "warn")
        else:
            for kind, text in a.weather_advice(d):
                a.note(text, kind)
            a.day_cards(d)
            need = d["ET0_mm"].sum()
            a.html('<p class="hint" style="margin-top:8px">' + t(
                f"A well-watered field loses about {need:.0f} mm this week, which is {need:.0f} m³ per dunum, before rain. Live data: Open-Meteo.",
                f"يفقد الحقل المروي جيداً حوالي {need:.0f} ملم هذا الأسبوع، أي {need:.0f} م³ للدونم، قبل احتساب المطر. بيانات مباشرة: Open-Meteo.") + "</p>")
        a.link(t("Work out how much to irrigate", "احسب كمية الري"), "weather")

    with st.container(border=True, key="card_farm"):
        a.sect(t("Your farm", "مزرعتك"))
        s = a.stock()
        low = s[s["state"] != "ok"]
        money = a.db().query("select (select coalesce(sum(revenue_jod),0) from farm_sales) s, (select coalesce(sum(amount_jod),0) from farm_expenses) e").iloc[0]
        if s.empty and not money["s"] and not money["e"]:
            a.note(t("No farm records yet. Add your first sale or stock item, or bring in an Excel file, and your profit and stock appear here.",
                     "لا توجد سجلات بعد. أضف أول بيع أو مادة في المستودع، أو استورد ملف Excel، ليظهر ربحك ومخزونك هنا."))
        else:
            a.kpis([("cash.png", t("Sales", "المبيعات"), jod(money["s"]), "", False), ("receipt.png", t("Expenses", "المصاريف"), jod(money["e"]), "", False),
                    ("pig-money.png", t("Profit", "الربح"), jod(money["s"] - money["e"]), "", money["s"] < money["e"]),
                    ("building-store.png", t("Value in the warehouse", "قيمة المستودع"), jod(s["value_jod"].sum()), t(f"{len(s)} items", f"عدد المواد: {len(s)}"), False)])
            if len(low):
                a.note(t("<b>Running low:</b> ", "<b>مواد قاربت على النفاد:</b> ") + t(", ", "، ").join(a.esc(x) for x in low["name"]), "warn")
        c = st.columns(3)
        a.link(t("Open the warehouse", "افتح المستودع"), "store", c[0])
        a.link(t("Add a sale or expense", "أضف بيعاً أو مصروفاً"), "add", c[1])
        a.link(t("Bring in an Excel file", "استورد ملف Excel"), "data", c[2])

    share = a.public("fact_retail_vs_farmgate")
    sh = share[share["Year"] == share["Year"].max()].set_index("Crop")["Farm_share_of_retail_pct"]
    prod = a.public("fact_production")
    pr = prod[prod["Year"] == prod["Year"].max()].sort_values("Production_t", ascending=False).iloc[0]
    ind = a.public("fact_country_indicators")
    wat = ind[ind["Indicator_Name"].str.startswith("Agriculture share of freshwater")].sort_values("Year").iloc[-1]
    a.kpis([("tag.png", t(f"Farmer's part of the shop price, {cr(sh.idxmin())}", f"حصة المزارع من سعر المستهلك، {cr(sh.idxmin())}"), f"{sh.min():.0f}%",
             t(f"{share['Year'].max()}, FAOSTAT and WFP", f"{share['Year'].max()}، FAOSTAT وWFP"), False),
            ("chart-line.png", t("Farming's part of Jordan's freshwater use", "حصة الزراعة من المياه العذبة في الأردن"), f"{wat['Value']:.0f}%",
             t(f"{wat['Year']}, World Bank", f"{wat['Year']}، البنك الدولي"), False),
            ("plant-2.png", t("Jordan's largest vegetable crop", "أكبر محصول خضار في الأردن"), cr(pr["Crop"]),
             t(f"{pr['Production_t']:,.0f} tonnes in {pr['Year']}, FAOSTAT", f"{pr['Production_t']:,.0f} طن في {pr['Year']}، FAOSTAT"), False)])
    a.link(t("See and download the data", "شاهد البيانات ونزّلها"), "data")
