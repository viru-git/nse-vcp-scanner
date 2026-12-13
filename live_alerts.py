import json, os, requests
import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30))
now_ist = datetime.now(IST)
today_str = now_ist.strftime("%Y-%m-%d")
print(f"Running live_alerts at {now_ist.strftime('%Y-%m-%d %H:%M:%S IST')}")

if now_ist.weekday() >= 5 or not ((10, 0) <= (now_ist.hour, now_ist.minute) <= (15, 0)):
    print("Outside market alert window (10:00-15:00 IST Mon-Fri). Exiting.")
    exit(0)

TOPIC = os.environ.get("NTFY_TOPIC")
if not TOPIC:
    print("ERROR: NTFY_TOPIC secret is missing!")
    exit(0)

STATE_FILE = "strategy_state.json"
JOURNAL_FILE = "trade_journal.json"
DEFAULT_STRATS = {
    "INTRADAY_LONG": {"minScore": 72.0, "minRvol": 1.25, "minWinPct": 50.0, "weight": 1.0},
    "INTRADAY_SHORT": {"minScore": 72.0, "minRvol": 1.25, "minWinPct": 50.0, "weight": 1.0},
    "POSITIONAL_LONG": {"minScore": 72.0, "minRvol": 1.35, "minWinPct": 52.0, "weight": 1.0},
}

state = json.load(open(STATE_FILE)) if os.path.exists(STATE_FILE) else {"strategies": DEFAULT_STRATS}
strat_cfg = state.get("strategies", DEFAULT_STRATS)
journal = json.load(open(JOURNAL_FILE)) if os.path.exists(JOURNAL_FILE) else []

with open("vcp_results.json") as f:
    watchlist = json.load(f).get("data", [])
print(f"Loaded {len(watchlist)} stocks from vcp_results.json")

alert_log_file = "sent_alerts.json"
sent_today = json.load(open(alert_log_file)) if os.path.exists(alert_log_file) else {}
if sent_today.get("date") != today_str:
    sent_today = {"date": today_str, "keys": []}


def get_live_nifty_bias():
    """Checks live ^NSEI price vs its intraday opening-range midpoint."""
    try:
        ndf = yf.download("^NSEI", period="2d", interval="5m", progress=False)
        if ndf.empty:
            return "NEUTRAL"
        if isinstance(ndf.columns, pd.MultiIndex):
            ndf.columns = ndf.columns.get_level_values(0)
        if ndf.index.tz is None:
            ndf.index = ndf.index.tz_localize("UTC").tz_convert(IST)
        else:
            ndf.index = ndf.index.tz_convert(IST)
        t_ndf = ndf[ndf.index.strftime("%Y-%m-%d") == today_str]
        if len(t_ndf) < 6:
            return "NEUTRAL"
        orb_mid = (float(t_ndf.iloc[:6]["High"].max()) + float(t_ndf.iloc[:6]["Low"].min())) / 2.0
        n_ltp = float(t_ndf["Close"].iloc[-1])
        return "BULLISH" if n_ltp >= orb_mid else "BEARISH"
    except Exception:
        return "NEUTRAL"


def compute_volume_footprint_5m(tdf):
    rng = (tdf["High"] - tdf["Low"]).replace(0, np.nan)
    bar_delta = ((tdf["Close"] - tdf["Low"]) - (tdf["High"] - tdf["Close"])) / rng * tdf["Volume"]
    cvd = float(bar_delta.fillna(0).sum())

    last_bar = tdf.iloc[-1]
    last_rng = max(0.05, float(last_bar["High"] - last_bar["Low"]))
    close_pos_pct = round(((float(last_bar["Close"]) - float(last_bar["Low"])) / last_rng) * 100, 1)

    low_min, high_max = float(tdf["Low"].min()), float(tdf["High"].max())
    if high_max > low_min:
        bins = np.linspace(low_min, high_max, 11)
        idx = np.clip(np.digitize(tdf["Close"].values, bins) - 1, 0, 9)
        vol_by_bin = np.bincount(idx, weights=tdf["Volume"].values, minlength=10)
        poc_bin = int(np.argmax(vol_by_bin))
        session_poc = round(float((bins[poc_bin] + bins[poc_bin + 1]) / 2.0), 2)
    else:
        session_poc = round(float(last_bar["Close"]), 2)

    return round(cvd, 0), close_pos_pct, session_poc


nifty_bias = get_live_nifty_bias()
print(f"Live Nifty 50 Intraday Bias: {nifty_bias}")

mins_elapsed = max(45, (now_ist.hour * 60 + now_ist.minute) - (9 * 60 + 15))
day_fraction = min(1.0, mins_elapsed / 375.0)

eligible_count = 0
alerts_sent = 0

for stock in watchlist:
    ticker = stock["ticker"]
    style = stock.get("tradeStyle", "POSITIONAL")
    side = stock.get("side", "LONG")
    strat_key = f"{style}_{side}"
    cfg = strat_cfg.get(strat_key, DEFAULT_STRATS["POSITIONAL_LONG"])

    score = float(stock.get("setupScore", 0))
    winnable_pct = float(stock.get("histWinRate", 0))
    bt_trades = int(stock.get("backtestTrades", 3))
    ev_r = float(stock.get("expectancyR", 0.5))

    if score < cfg["minScore"] or bt_trades < 2 or winnable_pct < cfg["minWinPct"]:
        continue

    eligible_count += 1
    alert_key = f"{ticker}_{style}_{side}"
    if alert_key in sent_today["keys"]:
        continue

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
    avg_daily_vol = prior_days.groupby(prior_days.index.strftime("%Y-%m-%d"))["Volume"].sum().mean()
    projected_rvol = round((float(today_df["Volume"].sum()) / day_fraction) / avg_daily_vol, 2) if avg_daily_vol > 0 else 0
    vol_ok = projected_rvol >= cfg["minRvol"] or bar_vol_ratio >= 1.7

    cvd, close_pos_pct, session_poc = compute_volume_footprint_5m(today_df)

    if style == "INTRADAY":
        orb_high = round(float(today_df.iloc[:6]["High"].max()), 2)
        orb_low = round(float(today_df.iloc[:6]["Low"].min()), 2)
        tp = (today_df["High"] + today_df["Low"] + today_df["Close"]) / 3.0
        vwap = round(float((tp * today_df["Volume"]).sum() / max(1, today_df["Volume"].sum())), 2)

        if side == "SHORT":
            trigger_price = orb_low
            stop_price = round(min(orb_high, max(vwap, session_poc) * 1.005), 2)
            footprint_ok = (cvd < 0) and (close_pos_pct <= 35.0) and (ltp <= session_poc)
            regime_ok = nifty_bias != "BULLISH"
            triggered = (ltp < trigger_price and ltp <= vwap) and vol_ok and footprint_ok and regime_ok
            rr_2 = round(trigger_price - 2 * max(0.05, stop_price - trigger_price), 2)
            title = f"[INTRADAY SHORT] {ticker} • Win {winnable_pct}% (EV +{ev_r}R)"
            tags = "chart_with_downwards_trend,red_circle"
        else:
            trigger_price = orb_high
            stop_price = round(max(orb_low, min(vwap, session_poc) * 0.995), 2)
            footprint_ok = (cvd > 0) and (close_pos_pct >= 65.0) and (ltp >= session_poc)
            regime_ok = nifty_bias != "BEARISH"
            triggered = (ltp > trigger_price and ltp >= vwap) and vol_ok and footprint_ok and regime_ok
            rr_2 = round(trigger_price + 2 * max(0.05, trigger_price - stop_price), 2)
            title = f"[INTRADAY LONG] {ticker} • Win {winnable_pct}% (EV +{ev_r}R)"
            tags = "zap,chart_with_upwards_trend"
    else:
        trigger_price = stock["pivot"]
        stop_price = stock["stopLoss"]
        footprint_ok = (cvd > 0) and (close_pos_pct >= 60.0)
        regime_ok = nifty_bias != "BEARISH"
        triggered = (ltp >= trigger_price) and vol_ok and footprint_ok and regime_ok
        rr_2 = round(trigger_price + 2 * max(0.05, trigger_price - stop_price), 2)
        title = f"[SWING VCP] {ticker} • Win {winnable_pct}% (EV +{ev_r}R)"
        tags = "rocket,chart_with_upwards_trend"

    print(
        f"Check {ticker} [{style}/{side}]: LTP={ltp}, Trig={trigger_price}, POC={session_poc}, "
        f"CVD={cvd:+.0f}, ClosePos={close_pos_pct}%, RVOL={projected_rvol}x, Nifty={nifty_bias} -> Triggered={triggered}"
    )

    if triggered:
        action_word = "Short Below" if side == "SHORT" else "Buy Above"
        body = (
            f"{action_word}: ₹{trigger_price} (LTP: ₹{ltp}) | SL: ₹{stop_price} | 2R: ₹{rr_2}\n"
            f"Winnable: {winnable_pct}% ({bt_trades} trades, EV {ev_r:+.2f}R) | Score: {score}% | RVOL: {projected_rvol}x | POC: ₹{session_poc}"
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

        # Log to Self-Learning Trade Journal for 4:15 PM IST EOD Grading
        journal.append({
            "timestamp": now_ist.strftime("%Y-%m-%d %H:%M:%S"),
            "ticker": ticker,
            "tradeStyle": style,
            "side": side,
            "triggerPrice": trigger_price,
            "stopLoss": stop_price,
            "target2R": rr_2,
            "score": score,
            "rvol": projected_rvol,
            "winnablePct": winnable_pct,
            "graded": False,
        })

print(f"Summary: Eligible={eligible_count}/{len(watchlist)}, AlertsSent={alerts_sent}")
with open(alert_log_file, "w") as f:
    json.dump(sent_today, f)
with open(JOURNAL_FILE, "w") as f:
    json.dump(journal[-300:], f, indent=2)
