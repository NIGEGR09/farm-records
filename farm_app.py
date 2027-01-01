"""Farm Records app: prices, weather, crop planning, warehouse and farm money for vegetable farms in Jordan.

Opens with the project's public data (prices, forecasts, weather, production). The farm adds its own sales, expenses,
harvests and stock. Everything is saved in the Supabase database, so Power BI shows it after Refresh.

Run:  python -m streamlit run farm_app.py
"""
import sys
from pathlib import Path

import psycopg2
import streamlit as st

# After an update the online server can keep old copies of the other files in memory. If any file changed, load them all again.
_here = Path(__file__).parent
_stamp = max(f.stat().st_mtime_ns for f in [*_here.glob("*.py"), *_here.glob("views/*.py")])
if "app_core" in sys.modules and getattr(sys.modules["app_core"], "STAMP", None) != _stamp:
    for _m in [m for m in sys.modules if m in ("app_core", "farm_app_text", "farm_app_tables") or m.split(".")[0] == "views"]:
        del sys.modules[_m]
    st.cache_resource.clear()
    st.cache_data.clear()

import app_core as a
from app_core import t
from views import data, farm, home, planner, prices, warehouse, weather

a.STAMP = _stamp
st.set_page_config(page_title="Farm Records", page_icon=str(a.ASSETS / "plant-2.png"), layout="wide")
st.session_state.setdefault("lang", "en")
st.session_state.setdefault("dark", st.query_params.get("mode") == "dark")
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

with st.container(key="top"):
    a.topbar(T["sub"])
    with st.container(horizontal=True, key="tools"):
        a.dark_button()
        a.lang_button()
try:
    a.db().alive()
    a.crops()
except Exception as e:
    print("Database connection error:", e)  # details go to the log, not to visitors
    st.error(t("The database did not answer. Wait a minute and reload the page.", "قاعدة البيانات لم تستجب. انتظر دقيقة ثم أعد تحميل الصفحة."))
    st.stop()

PAGES = {
    "home": (t(":material/home: Today", ":material/home: اليوم"), home.show),
    "prices": (t(":material/trending_up: Market prices", ":material/trending_up: أسعار السوق"), prices.show),
    "weather": (t(":material/partly_cloudy_day: Weather and water", ":material/partly_cloudy_day: الطقس والمياه"), weather.show),
    "planner": (t(":material/potted_plant: Crop planner", ":material/potted_plant: تخطيط المحاصيل"), planner.show),
    "store": (t(":material/inventory_2: Warehouse", ":material/inventory_2: المستودع"), warehouse.show),
    "money": (t(":material/payments: My profit", ":material/payments: أرباحي"), farm.dashboard),
    "add": (t(":material/add_circle: Add record", ":material/add_circle: إضافة سجل"), farm.add),
    "records": (t(":material/list_alt: Records", ":material/list_alt: السجلات"), farm.records),
    "data": (t(":material/download: Data and Excel", ":material/download: البيانات و Excel"), data.show),
}
st.session_state.setdefault("page", "home")
page = st.segmented_control("Page", list(PAGES), format_func=lambda k: PAGES[k][0], required=True, label_visibility="collapsed", key="page")
page = st.session_state["shown"] = page or st.session_state.get("shown", "home")  # clicking the open page keeps it open
st.fragment(PAGES[page][1])()  # clicks inside a page redraw that page only, which is much faster
