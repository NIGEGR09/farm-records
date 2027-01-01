"""Data and Excel: look at and download every public table, download the farm's records, import an Excel file."""
import io
from datetime import date

import pandas as pd
import streamlit as st

import app_core as a
from app_core import cr, mkt, t
from views import warehouse
from views.farm import farm_tables

# table: (English name, Arabic name, English description, Arabic description, source, link)
SETS = {
    "fact_prices": ("Vegetable prices by market", "أسعار الخضار حسب السوق", "Monthly shop price per kg in 12 governorates, 6 crops.", "سعر المستهلك الشهري للكغم في 12 محافظة، 6 محاصيل.", "WFP (HDX)", "https://data.humdata.org/dataset/wfp-food-prices-for-jordan"),
    "fact_price_forecast": ("Price forecast", "توقعات الأسعار", "Real prices and our 12-month forecast, with the likely range.", "الأسعار الحقيقية وتوقعاتنا لمدة 12 شهراً مع المدى المحتمل.", "WFP + SARIMA", ""),
    "fact_farm_gate_price": ("Farm prices", "أسعار المزرعة", "Yearly price the farmer receives, 15 crops.", "السعر السنوي الذي يستلمه المزارع، 15 محصولاً.", "FAOSTAT", "https://www.fao.org/faostat/en/#data/PP"),
    "fact_retail_vs_farmgate": ("Shop price and farm price", "سعر المستهلك وسعر المزرعة", "The farmer's part of the shop price, by year.", "حصة المزارع من سعر المستهلك حسب السنة.", "FAOSTAT, WFP", ""),
    "fact_production": ("Crop production", "إنتاج المحاصيل", "Area, production and yield in Jordan since 1961.", "المساحة والإنتاج والإنتاجية في الأردن منذ 1961.", "FAOSTAT", "https://www.fao.org/faostat/en/#data/QCL"),
    "fact_yield_forecast": ("Yield forecast", "توقعات الإنتاجية", "Past yields and our forecast, 12 crops.", "الإنتاجية السابقة وتوقعاتنا، 12 محصولاً.", "FAOSTAT + ARIMA", ""),
    "fact_weather_monthly": ("Weather by month", "الطقس الشهري", "Temperature, rain, water loss, sunlight and humidity for the Jordan Valley and Amman.", "الحرارة والمطر والتبخر والشمس والرطوبة للأغوار وعمّان.", "Open-Meteo, NASA POWER", "https://open-meteo.com"),
    "fact_fertilizer": ("Fertilizer use", "استخدام الأسمدة", "Fertilizer used in Jordan by year.", "الأسمدة المستخدمة في الأردن حسب السنة.", "FAOSTAT", "https://www.fao.org/faostat/en/#data/RFN"),
    "fact_land_use": ("Farm land", "الأراضي الزراعية", "Cropland and other land types by year.", "الأراضي المزروعة وأنواع الأراضي حسب السنة.", "FAOSTAT", "https://www.fao.org/faostat/en/#data/RL"),
    "fact_cpi": ("Food price index", "مؤشر أسعار الغذاء", "How food and general prices changed (2015 = 100).", "تغير أسعار الغذاء والأسعار العامة (2015 = 100).", "FAOSTAT", "https://www.fao.org/faostat/en/#data/CP"),
    "fact_country_indicators": ("Country figures", "مؤشرات الأردن", "Farming's part of water use, jobs and the economy.", "حصة الزراعة من المياه والوظائف والاقتصاد.", "World Bank", "https://data.worldbank.org/country/jordan"),
    "model_accuracy": ("How good the forecasts are", "دقة التوقعات", "Test results of every forecast model.", "نتائج اختبار كل نموذج توقع.", "Our tests", ""),
}


# column headings on screen; downloads keep the original names
HEADS = {"Date": ("Month", "الشهر"), "Year": ("Year", "السنة"), "Crop": ("Crop", "المحصول"), "Market": ("Market", "السوق"), "Type": ("Type", "النوع"),
         "Price_JOD_per_kg": ("Price (JOD/kg)", "السعر (دينار/كغم)"), "Low_80": ("Likely lowest", "الأدنى المحتمل"), "High_80": ("Likely highest", "الأعلى المحتمل"),
         "Farm_gate_JOD_per_tonne": ("Farm price (JOD/tonne)", "سعر المزرعة (دينار/طن)"), "Farm_gate_JOD_per_kg": ("Farm price (JOD/kg)", "سعر المزرعة (دينار/كغم)"),
         "Retail_JOD_per_kg": ("Shop price (JOD/kg)", "سعر المستهلك (دينار/كغم)"), "Farm_share_of_retail_pct": ("Farmer's part (%)", "حصة المزارع (%)"),
         "Margin_JOD_per_kg": ("Difference (JOD/kg)", "الفرق (دينار/كغم)"), "Area_ha": ("Area (hectare)", "المساحة (هكتار)"), "Production_t": ("Production (tonnes)", "الإنتاج (طن)"),
         "Yield_kg_per_ha": ("Yield (kg/hectare)", "الإنتاجية (كغم/هكتار)"), "Location": ("Area", "المنطقة"), "Temp_max_C": ("Day (°C)", "النهار (°م)"),
         "Temp_min_C": ("Night (°C)", "الليل (°م)"), "Temp_mean_C": ("Average (°C)", "المعدل (°م)"), "Rain_mm": ("Rain (mm)", "المطر (ملم)"),
         "ET0_mm": ("Water lost (mm)", "التبخر (ملم)"), "Solar_kWh_m2_day": ("Sunlight (kWh/m² a day)", "الشمس (كيلوواط ساعة/م² يومياً)"), "Humidity_pct": ("Humidity (%)", "الرطوبة (%)"),
         "Data_source": ("Source", "المصدر"), "Nutrient": ("Nutrient", "العنصر"), "Use_tonnes": ("Used (tonnes)", "المستخدم (طن)"), "Use_kg_per_ha_cropland": ("Used (kg/hectare)", "المستخدم (كغم/هكتار)"),
         "Land_type": ("Land type", "نوع الأرض"), "Area_1000_ha": ("Area (1,000 hectares)", "المساحة (ألف هكتار)"), "Index_type": ("Index", "المؤشر"), "CPI_2015_100": ("Value (2015 = 100)", "القيمة (2015 = 100)"),
         "Indicator_Name": ("Figure", "المؤشر"), "Value": ("Value", "القيمة"), "Target": ("What is forecast", "ما يتم توقعه"), "Model": ("Model", "النموذج"), "Test_period": ("Tested on", "فترة الاختبار"),
         "MAPE_model_pct": ("Average error (%)", "متوسط الخطأ (%)"), "MAPE_simple_baseline_pct": ("Simple guess error (%)", "خطأ التخمين البسيط (%)"), "Baseline": ("Simple guess", "التخمين البسيط")}


def farm_sheets():
    sales, costs, harv = farm_tables()
    return {"Sales": sales, "Expenses": costs, "Harvests": harv, "Warehouse": warehouse.stock_export(a.stock()), "Stock movements": warehouse.moves_table()}


def public_sheets():
    about = pd.DataFrame([(v[0], v[2], v[4], v[5]) for v in SETS.values()], columns=["Sheet", "What it is", "Source", "Link"])
    return {"About": about, **{v[0]: a.public(k) for k, v in SETS.items()}}


@st.cache_data(ttl=3600, show_spinner=False)
def public_file():
    return a.to_excel(public_sheets())


def library():
    l, r = st.columns(2)
    with l.container(border=True, key="card_all"):
        a.sect(t("All public data in one Excel file", "كل البيانات العامة في ملف Excel واحد"),
               t(f"{len(SETS)} tables about Jordan: prices, forecasts, production, weather and more, with their sources.",
                 f"{len(SETS)} جدولاً عن الأردن: الأسعار والتوقعات والإنتاج والطقس وغيرها، مع مصادرها."))
        st.download_button(t("Download everything", "تنزيل الكل"), public_file, "Jordan vegetable data.xlsx", a.XLSX, type="primary",
                           icon=":material/download:", on_click="ignore")
    with r.container(border=True, key="card_mine"):
        a.sect(t("Your farm in one Excel file", "مزرعتك في ملف Excel واحد"),
               t("Your sales, expenses, harvests, warehouse and stock movements. Keep it as a backup.", "مبيعاتك ومصاريفك وحصادك ومستودعك وحركاته. احتفظ به كنسخة احتياطية."))
        st.download_button(t("Download my farm", "تنزيل مزرعتي"), lambda: a.to_excel(farm_sheets()), f"My farm {date.today()}.xlsx", a.XLSX, type="primary",
                           icon=":material/download:", on_click="ignore")
    with st.container(border=True, key="card_lib"):
        a.sect(t("Look through the data", "تصفح البيانات"))
        k = st.selectbox(t("Choose a table", "اختر جدولاً"), list(SETS), format_func=lambda x: SETS[x][1 if a.is_ar() else 0])
        en, ar, d_en, d_ar, src, url = SETS[k]
        df = a.public(k)
        src = f'<a href="{url}" target="_blank">{src}</a>' if url else src
        a.html(f'<p class="hint">{t(d_en, d_ar)} {t("Source", "المصدر")}: {src}</p>')
        c = st.columns(2)
        if "Crop" in df:
            pick = c[0].multiselect(t("Crops", "المحاصيل"), [x for x in a.crops() if x in set(df["Crop"])], format_func=cr, placeholder=t("All crops", "كل المحاصيل"))
            df = df[df["Crop"].isin(pick)] if pick else df
        when = df["Year"] if "Year" in df else df["Date"].dt.year if "Date" in df else None
        if when is not None and len(df) and when.min() < when.max():
            lo, hi = c[1].slider(t("Years", "السنوات"), int(when.min()), int(when.max()), (int(when.min()), int(when.max())), key=f"years_{k}")
            df = df[when.between(lo, hi)]
        show = df.drop(columns="Is_National", errors="ignore")
        if a.is_ar():
            if "Crop" in show:
                show["Crop"] = show["Crop"].map(cr)
            if "Market" in show:
                show["Market"] = show["Market"].map(mkt)
        st.dataframe(show, hide_index=True, width="stretch", height=360, column_config={
            **{k: t(*v) for k, v in HEADS.items()}, "Date": st.column_config.DateColumn(t(*HEADS["Date"]), format="MM/YYYY"),
            "Year": st.column_config.NumberColumn(t(*HEADS["Year"]), format="%d")})
        a.html('<p class="hint">' + t(f"{len(df):,} rows. The download has these same rows.", f"{len(df):,} صفاً. التنزيل يحتوي الصفوف نفسها.") + "</p>")
        a.download_row(df, en, f"lib_{k}")
    a.note(t("<b>What is missing:</b> published shop prices cover 6 crops and end in September 2026, yearly crop figures end in 2024, and our monthly weather history ends in December 2025. The 7-day weather on the first page is live.",
             "<b>ما ينقص:</b> أسعار المستهلك المنشورة تغطي 6 محاصيل وتنتهي في أيلول 2026، وأرقام المحاصيل السنوية تنتهي في 2024، وسجل الطقس الشهري ينتهي في كانون الأول 2025. أما طقس الأيام السبعة في الصفحة الأولى فهو مباشر."))


# ---------- import ----------
SHEETS = {
    "Sales": ["Date", "Crop", "Quantity (kg)", "Price (JOD per kg)", "Sold to", "Field", "Note"],
    "Expenses": ["Date", "Type", "Amount (JOD)", "Crop", "Field", "Note"],
    "Harvests": ["Date", "Crop", "Quantity (kg)", "Field", "Note"],
    "Warehouse": ["Item", "Type", "Unit", "Quantity", "Price for one (JOD)", "Minimum"],
}


def template():
    from openpyxl import load_workbook
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation
    lists = {"Crops": a.crops(), "Expense types": a.EXPENSE_TYPES, "Buyers": a.SALE_PLACES, "Warehouse types": warehouse.CATEGORIES, "Units": warehouse.UNITS}
    guide = pd.DataFrame({k: pd.Series(v) for k, v in lists.items()}).fillna("")
    wb = load_workbook(io.BytesIO(a.to_excel({**{k: pd.DataFrame(columns=v) for k, v in SHEETS.items()}, "Lists": guide})))
    col = {k: f"=Lists!${get_column_letter(i)}$2:${get_column_letter(i)}${len(v) + 1}" for i, (k, v) in enumerate(lists.items(), 1)}
    for sheet, head, src in [("Sales", "Crop", "Crops"), ("Sales", "Sold to", "Buyers"), ("Expenses", "Type", "Expense types"), ("Expenses", "Crop", "Crops"),
                             ("Harvests", "Crop", "Crops"), ("Warehouse", "Type", "Warehouse types"), ("Warehouse", "Unit", "Units")]:
        dv = DataValidation(type="list", formula1=col[src], allow_blank=True)
        L = get_column_letter(SHEETS[sheet].index(head) + 1)
        wb[sheet].add_data_validation(dv)
        dv.add(f"{L}2:{L}1000")
    for sheet in ("Sales", "Expenses", "Harvests"):
        for i in range(2, 1001):
            wb[sheet].cell(i, 1).number_format = "yyyy-mm-dd"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def read_file(file):
    """Check every row. Returns good rows per sheet and a list of problems in plain words."""
    good, bad = {k: [] for k in SHEETS}, []
    book = pd.read_excel(file, sheet_name=None, dtype=object)
    norm = lambda d: {str(k).strip().casefold(): k for k in d}
    crop = norm(a.crops()) | {v.casefold(): k for k, v in a.crop_names().items()}
    from farm_app_text import CATEGORY_AR, EXPENSE_AR, PLACE_AR, UNIT_AR
    both = lambda names, ar: norm(names) | {ar[n].casefold(): n for n in names if n in ar}
    etype, buyer = both(a.EXPENSE_TYPES, EXPENSE_AR), both(a.SALE_PLACES, PLACE_AR)
    wtype, units = both(warehouse.CATEGORIES, CATEGORY_AR), both(warehouse.UNITS, UNIT_AR)
    blank = lambda x: x is None or (not isinstance(x, str) and pd.isna(x)) or str(x).strip() == ""

    for sheet in [s for s in SHEETS if s in book]:
        df = book[sheet].dropna(how="all")
        gone = [c for c in SHEETS[sheet] if c not in df.columns]
        if gone:
            bad.append(t(f"{sheet}: column missing: {', '.join(gone)}", f"{sheet}: عمود ناقص: {', '.join(gone)}"))
            continue
        for i, row in df.iterrows():
            at = f"{sheet}, {t('row', 'صف')} {i + 2}: "
            err = []

            def text(c):
                return None if blank(row[c]) else str(row[c]).strip()[:200]

            def choice(c, options, need=True, default=None):
                v = text(c)
                if v is None and not need:
                    return default
                if v is None or v.casefold() not in options:
                    err.append(t(f"{c} is not in the list", f"{c} غير موجود في القائمة"))
                    return None
                return options[v.casefold()]

            def number(c, zero=False):
                v = pd.to_numeric(row[c], errors="coerce") if not blank(row[c]) else (0.0 if zero else None)
                if v is None or pd.isna(v) or v in (float("inf"), float("-inf")) or v < 0 or (v == 0 and not zero):
                    err.append(t(f"{c} must be a number above 0", f"{c} يجب أن يكون رقماً أكبر من صفر"))
                    return None
                return float(v)

            def day():
                v = row["Date"]
                d = pd.to_datetime(v, errors="coerce", dayfirst=not str(v)[:4].isdigit()) if not blank(v) and not isinstance(v, (int, float)) else pd.NaT
                if pd.isna(d) or d.date() > date.today() or d.year < 1990:
                    err.append(t("the date is missing, wrong or in the future", "التاريخ ناقص أو خاطئ أو في المستقبل"))
                    return None
                return d.date()

            if sheet == "Sales":
                rec = (day(), choice("Crop", crop), text("Field"), number("Quantity (kg)"), number("Price (JOD per kg)"), choice("Sold to", buyer, False, "Other"), text("Note"))
            elif sheet == "Expenses":
                rec = (day(), choice("Type", etype), choice("Crop", crop, False), text("Field"), number("Amount (JOD)"), text("Note"))
            elif sheet == "Harvests":
                rec = (day(), choice("Crop", crop), text("Field"), number("Quantity (kg)"), text("Note"))
            else:
                rec = (text("Item"), choice("Type", wtype), choice("Unit", units), number("Quantity", True), number("Price for one (JOD)", True), number("Minimum", True))
                if not rec[0]:
                    err.append(t("Item name is missing", "اسم المادة ناقص"))
            if err:
                bad.append(at + t("; ", "؛ ").join(err))
            else:
                good[sheet].append(rec)
    if not any(s in book for s in SHEETS):
        bad.append(t("This file does not have the template's sheets.", "هذا الملف لا يحتوي على صفحات القالب."))
    return good, bad


INSERT = {"Sales": ("farm_sales", "sale_date, crop, field, quantity_kg, price_jod_per_kg, sold_to, note"),
          "Expenses": ("farm_expenses", "expense_date, category, crop, field, amount_jod, note"),
          "Harvests": ("farm_harvests", "harvest_date, crop, field, quantity_kg, note")}


def split_known(good):
    """Leave out rows that are already saved, so importing the same file twice does not double them."""
    new, known = {}, 0
    for sheet, rows in good.items():
        if sheet == "Warehouse":
            have, keep = set(a.stock()["name"].str.casefold()), []
            for r in rows:
                if r[0].casefold() in have:
                    known += 1
                else:
                    have.add(r[0].casefold())
                    keep.append(r)
        else:
            table, cols = INSERT[sheet]
            saved = a.db().query(f"select {cols} from {table}")
            left = pd.Series([tuple(None if pd.isna(x) else x for x in r) for r in saved.itertuples(index=False, name=None)], dtype=object).value_counts().to_dict()
            keep = []
            for r in rows:
                if left.get(r, 0) > 0:
                    left[r] -= 1
                    known += 1
                else:
                    keep.append(r)
        new[sheet] = keep
    return new, known


def save(new):
    def work(d):
        for sheet, (table, cols) in INSERT.items():
            for r in new[sheet]:
                d.run(f"insert into {table} ({cols}) values ({','.join(['%s'] * len(r))})", r)
        for name, category, u, qty, price, low in new["Warehouse"]:
            i = warehouse.add_item(d, name, category, u, low)
            if qty > 0:
                warehouse.stock_in(d, i, date.today(), qty, price, "Already in the store")
    a.db().together(work)


def excel():
    label = {"Sales": t("Sales", "المبيعات"), "Expenses": t("Expenses", "المصاريف"), "Harvests": t("Harvests", "الحصاد"), "Warehouse": t("Warehouse", "المستودع")}
    with st.container(border=True, key="card_tpl"):
        a.sect(t("1. Get the Excel template", "1. نزّل قالب Excel"),
               t("It has one sheet each for sales, expenses, harvests and the warehouse, with drop-down lists. Fill only what you need.",
                 "فيه صفحة للمبيعات والمصاريف والحصاد والمستودع مع قوائم اختيار. املأ ما تحتاجه فقط."))
        st.download_button(t("Download the template", "تنزيل القالب"), template, "Farm template.xlsx", a.XLSX, icon=":material/download:", on_click="ignore")
    with st.container(border=True, key="card_up"):
        a.sect(t("2. Upload the filled file", "2. ارفع الملف بعد تعبئته"),
               t("You see what will be saved before anything is saved.", "سترى ما سيُحفظ قبل حفظ أي شيء."))
        if "import_done" in st.session_state:
            a.note(st.session_state.pop("import_done"))
        file = st.file_uploader("Excel", type=["xlsx"], label_visibility="collapsed", key=f"up_{st.session_state.get('up_n', 0)}")
        if not file:
            return
        try:
            good, bad = read_file(file)
        except Exception as e:
            print("Excel import error:", e)
            return a.note(t("This file could not be read. Use the template and save it as .xlsx.", "تعذرت قراءة الملف. استخدم القالب واحفظه بصيغة xlsx."), "bad")
        new, known = split_known(good)
        total = sum(map(len, new.values()))
        for sheet, rows in new.items():
            if rows:
                with st.expander(t(f"{label[sheet]}, new rows: {len(rows)}", f"{label[sheet]}: صفوف جديدة {len(rows)}"), expanded=True):
                    C = a.words()["cols"] | {k: a.words()["date"] for k in ("sale_date", "expense_date", "harvest_date")}
                    heads = [C[c] for c in INSERT[sheet][1].split(", ")] if sheet in INSERT else SHEETS[sheet]
                    st.dataframe(pd.DataFrame(rows, columns=heads).fillna(""), hide_index=True, width="stretch")
        if known:
            a.note(t(f"{known} rows are already saved and will be skipped.", f"{known} صفوف محفوظة مسبقاً وسيتم تجاوزها."))
        if bad:
            a.note(t(f"<b>{len(bad)} problems.</b> These rows will not be saved:<br>", f"<b>{len(bad)} مشاكل.</b> لن تُحفظ هذه الصفوف:<br>") + "<br>".join(map(a.esc, bad[:15])), "warn")
        if total and st.button(t(f"Save all ({total})", f"احفظ الكل ({total})"), type="primary"):
            save(new)
            st.session_state["import_done"] = t(f"Saved from your file: {total}.", f"تم الحفظ من ملفك: {total}.")
            st.session_state["up_n"] = st.session_state.get("up_n", 0) + 1
            st.rerun()


def show():
    tabs = {"down": t("Download data", "تنزيل البيانات"), "up": t("Import from Excel", "استيراد من Excel")}
    tab = st.segmented_control("Data", list(tabs), default="down", format_func=tabs.get, label_visibility="collapsed", key="data_tab") or "down"
    if tab == "down":
        library()
    elif a.can_edit():
        excel()
    else:
        a.ask_password("unlock_excel")
