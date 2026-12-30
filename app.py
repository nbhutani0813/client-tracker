# Client service dashboard. Reads tracker.db (made-up data) and shows what to work on first.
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

# Build the made-up data if it is missing or was not made today, so the dates stay current
db_file = Path("tracker.db")
if not db_file.exists() or date.fromtimestamp(db_file.stat().st_mtime) != date.today():
    subprocess.run([sys.executable, "make_data.py"], check=True)


def run_sql(sql, params=()):
    """Run a SQL query on the database and return the results as a table."""
    db = sqlite3.connect("tracker.db")
    table = pd.read_sql_query(sql, db, params=params)
    db.close()
    return table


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

# A request is overdue if it is still open and was due before today
OVERDUE = "requests.status = 'Open' AND requests.due_date < date('now', 'localtime')"

st.title("Client Tracker")
st.caption("Shows which clients need attention first. All clients and requests are made up.")

# ---------- 1. The big numbers ----------
open_count = run_sql("SELECT COUNT(*) AS n FROM requests WHERE status = 'Open'")["n"][0]
overdue_count = run_sql(f"SELECT COUNT(*) AS n FROM requests WHERE {OVERDUE}")["n"][0]
avg_days = run_sql("""
    SELECT AVG(julianday(closed_date) - julianday(opened_date)) AS n
    FROM requests
    WHERE status = 'Closed'
""")["n"][0]

col1, col2, col3 = st.columns(3)
col1.metric("Open requests", int(open_count))
col2.metric("Overdue", int(overdue_count))
col3.metric("Average days to fix", f"{avg_days:.1f}")

# ---------- 2. What to work on first ----------
st.subheader("Work on these first")
st.write("Most urgent type of problem first. If two are the same type, the older one goes first.")

worklist = run_sql(f"""
    SELECT clients.name AS "Client",
           requests.request_type AS "Problem",
           requests.due_date AS "Due date",
           CAST(julianday(date('now', 'localtime')) - julianday(requests.due_date) AS INTEGER)
               AS "Days overdue"
    FROM requests
    JOIN clients ON clients.client_id = requests.client_id
    WHERE {OVERDUE}
    ORDER BY {URGENCY}, requests.due_date
""")
st.dataframe(worklist, hide_index=True)

# ---------- 3. Overdue requests by client ----------
st.subheader("Overdue requests by client")

by_client = run_sql(f"""
    SELECT clients.name AS "Client", COUNT(*) AS "Overdue"
    FROM requests
    JOIN clients ON clients.client_id = requests.client_id
    WHERE {OVERDUE}
    GROUP BY clients.name
""")
chart = alt.Chart(by_client).mark_bar().encode(
    x=alt.X("Overdue", axis=alt.Axis(tickMinStep=1, format="d")),  # whole numbers only
    y=alt.Y("Client", sort="-x", title=None, axis=alt.Axis(labelLimit=300)),  # full names
)
st.altair_chart(chart)

# ---------- 4. Before you call a client ----------
st.subheader("Before you call them")

names = run_sql("SELECT name FROM clients ORDER BY name")["name"].tolist()

# Start on the client with the most urgent problem
start = names.index(worklist["Client"][0]) if len(worklist) > 0 else 0
client = st.selectbox("Pick a client", names, index=start)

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
""", (client,))

client_open = int((history["Status"] == "Open").sum())
client_overdue = worklist[worklist["Client"] == client]

st.write(f"**{client}** has {client_open} open and {len(client_overdue)} overdue.")

if len(client_overdue) > 0:
    # The worklist is already sorted, so the first row is the most urgent
    top = client_overdue.iloc[0]
    st.write(f"**Bring up first:** {top['Problem'].lower()}, {days_text(top['Days overdue'])} overdue.")
    for _, row in client_overdue.iloc[1:].iterrows():
        st.write(f"**Then:** {row['Problem'].lower()}, {days_text(row['Days overdue'])} overdue.")
else:
    st.write("Nothing is overdue. Good time for a quick check-in.")

st.write("All of their requests:")
st.dataframe(history, hide_index=True)
