import json, os, requests
import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30))
now_ist = datetime.now(IST)
today_str = now_ist.strftime("%Y-%m-%d")
is_past_intraday_cutoff = (now_ist.hour, now_ist.minute) >= (14, 15)  # 2:15 PM IST cutoff

RESULTS_FILE = "vcp_results.json"
SENT_FILE = "sent_alerts.json"
JOURNAL_FILE = "trade_journal.json"
STATE_FILE = "strategy_state.json"
TOPIC = os.environ.get("NTFY_TOPIC")

MAX_EXTENSION_PCT = 1.0  # Skip A+ breakout alerts if price drifted > 1.0% past trigger
MIN_BAR_VOL = 5000       # Minimum 5-min bar share volume for A+ alert
MIN_DAY_VOL = 50000      # Minimum cumulative intraday share volume for A+ alert
MIN_WATCH_RVOL = 0.5     # Minimum RVOL floor for WATCH alerts

if not os.path.exists(RESULTS_FILE):
    print("No vcp_results.json found.")
    exit(0)

stocks = json.load(open(RESULTS_FILE)).get("data", [])
sent_alerts = json.load(open(SENT_FILE)) if os.path.exists(SENT_FILE) else {}
journal = json.load(open(JOURNAL_FILE)) if os.path.exists(JOURNAL_FILE) else []
state = json.load(open(STATE_FILE)) if os.path.exists(STATE_FILE) else {}
strat_cfg = state.get("strategies", {})

# Keep only today's sent alert keys
sent_alerts = {k: v for k, v in sent_alerts.items() if k.startswith(today_str)}

print(f"Running live_alerts at {now_ist.strftime('%Y-%m-%d %H:%M:%S IST')}")
print(f"Loaded {len(stocks)} stocks from {RESULTS_FILE} | IntradayCutoff={is_past_intraday_cutoff}")


def get_nifty_bias():
    try:
        ndf = yf.download("^NSEI", period="2d", interval="5m", progress=False)
        if ndf.empty:
            return "NEUTRAL"
        if isinstance(ndf.columns, pd.MultiIndex):
            ndf.columns = ndf.columns.get_level_values(0)
        ndf["EMA20"] = ndf["Close"].ewm(span=20).mean()
        last_c = float(ndf["Close"].iloc[-1])
        last_e = float(ndf["EMA20"].iloc[-1])
        if last_c > last_e * 1.0005:
            return "BULLISH"
        if last_c < last_e * 0.9995:
            return "BEARISH"
        return "NEUTRAL"
    except Exception:
        return "NEUTRAL"


def compute_footprint(tdf):
    rng = (tdf["High"] - tdf["Low"]).replace(0, np.nan)
    bar_delta = ((tdf["Close"] - tdf["Low"]) - (tdf["High"] - tdf["Close"])) / rng * tdf["Volume"]
    cvd = float(bar_delta.fillna(0).sum())

    last_bar = tdf.iloc[-1]
    last_rng = max(0.05, float(last_bar["High"] - last_bar["Low"]))
    close_pos = round(((float(last_bar["Close"]) - float(last_bar["Low"])) / last_rng) * 100, 1)

    low_min, high_max = float(tdf["Low"].min()), float(tdf["High"].max())
    if high_max > low_min:
        bins = np.linspace(low_min, high_max, 11)
        idx = np.clip(np.digitize(tdf["Close"].values, bins) - 1, 0, 9)
        vol_by_bin = np.bincount(idx, weights=tdf["Volume"].values, minlength=10)
        poc_bin = int(np.argmax(vol_by_bin))
        poc = round(float((bins[poc_bin] + bins[poc_bin + 1]) / 2.0), 2)
    else:
        poc = round(float(last_bar["Close"]), 2)

    return round(cvd, 0), close_pos, poc


nifty_bias = get_nifty_bias()
print(f"Live Nifty 50 Intraday Bias: {nifty_bias}")

alerts_sent = 0
for s in stocks:
    ticker = s["ticker"]
    side = s.get("side", "LONG")
    style = s.get("tradeStyle", "INTRADAY")
    pivot = float(s.get("pivot", 0))
    sl = float(s.get("stopLoss", 0))
    win_pct = float(s.get("histWinRate", 50.0))
    ev = float(s.get("expectancyR", 0.0))

    if pivot <= 0:
        continue

    # Rule 2: No new INTRADAY entries/alerts after 2:15 PM IST
    if style == "INTRADAY" and is_past_intraday_cutoff:
        continue

    cfg_key = f"{style}_{side}"
    min_rvol = float(strat_cfg.get(cfg_key, {}).get("minRvol", 1.20))

    try:
        df = yf.download(f"{ticker}.NS", period="2d", interval="5m", progress=False)
        if df.empty or len(df) < 3:
            continue
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df.index = df.index.tz_localize("UTC").tz_convert(IST) if df.index.tz is None else df.index.tz_convert(IST)
        tdf = df[df.index.strftime("%Y-%m-%d") == today_str]
        if len(tdf) < 2:
            continue

        # Fall back to last completed 5-min bar if latest bar is still forming (Vol==0 or flat OHLC)
        last_bar = tdf.iloc[-1]
        if len(tdf) >= 3 and (float(last_bar["Volume"]) <= 0 or float(last_bar["High"]) == float(last_bar["Low"])):
            tdf = tdf.iloc[:-1]

        ltp = round(float(tdf["Close"].iloc[-1]), 2)
        cvd, close_pos, poc = compute_footprint(tdf)
        avg_bar_vol = max(1.0, float(tdf["Volume"].iloc[:-1].mean()))
        bar_vol = float(tdf["Volume"].iloc[-1])
        day_vol = float(tdf["Volume"].sum())
        rvol = round(bar_vol / avg_bar_vol, 2)
        has_liquidity = (bar_vol >= MIN_BAR_VOL) or (day_vol >= MIN_DAY_VOL)

        dist_pct = round(((ltp - pivot) / pivot) * 100, 2) if side == "LONG" else round(((pivot - ltp) / pivot) * 100, 2)
        not_extended = dist_pct <= MAX_EXTENSION_PCT

        if side == "LONG":
            # Rule 1: Long A+ requires Nifty BULLISH
            nifty_ok_long = (nifty_bias == "BULLISH")
            aplus_ok = has_liquidity and nifty_ok_long and (ltp >= pivot) and not_extended and (rvol >= min_rvol) and (cvd > 0) and (ltp >= poc) and (close_pos >= 55.0)
            # Rule 3: Suppress WATCH if RVOL < 0.5x or CVD contradicts direction
            watch_ok = (-0.5 <= dist_pct <= MAX_EXTENSION_PCT) and (rvol >= MIN_WATCH_RVOL) and (cvd > 0)
        else:
            # Rule 1: Short A+ requires Nifty BEARISH (or NEUTRAL with RVOL >= 2.0x)
            nifty_ok_short = (nifty_bias == "BEARISH") or (nifty_bias == "NEUTRAL" and rvol >= 2.0)
            aplus_ok = has_liquidity and nifty_ok_short and (ltp <= pivot) and not_extended and (rvol >= min_rvol) and (cvd < 0) and (ltp <= poc) and (close_pos <= 45.0)
            # Rule 3: Suppress WATCH if RVOL < 0.5x or CVD contradicts direction
            watch_ok = (-0.5 <= dist_pct <= MAX_EXTENSION_PCT) and (rvol >= MIN_WATCH_RVOL) and (cvd < 0)

        print(f"Check {ticker} [{style}/{side}]: LTP={ltp}, Trig={pivot}, Dist={dist_pct:+.2f}%, Vol={int(bar_vol)}, DayVol={int(day_vol)}, POC={poc}, CVD={cvd:+.0f}, ClosePos={close_pos}%, RVOL={rvol}x, Nifty={nifty_bias} -> A+={aplus_ok}, Watch={watch_ok}")

        tier = "APLUS" if aplus_ok else ("WATCH" if watch_ok else None)
        if not tier:
            continue

        alert_key = f"{today_str}_{ticker}_{style}_{side}_{tier}"
        if alert_key in sent_alerts:
            continue

        sent_alerts[alert_key] = now_ist.strftime("%H:%M:%S IST")
        alerts_sent += 1

        # Compute risk and 2R target from actual entry price (LTP)
        entry_ref = ltp if (side == "LONG" and ltp > pivot) or (side == "SHORT" and ltp < pivot) else pivot
        risk = max(0.05, abs(entry_ref - sl))
        t2r = round(entry_ref + 2 * risk if side == "LONG" else entry_ref - 2 * risk, 2)
        tag_label = "A+ BREAKOUT" if tier == "APLUS" else "WATCH"
        title = f"[{style} {side} | {tag_label}] {ticker} | Win {win_pct:.0f}% (EV {ev:+.2f}R)"
        body = (
            f"LTP: Rs.{ltp} (Trigger: Rs.{pivot}) | SL: Rs.{sl} | 2R: Rs.{t2r}\n"
            f"Vol: {int(bar_vol):,} | RVOL: {rvol}x | CVD: {cvd:+.0f} | POC: Rs.{poc} | ClosePos: {close_pos}% | Nifty: {nifty_bias}"
        )

        if TOPIC:
            priority = "high" if tier == "APLUS" else "default"
            tags = "rotating_light,chart_with_upwards_trend" if (tier == "APLUS" and side == "LONG") else ("rotating_light,chart_with_downwards_trend" if tier == "APLUS" else "eyes")
            r = requests.post(
                f"https://ntfy.sh/{TOPIC}",
                data=body.encode("utf-8"),
                headers={"Title": title.encode("ascii", "ignore").decode("ascii"), "Priority": priority, "Tags": tags},
                timeout=10,
            )
            print(f"Sent {tier} alert for {ticker}: HTTP {r.status_code}")

        # Log only A+ trades into trade_journal.json for strict EOD R-multiple grading
        if tier == "APLUS":
            journal.append({
                "timestamp": now_ist.strftime("%Y-%m-%d %H:%M IST"),
                "ticker": ticker,
                "side": side,
                "tradeStyle": style,
                "triggerPrice": entry_ref,
                "stopLoss": sl,
                "graded": False,
            })
    except Exception as e:
        print(f"Error checking {ticker}: {e}")

with open(SENT_FILE, "w") as f:
    json.dump(sent_alerts, f, indent=2)
with open(JOURNAL_FILE, "w") as f:
    json.dump(journal[-300:], f, indent=2)

print(f"Summary: Checked={len(stocks)}, AlertsSent={alerts_sent}")
