import json, os, requests
import yfinance as yf
import pandas as pd
from datetime import datetime, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30))
now_ist = datetime.now(IST)

# Only run during NSE market hours (9:15 AM - 3:30 PM IST, Mon-Fri)
if now_ist.weekday() >= 5 or not ((9, 15) <= (now_ist.hour, now_ist.minute) <= (15, 30)):
    exit(0)

TOPIC = os.environ.get("NTFY_TOPIC")
if not TOPIC:
    exit(0)

with open("vcp_results.json") as f:
    watchlist = json.load(f).get("data", [])

alert_log_file = "sent_alerts.json"
today_str = now_ist.strftime("%Y-%m-%d")
sent_today = json.load(open(alert_log_file)) if os.path.exists(alert_log_file) else {}
if sent_today.get("date") != today_str:
    sent_today = {"date": today_str, "tickers": []}

for stock in watchlist:
    ticker = stock["ticker"]
    if ticker in sent_today["tickers"]:
        continue

    pivot = stock["pivot"]
    sl = stock["stopLoss"]
    df = yf.download(f"{ticker}.NS", period="2d", interval="5m", progress=False)
    if df.empty:
        continue
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    ltp = round(float(df["Close"].iloc[-1]), 2)
    day_high = round(float(df["High"].max()), 2)

    if ltp >= pivot or day_high >= pivot:
        body = (
            f"LTP: ₹{ltp} | Pivot: ₹{pivot} | SL: ₹{sl}\n"
            f"Score: {stock.get('setupScore', '-')}/100 ({stock.get('tradeStyle', 'VCP')}) | "
            f"Contractions: {stock['contractions']}"
        )
        requests.post(
            f"https://ntfy.sh/{TOPIC}",
            data=body.encode("utf-8"),
            headers={
                "Title": f"VCP Breakout: {ticker}",
                "Priority": "high",
                "Tags": "chart_with_upwards_trend,rocket",
                "Click": "https://viru-git.github.io/nse-vcp-scanner/",
            },
            timeout=10,
        )
        sent_today["tickers"].append(ticker)

with open(alert_log_file, "w") as f:
    json.dump(sent_today, f)
