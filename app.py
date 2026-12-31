# Client service dashboard. Reads tracker.db (made-up data) and shows what to work on first
# and how much money is involved.
# Run it with: streamlit run app.py

import sqlite3
import subprocess
import sys
from datetime import date
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Client Tracker", layout="wide")

# Assumption: what it costs per year to have cash stuck in a failed trade
YEARLY_CASH_RATE = 0.04


# ---------- Setup ----------
def data_is_current():
    """True if the database was made today and has the money columns."""
    db_file = Path("tracker.db")
    if not db_file.exists() or date.fromtimestamp(db_file.stat().st_mtime) != date.today():
        return False
    db = sqlite3.connect("tracker.db")
    columns = [row[1] for row in db.execute("PRAGMA table_info(requests)")]
    db.close()
    return "trade_value" in columns


if not data_is_current():
    subprocess.run([sys.executable, "make_data.py"], check=True)


def run_sql(sql, params=()):
    """Run a SQL query on the database and return the results as a table."""
    db = sqlite3.connect("tracker.db")
    table = pd.read_sql_query(sql, db, params=params)
    db.close()
    return table


def money(n):
    """Turn 6300000 into $6.3M."""
    if n >= 1_000_000_000:
        return f"${n / 1_000_000_000:.1f}B"
    if n >= 1_000_000:
        return f"${n / 1_000_000:.1f}M"
    return f"${n:,.0f}"


def days_text(n):
    """Turn 1 into '1 day' and 5 into '5 days'."""
    return "1 day" if n == 1 else f"{n} days"


# The urgency ranking: 1 is the most urgent
URGENCY = """
CASE requests.request_type
  WHEN 'Failed trade' THEN 1
  WHEN 'Late report' THEN 2
  WHEN 'Account opening' THEN 3
  WHEN 'Fee question' THEN 4
END
"""

TODAY = "date('now', 'localtime')"

# A request is overdue if it is still open and was due before today
OVERDUE = f"requests.status = 'Open' AND requests.due_date < {TODAY}"

# ---------- Get the data ----------
open_count = int(run_sql("SELECT COUNT(*) AS n FROM requests WHERE status = 'Open'")["n"][0])

avg_days = run_sql("""
    SELECT AVG(julianday(closed_date) - julianday(opened_date)) AS n
    FROM requests
    WHERE status = 'Closed'
""")["n"][0]

worklist = run_sql(f"""
    SELECT clients.name AS "Client",
           requests.request_type AS "Problem",
           requests.due_date AS "Due date",
           CAST(julianday({TODAY}) - julianday(requests.due_date) AS INTEGER) AS "Days overdue",
           clients.revenue_this_year AS "Client's yearly fees",
           COALESCE(requests.trade_value, 0) AS trade_value  -- 0 if it isn't a failed trade
    FROM requests
    JOIN clients ON clients.client_id = requests.client_id
    WHERE {OVERDUE}
    ORDER BY {URGENCY}, requests.due_date
""")

due_soon = run_sql(f"""
    SELECT clients.name AS "Client",
           requests.request_type AS "Problem",
           requests.due_date AS "Due date"
    FROM requests
    JOIN clients ON clients.client_id = requests.client_id
    WHERE requests.status = 'Open'
      AND requests.due_date BETWEEN {TODAY} AND date('now', 'localtime', '+2 days')
    ORDER BY requests.due_date, {URGENCY}
""")

# One row per client, with their money and how many requests are overdue
clients = run_sql(f"""
    SELECT clients.name,
           clients.client_type,
           clients.assets_held,
           clients.revenue_this_year,
           clients.revenue_last_year,
           SUM(CASE WHEN {OVERDUE} THEN 1 ELSE 0 END) AS overdue
    FROM clients
    LEFT JOIN requests ON requests.client_id = clients.client_id
    GROUP BY clients.client_id
    ORDER BY clients.revenue_this_year DESC
""")

# Failed trades that are still open, and what the stuck cash has cost so far
failed_trades = run_sql(f"""
    SELECT clients.name,
           requests.trade_value,
           CAST(julianday({TODAY}) - julianday(requests.opened_date) AS INTEGER) AS days_open
    FROM requests
    JOIN clients ON clients.client_id = requests.client_id
    WHERE requests.request_type = 'Failed trade' AND requests.status = 'Open'
""")
failed_trades["cost"] = (
    failed_trades["trade_value"] * YEARLY_CASH_RATE * failed_trades["days_open"] / 360
)

# Same client, same problem, 3 or more times within 7 days
repeats = run_sql("""
    SELECT name, request_type, MAX(times) AS times
    FROM (
        SELECT clients.name, first.request_type, COUNT(*) AS times
        FROM requests AS first
        JOIN requests AS later
          ON later.client_id = first.client_id
         AND later.request_type = first.request_type
         AND later.opened_date BETWEEN first.opened_date AND date(first.opened_date, '+6 days')
        JOIN clients ON clients.client_id = first.client_id
        GROUP BY first.request_id
    )
    WHERE times >= 3
    GROUP BY name, request_type
""")

# ---------- The money math ----------
total_revenue = clients["revenue_this_year"].sum()
waiting_revenue = clients.loc[clients["overdue"] > 0, "revenue_this_year"].sum()

clients["share"] = clients["revenue_this_year"] / total_revenue * 100
clients["change"] = (clients["revenue_this_year"] / clients["revenue_last_year"] - 1) * 100
# Fee rate in basis points: 1 basis point is 0.01%
clients["fee_rate"] = clients["revenue_this_year"] / clients["assets_held"] * 10_000

# ---------- The page ----------
st.title("Client Tracker")
st.caption("Which clients need attention first, and how much money is involved. "
           "All clients, requests and dollar amounts are made up.")

col1, col2, col3, col4 = st.columns(4)
col1.metric("Open requests", open_count)
col2.metric("Overdue", len(worklist))
col3.metric("Fees from waiting clients", money(waiting_revenue))
col4.metric("Cash stuck in failed trades", money(failed_trades["trade_value"].sum()))

today_tab, money_tab, what_if_tab, client_tab = st.tabs(
    ["Today", "The money", "What if", "Before you call"]
)

# ---------- Tab 1: Today ----------
with today_tab:
    if len(repeats) > 0:
        st.subheader("Keeps happening")
        for _, row in repeats.iterrows():
            st.warning(f"**{row['name']}**: {row['request_type'].lower()}, "
                       f"{row['times']} times within a week. Find out why.")

    st.subheader("Work on these first")
    st.write("Most urgent type of problem first. If two are the same type, the older one goes first.")
    st.dataframe(
        worklist.drop(columns="trade_value").style
        .format({"Client's yearly fees": money})
        .set_properties(subset=["Days overdue"], color="#e5484d", **{"font-weight": "bold"}),
        hide_index=True,
    )

    st.subheader("Due in the next 2 days")
    if len(due_soon) > 0:
        st.dataframe(due_soon, hide_index=True)
    else:
        st.write("Nothing due in the next 2 days.")

    st.caption(f"Average time to fix a request: {avg_days:.1f} days")

# ---------- Tab 2: The money ----------
with money_tab:
    percent = waiting_revenue / total_revenue * 100
    st.subheader(f"{percent:.0f}% of yearly fees come from clients who are waiting on us")
    # The backslash stops Streamlit from reading $ as a math symbol
    st.write(f"That's \\{money(waiting_revenue)} out of \\{money(total_revenue)}. It doesn't mean we'll "
             "lose it. It shows how much business depends on fixing these.")

    chart_data = pd.DataFrame({
        "Client": clients["name"],
        "Yearly fees ($M)": clients["revenue_this_year"] / 1_000_000,
        "Status": ["Has overdue requests" if n > 0 else "Nothing overdue" for n in clients["overdue"]],
    })
    chart = alt.Chart(chart_data).mark_bar().encode(
        x=alt.X("Yearly fees ($M)", axis=alt.Axis(tickMinStep=1, format="d")),
        y=alt.Y("Client", sort="-x", title=None, axis=alt.Axis(labelLimit=300, labelOverlap=False)),
        color=alt.Color("Status", title=None, legend=alt.Legend(orient="top"),
                        scale=alt.Scale(domain=["Has overdue requests", "Nothing overdue"],
                                        range=["#e5484d", "#8b95a5"])),
    ).properties(height=340)
    st.altair_chart(chart)

    st.subheader("Client by client")
    table = pd.DataFrame({
        "Client": clients["name"],
        "Type": clients["client_type"],
        "Assets we hold": clients["assets_held"].map(money),
        "Yearly fees": clients["revenue_this_year"].map(money),
        "Share of all fees": clients["share"].map("{:.0f}%".format),
        "Change from last year": clients["change"].map("{:+.1f}%".format),
        "Fee rate (basis points)": clients["fee_rate"].map("{:.1f}".format),
        "Overdue": clients["overdue"],
    })
    st.dataframe(table, hide_index=True)
    st.caption("Fee rate = yearly fees divided by assets we hold. 1 basis point is 0.01%.")

    st.subheader("What failed trades are costing")
    if len(failed_trades) > 0:
        for _, row in failed_trades.iterrows():
            st.write(f"**{row['name']}**: \\{money(row['trade_value'])} stuck for "
                     f"{days_text(row['days_open'])}, about \\{money(row['cost'])} in lost interest so far.")
        st.caption(f"Trade value x {YEARLY_CASH_RATE:.0%} a year x days stuck / 360. "
                   f"The {YEARLY_CASH_RATE:.0%} is my assumption.")
    else:
        st.write("No open failed trades.")

# ---------- Tab 3: What if ----------
with what_if_tab:
    st.subheader("What if you fix these today?")
    st.write("You can't fix everything at once. Pick what you'd work on and see what changes.")

    def fix_label(i):
        row = worklist.loc[i]
        return f"{row['Client']}: {row['Problem'].lower()} ({days_text(row['Days overdue'])} overdue)"

    fixed = st.multiselect("Fix these", list(worklist.index), format_func=fix_label)

    # Take out the ones you fixed. A client is still waiting if they have anything left.
    left = worklist.drop(index=fixed)
    fees_before = waiting_revenue
    fees_after = clients.loc[clients["name"].isin(left["Client"]), "revenue_this_year"].sum()
    cash_before = worklist["trade_value"].sum()
    cash_after = left["trade_value"].sum()

    def change_text(before, after):
        """Show how much a number went down, or nothing if it didn't change."""
        return f"-{money(before - after)}" if after < before else None

    x, y, z = st.columns(3)
    x.metric("Overdue", len(left), f"-{len(fixed)}" if fixed else None, delta_color="inverse")
    y.metric("Fees from waiting clients", money(fees_after),
             change_text(fees_before, fees_after), delta_color="inverse")
    z.metric("Cash stuck in overdue trades", money(cash_after),
             change_text(cash_before, cash_after), delta_color="inverse")
    st.caption("A client counts as waiting until everything overdue for them is fixed.")

    st.subheader("What if a client pays more or less next year?")
    left_side, right_side = st.columns(2)
    changed = left_side.selectbox("Client", clients["name"], key="what_if_client")
    percent_change = right_side.slider("Change in their yearly fees", -100, 50, -10, step=5, format="%d%%")

    client_fees = clients.loc[clients["name"] == changed, "revenue_this_year"].iloc[0]
    new_total = total_revenue + client_fees * percent_change / 100
    total_change = (new_total / total_revenue - 1) * 100

    st.metric("Total yearly fees", money(new_total), f"{total_change:+.1f}% from {money(total_revenue)} now")
    st.caption("-100% means they leave. This assumes every other client stays the same. "
               "It's a what-if, not a prediction.")

# ---------- Tab 4: Before you call ----------
with client_tab:
    names = sorted(clients["name"])
    # Start on the client with the most urgent problem
    start = names.index(worklist["Client"][0]) if len(worklist) > 0 else 0
    picked = st.selectbox("Pick a client", names, index=start)

    info = clients[clients["name"] == picked].iloc[0]
    a, b, c = st.columns(3)
    a.metric("Assets we hold", money(info["assets_held"]))
    b.metric("Yearly fees", money(info["revenue_this_year"]), f"{info['change']:+.1f}% from last year")
    c.metric("Share of all fees", f"{info['share']:.0f}%")

    # The ? gets filled in with the client you picked
    history = run_sql(f"""
        SELECT requests.request_type AS "Problem",
               requests.opened_date AS "Opened",
               requests.due_date AS "Due date",
               requests.closed_date AS "Closed",
               requests.status AS "Status"
        FROM requests
        JOIN clients ON clients.client_id = requests.client_id
        WHERE clients.name = ?
        ORDER BY requests.status DESC, {URGENCY}, requests.due_date
    """, (picked,))

    overdue_here = worklist[worklist["Client"] == picked]
    if len(overdue_here) > 0:
        # The worklist is already sorted, so the first row is the most urgent
        top = overdue_here.iloc[0]
        st.write(f"**Bring up first:** {top['Problem'].lower()}, {days_text(top['Days overdue'])} overdue.")
        for _, row in overdue_here.iloc[1:].iterrows():
            st.write(f"**Then:** {row['Problem'].lower()}, {days_text(row['Days overdue'])} overdue.")
    else:
        st.write("Nothing is overdue. Good time for a quick check-in.")

    for _, row in repeats[repeats["name"] == picked].iterrows():
        st.write(f"**Keeps happening:** {row['request_type'].lower()}, {row['times']} times within a week.")

    if info["change"] < 0:
        st.write("**Watch out:** their fees are down from last year, so service matters even more here.")

    st.write("All of their requests:")
    st.dataframe(history, hide_index=True)

st.divider()
st.caption("Built by Narun Bhutani · [LinkedIn](https://www.linkedin.com/in/narun-bhutani-704211288) · "
           "[Code](https://github.com/nbhutani0813/client-tracker)")
