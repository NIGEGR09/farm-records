"""Weather, irrigation calculator and solar estimate."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import app_core as a
from app_core import cr, month, t

# Crop water factor (Kc) at full growth, FAO Irrigation and Drainage Paper 56, Table 12
KC = {"Tomato": 1.15, "Cucumber": 1.0, "Green pepper": 1.05, "Eggplant": 1.05, "Squash / Zucchini": 0.95, "Green beans": 1.05,
      "Potato": 1.15, "Onion (dry)": 1.05, "Carrot": 1.05, "Garlic": 1.0, "Cauliflower": 1.05, "Cabbage": 1.05, "Lettuce": 1.0,
      "Spinach": 1.0, "Watermelon": 1.0, "Melon": 1.05}


def normals(where):
    w = a.public("fact_weather_monthly")
    w = w[w["Location"] == where]
    return w, w.groupby(w["Date"].dt.month)[["Temp_max_C", "Temp_min_C", "Rain_mm", "ET0_mm", "Solar_kWh_m2_day"]].mean()


def show():
    a.html('<p class="hint">' + t("The next 7 days for your area, how much to irrigate, and what each month is usually like.",
                  "الأيام السبعة القادمة في منطقتك، وكمية الري المناسبة، وطبيعة كل شهر عادة.") + "</p>")
    where = st.selectbox(t("Your area", "منطقتك"), list(a.PLACES), format_func=a.place)
    d = a.forecast(where)
    near = "Jordan Valley" if "Valley" in where else "Amman"
    if d is None:
        a.note(t("The live forecast is not answering right now. The calculator below uses the usual weather for this month instead.",
                 "التوقعات المباشرة لا تستجيب الآن. الحاسبة أدناه تستخدم معدل هذا الشهر بدلاً منها."), "warn")
        n = normals(near)[1].loc[pd.Timestamp.today().month]
        et, rain = n["ET0_mm"] * 7 / 30.4, n["Rain_mm"] * 7 / 30.4
    else:
        for kind, text in a.weather_advice(d):
            a.note(text, kind)
        a.day_cards(d)
        et, rain = d["ET0_mm"].sum(), d["Rain_mm"].sum()
    st.write("")
    with st.container(border=True, key="card_water"):
        a.html(f'<p class="sect">{t("How much should I irrigate this week?", "كم أسقي هذا الأسبوع؟")}</p>')
        c = st.columns(3)
        crop = c[0].selectbox(t("Crop", "المحصول"), [x for x in a.crops() if x in KC], format_func=cr)
        area = c[1].number_input(t("Area (dunum)", "المساحة (دونم)"), 0.1, 10000.0, 1.0, 0.5)
        eff = c[2].selectbox(t("Irrigation method", "طريقة الري"), [0.9, 0.75, 0.6], format_func=lambda x: {
            0.9: t("Drip", "تنقيط"), 0.75: t("Sprinkler", "رشاشات"), 0.6: t("Surface channels", "ري سطحي")}[x])
        inside = st.toggle(t("Inside a greenhouse (rain does not count)", "داخل بيت بلاستيكي (لا يُحسب المطر)"))
        need = max(0, et * KC[crop] - (0 if inside else rain)) / eff  # 1 mm on 1 dunum = 1 m3
        a.html(f'''<div class="flow"><div><div class="l">{t("The crop needs", "حاجة المحصول")}</div><div class="v">{et * KC[crop]:.0f} {t("mm", "ملم")}</div></div>
            <div><div class="l">{t("Rain gives", "المطر يعطي")}</div><div class="v">{0 if inside else rain:.0f} {t("mm", "ملم")}</div></div>
            <div><div class="l">{t("Irrigate this week", "اسقِ هذا الأسبوع")}</div><div class="v">{need * area:,.0f} {t("m³", "م³")}</div><div class="s">{t(f"about {need * area / 7:,.1f} m³ a day", f"حوالي {need * area / 7:,.1f} م³ يومياً")}</div></div></div>''')
        a.html('<p class="hint" style="margin-top:10px">' + t(
            "For a fully grown crop in the open field; young plants need less, and a greenhouse usually needs less than this. Method: FAO-56. Method losses (10%, 25%, 40%) are typical values.",
            "لمحصول مكتمل النمو في حقل مكشوف. النباتات الصغيرة تحتاج أقل، والبيت البلاستيكي يحتاج عادة أقل من هذا. الطريقة: FAO-56. نسب الفاقد (10% و25% و40%) قيم نموذجية.") + "</p>")

    w, n = normals(near)
    years = f"{w['Date'].dt.year.min()}-{w['Date'].dt.year.max()}"
    a.html(f'<p class="sect">{t("What each month is usually like", "كيف يكون كل شهر عادة")}</p><p class="hint">' + t(
        f"{near}, average of {years}. Source: Open-Meteo and NASA POWER. Our history covers the Jordan Valley and Amman, so other areas show Amman.",
        f"{a.mkt(near)}، متوسط {years}. المصدر: Open-Meteo وNASA POWER. بياناتنا التاريخية تغطي الأغوار وعمّان، لذلك تظهر عمّان للمناطق الأخرى.") + "</p>")
    names = [month(pd.Timestamp(2026, i, 1), year=False) for i in n.index]
    l, r = st.columns(2)
    with l.container(border=True, key="card_temp"):
        a.html(f'<p class="sect">{t("Temperature (°C)", "الحرارة (°م)")}</p>')
        fig = go.Figure([go.Scatter(x=names, y=n["Temp_max_C"], name=t("Day", "النهار"), line=dict(color=a.ORANGE, width=2.5)),
                         go.Scatter(x=names, y=n["Temp_min_C"], name=t("Night", "الليل"), line=dict(color=a.BLUE, width=2.5))])
        a.chart(fig.update_traces(hovertemplate="%{x}: %{y:.0f}°<extra></extra>"), 290)
    with r.container(border=True, key="card_rain"):
        a.html(f'<p class="sect">{t("Rain and water lost to the air (mm)", "المطر والماء المفقود بالتبخر (ملم)")}</p>')
        fig = go.Figure([go.Bar(x=names, y=n["Rain_mm"], name=t("Rain", "المطر"), marker_color=a.BLUE),
                         go.Bar(x=names, y=n["ET0_mm"], name=t("Water lost", "الماء المفقود"), marker_color=a.ORANGE)])
        a.chart(fig.update_traces(hovertemplate="%{x}: %{y:.0f}<extra></extra>").update_layout(bargap=.3), 290)
    recent = a.shown("fact_weather_monthly")
    recent = recent[recent["Location"] == near]
    with st.container(border=True, key="card_past"):
        a.sect(t("Past weather, month by month", "الطقس السابق شهراً بشهر"), t(f"{near}, real records. Choose what to see.", f"{a.mkt(near)}، سجلات حقيقية. اختر ما تريد رؤيته."))
        what = {"Rain_mm": t("Rain (mm)", "المطر (ملم)"), "Temp_max_C": t("Day temperature (°C)", "حرارة النهار (°م)"), "Temp_min_C": t("Night temperature (°C)", "حرارة الليل (°م)"),
                "ET0_mm": t("Water lost (mm)", "الماء المفقود (ملم)"), "Humidity_pct": t("Humidity (%)", "الرطوبة (%)")}
        m = st.segmented_control("Measure", list(what), default="Rain_mm", format_func=what.get, required=True, label_visibility="collapsed", key="past_what") or "Rain_mm"
        a.year_table(recent, m, digits=0 if m.endswith(("mm", "pct")) else 1, key=f"w_{near}", average="sum" if m.endswith("mm") else "mean")
    a.download_row(recent.sort_values("Date"), f"Weather {near}", "weather")

    a.html(f'<p class="sect">{t("Would solar panels help?", "هل تفيد الألواح الشمسية؟")}</p>')
    with st.container(border=True, key="card_solar"):
        c = st.columns(2)
        size = c[0].slider(t("System size (kWp)", "حجم النظام (كيلوواط)"), 5, 100, 20, 5)
        price = c[1].number_input(t("Your electricity price (JOD per kWh)", "سعر الكهرباء عندك (دينار لكل كيلوواط ساعة)"), 0.0, 1.0, 0.12, 0.01)
        days = pd.Series([31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31], index=range(1, 13))
        kwh = (n["Solar_kWh_m2_day"] * days * size * 0.75).sum()
        a.kpis([("chart-line.png", t("Electricity made in a year", "الكهرباء المنتجة في السنة"), f"{kwh:,.0f} {t('kWh', 'كيلوواط ساعة')}", "", False),
                 ("cash.png", t("Worth about", "قيمتها حوالي"), a.jod(kwh * price), t("if you use all of it", "إذا استخدمتها كلها"), False)])
        a.html('<p class="hint">' + t("Sunlight comes from NASA POWER. The 75% system efficiency and the starting price of 0.12 JOD are assumptions: type the price from your own bill.",
                                       "بيانات الشمس من NASA POWER. كفاءة النظام 75% والسعر المبدئي 0.12 دينار افتراضات: اكتب السعر من فاتورتك.") + "</p>")
