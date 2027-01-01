"""Shared parts of the app: language, look, database, downloads and live weather."""
import base64
import hmac
import io
import re
import threading
import time
from datetime import date
from pathlib import Path

import pandas as pd
import psycopg2
import requests
import streamlit as st

from farm_app_tables import TABLES_SQL
from farm_app_text import CATEGORY_AR, EXPENSE_AR, MARKET_AR, MONTH_AR, PLACE_AR, REASON_AR, TEXT, UNIT_AR

HERE = Path(__file__).parent
ASSETS = HERE / "assets"
SECRETS = HERE / ".streamlit" / "secrets.toml"
# Chart colours for light and dark mode. Used as a.GREEN, a.ORANGE, a.BLUE, a.INK: the right set is picked for each visitor.
LIGHT = dict(GREEN="#2E7D32", ORANGE="#E08A00", BLUE="#2F80C4", INK="#1F2F23", AXIS="#CFDDC6", GRID="#E8EFE2", BOX="#FFFFFF")
DARK = dict(GREEN="#1F9A63", ORANGE="#C4761B", BLUE="#4A8FD6", INK="#E6F0E6", AXIS="#3B5042", GRID="#2A3B30", BOX="#22342A")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
EXPENSE_TYPES = ["Seeds and seedlings", "Fertilizer", "Pesticides", "Irrigation water", "Electricity",
                 "Fuel", "Workers", "Plastic and greenhouse", "Transport", "Packaging", "Rent", "Other"]
SALE_PLACES = ["Central market (Amman)", "Local market", "Trader at the farm", "Export", "Other"]


# ---------- language. Saved values stay English so Power BI keeps working ----------
def is_ar():
    return st.session_state.get("lang", "en") == "ar"


def t(en, ar):
    return ar if is_ar() else en


def words():
    return TEXT["ar" if is_ar() else "en"]


def cr(name):  # crop name on screen
    return crop_names().get(name, name) if is_ar() else name


def _tr(table):
    return lambda name: table.get(name, name) if is_ar() else name


ex, pl, cat, unit, why, mkt = (_tr(x) for x in (EXPENSE_AR, PLACE_AR, CATEGORY_AR, UNIT_AR, REASON_AR, MARKET_AR))


def month(d, year=True):  # "Sep 2026" or "أيلول 2026"
    name = MONTH_AR[d.month - 1] if is_ar() else f"{d:%b}"
    return f"{name} {d.year}" if year else name


def jod(v, digits=0):
    return f"{v:,.{digits}f} {t('JOD', 'دينار')}"


# ---------- look ----------
def is_dark():
    return st.session_state.get("dark", False)


def __getattr__(name):  # a.GREEN and friends follow the visitor's light or dark mode
    if name in LIGHT:
        return (DARK if is_dark() else LIGHT)[name]
    raise AttributeError(name)


def dark_button():
    if st.button(t("Light", "فاتح") if is_dark() else t("Dark", "داكن"), key="dark_btn", width="stretch",
                 icon=":material/light_mode:" if is_dark() else ":material/dark_mode:"):
        st.session_state.dark = not is_dark()
        if is_dark():  # kept in the link, so reloading the page keeps the choice
            st.query_params["mode"] = "dark"
        else:
            st.query_params.pop("mode", None)
        st.rerun()


@st.cache_data
def b64(name):
    return base64.b64encode((ASSETS / name).read_bytes()).decode()


def html(text, where=st):
    where.markdown(re.sub(r"\n\s*", "", text), unsafe_allow_html=True)


LIGHT_VARS = """--page: #f6f9f1; --veil: rgba(246,250,240,.62); --card: rgba(255,255,255,.95); --solid: #fff; --soft: #F1F6EB; --line: #DDE7D5; --hair: #EBF1E5;
  --title: #1B5E20; --text: #1F2F23; --muted: #55685A; --main: #2E7D32; --main2: #256B2A; --field: #F7FAF3; --field-line: #CBDABF; --pick: #E1F0DA;
  --up: #1F7A3A; --down: #B3392B; --ok: #E1F0DA; --ok-t: #1F6A32; --low: #FDEBC6; --low-t: #744F00; --out: #F9DDD8; --out-t: #8C2A1D;
  --note: #EAF4E1; --note-t: #23402A; --warn: #FDF1D8; --warn-t: #5E4206; --bad: #FBE7E3; --bad-t: #77241A;
  --shadow: 0 1px 2px rgba(30,60,35,.05), 0 6px 20px rgba(30,60,35,.07); --lift: 0 2px 4px rgba(30,60,35,.07), 0 12px 28px rgba(30,60,35,.13); color-scheme: light;"""
DARK_VARS = """--page: #0F1A13; --veil: rgba(11,20,14,.86); --card: rgba(24,38,29,.95); --solid: #1D2D23; --soft: #213328; --line: #31453A; --hair: #2A3B30;
  --title: #A6DDB0; --text: #E6F0E6; --muted: #A5B7A9; --main: #2A7F41; --main2: #339650; --field: #213328; --field-line: #3F5747; --pick: #28432F;
  --up: #6FCB8A; --down: #F0917F; --ok: #1F4A2D; --ok-t: #A9E6B8; --low: #4D3A10; --low-t: #FFD98A; --out: #57251D; --out-t: #FFC0B3;
  --note: #1F3526; --note-t: #CFE8D3; --warn: #3F3215; --warn-t: #FFE1A3; --bad: #4A231D; --bad-t: #FFCABF;
  --shadow: 0 1px 2px rgba(0,0,0,.3), 0 6px 20px rgba(0,0,0,.25); --lift: 0 2px 4px rgba(0,0,0,.35), 0 12px 28px rgba(0,0,0,.4); color-scheme: dark;"""
DARK_ONLY = """[data-testid="stDataFrame"] canvas { filter: invert(1) hue-rotate(180deg); mix-blend-mode: screen; }
[data-testid="stDataFrame"], [data-testid="stDataFrame"] > div { background: var(--solid) !important; }
[data-testid="stCheckbox"] label:not([data-selected]) > span + div { background: #4A6152; }
.stApp [data-testid="stSliderThumbValue"] { color: var(--title); }
"""
STYLE = """@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@400;500;600;700&family=Cairo:wght@400;500;600;700&display=swap');
:root { COLOURS }
html, body, .stMarkdown, .stMarkdown :is(p, div, td, th, b, a, small), .stApp label p, .stApp button p, button, input, select, textarea { font-family: 'Poppins', 'Cairo', 'Segoe UI', sans-serif; }
.stApp { color: var(--text); background: linear-gradient(var(--veil), var(--veil)), url("data:image/jpeg;base64,HEROIMG") center bottom / cover fixed; }
body { background: var(--page); }
header[data-testid="stHeader"], footer, #MainMenu { display: none; }
.block-container { max-width: 1240px; padding-top: 1.4rem; padding-bottom: 3rem; }
.stApp :is([data-testid="stWidgetLabel"], [data-testid="stCaptionContainer"], [data-testid="stMarkdownContainer"], [data-testid="stExpander"] summary, input, textarea) { color: var(--text); }
.stApp button [data-testid="stMarkdownContainer"] { color: inherit; }

/* boxes */
[class*="st-key-card"] { background: var(--card); border-radius: 20px !important; border: 1px solid var(--line) !important; box-shadow: var(--shadow); }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(235px, 1fr)); gap: 14px; }
.kpi { display: flex; align-items: center; gap: 14px; background: var(--card); border-radius: 20px; padding: 16px 18px; border: 1px solid var(--line); box-shadow: var(--shadow); }
.kpi > span { width: 48px; height: 48px; flex: none; background: center / contain no-repeat; }
ICONCSS .kpi .l { font-size: 13px; color: var(--muted); }
.kpi .v { font-size: 24px; font-weight: 700; color: var(--title); line-height: 1.25; font-variant-numeric: tabular-nums; } .kpi .v small { font-size: 13px; font-weight: 500; }
.kpi .s { font-size: 12.5px; color: var(--muted); } .kpi.red .v { color: var(--down); }
.tiles { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-bottom: 14px; }
.tile, .day { background: var(--solid); border: 1px solid var(--line); border-radius: 16px; }
.tile { padding: 14px 16px; } .kpi, .tile, .day { transition: transform .15s, box-shadow .15s, border-color .15s; }
@media (hover: hover) { :is(.kpi, .tile, .day):hover { transform: translateY(-2px); box-shadow: var(--lift); border-color: var(--main); } }
.tile .n { font-weight: 600; font-size: 16px; color: var(--text); } .tile .v { font-size: 23px; font-weight: 700; color: var(--title); font-variant-numeric: tabular-nums; }
.tile .v small { font-size: 13px; font-weight: 500; color: var(--muted); } .tile .s { font-size: 12.5px; color: var(--muted); min-height: 19px; }
.tile .row { display: flex; justify-content: space-between; gap: 8px; font-size: 12.5px; color: var(--muted); border-top: 1px solid var(--hair); padding-top: 6px; margin-top: 6px; }
.tile .row b { color: var(--text); font-weight: 600; white-space: nowrap; }
.days { display: grid; grid-template-columns: repeat(7, minmax(96px, 1fr)); gap: 8px; overflow-x: auto; margin-bottom: 10px; padding-top: 3px; }
.day { text-align: center; padding: 10px 6px; font-size: 12.5px; color: var(--muted); }
.day b { display: block; font-size: 18px; color: var(--text); } .day .ic { font-size: 23px; line-height: 1.4; }
.flow { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; } .flow > div { background: var(--soft); border-radius: 14px; padding: 12px 14px; }
.flow .l, .flow .s { font-size: 13px; color: var(--muted); } .flow .v { font-size: 21px; font-weight: 700; color: var(--title); }

/* text */
.stApp input::placeholder { color: var(--muted); opacity: 1; } .stApp .stMarkdown a { color: var(--title); }
.stMarkdown p.sect { font-size: 17px; font-weight: 600; color: var(--title); margin: 0 0 4px; }
.stMarkdown p.hint, .hint { font-size: 13.5px; color: var(--muted); margin: 0 0 6px; }
.stMarkdown p.lead { font-size: 23px; font-weight: 700; color: var(--title); margin: 0 0 4px; line-height: 1.3; text-wrap: balance; }
.empty { text-align: center; padding: 26px 10px; color: var(--muted); } .empty img { width: 64px; } .empty p { text-align: center; }
.up { color: var(--up); font-weight: 600; } .down { color: var(--down); font-weight: 600; }
.note { border-radius: 14px; padding: 11px 15px; margin: 0 0 8px; font-size: 14px; background: var(--note); color: var(--note-t); }
.note.warn { background: var(--warn); color: var(--warn-t); } .note.bad { background: var(--bad); color: var(--bad-t); }
.tblwrap { overflow-x: auto; } .tbl { width: 100%; border-collapse: collapse; font-size: 14px; }
.stMarkdown .tbl :is(th, td) { border: 0; border-bottom: 1px solid var(--hair); }
.tbl th { text-align: start; color: var(--muted); font-weight: 500; padding: 8px 10px; white-space: nowrap; background: var(--soft); }
.tbl td { padding: 9px 10px; color: var(--text); font-variant-numeric: tabular-nums; } .tbl tr:hover td { background: var(--soft); }
.pill { border-radius: 99px; padding: 2px 10px; font-size: 12.5px; font-weight: 600; white-space: nowrap; }
.pill.ok { background: var(--ok); color: var(--ok-t); } .pill.low { background: var(--low); color: var(--low-t); } .pill.out { background: var(--out); color: var(--out-t); }

/* green header with the two switches inside it */
.st-key-top { display: flex; flex-direction: row !important; flex-wrap: wrap; align-items: center; gap: 12px; border-radius: 22px; padding: 16px 22px; box-shadow: var(--shadow); background: linear-gradient(105deg, #1B5E20, #2E7D32 55%, #3F8F45); }
.st-key-top > :first-child { flex: 1 1 300px; width: auto !important; } .st-key-tools, [data-testid="stLayoutWrapper"]:has(> .st-key-tools) { flex: 0 0 auto; width: auto !important; flex-wrap: nowrap; }
.stApp .st-key-top .stMarkdown [data-testid="stMarkdownContainer"]:has(.topbar) { margin: 0 !important; } .topbar { display: flex; align-items: center; gap: 16px; } .topbar img { width: 54px; height: 54px; }
.stMarkdown .topbar .t1 { font-size: 26px; font-weight: 700; color: #fff; line-height: 1.15; } .stMarkdown .topbar p { margin: 2px 0 0; color: #E2F1DF; font-size: 14px; }
.stApp .st-key-top .st-key-tools .stButton button[data-testid] { border-radius: 999px; font-weight: 600; color: #fff; background: rgba(255,255,255,.14); border: 1px solid rgba(255,255,255,.38); min-width: 104px; }
.stApp .st-key-top .st-key-tools .stButton button[data-testid]:hover { background: rgba(255,255,255,.26); border-color: #fff; color: #fff; }

/* menu and buttons */
[data-testid="stButtonGroup"] :is([role="radiogroup"], [role="group"]), [data-testid="stButtonGroup"] > div { flex-wrap: wrap !important; overflow: visible !important; mask-image: none !important; gap: 6px !important; }
.stApp [data-testid="stButtonGroup"] button { border-radius: 999px !important; font-weight: 500; color: var(--text); background: var(--solid); border: 1px solid var(--line) !important; }
.stApp [data-testid="stButtonGroup"] button:hover { background: var(--pick); border-color: var(--main) !important; color: var(--title); }
.stApp [data-testid="stButtonGroup"] button[data-selected]:is(*, :hover, :focus) { background: var(--main) !important; border-color: var(--main) !important; color: #fff !important; font-weight: 600; }
.st-key-page { background: var(--card); border: 1px solid var(--line); border-radius: 22px; padding: 8px 10px; box-shadow: var(--shadow); }
.stApp .st-key-page [data-testid="stButtonGroup"] button { padding-inline: 9px; } .stApp .st-key-page button p { font-size: 13.5px; } .stApp .st-key-page [data-testid="stButtonGroup"] :is([role="radiogroup"], [role="group"]) { gap: 2px !important; }
.stApp .st-key-page [data-testid="stButtonGroup"] button:not([data-selected]):not(:hover) { background: transparent; border-color: transparent !important; }
.stApp :is(.stButton, .stDownloadButton, .stFormSubmitButton, [data-testid="stFileUploader"]) button { border-radius: 12px; font-weight: 500; }
.stApp :is(.stButton, .stDownloadButton, .stFormSubmitButton, [data-testid="stFileUploader"]) button:is([data-testid$="secondary"], [data-testid$="secondaryFormSubmit"]) { background: var(--solid); border: 1px solid var(--field-line); color: var(--text); }
.stApp :is(.stButton, .stDownloadButton, .stFormSubmitButton, [data-testid="stFileUploader"]) button:is([data-testid$="secondary"], [data-testid$="secondaryFormSubmit"]):hover { background: var(--pick); border-color: var(--main); color: var(--title); }
.stApp button:is([data-testid$="-primary"], [data-testid$="primaryFormSubmit"]) { border-radius: 12px; padding: .55rem 1.5rem; font-weight: 600; color: #fff; background: var(--main); border: 1px solid var(--main); box-shadow: 0 3px 10px rgba(46,125,50,.28); }
.stApp button:is([data-testid$="-primary"], [data-testid$="primaryFormSubmit"]):hover { background: var(--main2); border-color: var(--main2); box-shadow: 0 5px 16px rgba(46,125,50,.38); }
.stApp button:disabled { opacity: .5; box-shadow: none !important; }
.stApp button:focus-visible { outline: 3px solid #7CC98A; outline-offset: 2px; }
.stApp button { transition: transform .08s, background-color .12s, border-color .12s, box-shadow .12s; } .stApp button:active { transform: scale(.96); filter: brightness(.94); }

/* boxes to type in, and what opens from them */
[data-testid="stForm"] { border: none; padding: 0; }
.stApp :is(.react-aria-ComboBox > [role="group"], [data-testid="stNumberInputContainer"], [data-testid="stDateInputField"], [data-testid="stTextInputRootElement"], [data-testid="stFileUploaderDropzone"]) { background: var(--field); border: 1px solid var(--field-line); border-radius: 12px; color: var(--text); }
.stApp :is(.react-aria-ComboBox > [role="group"], [data-testid="stNumberInputContainer"], [data-testid="stDateInputField"], [data-testid="stTextInputRootElement"]):focus-within { border-color: var(--main); box-shadow: 0 0 0 3px rgba(76,160,90,.22); }
.stApp :is([data-testid="stNumberInputContainer"], [data-testid="stDateInputField"], [data-testid="stTextInputRootElement"], .react-aria-ComboBox) :is(button, span, svg) { color: var(--text); }
[data-testid="stExpander"] details { background: var(--card); border-color: var(--line); border-radius: 16px; }
[data-testid="stDataFrame"] { border-radius: 12px; overflow: hidden; }
:is([data-testid="stSelectboxVirtualDropdown"], [data-testid="stTooltipContent"], #stFloatingOverlayPortal [role="dialog"], #stFloatingOverlayPortal [role="dialog"] > div) { background: var(--solid) !important; color: var(--text) !important; border-color: var(--line) !important; }
#stFloatingOverlayPortal :is([role="option"], [role="option"] div, [role="gridcell"], [role="gridcell"] *, [role="dialog"] :is(button, th, h2, span)) { color: var(--text); }
#stFloatingOverlayPortal [data-item-hl] { border-radius: 8px; }
[data-testid="stSelectboxVirtualDropdown"] * { color: var(--text) !important; } [data-testid="stSelectboxVirtualDropdown"] [data-item-hl]:hover { background: var(--pick); }
.stApp [data-testid="stFileUploaderDropzone"] :is(span, small, div, svg) { color: var(--muted); } .stApp [data-testid="stFileUploader"] button :is(span, div, p) { color: var(--text); } .stApp [data-testid="stFileUploaderFile"] * { color: var(--text); }
[data-testid="stToast"] { background: var(--solid) !important; border: 1px solid var(--line); border-radius: 14px; box-shadow: var(--lift); } [data-testid="stToast"] * { color: var(--text) !important; }
[data-testid="stAlertContainer"] { border-radius: 14px; } [data-testid="stAlertContainer"] * { color: var(--text) !important; }

.stApp[data-test-script-state="running"]::before { content: ""; position: fixed; top: 0; inset-inline: 0; height: 3px; z-index: 9999; opacity: 0;
  background: linear-gradient(90deg, transparent, #4CA75A, transparent) 0 0 / 40% 100% no-repeat; animation: load 1s linear .2s infinite; }
@keyframes load { from { opacity: 1; background-position: -60% 0; } to { opacity: 1; background-position: 160% 0; } }
@media (prefers-reduced-motion: reduce) { .stApp button:active, :is(.kpi, .tile, .day):hover { transform: none; } .stApp[data-test-script-state="running"]::before { animation: none; opacity: 1; background-size: 100% 100%; } }
@media (max-width: 640px) { .flow { grid-template-columns: 1fr; } .days { grid-template-columns: repeat(7, 96px); } .stMarkdown p.lead { font-size: 19px; } .stMarkdown .topbar .t1 { font-size: 21px; } .tiles { grid-template-columns: 1fr 1fr; } .st-key-top { padding: 14px 16px; } }
DARKONLY
RTLCSS
"""


def css():
    """The site's look: farm photo behind rounded cards, Poppins and Cairo fonts, light or dark colours."""
    rtl = """
.block-container, .stApp { direction: rtl; }
html, body, .stMarkdown, .stMarkdown :is(p, div, td, th, b, a, small), .stApp label p, .stApp button p, button, input, select, textarea { font-family: 'Cairo', 'Segoe UI', sans-serif !important; }
.stMarkdown, .kpi, .topbar, .tile, .note, .hint, .sect, label, p { text-align: right; }
.stButton button p, .day, .stDownloadButton button p { text-align: center; }
.js-plotly-plot, [data-testid="stDataFrame"] { direction: ltr; }
""" if is_ar() else ""
    icons = "".join(f'.ic-{p.stem} {{ background-image: url("data:image/png;base64,{b64(p.name)}") !important; }}\n' for p in sorted(ASSETS.glob("*.png")))
    st.markdown(("<style>\n" + STYLE + "</style>").replace("COLOURS", DARK_VARS if is_dark() else LIGHT_VARS).replace("DARKONLY", DARK_ONLY if is_dark() else "")
                .replace("HEROIMG", b64("farm-header.jpg")).replace("RTLCSS", rtl).replace("ICONCSS", icons), unsafe_allow_html=True)


# ---------- moving between pages ----------
def go(page):
    st.session_state.page = page


def link(label, page, where=st):
    if where.button(label, key=f"go_{page}_{label}", on_click=go, args=(page,)):
        st.rerun()  # the menu is outside the page part, so redraw both


def refresh():
    """Redraw only the open page when possible, not the whole site."""
    try:
        st.rerun(scope="fragment")
    except st.errors.StreamlitAPIException:
        st.rerun()


def topbar(sub):
    html(f'<div class="topbar"><img src="data:image/png;base64,{b64("plant-2.png")}"><div><div class="t1">{words()["title"]}</div><p>{sub}</p></div></div>')


def sect(title, hint=""):
    html(f'<p class="sect">{title}</p>' + (f'<p class="hint">{hint}</p>' if hint else ""))


def empty(text):
    html(f'<div class="empty"><img src="data:image/png;base64,{b64("seeding.png")}"><p>{text}</p></div>')


def lang_button():
    if st.button(words()["lang"], key="lang_btn", width="stretch"):
        st.session_state.lang = "en" if is_ar() else "ar"
        st.rerun()


def kpis(items):
    """items: (icon file, label, value, small text, is_bad)"""
    html('<div class="kpis">' + "".join(
        f'<div class="kpi{" red" if bad else ""}"><span class="ic-{i[:-4]}"></span><div><div class="l">{l}</div>'
        f'<div class="v">{v}</div><div class="s">{s}</div></div></div>' for i, l, v, s, bad in items) + "</div>")
    st.write("")


def note(text, kind=""):
    html(f'<div class="note {kind}">{text}</div>')


def esc(x):  # text typed by people is shown as plain text, never as HTML
    import html as h
    return h.escape("" if x is None or x != x else str(x)).replace("$", "&#36;")


def style(fig, h=320):
    c = DARK if is_dark() else LIGHT
    fig.update_layout(height=h, margin=dict(l=8, r=8, t=8, b=8), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(family="Poppins, Cairo, Segoe UI", color=c["INK"], size=13), dragmode=False,
                      legend=dict(orientation="h", y=1.12, x=0, font_color=c["INK"]), hoverlabel=dict(bgcolor=c["BOX"], font_color=c["INK"], bordercolor=c["AXIS"]), barcornerradius=4)
    fig.update_xaxes(showgrid=False, linecolor=c["AXIS"], tickfont_color=c["INK"], title_font_color=c["INK"])
    flat = any(getattr(d, "orientation", None) == "h" for d in fig.data)
    fig.update_yaxes(gridcolor=c["GRID"], tickfont_color=c["INK"], title_font_color=c["INK"], zeroline=False, showgrid=not flat, ticksuffix=" ")
    return fig


def bars(names, values, digits=0, colors=None, h=None, tip=""):
    """Horizontal bars with the value written at the end of each bar."""
    import plotly.graph_objects as go
    values = list(values)
    fig = go.Figure(go.Bar(x=values, y=list(names), orientation="h", marker_color=colors or (DARK if is_dark() else LIGHT)["GREEN"], text=[f"{v:,.{digits}f}" for v in values], textposition="outside",
                           cliponaxis=False, hovertemplate=f"%{{y}}: %{{x:,.{digits}f}} {tip}<extra></extra>"))
    fig.update_layout(xaxis=dict(visible=False, range=[0, max(values + [0]) * 1.14 or 1]), bargap=max(.35, 1 - len(values) * .2))
    chart(fig, h or 60 + 34 * len(values))


def year_table(d, value, digits=2, last=3, key="", average=None):
    """The real numbers behind a chart: months down the side, years across the top."""
    years = sorted(d["Date"].dt.year.unique())
    # include every year touched by the last N years of data, so the table matches the chart
    first = (d["Date"].max() - pd.DateOffset(years=last) + pd.DateOffset(months=1)).year
    lo, hi = st.select_slider(t("Years to show", "السنوات"), years, (max(first, years[0]), years[-1]), key=f"yt_{key}")
    show = [y for y in years if lo <= y <= hi]
    val = {(r.year, r.month): v for r, v in zip(d["Date"], d[value])}
    cell = lambda y, m: f"{val[y, m]:,.{digits}f}" if (y, m) in val and val[y, m] == val[y, m] else "-"
    rows = "".join(f"<tr><td>{month(pd.Timestamp(2026, m, 1), year=False)}</td>" + "".join(f"<td>{cell(y, m)}</td>" for y in show) + "</tr>" for m in range(1, 13))
    foot = ""
    if average:
        by = d.groupby(d["Date"].dt.year)[value].agg("sum" if average == "sum" else "mean")
        foot = f'<tr><td><b>{t("Total", "المجموع") if average == "sum" else t("Average", "المتوسط")}</b></td>' + "".join(f"<td><b>{by[y]:,.{digits}f}</b></td>" for y in show) + "</tr>"
    html(f'<div class="tblwrap"><table class="tbl"><tr><th>{t("Month", "الشهر")}</th>' + "".join(f"<th>{y}</th>" for y in show) + f"</tr>{rows}{foot}</table></div>")


def chart(fig, h=320, key=None):
    st.plotly_chart(style(fig, h), width="stretch", key=key, config={"displayModeBar": False})


# ---------- database ----------
def secret(name):
    """Read a setting from .streamlit/secrets.toml (laptop) or the Secrets box (Streamlit Cloud)."""
    try:
        return st.secrets.get(name, "")
    except FileNotFoundError:
        return ""


def parse_link(url):
    """postgresql://USER:PASSWORD@HOST:PORT/DB -> parts (works with symbols in the password)."""
    rest = url.strip().strip('"').split("://", 1)[1]
    login, server = rest.rsplit("@", 1)
    user, password = login.split(":", 1)
    hostport, _, db = server.partition("/")
    host, _, port = hostport.partition(":")
    return dict(host=host, port=port or "5432", dbname=(db.split("?")[0] or "postgres"),
                user=user, password=password.strip("[]"), sslmode="require", connect_timeout=15)


class Database:
    """One shared connection. Every question to the database is a trip to another country, so the class keeps trips few:
    it checks the connection only after a quiet minute, and remembers the farm's tables until something is saved."""

    def __init__(self, url):
        self.url, self.lock, self.conn = url, threading.RLock(), None
        self.used, self.begin, self.busy, self.snap, self.snap_at = 0.0, False, False, None, 0.0
        self._open()
        with self.conn.cursor() as cur:
            cur.execute(TABLES_SQL)

    def _open(self):
        self.conn = psycopg2.connect(**parse_link(self.url))
        self.conn.autocommit = True
        self.used = time.monotonic()

    def alive(self):
        """The free database closes idle connections: after a quiet minute, test it and reconnect if needed."""
        with self.lock:
            if self.busy or time.monotonic() - self.used < 60:
                return
            try:
                self.conn.cursor().execute("select 1")
                self.used = time.monotonic()
            except (psycopg2.OperationalError, psycopg2.InterfaceError):
                self._open()

    def _send(self, cur, sql, params):
        self.alive()
        if self.begin:  # the first step of a group travels together with "begin"
            sql, self.begin = "begin; " + sql, False
        cur.execute(sql, params)
        self.used = time.monotonic()

    def query(self, sql, params=None):
        with self.lock:
            try:
                return self._query(sql, params)
            except (psycopg2.OperationalError, psycopg2.InterfaceError):
                if self.busy or not sql.lstrip().lower().startswith("select"):
                    raise  # never repeat something that saves
                self._open()
                return self._query(sql, params)

    def _query(self, sql, params):
        with self.conn.cursor() as cur:
            self._send(cur, sql, params)
            return pd.DataFrame(cur.fetchall(), columns=[c[0] for c in cur.description])

    def run(self, sql, params=None):
        """Save or delete. Returns how many rows changed."""
        with self.lock:
            self.snap = None
            with self.conn.cursor() as cur:
                self._send(cur, sql, params)
                return cur.rowcount

    def together(self, work):
        """Save several rows as one step: all of them, or none if something fails."""
        with self.lock:
            self.alive()
            self.snap, self.busy, self.begin = None, True, True
            try:
                out = work(self)
                if not self.begin:
                    self.conn.cursor().execute("commit")
                return out
            except BaseException:
                if not self.begin and not self.conn.closed:
                    self.conn.cursor().execute("rollback")
                raise
            finally:
                self.snap, self.busy, self.begin = None, False, False

    def farm(self):
        """The farm's five tables in one trip. Kept until something is saved here, or for 20 seconds."""
        with self.lock:
            if self.snap is None or time.monotonic() - self.snap_at > 20:
                row = self.query("select " + ", ".join(
                    f"(select coalesce(json_agg(x), '[]'::json) from public.{t} x) as {t}" for t in FARM)).iloc[0]
                self.snap = {t: self._table(row[t], cols) for t, cols in FARM.items()}
                self.snap_at = time.monotonic()
            return self.snap

    @staticmethod
    def _table(rows, cols):
        df = pd.DataFrame(rows, columns=cols.split())
        for c in df.columns:
            if c.endswith("_date"):
                df[c] = pd.to_datetime(df[c]).dt.date
            elif c == "created_at":
                df[c] = pd.to_datetime(df[c], utc=True, format="ISO8601")
            elif c in NUMBERS:
                df[c] = df[c].astype(float)
            elif c not in ("id", "item_id"):
                df[c] = df[c].astype(object).where(df[c].notna(), None)
        return df


FARM = {"farm_sales": "id sale_date crop field quantity_kg price_jod_per_kg revenue_jod sold_to note created_at",
        "farm_expenses": "id expense_date category crop field amount_jod note created_at",
        "farm_harvests": "id harvest_date crop field quantity_kg note created_at",
        "stock_items": "id name category unit min_qty created_at",
        "stock_moves": "id item_id move_date kind reason quantity unit_cost_jod crop note expense_id created_at"}
NUMBERS = {"quantity_kg", "price_jod_per_kg", "revenue_jod", "amount_jod", "min_qty", "quantity", "unit_cost_jod"}


@st.cache_resource(show_spinner=False)
def _farm_database(url):
    return Database(url)


def db():
    return _farm_database(secret("db_url"))


PUBLIC = {"dim_crop", "fact_prices", "fact_price_forecast", "fact_yield_forecast", "model_accuracy", "fact_production",
          "fact_farm_gate_price", "fact_retail_vs_farmgate", "fact_weather_monthly", "fact_cpi", "fact_land_use",
          "fact_fertilizer", "fact_country_indicators"}


@st.cache_resource(ttl=3600, show_spinner=False)
def public(table):
    """A whole public-data table, kept for an hour. It is shared and not copied, so never change it in place."""
    assert table in PUBLIC
    df = db().query(f"select * from public.{table}")
    if "Date" in df:
        df["Date"] = pd.to_datetime(df["Date"])
    return df


# The site shows a selection of the collected data: these tables, recent years only, each under 60% of its rows
SHOWN_YEARS = {"fact_prices": 5, "fact_price_forecast": 5, "fact_weather_monthly": 5, "fact_production": 10,
               "fact_farm_gate_price": 7, "fact_retail_vs_farmgate": 7}


@st.cache_resource(ttl=3600, show_spinner=False)
def shown(table):
    """The part of a public table that visitors can see and download."""
    df, n = public(table), SHOWN_YEARS[table]
    if "Year" in df:
        return df[df["Year"] > df["Year"].max() - n]
    last = df.loc[df["Type"] == "Actual", "Date"].max() if "Type" in df else df["Date"].max()
    return df[df["Date"] > last - pd.DateOffset(years=n)]


@st.cache_resource(ttl=3600, show_spinner=False)
def crop_names():
    d = public("dim_crop")
    return dict(zip(d["Crop"], d["Crop_AR"]))


def crops():
    return public("dim_crop")["Crop"].tolist()


# ---------- who can edit: with edit_password set, visitors can look and download, not change ----------
def can_edit():
    return not secret("edit_password") or st.session_state.get("editor", False)


def ask_password(key="unlock"):
    T = words()
    with st.container(border=True, key=f"card_{key}"):
        with st.form(key, border=False):
            html(f'<p class="sect">{T["view_only"]}</p><p class="hint">{T["view_hint"]}</p>')
            typed = st.text_input(T["password"], type="password")
            if st.form_submit_button(T["unlock"], type="primary"):
                if hmac.compare_digest(typed.encode(), str(secret("edit_password")).encode()):
                    st.session_state.editor = True
                    refresh()
                st.error(T["wrong_password"])


# ---------- Excel and CSV downloads ----------
def to_excel(sheets):
    """{sheet name: table} -> one Excel file with a bold header, a filter and sensible column widths."""
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl", date_format="yyyy-mm-dd", datetime_format="yyyy-mm-dd") as w:
        for name, df in sheets.items():
            df = df.copy()
            for c in df.columns:
                if isinstance(df[c].dtype, pd.DatetimeTZDtype):
                    df[c] = df[c].dt.tz_localize(None)
            df.to_excel(w, sheet_name=name[:31], index=False)
            ws = w.sheets[name[:31]]
            for row in ws.iter_rows(min_row=2):
                for cell in row:
                    if cell.data_type == "f":  # typed text that starts with "=" must stay text
                        cell.data_type = "s"
            for i, c in enumerate(df.columns, 1):
                ws.cell(1, i).font = Font(bold=True, color="FFFFFF")
                ws.cell(1, i).fill = PatternFill("solid", fgColor="2E7D32")
                longest = max((len(str(v)) for v in df[c].head(200)), default=0)
                ws.column_dimensions[get_column_letter(i)].width = min(46, max(12, len(str(c)) + 3, longest + 2))
            ws.freeze_panes = "A2"
            if len(df):
                ws.auto_filter.ref = ws.dimensions
    return buf.getvalue()


def download_row(df, name, key):
    """Excel and CSV buttons for the table behind a chart."""
    a, b, _ = st.columns([1.3, 1.2, 3])
    a.download_button(t("Download Excel", "تنزيل Excel"), lambda: to_excel({name: df}), f"{name}.xlsx", XLSX,
                      key=f"x_{key}", icon=":material/download:", width="stretch", on_click="ignore")
    b.download_button(t("Download CSV", "تنزيل CSV"), lambda: df.to_csv(index=False).encode("utf-8-sig"), f"{name}.csv", "text/csv",
                      key=f"c_{key}", icon=":material/download:", width="stretch", on_click="ignore")


# ---------- live weather (Open-Meteo, free, no key) ----------
PLACES = {"Jordan Valley (Deir Alla)": ("الأغوار (دير علا)", 32.19, 35.62), "Amman": ("عمّان", 31.95, 35.93),
          "Irbid": ("إربد", 32.55, 35.85), "Mafraq": ("المفرق", 32.34, 36.21), "Karak": ("الكرك", 31.18, 35.70),
          "Aqaba": ("العقبة", 29.53, 35.01)}


def place(name):
    return PLACES[name][0] if is_ar() else name


@st.cache_data(ttl=3600, show_spinner=False)
def _forecast(lat, lon):
    r = requests.get("https://api.open-meteo.com/v1/forecast", timeout=12, params={
        "latitude": lat, "longitude": lon, "timezone": "Asia/Amman", "forecast_days": 7,
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,et0_fao_evapotranspiration,"
                 "wind_speed_10m_max,shortwave_radiation_sum"})
    r.raise_for_status()
    d = pd.DataFrame(r.json()["daily"])
    d.columns = ["Date", "Code", "Temp_max_C", "Temp_min_C", "Rain_mm", "ET0_mm", "Wind_kmh", "Sun_MJ_m2"]
    return d.assign(Date=pd.to_datetime(d["Date"])).dropna()


def forecast(name):
    """Next 7 days, or None when the weather service does not answer."""
    try:
        d = _forecast(*PLACES[name][1:])
        return d if len(d) else None
    except Exception as e:
        print("Open-Meteo error:", e)
        return None


def sky(code):
    for top, icon in ((0, "☀️"), (2, "🌤️"), (3, "☁️"), (48, "🌫️"), (67, "🌧️"), (77, "🌨️"), (82, "🌦️"), (86, "🌨️")):
        if code <= top:
            return icon
    return "⛈️"


DAYS_AR = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]


def day_cards(d):
    html('<div class="days">' + "".join(
        f'<div class="day">{DAYS_AR[r.Date.weekday()] if is_ar() else f"{r.Date:%a %d %b}"}<div class="ic">{sky(r.Code)}</div>'
        f'<b>{r.Temp_max_C:.0f}°</b>{t("low", "الصغرى")} {r.Temp_min_C:.0f}°<br>{t("rain", "مطر")} {r.Rain_mm:.0f} {t("mm", "ملم")}</div>'
        for r in d.itertuples()) + "</div>")


def weather_advice(d):
    """Plain warnings from the 7-day forecast: (kind, text)."""
    out, day = [], lambda r: DAYS_AR[r["Date"].weekday()] if is_ar() else f"{r['Date']:%A}"
    cold, hot = d.loc[d["Temp_min_C"].idxmin()], d.loc[d["Temp_max_C"].idxmax()]
    if cold["Temp_min_C"] <= 3:
        out.append(("bad", t(f"<b>Frost risk on {day(cold)}</b> ({cold['Temp_min_C']:.0f}°). Cover seedlings and close the greenhouses the evening before.",
                             f"<b>خطر صقيع يوم {day(cold)}</b> ({cold['Temp_min_C']:.0f}°). غطِّ الأشتال وأغلق البيوت البلاستيكية في المساء السابق.")))
    if hot["Temp_max_C"] >= 38:
        out.append(("bad", t(f"<b>Very hot on {day(hot)}</b> ({hot['Temp_max_C']:.0f}°). Irrigate early in the morning and plan field work before noon.",
                             f"<b>حر شديد يوم {day(hot)}</b> ({hot['Temp_max_C']:.0f}°). اسقِ في الصباح الباكر وأنجز العمل قبل الظهر.")))
    wet = d[d["Rain_mm"] >= 5]
    if len(wet):
        r = wet.iloc[0]
        out.append(("warn", t(f"<b>Rain on {day(r)}</b> ({r['Rain_mm']:.0f} mm). Spraying before it may be washed off, and you can irrigate less.",
                              f"<b>مطر يوم {day(r)}</b> ({r['Rain_mm']:.0f} ملم). الرش قبله قد يُغسل، ويمكنك تقليل الري.")))
    windy = d[d["Wind_kmh"] >= 35]
    if len(windy):
        r = windy.iloc[0]
        out.append(("warn", t(f"<b>Strong wind on {day(r)}</b> ({r['Wind_kmh']:.0f} km/h). Avoid spraying and check the plastic covers.",
                              f"<b>رياح قوية يوم {day(r)}</b> ({r['Wind_kmh']:.0f} كم/س). تجنب الرش وتفقد البلاستيك.")))
    return out or [("", t("No frost, extreme heat, heavy rain or strong wind in the next 7 days.",
                          "لا صقيع ولا حر شديد ولا أمطار غزيرة ولا رياح قوية خلال الأيام السبعة القادمة."))]


# ---------- prices: what we know now ----------
def price_view(crop):
    return _price_view(crop, date.today().replace(day=1))


@st.cache_resource(ttl=3600, show_spinner=False)
def _price_view(crop, today):
    """Last real price, this month's estimate, and the best month still ahead."""
    f = public("fact_price_forecast")
    f = f[f["Crop"] == crop].sort_values("Date")
    act, fut = f[f["Type"] == "Actual"], f[f["Type"] == "Forecast"]
    this = pd.Timestamp(today)
    ahead = fut[fut["Date"] >= this]
    last = act.iloc[-1]
    before = act[act["Date"] == last["Date"] - pd.DateOffset(years=1)]
    return dict(act=act, fut=fut, ahead=ahead, last=last,
                now=ahead.iloc[0] if len(ahead) and ahead.iloc[0]["Date"] == this else None,
                best=ahead.loc[ahead["Price_JOD_per_kg"].idxmax()] if len(ahead) else None,
                low=ahead.loc[ahead["Price_JOD_per_kg"].idxmin()] if len(ahead) else None,
                year=(last["Price_JOD_per_kg"] / before.iloc[0]["Price_JOD_per_kg"] - 1) if len(before) else None)


def price_crops():
    have = set(public("fact_price_forecast")["Crop"])
    return [c for c in crops() if c in have]


# ---------- warehouse numbers ----------
STOCK_SQL = """
select i.id, i.name, i.category, i.unit, i.min_qty,
  coalesce(sum(case when m.kind='in' then m.quantity else -m.quantity end),0) as left_qty,
  coalesce(sum(case when m.kind='in' then m.quantity*m.unit_cost_jod else -m.quantity*m.unit_cost_jod end),0) as value_jod,
  coalesce(sum(m.quantity) filter (where m.kind='out' and m.reason='Used on a crop' and m.move_date > current_date - 30),0) as used_30
from public.stock_items i left join public.stock_moves m on m.item_id = i.id {where}
group by i.id order by i.name"""


def stock():
    """Every item with what is left, its value and its status."""
    farm = db().farm()
    m, s = farm["stock_moves"], farm["stock_items"].drop(columns="created_at")
    sign = m["kind"].map({"in": 1.0, "out": -1.0}).astype(float)
    recent = (m["kind"] == "out") & (m["reason"] == "Used on a crop") & (pd.to_datetime(m["move_date"]) > pd.Timestamp(date.today()) - pd.Timedelta(days=30))
    add = lambda v: s["id"].map(v.groupby(m["item_id"]).sum()).fillna(0.0).astype(float)
    return _status(s.assign(left_qty=add(sign * m["quantity"]), value_jod=add(sign * m["quantity"] * m["unit_cost_jod"]),
                            used_30=add(m["quantity"].where(recent, 0.0))).sort_values("name"))


def stock_locked(d, item_id):
    """One item straight from the database, held so nobody else can take it at the same moment."""
    return _status(d.query("select id from public.stock_items where id = %s for update; " + STOCK_SQL.format(where="where i.id = %s"), (item_id, item_id))).iloc[0]


def _status(s):
    num = ["min_qty", "left_qty", "value_jod", "used_30"]
    s[num] = s[num].astype(float).where(lambda x: x.abs() > 1e-6, 0.0)
    s["unit_cost"] = (s["value_jod"] / s["left_qty"]).where(s["left_qty"] > 0, 0.0)
    s["state"] = ["out" if q <= 0 else "low" if q <= m else "ok" for q, m in zip(s["left_qty"], s["min_qty"])]
    return s.reset_index(drop=True)
