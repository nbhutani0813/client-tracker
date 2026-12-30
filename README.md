# Client Tracker

A small dashboard that shows a client service team which clients need attention first, and why.

**All clients and requests are made up.** I built this to learn what a client service team at a bank deals with day to day.

## What it does

- Shows how many requests are open, how many are overdue, and the average days to fix one
- Ranks overdue requests so the most urgent one is on top
- Shows which clients have the most overdue requests
- Gives a short "before you call them" summary for any client, with their full history

## How it decides what's urgent

1. Failed trade: money is at risk
2. Late report
3. Account opening
4. Fee question

If two requests are the same type, the one that has been overdue longer goes first.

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
