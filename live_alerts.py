import json, os, requests
import yfinance as yf
import pandas as pd
from datetime import datetime, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30))
now_ist = datetime.now(IST)
print(f"Running live_alerts at {now_ist.strftime('%Y-%m-%d %H:%M:%S IST')}")

if now_ist.weekday() >= 5 or not ((10, 0) <= (now_ist.hour, now_ist.minute) <= (15, 0)):
    print("Outside market alert window (10:00-15:00 IST Mon-Fri). Exiting.")
    exit(0)

TOPIC = os.environ.get("NTFY_TOPIC")
if not TOPIC:
    print("ERROR: NTFY_TOPIC secret is missing!")
    exit(0)

with open("vcp_results.json") as f:
    watchlist = json.load(f).get("data", [])
print(f"Loaded {len(watchlist)} stocks from vcp_results.json")

alert_log_file = "sent_alerts.json"
today_str = now_ist.strftime("%Y-%m-%d")
sent_today = json.load(open(alert_log_file)) if os.path.exists(alert_log_file) else {}
if sent_today.get("date") != today_str:
    sent_today = {"date": today_str, "keys": []}

mins_elapsed = max(45, (now_ist.hour * 60 + now_ist.minute) - (9 * 60 + 15))
day_fraction = min(1.0, mins_elapsed / 375.0)

eligible_count = 0
alerts_sent = 0

for stock in watchlist:
    ticker = stock["ticker"]
    style = stock.get("tradeStyle", "POSITIONAL")
    side = stock.get("side", "LONG")
    score = float(stock.get("setupScore", 0))
    winnable_pct = float(stock.get("histWinRate", 0))
    bt_trades = int(stock.get("backtestTrades", 3))
    cap_cat = stock.get("capCategory", "Nifty 500")

    # Enforce Conditions: Score > 70, Backtested (>= 2 trades, Winnable >= 50%)
    if score <= 70.0 or bt_trades < 2 or winnable_pct < 50.0:
        continue

    eligible_count += 1
    alert_key = f"{ticker}_{style}_{side}"
    if alert_key in sent_today["keys"]:
        continue

    pivot = stock["pivot"]
    sl = stock["stopLoss"]

    df = yf.download(f"{ticker}.NS", period="5d", interval="5m", progress=False)
    if df.empty or len(df) < 25:
        continue
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC").tz_convert(IST)
    else:
        df.index = df.index.tz_convert(IST)

    today_df = df[df.index.strftime("%Y-%m-%d") == today_str]
    if len(today_df) < 6:
        continue

    ltp = round(float(today_df["Close"].iloc[-1]), 2)
    if ltp <= 100.0:
        continue

    latest_bar_vol = float(today_df["Volume"].iloc[-1])
    avg_5m_vol = float(df["Volume"].tail(25).iloc[:-1].mean())
    bar_vol_ratio = round(latest_bar_vol / avg_5m_vol, 2) if avg_5m_vol > 0 else 0

    prior_days = df[df.index.strftime("%Y-%m-%d") != today_str]
    avg_daily_vol = (
        prior_days.groupby(prior_days.index.strftime("%Y-%m-%d"))["Volume"]
        .sum()
        .mean()
    )
    projected_rvol = (
        round((float(today_df["Volume"].sum()) / day_fraction) / avg_daily_vol, 2)
        if avg_daily_vol > 0
        else 0
    )
    vol_ok = projected_rvol >= 1.15 or bar_vol_ratio >= 1.6

    if style == "INTRADAY":
        orb_high = round(float(today_df.iloc[:6]["High"].max()), 2)
        orb_low = round(float(today_df.iloc[:6]["Low"].min()), 2)
        tp = (today_df["High"] + today_df["Low"] + today_df["Close"]) / 3.0
        vwap = round(
            float((tp * today_df["Volume"]).sum() / max(1, today_df["Volume"].sum())), 2
        )

        if side == "SHORT":
            trigger_price = orb_low
            stop_price = round(min(orb_high, vwap * 1.005), 2)
            triggered = (ltp < trigger_price and ltp <= vwap) and vol_ok
            rr_2 = round(trigger_price - 2 * max(0.05, stop_price - trigger_price), 2)
            title = f"[INTRADAY SHORT] {ticker} ({cap_cat}) • Winnable {winnable_pct}%"
            tags = "chart_with_downwards_trend,red_circle"
        else:
            trigger_price = orb_high
            stop_price = round(max(orb_low, vwap * 0.995), 2)
            triggered = (ltp > trigger_price and ltp >= vwap) and vol_ok
            rr_2 = round(trigger_price + 2 * max(0.05, trigger_price - stop_price), 2)
            title = f"[INTRADAY LONG] {ticker} ({cap_cat}) • Winnable {winnable_pct}%"
            tags = "zap,chart_with_upwards_trend"
    else:
        trigger_price = pivot
        stop_price = sl
        triggered = (ltp >= trigger_price) and vol_ok
        rr_2 = round(trigger_price + 2 * max(0.05, trigger_price - stop_price), 2)
        title = f"[SWING VCP] {ticker} ({cap_cat}) • Winnable {winnable_pct}%"
        tags = "rocket,chart_with_upwards_trend"

    print(
        f"Check {ticker} [{style}/{side}]: LTP={ltp}, Trigger={trigger_price}, "
        f"RVOL={projected_rvol}x, BarVol={bar_vol_ratio}x, Score={score}, Win={winnable_pct}% -> Triggered={triggered}"
    )

    if triggered:
        action_word = "Short Below" if side == "SHORT" else "Buy Above"
        body = (
            f"{action_word}: ₹{trigger_price} (LTP: ₹{ltp}) | SL: ₹{stop_price} | 2R Target: ₹{rr_2}\n"
            f"Winnable: {winnable_pct}% ({bt_trades} backtested) | Score: {score}% | RVOL: {projected_rvol}x"
        )
        r = requests.post(
            f"https://ntfy.sh/{TOPIC}",
            data=body.encode("utf-8"),
            headers={
                "Title": title,
                "Priority": "high",
                "Tags": tags,
                "Click": "https://viru-git.github.io/nse-vcp-scanner/",
            },
            timeout=10,
        )
        print(f"Sent ntfy alert for {ticker}: HTTP {r.status_code}")
        sent_today["keys"].append(alert_key)
        alerts_sent += 1

print(f"Summary: Eligible={eligible_count}/{len(watchlist)}, AlertsSent={alerts_sent}")
with open(alert_log_file, "w") as f:
    json.dump(sent_today, f)
