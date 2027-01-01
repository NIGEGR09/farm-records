"""The farm's own money and records: dashboard, add a record, all records."""
from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import app_core as a
from app_core import cr, ex, jod, pl, t, words


def farm_tables():
    """Sales, expenses and harvests, newest first."""
    farm = a.db().farm()
    return tuple(farm[t].sort_values([d, "id"], ascending=False).drop(columns="created_at").reset_index(drop=True)
                 for t, d in (("farm_sales", "sale_date"), ("farm_expenses", "expense_date"), ("farm_harvests", "harvest_date")))


def latest(n=8):
    """The newest records of every kind, by when they were typed in."""
    f = a.db().farm()
    s, e, h = f["farm_sales"], f["farm_expenses"], f["farm_harvests"]
    parts = [pd.DataFrame({"k": "sale", "d": s["sale_date"], "a": s["crop"], "q": s["quantity_kg"], "jod": s["revenue_jod"], "at": s["created_at"]}),
             pd.DataFrame({"k": "expense", "d": e["expense_date"], "a": e["category"], "q": None, "jod": -e["amount_jod"], "at": e["created_at"]}),
             pd.DataFrame({"k": "harvest", "d": h["harvest_date"], "a": h["crop"], "q": h["quantity_kg"], "jod": None, "at": h["created_at"]})]
    parts = [p for p in parts if len(p)]
    return pd.concat(parts).sort_values("at", ascending=False).head(n) if parts else pd.DataFrame()


def dashboard():
    T = words()
    sales, costs, harv = farm_tables()
    if sales.empty and costs.empty and harv.empty:
        with st.container(border=True, key="card_none"):
            a.empty(T["no_records"])
            a.link(t("Add your first record", "أضف أول سجل"), "add")
        return
    costs["crop"] = costs["crop"].fillna("Whole farm")
    years = sorted({d.year for d in pd.concat([sales["sale_date"], costs["expense_date"], harv["harvest_date"]])}, reverse=True)
    year = st.segmented_control("Year", ["all"] + years, default="all", required=True, label_visibility="collapsed",
                                format_func=lambda y: T["all_years"] if y == "all" else str(y)) or "all"
    if year != "all":
        pick = lambda df, c: df[pd.to_datetime(df[c]).dt.year == year]
        sales, costs, harv = pick(sales, "sale_date"), pick(costs, "expense_date"), pick(harv, "harvest_date")
    rev, exp = float(sales["revenue_jod"].sum()), float(costs["amount_jod"].sum())
    profit = rev - exp
    a.kpis([("cash.png", T["sales"], jod(rev), T["n_sales"].format(len(sales)), False),
            ("receipt.png", T["expenses"], jod(exp), T["n_exp"].format(len(costs)), False),
            ("pig-money.png", T["profit"], jod(profit), T["margin"].format(profit / rev) if rev else "", profit < 0),
            ("seeding.png", T["harvested"], f"{harv['quantity_kg'].sum():,.0f} {t('kg', 'كغم')}", T["n_crops"].format(harv["crop"].nunique()), False)])

    left, right = st.columns([3, 2])
    tip = ": %{y:,.0f} " + T["jod"] + "<extra></extra>"
    with left.container(border=True, key="card_crop"):
        a.sect(T["by_crop"])
        by = pd.DataFrame({"Sales": sales.groupby("crop")["revenue_jod"].sum(),
                           "Expenses": costs[costs["crop"] != "Whole farm"].groupby("crop")["amount_jod"].sum()}).fillna(0)
        if by.empty:
            a.empty(T["no_crop"])
        else:
            by = by.sort_values("Sales", ascending=False)
            xs = [cr(x) for x in by.index]
            fig = go.Figure([go.Bar(name=T["sales"], x=xs, y=by["Sales"], marker_color=a.GREEN),
                             go.Bar(name=T["expenses"], x=xs, y=by["Expenses"], marker_color=a.ORANGE)])
            a.chart(fig.update_traces(hovertemplate="%{x}" + tip).update_layout(bargap=max(.35, .85 - len(by) * .12)))
            a.html(f'<p class="hint">{T["whole_hint"]}</p>')
    with right.container(border=True, key="card_money"):
        a.sect(T["money"])
        if costs.empty:
            a.empty(T["no_exp"])
        else:
            c = costs.groupby("category")["amount_jod"].sum().sort_values()
            a.bars([ex(x) for x in c.index], c.values, 0, a.ORANGE, 345)
    with st.container(border=True, key="card_month"):
        a.sect(T["monthly"])
        mon = lambda df, d, v: df.assign(m=pd.to_datetime(df[d]).dt.to_period("M").dt.to_timestamp()).groupby("m")[v].sum()
        mm = pd.DataFrame({"Sales": mon(sales, "sale_date", "revenue_jod"), "Expenses": mon(costs, "expense_date", "amount_jod")}).fillna(0).sort_index()
        xs = [a.month(x) for x in mm.index]
        fig = go.Figure([go.Bar(name=T["sales"], x=xs, y=mm["Sales"], marker_color=a.GREEN),
                         go.Bar(name=T["expenses"], x=xs, y=mm["Expenses"], marker_color=a.ORANGE),
                         go.Scatter(name=T["profit_so_far"], x=xs, y=(mm["Sales"] - mm["Expenses"]).cumsum(), mode="lines+markers", line=dict(color=a.INK, width=2.5))])
        a.chart(fig.update_traces(hovertemplate="%{x}" + tip).update_layout(bargap=max(.4, .9 - len(mm) * .1)), 300)


def add():
    T = words()
    if not a.can_edit():
        return a.ask_password()
    crops, run = a.crops(), a.db().run
    left, right = st.columns([3, 2])
    with left.container(border=True, key="card_add"):
        kinds = ["Sale", "Expense", "Harvest"]
        kind = st.segmented_control("Type", kinds, default="Sale", key="kind", format_func=lambda k: T["kinds"][kinds.index(k)],
                                    required=True, label_visibility="collapsed") or "Sale"
        with st.form("add", clear_on_submit=True, border=False):
            c1, c2 = st.columns(2)
            when = c1.date_input(T["date"], value=date.today(), max_value=date.today(), format="DD/MM/YYYY")
            c3, c4 = st.columns(2)
            if kind == "Sale":
                crop = c2.selectbox(T["crop"], crops, format_func=cr)
                qty = c3.number_input(T["qty_sold"], min_value=0.0, step=10.0, format="%.0f")
                price = c4.number_input(T["price"], min_value=0.0, step=0.05, format="%.3f")
                c5, c6 = st.columns(2)
                sold_to = c5.selectbox(T["sold_to"], a.SALE_PLACES, format_func=pl)
                field = c6.text_input(T["field"], placeholder=T["optional"])
            elif kind == "Expense":
                category = c2.selectbox(T["exp_type"], a.EXPENSE_TYPES, format_func=ex)
                amount = c3.number_input(T["amount"], min_value=0.0, step=5.0, format="%.2f")
                crop = c4.selectbox(T["for_crop"], ["Whole farm"] + crops, format_func=lambda x: T["whole"] if x == "Whole farm" else cr(x))
                field = st.text_input(T["field"], placeholder=T["optional"])
            else:
                crop = c2.selectbox(T["crop"], crops, format_func=cr)
                qty = c3.number_input(T["qty_harv"], min_value=0.0, step=10.0, format="%.0f")
                field = c4.text_input(T["field"], placeholder=T["optional"])
            memo = st.text_input(T["note"], placeholder=T["optional"])
            if st.form_submit_button(T["save"], type="primary"):
                if kind == "Sale" and qty > 0 and price > 0:
                    run("insert into farm_sales (sale_date, crop, field, quantity_kg, price_jod_per_kg, sold_to, note) "
                        "values (%s,%s,%s,%s,%s,%s,%s)", (when, crop, field or None, qty, price, sold_to, memo or None))
                    st.toast(T["saved_sale"].format(qty, cr(crop), qty * price), icon="✅")
                elif kind == "Expense" and amount > 0:
                    run("insert into farm_expenses (expense_date, category, crop, field, amount_jod, note) values (%s,%s,%s,%s,%s,%s)",
                        (when, category, None if crop == "Whole farm" else crop, field or None, amount, memo or None))
                    st.toast(T["saved_exp"].format(ex(category), amount), icon="✅")
                elif kind == "Harvest" and qty > 0:
                    run("insert into farm_harvests (harvest_date, crop, field, quantity_kg, note) values (%s,%s,%s,%s,%s)",
                        (when, crop, field or None, qty, memo or None))
                    st.toast(T["saved_harv"].format(qty, cr(crop)), icon="✅")
                else:
                    st.warning(T["fill"])
        if kind == "Expense":
            a.html('<p class="hint">' + t("Bought something you keep in the store, like fertilizer or boxes? Add it on the Warehouse page; it is saved as an expense for you.",
                                           "اشتريت شيئاً تحفظه في المستودع مثل السماد أو الصناديق؟ أضفه من صفحة المستودع وسيُسجل كمصروف تلقائياً.") + "</p>")
    with right.container(border=True, key="card_latest"):
        a.sect(T["latest"])
        recent = latest()
        if recent.empty:
            a.empty(T["latest_empty"])
        else:
            kg, comma = t("kg", "كغم"), t(", ", "، ")
            what = {"sale": lambda r: f"{cr(r.a)}{comma}{r.q:,.0f} {kg}", "expense": lambda r: f"{ex(r.a)}",
                    "harvest": lambda r: f"{cr(r.a)}{comma}{r.q:,.0f} {kg}"}
            rows = "".join(f"<tr><td>{r.d:%d/%m/%Y}</td><td>{what[r.k](r)}</td><td>{'' if pd.isna(r.jod) else f'{r.jod:,.0f}'}</td></tr>" for r in recent.itertuples())
            a.html(f'<div class="tblwrap"><table class="tbl"><tr><th>{T["date"]}</th><th>{T["record"]}</th><th>{T["jod"]}</th></tr>{rows}</table></div>')


def records():
    T, C = words(), words()["cols"]
    which = st.segmented_control("Show", [0, 1, 2], default=0, format_func=lambda i: T["shows"][i], required=True, label_visibility="collapsed", key="which") or 0
    table, dcol = [("farm_sales", "sale_date"), ("farm_expenses", "expense_date"), ("farm_harvests", "harvest_date")][which]
    df = farm_tables()[which]
    undo_bar()
    records_table(table, dcol, df, T, C)
    if not a.can_edit():
        a.ask_password("unlock_records")


def records_table(table, dcol, df, T, C):
    with st.container(border=True, key="card_records"):
        if df.empty:
            return a.empty(T["no_records"])
        show = df.copy()
        for col in ("field", "note", "sold_to"):
            if col in show:
                show[col] = show[col].fillna("")
        show["crop"] = show["crop"].map(lambda x: cr(x) if x else T["whole"])
        if "category" in show:
            show["category"] = show["category"].map(ex)
        if "sold_to" in show:
            show["sold_to"] = show["sold_to"].map(lambda x: pl(x) if x else x)
        num = lambda name, f: st.column_config.NumberColumn(C[name], format=f)
        edit = a.can_edit()
        pick = {}
        if edit:
            a.html('<p class="hint">' + t("To delete a record, tick the box at the start of its row.", "لحذف سجل، ضع علامة في المربع في أول الصف.") + "</p>")
            # the key changes with the data, so a tick can never point at a different record after something changes
            pick = dict(on_select="rerun", selection_mode="multi-row", key=f"rows_{table}_{hash(tuple(df['id']))}")
        event = st.dataframe(show, hide_index=True, width="stretch", height=min(420, 45 + 35 * len(df)), **pick, column_config={
            dcol: st.column_config.DateColumn(C["date"], format="DD/MM/YYYY"), "id": st.column_config.NumberColumn(C["id"], width="small"),
            "quantity_kg": num("quantity_kg", "%.0f"), "price_jod_per_kg": num("price_jod_per_kg", "%.3f"),
            "revenue_jod": num("revenue_jod", "%.2f"), "amount_jod": num("amount_jod", "%.2f"),
            "crop": C["crop"], "field": C["field"], "sold_to": C["sold_to"], "note": C["note"], "category": C["category"]})
        if edit:
            chosen = df.iloc[[r for r in event.selection.rows if r < len(df)]]
            if len(chosen):
                label = t(f"Delete the ticked records ({len(chosen)})", f"احذف السجلات المحددة ({len(chosen)})")
                if st.button(label, type="primary", key="delete_rows"):
                    delete(table, chosen)
                    a.refresh()
        a.download_row(df, table, "rec")
        if table == "farm_expenses":
            a.html('<p class="hint">' + t("Deleting an expense does not change the warehouse. To cancel a purchase there, use Warehouse, History, Fix a mistake.",
                                           "حذف المصروف لا يغير المستودع. لإلغاء شراء هناك استخدم: المستودع، سجل الحركات، تصحيح خطأ.") + "</p>")


def delete(table, rows):
    """Delete the records, look again to be sure they are gone, and keep them for Undo."""
    ids = [int(x) for x in rows["id"]]
    a.db().run(f"delete from {table} where id = any(%s)", (ids,))
    still = int(a.db().farm()[table]["id"].isin(ids).sum())  # read again from the database, not assumed
    if still:
        st.session_state["rec_msg"] = ("bad", t(f"{still} records could not be deleted. Reload the page and try again.", f"تعذر حذف {still} سجلات. أعد تحميل الصفحة وحاول مرة أخرى."))
    else:
        st.session_state["rec_undo"] = (table, rows.drop(columns="revenue_jod", errors="ignore"))
        st.session_state["rec_msg"] = ("", t(f"Deleted: {len(ids)}. Profit and totals are already updated.", f"تم الحذف: {len(ids)}. تم تحديث الربح والمجاميع."))


def undo_bar():
    """After a delete: say what happened and offer to bring the records back."""
    if "rec_msg" in st.session_state:
        kind, text = st.session_state.pop("rec_msg")
        a.note(text, kind)
    if "rec_undo" in st.session_state and a.can_edit():
        table, rows = st.session_state["rec_undo"]
        if st.button(t("Undo the last delete", "تراجع عن آخر حذف"), icon=":material/undo:"):
            cols = list(rows.columns)
            def back(d):
                for r in rows.astype(object).where(rows.notna(), None).itertuples(index=False, name=None):
                    d.run(f"insert into {table} ({', '.join(cols)}) values ({', '.join(['%s'] * len(cols))}) on conflict (id) do nothing", r)
            a.db().together(back)
            del st.session_state["rec_undo"]
            st.session_state["rec_msg"] = ("", t("The records are back.", "تمت إعادة السجلات."))
            a.refresh()
