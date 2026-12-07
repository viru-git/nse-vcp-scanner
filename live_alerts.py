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

# Fraction of 375-min NSE session elapsed (clamped between 5% and 100%)
mins_elapsed = max(15, (now_ist.hour * 60 + now_ist.minute) - (9 * 60 + 15))
day_fraction = min(1.0, max(0.05, mins_elapsed / 375.0))

for stock in watchlist:
    ticker = stock["ticker"]
    if ticker in sent_today["tickers"]:
        continue

    pivot = stock["pivot"]
    sl = stock["stopLoss"]

    # Fetch 5d of 5m candles so we have a clean 20-bar intraday volume baseline
    df = yf.download(f"{ticker}.NS", period="5d", interval="5m", progress=False)
    if df.empty or len(df) < 25:
        continue
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    # Filter strictly to today's IST session candles
    df_ist = df.copy()
    if df_ist.index.tz is None:
        df_ist.index = df_ist.index.tz_localize("UTC").tz_convert(IST)
    else:
        df_ist.index = df_ist.index.tz_convert(IST)

    today_df = df_ist[df_ist.index.strftime("%Y-%m-%d") == today_str]
    if today_df.empty:
        continue

    ltp = round(float(today_df["Close"].iloc[-1]), 2)
    latest_bar_vol = float(today_df["Volume"].iloc[-1])
    avg_5m_vol = float(df_ist["Volume"].tail(25).iloc[:-1].mean())
    bar_vol_ratio = round(latest_bar_vol / avg_5m_vol, 2) if avg_5m_vol > 0 else 0

    # Estimate full-day volume pace vs prior 5-day average daily volume
    prior_days = df_ist[df_ist.index.strftime("%Y-%m-%d") != today_str]
    avg_daily_vol = prior_days.groupby(prior_days.index.strftime("%Y-%m-%d"))["Volume"].sum().mean()
    today_cum_vol = float(today_df["Volume"].sum())
    projected_rvol = round((today_cum_vol / day_fraction) / avg_daily_vol, 2) if avg_daily_vol > 0 else 0

    # Trigger only if LTP is currently ABOVE Pivot AND either:
    # 1) Projected full-day RVOL >= 1.4x average, OR
    # 2) Current 5m breakout bar volume >= 2.0x average 5m volume
    price_confirmed = ltp >= pivot
    volume_confirmed = (projected_rvol >= 1.4) or (bar_vol_ratio >= 2.0)

    if price_confirmed and volume_confirmed:
        body = (
            f"LTP: ₹{ltp} (Pivot: ₹{pivot}) | SL: ₹{sl}\n"
            f"RVOL Pace: {projected_rvol}x | 5m Bar Vol: {bar_vol_ratio}x\n"
            f"Score: {stock.get('setupScore', '-')}/100 ({stock.get('tradeStyle', 'VCP')})"
        )
        requests.post(
            f"https://ntfy.sh/{TOPIC}",
            data=body.encode("utf-8"),
            headers={
                "Title": f"High-Vol VCP Breakout: {ticker}",
                "Priority": "high",
                "Tags": "chart_with_upwards_trend,fire",
                "Click": "https://viru-git.github.io/nse-vcp-scanner/",
            },
            timeout=10,
        )
        sent_today["tickers"].append(ticker)

with open(alert_log_file, "w") as f:
    json.dump(sent_today, f)
