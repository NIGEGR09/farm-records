"""Warehouse: what is in the store, what it is worth, and what changes when something is used."""
from datetime import date

import pandas as pd
import streamlit as st

import app_core as a
from app_core import cat, cr, esc, jod, t, unit, why, words

CATEGORIES = ["Seeds and seedlings", "Fertilizer", "Pesticides", "Packaging", "Plastic and greenhouse", "Fuel", "Irrigation parts",
              "Tools and spare parts", "Other"]
UNITS = ["kg", "litre", "bag", "box", "piece", "roll", "metre", "seedling"]
OUT = ["Used on a crop", "General farm use", "Damaged or expired", "Sold or given away", "Count correction"]
IN = ["Bought", "Already in the store", "Returned", "Count correction"]
SMALL = 1e-6


class NotEnough(Exception):
    pass


def num(x):
    return f"{x:,.2f}".rstrip("0").rstrip(".") if x % 1 else f"{x:,.0f}"


def add_item(d, name, category, unit_, minimum):
    return int(d.query("insert into stock_items (name, category, unit, min_qty) values (%s,%s,%s,%s) returning id",
                       (name, category, unit_, minimum)).iloc[0, 0])


def stock_in(d, item_id, when, qty, cost, reason, memo=None, expense=None):
    """Add stock. expense = (category, item name) also saves the purchase as a farm expense."""
    eid = None
    if expense:
        eid = int(d.query("insert into farm_expenses (expense_date, category, amount_jod, note) values (%s,%s,%s,%s) returning id",
                          (when, expense[0] if expense[0] in a.EXPENSE_TYPES else "Other", qty * cost, f"Warehouse: {expense[1]}")).iloc[0, 0])
    d.run("insert into stock_moves (item_id, move_date, kind, reason, quantity, unit_cost_jod, note, expense_id) values (%s,%s,'in',%s,%s,%s,%s,%s)",
          (item_id, when, reason, qty, cost, memo or None, eid))


def stock_out(d, item_id, when, qty, reason, crop=None, memo=None):
    """Take stock out at its average cost. Refuses to take more than what is left."""
    s = a.stock_locked(d, item_id)  # two people cannot take the last bag
    if qty > s["left_qty"] + SMALL:
        raise NotEnough()
    d.run("insert into stock_moves (item_id, move_date, kind, reason, quantity, unit_cost_jod, crop, note) values (%s,%s,'out',%s,%s,%s,%s,%s)",
          (item_id, when, reason, qty, max(0.0, float(s["unit_cost"])), crop, memo or None))


def undo_last(d, item_id):
    """Remove the newest movement of an item, with the expense it created."""
    m = d.query("delete from stock_moves where id = (select max(id) from stock_moves where item_id = %s) returning expense_id", (item_id,))
    if len(m) and pd.notna(m.iloc[0, 0]):
        d.run("delete from farm_expenses where id = %s", (int(m.iloc[0, 0]),))


def moves_table():
    """Every stock movement with the item's name and the value it moved, newest first."""
    f = a.db().farm()
    m = f["stock_moves"].merge(f["stock_items"][["id", "name", "unit"]].rename(columns={"id": "item_id", "name": "item"}), on="item_id")
    m["value_jod"] = m["quantity"] * m["unit_cost_jod"]
    return m.sort_values("id", ascending=False)[["id", "move_date", "item", "kind", "reason", "quantity", "unit", "unit_cost_jod", "value_jod", "crop", "note"]].reset_index(drop=True)


def stock_export(s):
    return s[["name", "category", "unit", "left_qty", "min_qty", "unit_cost", "value_jod", "state"]].set_axis(
        ["Item", "Category", "Unit", "Left", "Minimum", "Average_cost_JOD", "Value_JOD", "Status"], axis=1).round(3)


def item_table(s):
    state = {"ok": t("Enough", "كافٍ"), "low": t("Low, buy more", "قليل، اشترِ"), "out": t("None left", "نفد")}
    rows = ""
    for r in s.sort_values("state", key=lambda x: x.map({"out": 0, "low": 1, "ok": 2})).itertuples():
        days = num(round(r.left_qty / (r.used_30 / 30))) if r.used_30 > 0 and r.left_qty > 0 else "-"
        rows += (f'<tr><td><b>{esc(r.name)}</b><br><span class="hint">{cat(r.category)}</span></td><td>{num(r.left_qty)} {unit(r.unit)}</td>'
                 f'<td>{num(r.min_qty)}</td><td>{r.unit_cost:,.2f}</td><td>{r.value_jod:,.2f}</td><td>{days}</td><td><span class="pill {r.state}">{state[r.state]}</span></td></tr>')
    heads = [t("Item", "المادة"), t("Left", "المتبقي"), t("Minimum", "الحد الأدنى"), t("Average price (JOD)", "متوسط السعر (دينار)"),
             t("Value (JOD)", "القيمة (دينار)"), t("Days left", "تكفي لأيام"), t("Status", "الحالة")]
    a.html('<div class="tblwrap"><table class="tbl"><tr>' + "".join(f"<th>{h}</th>" for h in heads) + f"</tr>{rows}</table></div>")
    a.html('<p class="hint" style="margin-top:8px">' + t("Days left is based on what you used on crops in the last 30 days.", "عدد الأيام محسوب من استخدامك على المحاصيل في آخر 30 يوماً.") + "</p>")


def pick(s, label, key):
    names = dict(zip(s["id"], s["name"]))
    i = st.selectbox(label, list(names), format_func=names.get, key=key)
    return s[s["id"] == i].iloc[0]


def flow(r, qty, left, value):
    u = unit(r["unit"])
    a.html(f'''<div class="flow"><div><div class="l">{t("You have now", "لديك الآن")}</div><div class="v">{num(r["left_qty"])} {u}</div><div class="s">{jod(r["value_jod"], 2)}</div></div>
        <div><div class="l">{t("This change", "هذا التغيير")}</div><div class="v">{"" if not qty else "+" if left > r["left_qty"] else "−"}{num(qty)} {u}</div><div class="s">{jod(abs(value - r["value_jod"]), 2)}</div></div>
        <div><div class="l">{t("You will have", "سيبقى لديك")}</div><div class="v">{num(left)} {u}</div><div class="s">{jod(value, 2)}</div></div></div>''')
    st.write("")


def take_out(s, edit):
    have = s[s["left_qty"] > 0]
    if have.empty:
        return a.note(t("Nothing is left to take out. Add stock first.", "لا يوجد مخزون لإخراجه. أضف مخزوناً أولاً."))
    r = pick(have, t("What are you taking out?", "ماذا ستُخرج؟"), "out_item")
    c = st.columns(2)
    qty = c[0].number_input(t(f"How much? ({r['unit']})", f"كم الكمية؟ ({unit(r['unit'])})"), min_value=0.0, step=1.0, key=f"out_qty_{r['id']}")
    reason = c[1].selectbox(t("Why?", "لماذا؟"), OUT, format_func=why)
    c = st.columns(2)
    crop = c[0].selectbox(t("For which crop?", "لأي محصول؟"), a.crops(), format_func=cr) if reason == OUT[0] else None
    when = c[1].date_input(words()["date"], date.today(), max_value=date.today(), format="DD/MM/YYYY", key="out_when")
    left, cost = float(r["left_qty"]) - qty, qty * float(r["unit_cost"])
    if left < -SMALL:
        return a.note(t(f"You only have {num(r['left_qty'])} {r['unit']}.", f"لديك فقط {num(r['left_qty'])} {unit(r['unit'])}."), "bad")
    left = max(0.0, left)
    flow(r, qty, left, max(0.0, float(r["value_jod"]) - cost))
    if qty:
        if left <= r["min_qty"]:
            a.note(t(f"This leaves you at or below your minimum of {num(r['min_qty'])}. Plan to buy more.", f"ستصل إلى الحد الأدنى ({num(r['min_qty'])}) أو أقل. خطط للشراء."), "warn")
        if crop:
            a.note(t(f"{jod(cost, 2)} will be counted as input cost for {cr(crop)}.", f"سيُحسب {jod(cost, 2)} ككلفة مواد على {cr(crop)}."))
        elif reason == "Damaged or expired":
            a.note(t(f"You lose {jod(cost, 2)} of stock.", f"تخسر مخزوناً بقيمة {jod(cost, 2)}."), "warn")
    if edit and st.button(t("Take it out", "أخرج الكمية"), type="primary", disabled=qty <= 0):
        try:
            a.db().together(lambda d: stock_out(d, int(r["id"]), when, qty, reason, crop))
        except NotEnough:
            return a.note(t("Someone just used this item and there is not enough left. Reload the page.", "استُخدمت هذه المادة للتو ولم تعد الكمية كافية. أعد تحميل الصفحة."), "bad")
        done(t(f"Saved. {num(left)} {r['unit']} of {r['name']} left.", f"تم الحفظ. بقي {num(left)} {unit(r['unit'])} من {r['name']}."))


def put_in(s, edit):
    r = pick(s, t("What came in?", "ماذا دخل؟"), "in_item")
    m = a.db().farm()["stock_moves"]
    last = m[(m["item_id"] == r["id"]) & (m["kind"] == "in")].sort_values("id")["unit_cost_jod"]
    last = float(last.iloc[-1]) if len(last) else 0.0
    c = st.columns(2)
    qty = c[0].number_input(t(f"How much? ({r['unit']})", f"كم الكمية؟ ({unit(r['unit'])})"), min_value=0.0, step=1.0, key=f"in_qty_{r['id']}")
    price = c[1].number_input(t(f"Price for one {r['unit']} (JOD)", f"سعر الوحدة، {unit(r['unit'])} (دينار)"), min_value=0.0, value=last, step=0.5, key=f"in_price_{r['id']}")
    c = st.columns(2)
    reason = c[0].selectbox(t("Why?", "لماذا؟"), IN, format_func=why, key=f"in_why_{a.is_ar()}")
    when = c[1].date_input(words()["date"], date.today(), max_value=date.today(), format="DD/MM/YYYY", key="in_when")
    exp = reason == "Bought" and st.checkbox(t("Also save it as a farm expense", "سجله أيضاً كمصروف للمزرعة"), value=True)
    left, value = float(r["left_qty"]) + qty, float(r["value_jod"]) + qty * price
    flow(r, qty, left, value)
    if qty and last and abs(price / last - 1) >= .01:
        up = price > last
        a.note(t(f"The price is {abs(price / last - 1):.0%} {'higher' if up else 'lower'} than last time ({last:,.2f} JOD).",
                 f"السعر {'أعلى' if up else 'أقل'} بنسبة {abs(price / last - 1):.0%} من المرة السابقة ({last:,.2f} دينار)."), "warn" if up else "")
    if edit and st.button(t("Add to the warehouse", "أضف إلى المستودع"), type="primary", disabled=qty <= 0 or (reason == "Bought" and price <= 0)):
        a.db().together(lambda d: stock_in(d, int(r["id"]), when, qty, price, reason, expense=(r["category"], r["name"]) if exp else None))
        done(t(f"Saved. You now have {num(left)} {r['unit']} of {r['name']}.", f"تم الحفظ. لديك الآن {num(left)} {unit(r['unit'])} من {r['name']}."))


def new_item(s):
    with st.form("new_item", clear_on_submit=True, border=False):
        c = st.columns(3)
        name = c[0].text_input(t("Item name", "اسم المادة"), max_chars=80).strip()
        category = c[1].selectbox(t("Type", "النوع"), CATEGORIES, format_func=cat)
        u = c[2].selectbox(t("Counted in", "وحدة القياس"), UNITS, format_func=unit)
        c = st.columns(3)
        qty = c[0].number_input(t("How much is in the store now?", "كم يوجد في المستودع الآن؟"), min_value=0.0, step=1.0)
        price = c[1].number_input(t("Price for one (JOD)", "سعر الوحدة (دينار)"), min_value=0.0, step=0.5)
        low = c[2].number_input(t("Warn me when it falls to", "نبهني عندما تصل إلى"), min_value=0.0, step=1.0)
        if st.form_submit_button(t("Save the item", "احفظ المادة"), type="primary"):
            if not name:
                st.warning(t("Write the item name.", "اكتب اسم المادة."))
            elif name.casefold() in set(s["name"].str.casefold()):
                st.warning(t("This item is already in the warehouse.", "هذه المادة موجودة في المستودع."))
            else:
                def work(d):
                    i = add_item(d, name, category, u, low)
                    if qty > 0:
                        stock_in(d, i, date.today(), qty, price, "Already in the store")
                a.db().together(work)
                done(t(f"{name} is in the warehouse.", f"تمت إضافة {name} إلى المستودع."))


def history(s, edit):
    m = moves_table()
    if m.empty:
        return a.empty(t("No movements yet.", "لا توجد حركات بعد."))
    show = pd.DataFrame({"d": m["move_date"], "i": m["item"], "w": m["reason"].map(why),
                         "q": [f"{'+' if k == 'in' else '−'}{num(q)} {unit(u)}" for k, q, u in zip(m["kind"], m["quantity"], m["unit"])],
                         "v": m["value_jod"], "c": m["crop"].map(lambda x: cr(x) if x else "")})
    st.dataframe(show, hide_index=True, width="stretch", height=min(400, 40 + 35 * len(show)), column_config={
        "d": st.column_config.DateColumn(words()["date"], format="DD/MM/YYYY"), "i": t("Item", "المادة"), "w": t("Reason", "السبب"),
        "q": t("Change", "التغيير"), "v": st.column_config.NumberColumn(t("Value (JOD)", "القيمة (دينار)"), format="%.2f"), "c": t("Crop", "المحصول")})
    a.download_row(m, "Stock movements", "moves")
    if edit:
        with st.expander(t("Fix a mistake", "تصحيح خطأ")):
            r = pick(s, t("Item", "المادة"), "fix_item")
            mine = m[m["item"] == r["name"]]
            c = st.columns(2)
            if c[0].button(t("Undo its last movement", "تراجع عن آخر حركة"), disabled=mine.empty):
                a.db().together(lambda d: undo_last(d, int(r["id"])))
                done(t("The last movement was undone.", "تم التراجع عن آخر حركة."))
            sure = c[1].checkbox(t("I want to delete this item and its history", "أريد حذف هذه المادة وسجل حركاتها"), key=f"sure_{r['id']}")
            if c[1].button(t("Delete the item", "احذف المادة"), disabled=not sure):
                a.db().run("delete from stock_items where id = %s", (int(r["id"]),))
                done(t("Item deleted. Expenses already saved are kept.", "تم حذف المادة. المصاريف المسجلة باقية."))


def done(message):
    """Show the message after the page reloads, with empty quantity boxes."""
    st.session_state["stock_done"] = message
    for k in [k for k in st.session_state if str(k).startswith(("out_qty", "in_qty", "in_price"))]:
        del st.session_state[k]
    a.refresh()


def show():
    if "stock_done" in st.session_state:
        st.toast(st.session_state.pop("stock_done"), icon="✅")
    a.html('<p class="hint">' + t("Everything you keep in the store: how much is left, what it cost, and what changes when you use it.",
                                   "كل ما تحفظه في المستودع: كم بقي، وكم كلّف، وماذا يتغير عند استخدامه.") + "</p>")
    s, edit = a.stock(), a.can_edit()
    if s.empty:
        with st.container(border=True, key="card_nostock"):
            a.empty(t("The warehouse is empty.", "المستودع فارغ."))
            a.html('<div class="flow">' + "".join(f'<div><div class="v">{i}</div><div class="s">{x}</div></div>' for i, x in enumerate([
                t("Add each item you keep, with its price and the amount where you want a warning.", "أضف كل مادة تحفظها مع سعرها والحد الذي تريد التنبيه عنده."),
                t("When you use some, take it out and choose the crop. You see what is left before you save.", "عند الاستخدام أخرج الكمية واختر المحصول. ترى المتبقي قبل الحفظ."),
                t("The app keeps the value of the store, the cost of each crop, and warns you before you run out.", "يحسب التطبيق قيمة المستودع وكلفة كل محصول وينبهك قبل النفاد.")], 1)) + "</div>")
            st.write("")
    else:
        low = s[s["state"] != "ok"]
        m = moves_table()
        used = m[(m["kind"] == "out") & m["crop"].notna()].groupby("crop")["value_jod"].sum().sort_values().rename("v").reset_index()
        lost = float(m.loc[m["reason"] == "Damaged or expired", "value_jod"].sum())
        a.kpis([("building-store.png", t("Value in the warehouse", "قيمة المستودع"), jod(s["value_jod"].sum(), 2), t(f"{len(s)} items", f"عدد المواد: {len(s)}"), False),
                ("calendar-stats.png", t("Need buying", "تحتاج شراء"), str(len(low)), t("at or below the minimum", "عند الحد الأدنى أو أقل"), len(low) > 0),
                ("plant-2.png", t("Used on crops", "استُخدم على المحاصيل"), jod(used["v"].sum(), 2), t("since you started", "منذ البداية"), False),
                ("wallet.png", t("Damaged or expired", "تالف أو منتهي"), jod(lost, 2), t("money lost", "مال ضائع"), lost > 0)])
        with st.container(border=True, key="card_items"):
            a.sect(t("What is in the store", "ما يوجد في المستودع"))
            item_table(s)
            a.download_row(stock_export(s), "Warehouse", "stock")
    if not edit:
        a.ask_password("unlock_store")
    if s.empty:
        if edit:
            with st.container(border=True, key="card_first"):
                a.sect(t("Add your first item", "أضف أول مادة"))
                new_item(s)
        return
    with st.container(border=True, key="card_act"):
        acts = {"out": t("Take out", "إخراج"), "in": t("Add stock", "إضافة مخزون"), "new": t("New item", "مادة جديدة"), "log": t("History", "سجل الحركات")}
        if not edit:
            acts.pop("new")
        act = st.segmented_control("Action", list(acts), default="out", format_func=acts.get, required=True, label_visibility="collapsed", key="act") or "out"
        {"out": lambda: take_out(s, edit), "in": lambda: put_in(s, edit), "new": lambda: new_item(s), "log": lambda: history(s, edit)}[act]()
    if len(used):
        with st.container(border=True, key="card_used"):
            a.sect(t("Materials used by each crop (JOD)", "المواد المستخدمة لكل محصول (دينار)"),
                   t("Taken from the warehouse, at average cost.", "من المستودع، بمتوسط الكلفة."))
            a.bars([cr(x) for x in used["crop"]], used["v"], 2)
