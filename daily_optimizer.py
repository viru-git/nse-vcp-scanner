import json, os, requests
import yfinance as yf
import pandas as pd
from datetime import datetime, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30))
now_ist = datetime.now(IST)
today_str = now_ist.strftime("%Y-%m-%d")

STATE_FILE = "strategy_state.json"
JOURNAL_FILE = "trade_journal.json"
RESULTS_FILE = "vcp_results.json"
TOPIC = os.environ.get("NTFY_TOPIC")

DEFAULT_STATE = {
    "lastUpdated": today_str,
    "lastReviewDate": "",
    "strategies": {
        "INTRADAY_LONG": {"minScore": 70.0, "minRvol": 1.20, "minWinPct": 50.0, "weight": 1.0, "rollingEV": 0.0, "trades": 0, "wins": 0},
        "INTRADAY_SHORT": {"minScore": 70.0, "minRvol": 1.20, "minWinPct": 50.0, "weight": 1.0, "rollingEV": 0.0, "trades": 0, "wins": 0},
        "POSITIONAL_LONG": {"minScore": 65.0, "minRvol": 1.25, "minWinPct": 45.0, "weight": 1.0, "rollingEV": 0.0, "trades": 0, "wins": 0},
    },
    "dailyHistory": []
}

state = json.load(open(STATE_FILE)) if os.path.exists(STATE_FILE) else DEFAULT_STATE
journal = json.load(open(JOURNAL_FILE)) if os.path.exists(JOURNAL_FILE) else []

if not os.path.exists(STATE_FILE):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)

# Do NOT grade trades while NSE is still open (wait until after 15:35 IST)
if now_ist.weekday() < 5 and (now_ist.hour, now_ist.minute) < (15, 35):
    print(f"Market still open ({now_ist.strftime('%H:%M IST')}). Skipping EOD review.")
    exit(0)

# Deduplicate: send at most ONE EOD AI Review per day
if state.get("lastReviewDate") == today_str:
    print(f"EOD AI Review already sent for {today_str}. Skipping duplicate.")
    exit(0)

graded_today = []
for entry in journal:
    if entry.get("graded"):
        continue
    ticker = entry["ticker"]
    side = entry["side"]
    style = entry["tradeStyle"]
    trig = float(entry["triggerPrice"])
    sl = float(entry["stopLoss"])
    risk = max(0.05, abs(trig - sl))
    target_2r = trig - 2 * risk if side == "SHORT" else trig + 2 * risk

    df = yf.download(f"{ticker}.NS", period="5d", interval="5m", progress=False)
    if df.empty:
        continue
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.index = df.index.tz_localize("UTC").tz_convert(IST) if df.index.tz is None else df.index.tz_convert(IST)

    post_df = df[df.index.strftime("%Y-%m-%d %H:%M") >= entry["timestamp"][:16]]
    if post_df.empty:
        continue

    outcome_r = 0.0
    status = "OPEN"
    for _, bar in post_df.iterrows():
        hi, lo = float(bar["High"]), float(bar["Low"])
        if side == "LONG":
            if lo <= sl:
                outcome_r, status = -1.0, "STOPPED"
                break
            if hi >= target_2r:
                outcome_r, status = 2.0, "TARGET_2R"
                break
        else:
            if hi >= sl:
                outcome_r, status = -1.0, "STOPPED"
                break
            if lo <= target_2r:
                outcome_r, status = 2.0, "TARGET_2R"
                break

    if status == "OPEN" and style == "INTRADAY":
        eod_close = float(post_df["Close"].iloc[-1])
        raw_move = (trig - eod_close) if side == "SHORT" else (eod_close - trig)
        outcome_r = round(raw_move / risk, 2)
        status = "EOD_EXIT"

    if status != "OPEN":
        entry["graded"] = True
        entry["status"] = status
        entry["outcomeR"] = outcome_r
        graded_today.append(entry)

        strat_key = f"{style}_{side}"
        if strat_key in state["strategies"]:
            s = state["strategies"][strat_key]
            s["trades"] += 1
            if outcome_r > 0:
                s["wins"] += 1
            s["rollingEV"] = round((0.75 * s["rollingEV"]) + (0.25 * outcome_r), 3)

tuning_notes = []
if graded_today:
    for strat_key, s in state["strategies"].items():
        if s["trades"] < 3:
            continue
        ev = s["rollingEV"]
        win_rate = (s["wins"] / s["trades"]) * 100
        if ev < -0.15:
            s["minScore"] = min(85.0, round(s["minScore"] + 2.0, 1))
            s["minRvol"] = min(1.80, round(s["minRvol"] + 0.10, 2))
            s["weight"] = max(0.4, round(s["weight"] - 0.15, 2))
            tuning_notes.append(f"{strat_key}: Tightened -> Score>={s['minScore']}, RVOL>={s['minRvol']}x")
        elif ev > 0.45:
            s["minScore"] = max(68.0, round(s["minScore"] - 1.0, 1))
            s["minRvol"] = max(1.10, round(s["minRvol"] - 0.05, 2))
            s["weight"] = min(1.5, round(s["weight"] + 0.10, 2))
            tuning_notes.append(f"{strat_key}: Expanded -> Score>={s['minScore']}, RVOL>={s['minRvol']}x")

state["lastUpdated"] = today_str
state["lastReviewDate"] = today_str
net_r = round(sum(x["outcomeR"] for x in graded_today), 2)
if graded_today:
    state["dailyHistory"].append({"date": today_str, "trades": len(graded_today), "netR": net_r})
    state["dailyHistory"] = state["dailyHistory"][-60:]

with open(STATE_FILE, "w") as f:
    json.dump(state, f, indent=2)
with open(JOURNAL_FILE, "w") as f:
    json.dump(journal[-300:], f, indent=2)

# Build Tomorrow's Game Plan from current vcp_results.json
swing_picks, intra_picks = [], []
if os.path.exists(RESULTS_FILE):
    data = json.load(open(RESULTS_FILE)).get("data", [])
    swing_picks = [f"{x['ticker']} (P:Rs.{x['pivot']}, Win:{x['histWinRate']:.0f}%)" for x in data if x.get("tradeStyle") == "POSITIONAL"][:3]
    intra_picks = [f"{x['ticker']} [{x['side']}] (P:Rs.{x['pivot']})" for x in data if x.get("tradeStyle") == "INTRADAY"][:3]

if TOPIC:
    trade_lines = "\n".join([f"- {x['ticker']} ({x['side']}): {x['status']} ({x['outcomeR']:+.2f}R)" for x in graded_today]) if graded_today else "No A+ trades triggered today (staying patient)."
    tune_lines = "\n".join(tuning_notes) if tuning_notes else "Parameters held steady."
    next_swing = ", ".join(swing_picks) if swing_picks else "None"
    next_intra = ", ".join(intra_picks) if intra_picks else "None"

    body = (
        f"Today: {len(graded_today)} graded | Net: {net_r:+.2f}R\n"
        f"{trade_lines}\n"
        f"Tuning: {tune_lines}\n"
        f"Next Swing: {next_swing}\n"
        f"Next Intraday: {next_intra}"
    )
    r = requests.post(
        f"https://ntfy.sh/{TOPIC}",
        data=body.encode("utf-8"),
        headers={"Title": f"[EOD BRIEFING] {today_str} | {net_r:+.2f}R", "Tags": "bar_chart,brain"},
        timeout=10,
    )
    print(f"Sent EOD Briefing ntfy: HTTP {r.status_code}")
