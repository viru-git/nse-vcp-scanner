import json, io, os, requests
import yfinance as yf
import pandas as pd
import numpy as np
from scipy.signal import argrelextrema
from datetime import datetime, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30))
now_ist = datetime.now(IST)
today_str = now_ist.strftime("%Y-%m-%d")

STATE_FILE = "strategy_state.json"
RESULTS_FILE = "vcp_results.json"

DEFAULT_STATE = {
    "lastUpdated": today_str,
    "strategies": {
        "INTRADAY_LONG": {"minScore": 72.0, "minRvol": 1.25, "minWinPct": 50.0, "weight": 1.0, "rollingEV": 0.0, "trades": 0, "wins": 0},
        "INTRADAY_SHORT": {"minScore": 72.0, "minRvol": 1.25, "minWinPct": 50.0, "weight": 1.0, "rollingEV": 0.0, "trades": 0, "wins": 0},
        "POSITIONAL_LONG": {"minScore": 72.0, "minRvol": 1.35, "minWinPct": 52.0, "weight": 1.0, "rollingEV": 0.0, "trades": 0, "wins": 0},
    },
    "dailyHistory": []
}

state = json.load(open(STATE_FILE)) if os.path.exists(STATE_FILE) else DEFAULT_STATE
strat_cfg = state.get("strategies", DEFAULT_STATE["strategies"])

MIN_PRICE = 100.0
MIN_BACKTEST_TRADES = 2
WATCHLIST_MIN_SCORE = 55.0


def to_ascii(text):
    return str(text).encode("ascii", "ignore").decode("ascii").strip()


def get_nifty500_symbols():
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://www.nseindia.com/",
    }
    for url, is_csv in [
        ("https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv", True),
        ("https://en.wikipedia.org/wiki/NIFTY_500", False),
    ]:
        try:
            resp = requests.get(url, headers=headers, timeout=15)
            if resp.status_code != 200:
                continue
            tables = [pd.read_csv(io.StringIO(resp.text))] if is_csv else pd.read_html(io.StringIO(resp.text))
            for tbl in tables:
                if "Symbol" in tbl.columns:
                    syms = [
                        (
                            to_ascii(r["Symbol"]),
                            to_ascii(r.get("Company Name", r["Symbol"])),
                            to_ascii(r.get("Industry", "NSE Equity")),
                        )
                        for _, r in tbl.iterrows()
                        if pd.notna(r.get("Symbol"))
                    ]
                    if len(syms) >= 100:
                        return syms
        except Exception:
            continue
    return []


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


def has_pocket_pivot(df):
    recent = df.tail(12).copy()
    if len(recent) < 11:
        return False
    prev10 = recent.iloc[:-1]
    down_vols = prev10[prev10["Close"] < prev10["Open"]]["Volume"]
    max_down_vol = float(down_vols.max()) if not down_vols.empty else 0.0
    last = recent.iloc[-1]
    return (float(last["Close"]) > float(last["Open"])) and (float(last["Volume"]) > max_down_vol)


def quick_historical_edge(df, side="LONG"):
    wins, total = 0, 0
    r_outcomes = []
    for i in range(60, len(df) - 10, 5):
        c = df.iloc[i]
        if side == "LONG":
            prev_level = df["High"].iloc[i - 20 : i].max()
            triggered = c["Close"] > prev_level and c["Volume"] > 1.3 * df["Vol20"].iloc[i]
            if triggered:
                total += 1
                future_best = df["High"].iloc[i + 1 : i + 11].max()
                future_worst = df["Low"].iloc[i + 1 : i + 11].min()
                risk = max(0.01, c["Close"] - df["Low"].iloc[i - 5 : i].min())
                if (future_best - c["Close"]) >= 1.5 * risk and future_worst > (c["Close"] - risk):
                    wins += 1
                    r_outcomes.append(1.8)
                else:
                    r_outcomes.append(-1.0)
        else:
            prev_level = df["Low"].iloc[i - 20 : i].min()
            triggered = c["Close"] < prev_level and c["Volume"] > 1.3 * df["Vol20"].iloc[i]
            if triggered:
                total += 1
                future_best = df["Low"].iloc[i + 1 : i + 11].min()
                future_worst = df["High"].iloc[i + 1 : i + 11].max()
                risk = max(0.01, df["High"].iloc[i - 5 : i].max() - c["Close"])
                if (c["Close"] - future_best) >= 1.5 * risk and future_worst < (c["Close"] + risk):
                    wins += 1
                    r_outcomes.append(1.8)
                else:
                    r_outcomes.append(-1.0)
    if total == 0:
        return 0.0, 0, -1.0
    return round((wins / total) * 100, 1), total, round(float(np.mean(r_outcomes)), 2)


def run_scan():
    symbols = get_nifty500_symbols()
    if not symbols:
        print("WARNING: Failed to fetch Nifty 500 symbol list. Preserving existing results.")
        return

    results = []
    is_intraday_window = (now_ist.weekday() < 5) and (
        (9, 45) <= (now_ist.hour, now_ist.minute) <= (15, 30)
    )
    cap_label = "Nifty 500"

    for ticker, comp_name, sector in symbols:
        sym = f"{ticker}.NS"
        try:
            df = yf.download(sym, period="1y", interval="1d", progress=False)
            if df.empty or len(df) < 200:
                continue
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)

            df["SMA20"] = df["Close"].rolling(20).mean()
            df["SMA50"] = df["Close"].rolling(50).mean()
            df["SMA150"] = df["Close"].rolling(150).mean()
            df["SMA200"] = df["Close"].rolling(200).mean()
            df["Vol20"] = df["Volume"].rolling(20).mean()
            df["Vol50"] = df["Volume"].rolling(50).mean()
            df["ATR14"] = (df["High"] - df["Low"]).rolling(14).mean()

            curr, prev = df.iloc[-1], df.iloc[-2]
            close = round(float(curr["Close"]), 2)
            if close <= MIN_PRICE or curr["Vol20"] < 200000:
                continue

            high_52w = float(df["High"].max())
            low_52w = float(df["Low"].min())
            atr_pct = round(float((curr["ATR14"] / close) * 100), 2)
            pocket_pivot = has_pocket_pivot(df)

            recent = df.tail(70).reset_index()
            candles_daily = [
                {
                    "date": str(r["Date"])[:10],
                    "open": round(float(r["Open"]), 2),
                    "high": round(float(r["High"]), 2),
                    "low": round(float(r["Low"]), 2),
                    "close": round(float(r["Close"]), 2),
                    "volume": int(r["Volume"]),
                }
                for _, r in recent.iterrows()
            ]

            is_stage2_up = (
                curr["Close"] > curr["SMA50"] > curr["SMA150"] > curr["SMA200"]
                and curr["SMA200"] > df["SMA200"].iloc[-22]
            )
            is_stage4_down = (
                curr["Close"] < curr["SMA20"] < curr["SMA50"]
                and (curr["SMA50"] < curr["SMA200"] or curr["Close"] < curr["SMA200"])
            )

            # ==========================================================
            # 1. POSITIONAL / SWING VCP (LONG)
            # ==========================================================
            pos_cfg = strat_cfg["POSITIONAL_LONG"]
            is_swing_uptrend = (
                curr["Close"] >= curr["SMA50"] * 0.96
                and curr["SMA50"] > curr["SMA200"]
                and curr["SMA150"] > curr["SMA200"]
            )
            if is_swing_uptrend:
                long_win_pct, long_trades, long_ev = quick_historical_edge(df, side="LONG")
                if long_trades >= 1 and long_win_pct >= 45.0:
                    h_idx = argrelextrema(recent["High"].values, np.greater_equal, order=2)[0]
                    l_idx = argrelextrema(recent["Low"].values, np.less_equal, order=2)[0]
                    contractions = []
                    for hi in h_idx:
                        next_lows = [li for li in l_idx if li > hi]
                        if next_lows:
                            sh = float(recent["High"].iloc[hi])
                            sl = float(recent["Low"].iloc[next_lows[0]])
                            depth = round(((sh - sl) / sh) * 100, 1)
                            if depth >= 1.5:
                                contractions.append({"high": sh, "low": sl, "depth": depth})

                    # Fallback: 10-day tight handle consolidation near highs
                    if len(contractions) < 2:
                        h10 = float(df["High"].tail(12).max())
                        l10 = float(df["Low"].tail(10).min())
                        d10 = round(((h10 - l10) / h10) * 100, 1)
                        if 1.5 <= d10 <= 8.5:
                            contractions.append({"high": h10, "low": l10, "depth": d10})

                    if len(contractions) >= 1:
                        final_depth = contractions[-1]["depth"]
                        vol_dry_ratio = round(float(df["Volume"].tail(10).mean() / curr["Vol50"]), 2)
                        if final_depth <= 10.0 and vol_dry_ratio <= 1.30:
                            pivot = round(contractions[-1]["high"], 2)
                            sl_swing = round(contractions[-1]["low"], 2)
                            vol_ratio = round(float(curr["Volume"] / curr["Vol20"]), 2)
                            dist_pivot = round(((pivot - close) / pivot) * 100, 2)

                            if (close > pivot and vol_ratio >= pos_cfg["minRvol"]) or (-3.0 <= dist_pivot <= 7.0):
                                vcp_status = "BREAKOUT" if (close > pivot and vol_ratio >= pos_cfg["minRvol"]) else "FORMING"
                                pp_bonus = 6.0 if pocket_pivot else 0.0
                                swing_score = round(
                                    min(
                                        100,
                                        max(0, (10.0 - final_depth) * 3.0)
                                        + max(0, (7.0 - abs(dist_pivot)) * 4.0)
                                        + (long_win_pct * 0.40)
                                        + (max(0, long_ev) * 10.0)
                                        + pp_bonus,
                                    ),
                                    1,
                                )
                                if swing_score >= 48.0:
                                    results.append({
                                        "ticker": ticker,
                                        "name": f"{comp_name} ({cap_label}{' | PocketPivot' if pocket_pivot else ''})",
                                        "sector": sector,
                                        "capCategory": cap_label,
                                        "tradeStyle": "POSITIONAL",
                                        "side": "LONG",
                                        "strategyLabel": "Stage 2 VCP",
                                        "setupScore": swing_score,
                                        "histWinRate": long_win_pct,
                                        "backtestTrades": long_trades,
                                        "expectancyR": long_ev,
                                        "pocketPivot": pocket_pivot,
                                        "atrPct": atr_pct,
                                        "close": close,
                                        "changePct": round(((close - float(prev["Close"])) / float(prev["Close"])) * 100, 2),
                                        "status": vcp_status,
                                        "contractions": [c["depth"] for c in contractions[-3:]],
                                        "pivot": pivot,
                                        "stopLoss": sl_swing,
                                        "distToPivot": dist_pivot,
                                        "volRatio": vol_ratio,
                                        "rsRating": int(min(99, 75 + swing_score * 0.24)),
                                        "trendScore": 8,
                                        "sma50": round(float(curr["SMA50"]), 2),
                                        "sma150": round(float(curr["SMA150"]), 2),
                                        "sma200": round(float(curr["SMA200"]), 2),
                                        "high52w": high_52w,
                                        "low52w": low_52w,
                                        "candles": candles_daily,
                                    })

            # ==========================================================
            # 2. INTRADAY & OFF-MARKET COIL WATCHLIST
            # ==========================================================
            if curr["Vol20"] >= 400000 and atr_pct >= 1.6:
                if is_intraday_window:
                    idf = yf.download(sym, period="2d", interval="5m", progress=False)
                    if not idf.empty:
                        if isinstance(idf.columns, pd.MultiIndex):
                            idf.columns = idf.columns.get_level_values(0)
                        idf.index = idf.index.tz_localize("UTC").tz_convert(IST) if idf.index.tz is None else idf.index.tz_convert(IST)
                        tdf = idf[idf.index.strftime("%Y-%m-%d") == today_str]
                        if len(tdf) >= 6:
                            orb_slice = tdf.iloc[:6]
                            orb_high = round(float(orb_slice["High"].max()), 2)
                            orb_low = round(float(orb_slice["Low"].min()), 2)
                            ltp_now = round(float(tdf["Close"].iloc[-1]), 2)
                            if ltp_now <= MIN_PRICE:
                                continue

                            typical_p = (tdf["High"] + tdf["Low"] + tdf["Close"]) / 3.0
                            vwap = round(float((typical_p * tdf["Volume"]).sum() / max(1, tdf["Volume"].sum())), 2)
                            cvd, _, session_poc = compute_volume_footprint_5m(tdf)

                            mins_elapsed = max(30, (now_ist.hour * 60 + now_ist.minute) - (9 * 60 + 15))
                            day_frac = min(1.0, mins_elapsed / 375.0)
                            rvol = round(float((tdf["Volume"].sum() / day_frac) / curr["Vol20"]), 2)
                            orb_range_pct = ((orb_high - orb_low) / orb_high) * 100

                            if orb_range_pct <= 5.0:
                                il_cfg = strat_cfg["INTRADAY_LONG"]
                                dist_high = round(((orb_high - ltp_now) / orb_high) * 100, 2)
                                if is_stage2_up and ltp_now >= vwap and -6.0 <= dist_high <= 4.0:
                                    win_l, trades_l, ev_l = quick_historical_edge(df, side="LONG")
                                    score_l = round(min(100, (rvol * 20) + (win_l * 0.45) + (ev_l * 10) + max(0, (4.0 - abs(dist_high)) * 6)), 1)
                                    if trades_l >= MIN_BACKTEST_TRADES and win_l >= il_cfg["minWinPct"] and score_l >= WATCHLIST_MIN_SCORE:
                                        status_l = "BREAKOUT" if (ltp_now > orb_high and rvol >= il_cfg["minRvol"] and cvd > 0) else "FORMING"
                                        results.append({
                                            "ticker": ticker,
                                            "name": f"{comp_name} (VWAP Rs.{vwap} | POC Rs.{session_poc})",
                                            "sector": sector,
                                            "capCategory": cap_label,
                                            "tradeStyle": "INTRADAY",
                                            "side": "LONG",
                                            "strategyLabel": "LONG: ORB + VWAP + CVD",
                                            "setupScore": score_l,
                                            "histWinRate": win_l,
                                            "backtestTrades": trades_l,
                                            "expectancyR": ev_l,
                                            "sessionPoc": session_poc,
                                            "cvd": cvd,
                                            "atrPct": atr_pct,
                                            "close": ltp_now,
                                            "changePct": round(((ltp_now - float(prev["Close"])) / float(prev["Close"])) * 100, 2),
                                            "status": status_l,
                                            "contractions": [round(orb_range_pct, 1)],
                                            "pivot": orb_high,
                                            "stopLoss": round(max(orb_low, min(vwap, session_poc) * 0.995), 2),
                                            "distToPivot": dist_high,
                                            "volRatio": rvol,
                                            "rsRating": int(min(99, 75 + score_l * 0.24)),
                                            "trendScore": 8,
                                            "sma50": vwap,
                                            "sma150": round(float(curr["SMA150"]), 2),
                                            "sma200": round(float(curr["SMA200"]), 2),
                                            "high52w": high_52w,
                                            "low52w": low_52w,
                                            "candles": candles_daily,
                                        })

                                is_cfg = strat_cfg["INTRADAY_SHORT"]
                                dist_low = round(((ltp_now - orb_low) / orb_low) * 100, 2)
                                if is_stage4_down and ltp_now <= vwap and -6.0 <= dist_low <= 4.0:
                                    win_s, trades_s, ev_s = quick_historical_edge(df, side="SHORT")
                                    score_s = round(min(100, (rvol * 20) + (win_s * 0.45) + (ev_s * 10) + max(0, (4.0 - abs(dist_low)) * 6)), 1)
                                    if trades_s >= MIN_BACKTEST_TRADES and win_s >= is_cfg["minWinPct"] and score_s >= WATCHLIST_MIN_SCORE:
                                        status_s = "BREAKOUT" if (ltp_now < orb_low and rvol >= is_cfg["minRvol"] and cvd < 0) else "FORMING"
                                        results.append({
                                            "ticker": ticker,
                                            "name": f"{comp_name} (VWAP Rs.{vwap} | POC Rs.{session_poc})",
                                            "sector": sector,
                                            "capCategory": cap_label,
                                            "tradeStyle": "INTRADAY",
                                            "side": "SHORT",
                                            "strategyLabel": "SHORT: ORB + VWAP + CVD",
                                            "setupScore": score_s,
                                            "histWinRate": win_s,
                                            "backtestTrades": trades_s,
                                            "expectancyR": ev_s,
                                            "sessionPoc": session_poc,
                                            "cvd": cvd,
                                            "atrPct": atr_pct,
                                            "close": ltp_now,
                                            "changePct": round(((ltp_now - float(prev["Close"])) / float(prev["Close"])) * 100, 2),
                                            "status": status_s,
                                            "contractions": [round(orb_range_pct, 1)],
                                            "pivot": orb_low,
                                            "stopLoss": round(min(orb_high, max(vwap, session_poc) * 1.005), 2),
                                            "distToPivot": dist_low,
                                            "volRatio": rvol,
                                            "rsRating": int(min(99, 75 + score_s * 0.24)),
                                            "trendScore": 3,
                                            "sma50": vwap,
                                            "sma150": round(float(curr["SMA150"]), 2),
                                            "sma200": round(float(curr["SMA200"]), 2),
                                            "high52w": high_52w,
                                            "low52w": low_52w,
                                            "candles": candles_daily,
                                        })
                else:
                    # Off-market Tight-Range Coil Watchlist (Long & Short)
                    prev_range_pct = ((float(curr["High"]) - float(curr["Low"])) / close) * 100
                    if prev_range_pct <= atr_pct * 1.1:
                        il_cfg = strat_cfg["INTRADAY_LONG"]
                        is_cfg = strat_cfg["INTRADAY_SHORT"]
                        if is_stage2_up:
                            high_20d = round(float(df["High"].tail(20).max()), 2)
                            dist_20d = round(((high_20d - close) / high_20d) * 100, 2)
                            if 0 <= dist_20d <= 6.0:
                                win_l, trades_l, ev_l = quick_historical_edge(df, side="LONG")
                                score_l = round(min(100, (atr_pct * 8) + (win_l * 0.5) + (ev_l * 10) + max(0, (6.0 - dist_20d) * 5)), 1)
                                if trades_l >= MIN_BACKTEST_TRADES and win_l >= il_cfg["minWinPct"] and score_l >= 50.0:
                                    results.append({
                                        "ticker": ticker,
                                        "name": f"{comp_name} ({cap_label})",
                                        "sector": sector,
                                        "capCategory": cap_label,
                                        "tradeStyle": "INTRADAY",
                                        "side": "LONG",
                                        "strategyLabel": "LONG: Inside Coil",
                                        "setupScore": score_l,
                                        "histWinRate": win_l,
                                        "backtestTrades": trades_l,
                                        "expectancyR": ev_l,
                                        "atrPct": atr_pct,
                                        "close": close,
                                        "changePct": round(((close - float(prev["Close"])) / float(prev["Close"])) * 100, 2),
                                        "status": "FORMING",
                                        "contractions": [round(prev_range_pct, 1)],
                                        "pivot": round(float(curr["High"]), 2),
                                        "stopLoss": round(float(curr["Low"]), 2),
                                        "distToPivot": round(((float(curr["High"]) - close) / float(curr["High"])) * 100, 2),
                                        "volRatio": round(float(curr["Volume"] / curr["Vol20"]), 2),
                                        "rsRating": int(min(99, 75 + score_l * 0.24)),
                                        "trendScore": 8,
                                        "sma50": round(float(curr["SMA50"]), 2),
                                        "sma150": round(float(curr["SMA150"]), 2),
                                        "sma200": round(float(curr["SMA200"]), 2),
                                        "high52w": high_52w,
                                        "low52w": low_52w,
                                        "candles": candles_daily,
                                    })
                        elif is_stage4_down:
                            low_20d = round(float(df["Low"].tail(20).min()), 2)
                            dist_20d = round(((close - low_20d) / low_20d) * 100, 2)
                            if 0 <= dist_20d <= 6.0:
                                win_s, trades_s, ev_s = quick_historical_edge(df, side="SHORT")
                                score_s = round(min(100, (atr_pct * 8) + (win_s * 0.5) + (ev_s * 10) + max(0, (6.0 - dist_20d) * 5)), 1)
                                if trades_s >= MIN_BACKTEST_TRADES and win_s >= is_cfg["minWinPct"] and score_s >= 50.0:
                                    results.append({
                                        "ticker": ticker,
                                        "name": f"{comp_name} ({cap_label})",
                                        "sector": sector,
                                        "capCategory": cap_label,
                                        "tradeStyle": "INTRADAY",
                                        "side": "SHORT",
                                        "strategyLabel": "SHORT: Inside Breakdown",
                                        "setupScore": score_s,
                                        "histWinRate": win_s,
                                        "backtestTrades": trades_s,
                                        "expectancyR": ev_s,
                                        "atrPct": atr_pct,
                                        "close": close,
                                        "changePct": round(((close - float(prev["Close"])) / float(prev["Close"])) * 100, 2),
                                        "status": "FORMING",
                                        "contractions": [round(prev_range_pct, 1)],
                                        "pivot": round(float(curr["Low"]), 2),
                                        "stopLoss": round(float(curr["High"]), 2),
                                        "distToPivot": round(((close - float(curr["Low"])) / float(curr["Low"])) * 100, 2),
                                        "volRatio": round(float(curr["Volume"] / curr["Vol20"]), 2),
                                        "rsRating": int(min(99, 75 + score_s * 0.24)),
                                        "trendScore": 3,
                                        "sma50": round(float(curr["SMA50"]), 2),
                                        "sma150": round(float(curr["SMA150"]), 2),
                                        "sma200": round(float(curr["SMA200"]), 2),
                                        "high52w": high_52w,
                                        "low52w": low_52w,
                                        "candles": candles_daily,
                                    })
        except Exception:
            continue

    print(f"Scan complete: {len(results)} institutional-grade setups found.")
    results.sort(
        key=lambda x: (x["status"] == "BREAKOUT", x.get("expectancyR", 0), x["setupScore"]),
        reverse=True,
    )

    # Guard: During intraday hours, never overwrite a populated same-day watchlist with 0 items
    existing_same_day = False
    if os.path.exists(RESULTS_FILE):
        try:
            old_payload = json.load(open(RESULTS_FILE))
            if old_payload.get("updatedAt", "").startswith(today_str) and len(old_payload.get("data", [])) > 0:
                existing_same_day = True
        except Exception:
            pass

    if len(results) > 0 or not (is_intraday_window and existing_same_day):
        payload = {"updatedAt": now_ist.strftime("%Y-%m-%d %H:%M IST"), "data": results}
        json.dumps(payload)
        with open(RESULTS_FILE, "w") as f:
            json.dump(payload, f)
        print(f"Wrote {len(results)} setups to {RESULTS_FILE}.")
    else:
        print("Midday scan returned 0 new setups; preserved existing same-day watchlist.")


if __name__ == "__main__":
    run_scan()
