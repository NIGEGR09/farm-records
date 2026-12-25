"""Farm Records app: the farmer enters sales, expenses and harvests.

Records are saved in the Supabase database, so the Power BI dashboard shows them after Refresh
(page "My Farm Records"). The app also shows the farm's profit and the price forecast from 2_forecast.py.

Run:  python -m streamlit run farm_app.py
"""
import base64
import hmac
from datetime import date
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import psycopg2
import streamlit as st

from farm_app_tables import TABLES_SQL  # the 3 record tables
from farm_app_text import TEXT, EXPENSE_AR, PLACE_AR, MONTH_AR  # English / Arabic words

HERE = Path(__file__).parent
ASSETS = HERE / "assets"
SECRETS = HERE / ".streamlit" / "secrets.toml"
GREEN, DARK, GOLD, TEAL, RED, BROWN = "#2E7D32", "#1B5E20", "#F9A825", "#1B9AAA", "#C0392B", "#8D6E63"
EXPENSE_TYPES = ["Seeds and seedlings", "Fertilizer", "Pesticides", "Irrigation water", "Electricity",
                 "Fuel", "Workers", "Plastic and greenhouse", "Transport", "Packaging", "Rent", "Other"]
SALE_PLACES = ["Central market (Amman)", "Local market", "Trader at the farm", "Export", "Other"]

st.set_page_config(page_title="Farm Records", page_icon=str(ASSETS / "plant-2.png"), layout="wide")


# ---------- language (English / Arabic). Saved values stay English so Power BI keeps working ----------
if "lang" not in st.session_state:
    st.session_state.lang = "en"
AR = st.session_state.lang == "ar"
T = TEXT[st.session_state.lang]
CROP_AR = {}


def cr(name):  # crop name on screen
    return CROP_AR.get(name, name) if AR else name


def ex(name):  # expense type on screen
    return EXPENSE_AR.get(name, name) if AR else name


def pl(name):  # buyer on screen
    return PLACE_AR.get(name, name) if AR else name


def mon_name(d):  # "Sep 2026" or "أيلول 2026"
    return f"{MONTH_AR[d.month - 1]} {d.year}" if AR else f"{d:%b %Y}"


def lang_button():
    if st.button(T["lang"], key="lang_btn"):
        st.session_state.lang = "en" if AR else "ar"
        st.rerun()


# ---------- look and feel (same style as the Power BI dashboard) ----------
@st.cache_data
def b64(name):
    return base64.b64encode((ASSETS / name).read_bytes()).decode()


RTL = """
.block-container, .stApp { direction: rtl; }
html, body, [class*="css"], .stMarkdown, button, input, select, textarea, .kpi, .topbar { font-family: 'Cairo', 'Segoe UI', sans-serif !important; }
.kpi, .topbar, .callout, .hint, .sect, label, p { text-align: right; }
.callout { border-left: none; border-right: 5px solid #2E7D32; }
.js-plotly-plot, [data-testid="stDataFrame"], input[type="text"][placeholder^="postgresql"] { direction: ltr; }
""" if AR else ""

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@400;500;600;700&family=Cairo:wght@400;500;600;700&display=swap');
html, body, [class*="css"], .stMarkdown, .stText, button, input, select, textarea {{ font-family: 'Poppins', 'Cairo', 'Segoe UI', sans-serif; }}
.stApp {{ background: linear-gradient(rgba(246,250,240,.55), rgba(246,250,240,.55)),
          url("data:image/jpeg;base64,{b64('farm-header.jpg')}") center bottom / cover fixed; }}
header[data-testid="stHeader"], footer, #MainMenu {{ display: none; }}
.block-container {{ max-width: 1240px; padding-top: 1.6rem; padding-bottom: 3rem; }}
[class*="st-key-card"] {{ background: rgba(255,255,255,.88); border-radius: 18px !important;
          border: 1px solid rgba(46,125,50,.12) !important; box-shadow: 0 6px 22px rgba(27,94,32,.08); }}
.topbar {{ display:flex; align-items:center; gap:16px; background: rgba(255,255,255,.9); border-radius: 20px;
          padding: 14px 22px; box-shadow: 0 6px 22px rgba(27,94,32,.10); margin-bottom: 14px; }}
.topbar img {{ width: 54px; height: 54px; }}
.topbar .t1 {{ font-size: 28px; font-weight: 700; color: {DARK}; margin: 0; padding: 0; line-height: 1.1; }}
.topbar p {{ margin: 2px 0 0; color: #4E6B52; font-size: 14px; }}
.kpi {{ display:flex; align-items:center; gap:14px; background: rgba(255,255,255,.92); border-radius: 18px;
        padding: 16px 18px; box-shadow: 0 6px 22px rgba(27,94,32,.08); border: 1px solid rgba(46,125,50,.12); height: 100%; }}
.kpi img {{ width: 52px; height: 52px; flex: none; }}
.kpi .l {{ font-size: 13px; color: #4E6B52; }}
.kpi .v {{ font-size: 26px; font-weight: 700; color: {DARK}; line-height: 1.15; }}
.kpi .s {{ font-size: 12px; color: #6B7F6E; }}
.kpi.red .v {{ color: {RED}; }}
.sect {{ font-size: 17px; font-weight: 600; color: {DARK}; margin: 0 0 4px; }}
.hint {{ font-size: 13px; color: #6B7F6E; margin: 0 0 6px; }}
.empty {{ text-align:center; padding: 34px 10px; color:#4E6B52; }}
.empty img {{ width: 72px; opacity: .9; }}
.callout {{ background: #EAF4E1; border-left: 5px solid {GREEN}; border-radius: 12px; padding: 12px 16px; color: #23402A; font-size: 14px; }}
div[data-testid="stSegmentedControl"] button, div[data-testid="stButtonGroup"] button {{ border-radius: 999px !important; font-weight: 500; }}
.stButton > button[kind="primary"], .stFormSubmitButton > button {{ border-radius: 12px; padding: 0.55rem 1.6rem; font-weight: 600; }}
[data-testid="stForm"] {{ border: none; padding: 0; }}
.st-key-lang_btn button {{ border-radius: 999px; font-weight: 600; float: {'left' if AR else 'right'}; }}
{RTL}
</style>
""".replace("{RTL}", RTL), unsafe_allow_html=True)


def kpi(col, icon, label, value, sub="", red=False):
    col.markdown(f'<div class="kpi{" red" if red else ""}"><img src="data:image/png;base64,{b64(icon)}">'
                 f'<div><div class="l">{label}</div><div class="v">{value}</div><div class="s">{sub}</div></div></div>',
                 unsafe_allow_html=True)


def empty(text):
    st.markdown(f'<div class="empty"><img src="data:image/png;base64,{b64("seeding.png")}"><p>{text}</p></div>',
                unsafe_allow_html=True)


def style(fig, h=320):
    fig.update_layout(height=h, margin=dict(l=8, r=8, t=8, b=8), paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", font=dict(family="Poppins, Segoe UI", color="#2F4733", size=12),
                      legend=dict(orientation="h", y=1.08, x=0), hoverlabel=dict(bgcolor="white"))
    fig.update_xaxes(showgrid=False, linecolor="#CFE0C8")
    fig.update_yaxes(gridcolor="#E5EFDF", zeroline=False)
    return fig


# ---------- database connection ----------
def parse_link(url):
    """postgresql://USER:PASSWORD@HOST:PORT/DB -> parts (works with symbols in the password)."""
    rest = url.strip().strip('"').split("://", 1)[1]
    login, server = rest.rsplit("@", 1)
    user, password = login.split(":", 1)
    hostport, _, db = server.partition("/")
    host, _, port = hostport.partition(":")
    return dict(host=host, port=port or "5432", dbname=(db.split("?")[0] or "postgres"),
                user=user, password=password.strip("[]"), sslmode="require")


def topbar(sub):
    st.markdown(f'<div class="topbar"><img src="data:image/png;base64,{b64("plant-2.png")}">'
                f'<div><div class="t1">{T["title"]}</div><p>{sub}</p></div></div>', unsafe_allow_html=True)


def secret(name):
    """Read a setting from .streamlit/secrets.toml (laptop) or the Secrets box (Streamlit Cloud)."""
    try:
        return st.secrets.get(name, "")
    except FileNotFoundError:  # no secrets saved yet
        return ""


if not secret("db_url"):
    lang_button()
    topbar(T["setup_sub"])
    with st.container(border=True, key="card1"):
        st.markdown(f'<p class="sect">{T["paste"]}</p><p class="hint">{T["paste_hint"]}</p>', unsafe_allow_html=True)
        link = st.text_input("Supabase link", type="password", placeholder="postgresql://postgres.xxxx:...", label_visibility="collapsed")
        if st.button(T["save_connect"], type="primary") and link:
            try:
                psycopg2.connect(**parse_link(link)).close()
                SECRETS.parent.mkdir(exist_ok=True)
                SECRETS.write_text(f'db_url = "{link.strip().strip(chr(34))}"\n', encoding="utf-8")
                st.rerun()
            except Exception as e:
                st.error(f"{T['no_connect']}: {e}")
    st.stop()


@st.cache_resource
def connect(url):
    conn = psycopg2.connect(**parse_link(url))
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute(TABLES_SQL)  # creates the 3 record tables the first time
    return conn


try:
    conn = connect(secret("db_url"))
    conn.cursor().execute("select 1")
except Exception as e:
    st.cache_resource.clear()
    print("Supabase connection error:", e)  # details go to the log, not to visitors
    st.error(T["no_connect"] + " (Supabase)")
    st.stop()


def query(sql, params=None):
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return pd.DataFrame(cur.fetchall(), columns=[c[0] for c in cur.description])


def run(sql, params):
    with conn.cursor() as cur:
        cur.execute(sql, params)


# ---------- who can edit: with edit_password set, visitors can look but not add or delete ----------
def can_edit():
    return not secret("edit_password") or st.session_state.get("editor", False)


def ask_password():
    with st.container(border=True, key="card11"):
        with st.form("unlock", border=False):
            st.markdown(f'<p class="sect">{T["view_only"]}</p><p class="hint">{T["view_hint"]}</p>', unsafe_allow_html=True)
            typed = st.text_input(T["password"], type="password")
            if st.form_submit_button(T["unlock"], type="primary"):
                if hmac.compare_digest(typed.encode(), str(secret("edit_password")).encode()):
                    st.session_state.editor = True
                    st.rerun()
                st.error(T["wrong_password"])


dim = query('select "Crop", "Crop_AR" from public.dim_crop')
crops = dim["Crop"].tolist()
CROP_AR.update(dict(zip(dim["Crop"], dim["Crop_AR"])))

# ---------- header and navigation ----------
topbar(T["sub"])
nav_col, lang_col = st.columns([5, 1], vertical_alignment="center")
with lang_col:
    lang_button()
page = nav_col.segmented_control("Page", [0, 1, 2, 3], format_func=lambda i: T["nav"][i], default=0,
                                 label_visibility="collapsed", key="page")
page = 0 if page is None else page
st.write("")

# ---------- page: dashboard ----------
if page == 0:
    sales = query("select sale_date, crop, quantity_kg, revenue_jod, sold_to from farm_sales")
    costs = query("select expense_date, category, coalesce(crop,'Whole farm') as crop, amount_jod from farm_expenses")
    harv = query("select harvest_date, crop, quantity_kg from farm_harvests")
    if sales.empty and costs.empty and harv.empty:
        with st.container(border=True, key="card2"):
            empty(T["no_records"])
        st.stop()
    years = sorted({d.year for d in pd.concat([sales["sale_date"], costs["expense_date"], harv["harvest_date"]])}, reverse=True)
    year = st.segmented_control("Year", ["all"] + years, default="all", label_visibility="collapsed",
                                format_func=lambda y: T["all_years"] if y == "all" else str(y)) or "all"
    if year != "all":
        sales = sales[pd.to_datetime(sales["sale_date"]).dt.year == year]
        costs = costs[pd.to_datetime(costs["expense_date"]).dt.year == year]
        harv = harv[pd.to_datetime(harv["harvest_date"]).dt.year == year]
    rev, exp = float(sales["revenue_jod"].sum()), float(costs["amount_jod"].sum())
    profit = rev - exp
    c = st.columns(4)
    J, KG = T["jod"], ("كغم" if AR else "kg")
    kpi(c[0], "cash.png", T["sales"], f"{rev:,.0f} {J}", T["n_sales"].format(len(sales)))
    kpi(c[1], "receipt.png", T["expenses"], f"{exp:,.0f} {J}", T["n_exp"].format(len(costs)))
    kpi(c[2], "pig-money.png", T["profit"], f"{profit:,.0f} {J}", T["margin"].format(profit / rev) if rev else "", red=profit < 0)
    kpi(c[3], "seeding.png", T["harvested"], f"{harv['quantity_kg'].sum():,.0f} {KG}", T["n_crops"].format(harv['crop'].nunique()))
    st.write("")

    left, right = st.columns([3, 2])
    with left.container(border=True, key="card3"):
        st.markdown(f'<p class="sect">{T["by_crop"]}</p>', unsafe_allow_html=True)
        by = pd.DataFrame({"Sales": sales.groupby("crop")["revenue_jod"].sum(),
                           "Expenses": costs[costs["crop"] != "Whole farm"].groupby("crop")["amount_jod"].sum()}).fillna(0)
        if by.empty:
            empty(T["no_crop"])
        else:
            by = by.sort_values("Sales", ascending=False)
            xs = [cr(x) for x in by.index]
            fig = go.Figure([go.Bar(name=T["sales"], x=xs, y=by["Sales"], marker_color=GREEN),
                             go.Bar(name=T["expenses"], x=xs, y=by["Expenses"], marker_color=GOLD)])
            fig.update_traces(marker_line_width=0, hovertemplate="%{x}: %{y:,.0f} " + T["jod"] + "<extra></extra>")
            st.plotly_chart(style(fig).update_layout(barmode="group", bargap=.35), width="stretch")
            st.markdown(f'<p class="hint">{T["whole_hint"]}</p>', unsafe_allow_html=True)
    with right.container(border=True, key="card4"):
        st.markdown(f'<p class="sect">{T["money"]}</p>', unsafe_allow_html=True)
        if costs.empty:
            empty(T["no_exp"])
        else:
            cat = costs.groupby("category")["amount_jod"].sum().sort_values(ascending=False)
            fig = go.Figure(go.Pie(labels=[ex(x) for x in cat.index], values=cat.values, hole=.62, sort=False,
                                   marker=dict(colors=[GREEN, GOLD, TEAL, RED, "#6C5B7B", BROWN, "#4C9F70", "#355070"] * 2),
                                   textinfo="percent", hovertemplate="%{label}: %{value:,.0f} " + T["jod"] + "<extra></extra>"))
            fig.add_annotation(text=f"<b>{exp:,.0f}</b><br>{T['jod']}", showarrow=False, font=dict(size=16, color=DARK))
            st.plotly_chart(style(fig).update_layout(showlegend=True, legend=dict(orientation="v", y=.5, x=1.02)), width="stretch")

    with st.container(border=True, key="card5"):
        st.markdown(f'<p class="sect">{T["monthly"]}</p>', unsafe_allow_html=True)
        mon = lambda df, d, v: df.assign(m=pd.to_datetime(df[d]).dt.to_period("M").dt.to_timestamp()).groupby("m")[v].sum()
        mm = pd.DataFrame({"Sales": mon(sales, "sale_date", "revenue_jod"), "Expenses": mon(costs, "expense_date", "amount_jod")}).fillna(0).sort_index()
        fig = go.Figure([go.Bar(name=T["sales"], x=mm.index, y=mm["Sales"], marker_color=GREEN),
                         go.Bar(name=T["expenses"], x=mm.index, y=mm["Expenses"], marker_color=GOLD),
                         go.Scatter(name="Profit", x=mm.index, y=(mm["Sales"] - mm["Expenses"]).cumsum(), mode="lines+markers",
                                    line=dict(color=DARK, width=3), yaxis="y")])
        fig.update_traces(hovertemplate="%{x|%m/%Y}: %{y:,.0f} " + T["jod"] + "<extra></extra>")
        fig.data[2].name = T["profit_so_far"]
        st.plotly_chart(style(fig, 300).update_layout(barmode="group", bargap=.4, xaxis=dict(tickformat="%m/%Y" if AR else "%b %Y")), width="stretch")

# ---------- page: add record ----------
elif page == 1 and not can_edit():
    ask_password()
elif page == 1:
    left, right = st.columns([3, 2])
    with left.container(border=True, key="card6"):
        kind = st.segmented_control("Type", ["Sale", "Expense", "Harvest"], default="Sale", key="kind",
                                    format_func=lambda k: T["kinds"][["Sale", "Expense", "Harvest"].index(k)],
                                    label_visibility="collapsed") or "Sale"
        with st.form("add", clear_on_submit=True, border=False):
            c1, c2 = st.columns(2)
            when = c1.date_input(T["date"], value=date.today(), max_value=date.today(), format="DD/MM/YYYY")
            if kind == "Sale":
                crop = c2.selectbox(T["crop"], crops, format_func=cr)
                c3, c4 = st.columns(2)
                qty = c3.number_input(T["qty_sold"], min_value=0.0, step=10.0, format="%.0f")
                price = c4.number_input(T["price"], min_value=0.0, step=0.05, format="%.3f")
                c5, c6 = st.columns(2)
                sold_to = c5.selectbox(T["sold_to"], SALE_PLACES, format_func=pl)
                field = c6.text_input(T["field"], placeholder=T["optional"])
            elif kind == "Expense":
                category = c2.selectbox(T["exp_type"], EXPENSE_TYPES, format_func=ex)
                c3, c4 = st.columns(2)
                amount = c3.number_input(T["amount"], min_value=0.0, step=5.0, format="%.2f")
                crop = c4.selectbox(T["for_crop"], ["Whole farm"] + crops,
                                    format_func=lambda x: T["whole"] if x == "Whole farm" else cr(x))
                field = st.text_input(T["field"], placeholder=T["optional"])
            else:
                crop = c2.selectbox(T["crop"], crops, format_func=cr)
                c3, c4 = st.columns(2)
                qty = c3.number_input(T["qty_harv"], min_value=0.0, step=10.0, format="%.0f")
                field = c4.text_input(T["field"], placeholder=T["optional"])
            note = st.text_input(T["note"], placeholder=T["optional"])
            if st.form_submit_button(T["save"], type="primary"):
                if kind == "Sale" and qty > 0 and price > 0:
                    run("insert into farm_sales (sale_date, crop, field, quantity_kg, price_jod_per_kg, sold_to, note) "
                        "values (%s,%s,%s,%s,%s,%s,%s)", (when, crop, field or None, qty, price, sold_to, note or None))
                    st.toast(T["saved_sale"].format(qty, cr(crop), qty * price), icon="✅")
                elif kind == "Expense" and amount > 0:
                    run("insert into farm_expenses (expense_date, category, crop, field, amount_jod, note) values (%s,%s,%s,%s,%s,%s)",
                        (when, category, None if crop == "Whole farm" else crop, field or None, amount, note or None))
                    st.toast(T["saved_exp"].format(ex(category), amount), icon="✅")
                elif kind == "Harvest" and qty > 0:
                    run("insert into farm_harvests (harvest_date, crop, field, quantity_kg, note) values (%s,%s,%s,%s,%s)",
                        (when, crop, field or None, qty, note or None))
                    st.toast(T["saved_harv"].format(qty, cr(crop)), icon="✅")
                else:
                    st.warning(T["fill"])
    with right.container(border=True, key="card7"):
        st.markdown(f'<p class="sect">{T["latest"]}</p>', unsafe_allow_html=True)
        recent = query("""select * from (
            select 'sale' k, sale_date d, crop a, quantity_kg q, revenue_jod jod, created_at from farm_sales
            union all select 'expense', expense_date, category, null::double precision, -amount_jod, created_at from farm_expenses
            union all select 'harvest', harvest_date, crop, quantity_kg, null::double precision, created_at from farm_harvests
            ) r order by created_at desc limit 8""")
        if recent.empty:
            empty(T["latest_empty"])
        else:
            KG = "كغم" if AR else "kg"
            def what(r):
                if r.k == "sale":
                    return f"💰 {cr(r.a)}، {r.q:,.0f} {KG}" if AR else f"💰 {r.a}, {r.q:,.0f} kg"
                if r.k == "expense":
                    return f"🧾 {ex(r.a)}"
                return f"🌾 {T['harvest_word']} {cr(r.a)}، {r.q:,.0f} {KG}" if AR else f"🌾 {r.a} harvest, {r.q:,.0f} kg"
            show = pd.DataFrame({"d": recent["d"], "what": [what(r) for r in recent.itertuples()],
                                 "jod": [f"{v:,.0f}" if pd.notna(v) else "" for v in recent["jod"]]})
            st.dataframe(show, hide_index=True, width="stretch",
                         column_config={"d": st.column_config.DateColumn(T["date"], format="DD/MM/YYYY"),
                                        "what": T["record"], "jod": T["jod"]})

# ---------- page: market prices ----------
elif page == 2:
    fc = query('select "Date", "Crop", "Type", "Price_JOD_per_kg", "Low_80", "High_80" from public.fact_price_forecast')
    if fc.empty:
        with st.container(border=True, key="card8"):
            empty(T["no_fc"])
        st.stop()
    order = [c for c in crops if c in set(fc["Crop"])]
    crop = st.segmented_control("Crop", order, default=order[0], format_func=cr, label_visibility="collapsed") or order[0]
    f = fc[fc["Crop"] == crop].assign(Date=lambda d: pd.to_datetime(d["Date"]))
    act, fut = f[f["Type"] == "Actual"].sort_values("Date"), f[f["Type"] == "Forecast"].sort_values("Date")
    last, nxt = act.iloc[-1], fut.iloc[0]
    best, low = fut.loc[fut["Price_JOD_per_kg"].idxmax()], fut.loc[fut["Price_JOD_per_kg"].idxmin()]
    c = st.columns(4)
    J = T["jod"]
    kpi(c[0], "tag.png", T["price_now"].format(mon_name(last["Date"])), f"{last['Price_JOD_per_kg']:.2f} {J}", T["per_kg"])
    kpi(c[1], "trending-up.png", T["fc_month"].format(mon_name(nxt["Date"])), f"{nxt['Price_JOD_per_kg']:.2f} {J}",
        T["vs_now"].format(nxt['Price_JOD_per_kg'] - last['Price_JOD_per_kg']))
    kpi(c[2], "calendar-stats.png", T["best"], mon_name(best["Date"]), T["about"].format(best['Price_JOD_per_kg']))
    kpi(c[3], "chart-line.png", T["lowest"], mon_name(low["Date"]), T["about"].format(low['Price_JOD_per_kg']))
    st.write("")
    with st.container(border=True, key="card9"):
        st.markdown(f'<p class="sect">{T["chart_title"].format(cr(crop))}</p>', unsafe_allow_html=True)
        a = act[act["Date"] > act["Date"].max() - pd.DateOffset(years=3)]
        fd = pd.concat([act.tail(1), fut])
        fig = go.Figure([
            go.Scatter(x=list(fut["Date"]) + list(fut["Date"][::-1]), y=list(fut["High_80"]) + list(fut["Low_80"][::-1]),
                       fill="toself", fillcolor="rgba(249,168,37,.22)", line=dict(width=0), name=T["range"], hoverinfo="skip"),
            go.Scatter(x=a["Date"], y=a["Price_JOD_per_kg"], name=T["actual"], line=dict(color=GREEN, width=3),
                       hovertemplate="%{x|%m/%Y}: %{y:.2f}<extra></extra>"),
            go.Scatter(x=fd["Date"], y=fd["Price_JOD_per_kg"], name=T["forecast"], line=dict(color="#E65100", width=3, dash="dot"),
                       mode="lines+markers", hovertemplate="%{x|%m/%Y}: %{y:.2f}<extra></extra>")])
        st.plotly_chart(style(fig, 360).update_layout(xaxis=dict(tickformat="%m/%Y" if AR else "%b %Y"), yaxis=dict(title=T["jod_kg"])), width="stretch")
        acc = query('select "MAPE_model_pct", "MAPE_simple_baseline_pct" from public.model_accuracy where "Crop"=%s and "Target"=%s',
                    (crop, "Retail price"))
        if not acc.empty:
            m, b = acc.iloc[0]
            better = T["better"] if m < b else T["not_better"]
            st.markdown(f'<div class="callout">{T["callout"].format(m, better, b)}</div>', unsafe_allow_html=True)

# ---------- page: records ----------
else:
    which = st.segmented_control("Show", [0, 1, 2], default=0, format_func=lambda i: T["shows"][i],
                                 label_visibility="collapsed", key="which")
    which = 0 if which is None else which
    table, dcol = [("farm_sales", "sale_date"), ("farm_expenses", "expense_date"), ("farm_harvests", "harvest_date")][which]
    df = query(f"select * from {table} order by {dcol} desc, id desc").drop(columns="created_at")
    with st.container(border=True, key="card10"):
        if df.empty:
            empty(T["no_records"])
        else:
            C = T["cols"]
            show = df.copy()
            for col in ("field", "note", "sold_to"):
                if col in show:
                    show[col] = show[col].fillna("")
            if "crop" in show:
                show["crop"] = show["crop"].map(lambda x: cr(x) if x else (T["whole"] if table == "farm_expenses" else x))
            if "category" in show:
                show["category"] = show["category"].map(ex)
            if "sold_to" in show:
                show["sold_to"] = show["sold_to"].map(lambda x: pl(x) if x else x)
            st.dataframe(show, hide_index=True, width="stretch", height=min(420, 40 + 35 * len(df)), column_config={
                dcol: st.column_config.DateColumn(C["date"], format="DD/MM/YYYY"), "id": st.column_config.NumberColumn(C["id"], width="small"),
                "quantity_kg": st.column_config.NumberColumn(C["quantity_kg"], format="%.0f"),
                "price_jod_per_kg": st.column_config.NumberColumn(C["price_jod_per_kg"], format="%.3f"),
                "revenue_jod": st.column_config.NumberColumn(C["revenue_jod"], format="%.2f"),
                "amount_jod": st.column_config.NumberColumn(C["amount_jod"], format="%.2f"),
                "crop": C["crop"], "field": C["field"], "sold_to": C["sold_to"], "note": C["note"], "category": C["category"]})
            if can_edit():
                c1, c2, _ = st.columns([1, 1, 3])
                rid = c1.selectbox(T["wrong"], df["id"].tolist())
                c2.write(""); c2.write("")
                if c2.button(T["delete"]):
                    run(f"delete from {table} where id = %s", (int(rid),))
                    st.toast(T["deleted"].format(rid), icon="🗑️")
                    st.rerun()
