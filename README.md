# Client Tracker

A small dashboard that shows a client service team which clients need attention first, and how much money is involved.

**All clients, requests and dollar amounts are made up.** I built this to learn what a client service team at a bank deals with day to day.

## What it does

- **Today:** ranks overdue requests, shows what's due in the next 2 days, and flags problems that keep happening
- **The money:** shows how much of the bank's fees come from clients who are waiting, plus each client's fee rate and change from last year
- **What if:** pick which problems to fix today, or change what a client pays next year, and see what happens to the numbers
- **Before you call:** a quick summary of any client, with their money and full history

## How it decides what's urgent

1. Failed trade: money is at risk
2. Late report
3. Account opening
4. Fee question

If two requests are the same type, the one that has been overdue longer goes first.

## How the money math works

- **Fees from waiting clients:** yearly fees from every client with at least one overdue request. This is how much business is involved, not a prediction of what would be lost.
- **Fee rate:** yearly fees divided by assets held, in basis points (1 basis point is 0.01%)
- **Cost of a failed trade:** trade value x 4% a year x days stuck / 360. The 4% is my assumption.

## Why not use an issue tracker?

A real team would log these in a tool like ServiceNow or Salesforce. This project focuses on what to do with that data: who to call first, what keeps going wrong, and how much money is involved.

## What I noticed

A client can look fine if you only check one request at a time. One made-up client had three failed trades in four days. Two were already fixed, but the pattern is the real problem to solve.

## Built with

Python, SQL (SQLite), Streamlit, pandas and Altair

## Run it yourself

```
pip install -r requirements.txt
streamlit run app.py
```

The app creates its own data the first time it runs.

## Files

- `app.py`: the dashboard
- `make_data.py`: creates the made-up clients and requests
- `requirements.txt`: the Python packages it needs
