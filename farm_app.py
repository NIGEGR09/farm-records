"""Farm Records app: prices, weather, crop planning, warehouse and farm money for vegetable farms in Jordan.

Opens with the project's public data (prices, forecasts, weather, production). The farm adds its own sales, expenses,
harvests and stock. Everything is saved in the Supabase database, so Power BI shows it after Refresh.

Run:  python -m streamlit run farm_app.py
"""
import psycopg2
import streamlit as st

import app_core as a
from app_core import t
from views import data, farm, home, planner, prices, warehouse, weather

st.set_page_config(page_title="Farm Records", page_icon=str(a.ASSETS / "plant-2.png"), layout="wide")
st.session_state.setdefault("lang", "en")
a.css()
T = a.words()

if not a.secret("db_url"):  # first run on a new computer
    a.lang_button()
    a.topbar(T["setup_sub"])
    with st.container(border=True, key="card_setup"):
        a.sect(T["paste"], T["paste_hint"])
        link = st.text_input("Supabase link", type="password", placeholder="postgresql://postgres.xxxx:...", label_visibility="collapsed")
        if st.button(T["save_connect"], type="primary") and link:
            try:
                psycopg2.connect(**a.parse_link(link)).close()
                a.SECRETS.parent.mkdir(exist_ok=True)
                a.SECRETS.write_text(f'db_url = "{link.strip().strip(chr(34))}"\n', encoding="utf-8")
                st.rerun()
            except Exception as e:
                st.error(f"{T['no_connect']}: {e}")
    st.stop()

head, lang = st.columns([8, 1], vertical_alignment="center")
with head:
    a.topbar(T["sub"])
with lang:
    a.lang_button()
try:
    a.db().alive()
    a.crops()
except Exception as e:
    print("Database connection error:", e)  # details go to the log, not to visitors
    st.error(t("The database did not answer. Wait a minute and reload the page.", "قاعدة البيانات لم تستجب. انتظر دقيقة ثم أعد تحميل الصفحة."))
    st.stop()

PAGES = {
    "home": (t("🏠 Today", "🏠 اليوم"), home.show),
    "prices": (t("📈 Market prices", "📈 أسعار السوق"), prices.show),
    "weather": (t("🌦️ Weather and water", "🌦️ الطقس والمياه"), weather.show),
    "planner": (t("🌱 Crop planner", "🌱 تخطيط المحاصيل"), planner.show),
    "store": (t("📦 Warehouse", "📦 المستودع"), warehouse.show),
    "money": (t("💰 My profit", "💰 أرباحي"), farm.dashboard),
    "add": (t("➕ Add record", "➕ إضافة سجل"), farm.add),
    "records": (t("📋 Records", "📋 السجلات"), farm.records),
    "data": (t("📥 Data and Excel", "📥 البيانات و Excel"), data.show),
}
st.session_state.setdefault("page", "home")
page = st.segmented_control("Page", list(PAGES), format_func=lambda k: PAGES[k][0], label_visibility="collapsed", key="page")
page = st.session_state["shown"] = page or st.session_state.get("shown", "home")  # clicking the open page keeps it open
st.fragment(PAGES[page][1])()  # clicks inside a page redraw that page only, which is much faster
