# Creates tracker.db: a small database of MADE-UP clients and service requests.
# Run it again any time to rebuild the data with dates relative to today.

import random
import sqlite3
from datetime import date, timedelta

random.seed(7)  # same "random" data every time, so your numbers stay consistent
today = date.today()

# (id, name, type of client, how often their requests run late)
clients = [
    (1, "Harborline Asset Management", "Asset manager", 0.55),
    (2, "Maple Ridge Pension Fund", "Pension fund", 0.15),
    (3, "Northgate Wealth Advisors", "RIA", 0.30),
    (4, "Silver Birch Insurance", "Insurer", 0.20),
    (5, "Copperfield Capital", "Hedge fund", 0.40),
]

# request type: how many days the team has to finish it
days_allowed = {
    "Failed trade": 2,
    "Late report": 3,
    "Fee question": 5,
    "Account opening": 10,
}

# Start fresh each time
db = sqlite3.connect("tracker.db")
db.execute("DROP TABLE IF EXISTS requests")
db.execute("DROP TABLE IF EXISTS clients")

db.execute("""
    CREATE TABLE clients (
        client_id   INTEGER PRIMARY KEY,
        name        TEXT,
        client_type TEXT
    )
""")
db.execute("""
    CREATE TABLE requests (
        request_id   INTEGER PRIMARY KEY,
        client_id    INTEGER REFERENCES clients(client_id),
        request_type TEXT,
        priority     TEXT,
        opened_date  TEXT,
        due_date     TEXT,
        closed_date  TEXT,   -- empty (NULL) means it is still open
        status       TEXT
    )
""")

for client_id, name, client_type, late_chance in clients:
    db.execute("INSERT INTO clients VALUES (?, ?, ?)", (client_id, name, client_type))

for request_id in range(1, 41):
    client_id, name, client_type, late_chance = random.choice(clients)
    request_type = random.choice(list(days_allowed))
    allowed = days_allowed[request_type]
    priority = "High" if request_type == "Failed trade" else random.choice(["Medium", "Low"])

    opened = today - timedelta(days=random.randint(1, 18))
    due = opened + timedelta(days=allowed)

    # Decide how long the request takes: late or on time
    if random.random() < late_chance:
        days_taken = allowed + random.randint(2, 12)
    else:
        days_taken = random.randint(1, allowed)
    finished = opened + timedelta(days=days_taken)

    # If it would finish in the future, it is still open today
    if finished <= today:
        closed, status = finished.isoformat(), "Closed"
    else:
        closed, status = None, "Open"

    db.execute(
        "INSERT INTO requests VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (request_id, client_id, request_type, priority,
         opened.isoformat(), due.isoformat(), closed, status),
    )

db.commit()

# Print a quick check so you can see it worked
total = db.execute("SELECT COUNT(*) FROM requests").fetchone()[0]
still_open = db.execute("SELECT COUNT(*) FROM requests WHERE status = 'Open'").fetchone()[0]
print(f"Done! Made {len(clients)} clients and {total} requests ({still_open} still open).")
print("\nFirst 5 requests:")
for row in db.execute("""
    SELECT r.request_id, c.name, r.request_type, r.due_date, r.status
    FROM requests r
    JOIN clients c ON c.client_id = r.client_id
    LIMIT 5
"""):
    print(row)

db.close()
