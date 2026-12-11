import json, io, os, requests
import yfinance as yf
import pandas as pd
import numpy as np
from scipy.signal import argrelextrema
from datetime import datetime, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30))
now_ist = datetime.now(IST)
today_str = now_ist.strftime("%Y-%m-%d")

# Screening thresholds
MIN_PRICE = 100.0
MIN_SCORE = 70.0
MIN_BACKTEST_TRADES = 2
MIN_WINNABLE_PCT = 50.0


def get_nifty500_symbols():
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://www.nseindia.com/",
    }
    try:
        resp = requests.get(
            "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv",
            headers=headers,
            timeout=15,
        )
        if resp.status_code == 200 and "Symbol" in resp.text:
            df_list = pd.read_csv(io.StringIO(resp.text))
            syms = [
                (
                    str(r["Symbol"]).strip(),
                    str(r.get("Company Name", r["Symbol"])).strip(),
                    str(r.get("Industry", "NSE Equity")).strip(),
                )
                for _, r in df_list.iterrows()
                if pd.notna(r.get("Symbol"))
            ]
            if len(syms) >= 100:
                return syms
    except Exception:
        pass

    try:
        wiki_resp = requests.get(
            "https://en.wikipedia.org/wiki/NIFTY_500",
            headers={"User-Agent": headers["User-Agent"]},
            timeout=15,
        )
        for tbl in pd.read_html(io.StringIO(wiki_resp.text)):
            if "Symbol" in tbl.columns:
                syms = [
                    (
                        str(r["Symbol"]).strip(),
                        str(r.get("Company Name", r["Symbol"])).strip(),
                        str(r.get("Industry", "NSE Equity")).strip(),
                    )
                    for _, r in tbl.iterrows()
                    if pd.notna(r.get("Symbol"))
                ]
                if len(syms) >= 100:
                    return syms
    except Exception:
        pass
    return []


def quick_historical_edge(df, side="LONG"):
    """Backtests 1-year historical breakout/breakdown setups; returns (winnable_pct, total_trades)."""
    wins, total = 0, 0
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
    if total == 0:
        return 0.0, 0
    return round((wins / total) * 100, 1), total


symbols = get_nifty500_symbols()
results = []
is_intraday_window = (now_ist.weekday() < 5) and (
    (9, 45) <= (now_ist.hour, now_ist.minute) <= (15, 30)
)

# Nifty 500 constituents are Large Cap, Mid Cap, or Small Cap by index definition
cap_label = "Nifty 500"
mcap_cr = 0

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

        # Price > ₹100 and minimum liquidity
        if close <= MIN_PRICE or curr["Vol20"] < 200000:
            continue

        high_52w = float(df["High"].max())
        low_52w = float(df["Low"].min())
        atr_pct = round(float((curr["ATR14"] / close) * 100), 2)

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

        # ==========================================================
        # 1. SWING / POSITIONAL VCP (LONG)
        # ==========================================================
        if is_stage2_up:
            long_win_pct, long_trades = quick_historical_edge(df, side="LONG")
            if long_trades >= MIN_BACKTEST_TRADES and long_win_pct >= MIN_WINNABLE_PCT:
                h_idx = argrelextrema(recent["High"].values, np.greater_equal, order=4)[0]
                l_idx = argrelextrema(recent["Low"].values, np.less_equal, order=4)[0]
                contractions = []
                for hi in h_idx:
                    next_lows = [li for li in l_idx if li > hi]
                    if next_lows:
                        sh = float(recent["High"].iloc[hi])
                        sl = float(recent["Low"].iloc[next_lows[0]])
                        depth = round(((sh - sl) / sh) * 100, 1)
                        if depth >= 2.0:
                            contractions.append({"high": sh, "low": sl, "depth": depth})

                if len(contractions) >= 2:
                    final_depth = contractions[-1]["depth"]
                    vol_dry_ratio = round(
                        float(df["Volume"].tail(10).mean() / curr["Vol50"]), 2
                    )
                    if (
                        contractions[-2]["depth"] > final_depth
                        and final_depth <= 8.0
                        and vol_dry_ratio < 1.0
                    ):
                        pivot = round(contractions[-1]["high"], 2)
                        sl_swing = round(contractions[-1]["low"], 2)
                        vol_ratio = round(float(curr["Volume"] / curr["Vol20"]), 2)
                        dist_pivot = round(((pivot - close) / pivot) * 100, 2)

                        if (close > pivot and vol_ratio >= 1.4) or (
                            -1.5 <= dist_pivot <= 5.0
                        ):
                            vcp_status = (
                                "BREAKOUT"
                                if (close > pivot and vol_ratio >= 1.4)
                                else "FORMING"
                            )
                            swing_score = round(
                                min(
                                    100,
                                    max(0, (8.0 - final_depth) * 4)
                                    + max(0, (5.0 - abs(dist_pivot)) * 5)
                                    + (long_win_pct * 0.45),
                                ),
                                1,
                            )
                            if swing_score > MIN_SCORE:
                                results.append(
                                    {
                                        "ticker": ticker,
                                        "name": f"{comp_name} ({cap_label})",
                                        "sector": sector,
                                        "capCategory": cap_label,
                                        "marketCapCr": mcap_cr,
                                        "tradeStyle": "POSITIONAL",
                                        "side": "LONG",
                                        "strategyLabel": "Stage 2 VCP",
                                        "setupScore": swing_score,
                                        "histWinRate": long_win_pct,
                                        "backtestTrades": long_trades,
                                        "atrPct": atr_pct,
                                        "close": close,
                                        "changePct": round(
                                            (
                                                (close - float(prev["Close"]))
                                                / float(prev["Close"])
                                            )
                                            * 100,
                                            2,
                                        ),
                                        "status": vcp_status,
                                        "contractions": [
                                            c["depth"] for c in contractions[-3:]
                                        ],
                                        "pivot": pivot,
                                        "stopLoss": sl_swing,
                                        "distToPivot": dist_pivot,
                                        "volRatio": vol_ratio,
                                        "rsRating": int(
                                            min(99, 75 + swing_score * 0.24)
                                        ),
                                        "trendScore": 8,
                                        "sma50": round(float(curr["SMA50"]), 2),
                                        "sma150": round(float(curr["SMA150"]), 2),
                                        "sma200": round(float(curr["SMA200"]), 2),
                                        "high52w": high_52w,
                                        "low52w": low_52w,
                                        "candles": candles_daily,
                                    }
                                )

        # ==========================================================
        # 2. INTRADAY LONG & SHORT (30-Min ORB + VWAP + RVOL)
        # ==========================================================
        if curr["Vol20"] >= 500000 and atr_pct >= 1.8:
            if is_intraday_window:
                idf = yf.download(sym, period="2d", interval="5m", progress=False)
                if not idf.empty:
                    if isinstance(idf.columns, pd.MultiIndex):
                        idf.columns = idf.columns.get_level_values(0)
                    if idf.index.tz is None:
                        idf.index = idf.index.tz_localize("UTC").tz_convert(IST)
                    else:
                        idf.index = idf.index.tz_convert(IST)

                    tdf = idf[idf.index.strftime("%Y-%m-%d") == today_str]
                    if len(tdf) >= 6:
                        orb_slice = tdf.iloc[:6]
                        orb_high = round(float(orb_slice["High"].max()), 2)
                        orb_low = round(float(orb_slice["Low"].min()), 2)
                        ltp_now = round(float(tdf["Close"].iloc[-1]), 2)

                        if ltp_now <= MIN_PRICE:
                            continue

                        typical_p = (tdf["High"] + tdf["Low"] + tdf["Close"]) / 3.0
                        vwap = round(
                            float(
                                (typical_p * tdf["Volume"]).sum()
                                / max(1, tdf["Volume"].sum())
                            ),
                            2,
                        )

                        mins_elapsed = max(
                            30, (now_ist.hour * 60 + now_ist.minute) - (9 * 60 + 15)
                        )
                        day_frac = min(1.0, mins_elapsed / 375.0)
                        rvol = round(
                            float((tdf["Volume"].sum() / day_frac) / curr["Vol20"]), 2
                        )
                        orb_range_pct = ((orb_high - orb_low) / orb_high) * 100

                        if orb_range_pct <= 3.5:
                            # --- 2A. INTRADAY LONG ---
                            dist_high = round(
                                ((orb_high - ltp_now) / orb_high) * 100, 2
                            )
                            if (
                                is_stage2_up
                                and ltp_now >= vwap
                                and -2.5 <= dist_high <= 2.0
                            ):
                                win_l, trades_l = quick_historical_edge(df, side="LONG")
                                score_l = round(
                                    min(
                                        100,
                                        (rvol * 22)
                                        + (win_l * 0.5)
                                        + max(0, (2.0 - abs(dist_high)) * 10),
                                    ),
                                    1,
                                )
                                if (
                                    trades_l >= MIN_BACKTEST_TRADES
                                    and win_l >= MIN_WINNABLE_PCT
                                    and score_l > MIN_SCORE
                                ):
                                    status_l = (
                                        "BREAKOUT"
                                        if (ltp_now > orb_high and rvol >= 1.3)
                                        else "FORMING"
                                    )
                                    sl_l = round(max(orb_low, vwap * 0.995), 2)
                                    results.append(
                                        {
                                            "ticker": ticker,
                                            "name": f"{comp_name} ({cap_label} • VWAP ₹{vwap})",
                                            "sector": sector,
                                            "capCategory": cap_label,
                                            "marketCapCr": mcap_cr,
                                            "tradeStyle": "INTRADAY",
                                            "side": "LONG",
                                            "strategyLabel": "LONG: 30m ORB + VWAP",
                                            "setupScore": score_l,
                                            "histWinRate": win_l,
                                            "backtestTrades": trades_l,
                                            "atrPct": atr_pct,
                                            "close": ltp_now,
                                            "changePct": round(
                                                (
                                                    (ltp_now - float(prev["Close"]))
                                                    / float(prev["Close"])
                                                )
                                                * 100,
                                                2,
                                            ),
                                            "status": status_l,
                                            "contractions": [round(orb_range_pct, 1)],
                                            "pivot": orb_high,
                                            "stopLoss": sl_l,
                                            "distToPivot": dist_high,
                                            "volRatio": rvol,
                                            "rsRating": int(
                                                min(99, 75 + score_l * 0.24)
                                            ),
                                            "trendScore": 8,
                                            "sma50": vwap,
                                            "sma150": round(float(curr["SMA150"]), 2),
                                            "sma200": round(float(curr["SMA200"]), 2),
                                            "high52w": high_52w,
                                            "low52w": low_52w,
                                            "candles": candles_daily,
                                        }
                                    )

                            # --- 2B. INTRADAY SHORT ---
                            dist_low = round(((ltp_now - orb_low) / orb_low) * 100, 2)
                            if (
                                curr["Close"] < curr["SMA50"]
                                and ltp_now <= vwap
                                and -2.5 <= dist_low <= 2.0
                            ):
                                win_s, trades_s = quick_historical_edge(
                                    df, side="SHORT"
                                )
                                score_s = round(
                                    min(
                                        100,
                                        (rvol * 22)
                                        + (win_s * 0.5)
                                        + max(0, (2.0 - abs(dist_low)) * 10),
                                    ),
                                    1,
                                )
                                if (
                                    trades_s >= MIN_BACKTEST_TRADES
                                    and win_s >= MIN_WINNABLE_PCT
                                    and score_s > MIN_SCORE
                                ):
                                    status_s = (
                                        "BREAKOUT"
                                        if (ltp_now < orb_low and rvol >= 1.3)
                                        else "FORMING"
                                    )
                                    sl_s = round(min(orb_high, vwap * 1.005), 2)
                                    results.append(
                                        {
                                            "ticker": ticker,
                                            "name": f"{comp_name} ({cap_label} • VWAP ₹{vwap})",
                                            "sector": sector,
                                            "capCategory": cap_label,
                                            "marketCapCr": mcap_cr,
                                            "tradeStyle": "INTRADAY",
                                            "side": "SHORT",
                                            "strategyLabel": "SHORT: 30m ORB + VWAP",
                                            "setupScore": score_s,
                                            "histWinRate": win_s,
                                            "backtestTrades": trades_s,
                                            "atrPct": atr_pct,
                                            "close": ltp_now,
                                            "changePct": round(
                                                (
                                                    (ltp_now - float(prev["Close"]))
                                                    / float(prev["Close"])
                                                )
                                                * 100,
                                                2,
                                            ),
                                            "status": status_s,
                                            "contractions": [round(orb_range_pct, 1)],
                                            "pivot": orb_low,
                                            "stopLoss": sl_s,
                                            "distToPivot": dist_low,
                                            "volRatio": rvol,
                                            "rsRating": int(
                                                min(99, 75 + score_s * 0.24)
                                            ),
                                            "trendScore": 3,
                                            "sma50": vwap,
                                            "sma150": round(float(curr["SMA150"]), 2),
                                            "sma200": round(float(curr["SMA200"]), 2),
                                            "high52w": high_52w,
                                            "low52w": low_52w,
                                            "candles": candles_daily,
                                        }
                                    )
            else:
                # Pre-market / Post-market Intraday Watchlist (Tight Inside-Day Coils)
                prev_range_pct = (
                    (float(curr["High"]) - float(curr["Low"])) / close
                ) * 100
                if prev_range_pct <= atr_pct * 0.85:
                    if is_stage2_up:
                        high_20d = round(float(df["High"].tail(20).max()), 2)
                        dist_20d = round(((high_20d - close) / high_20d) * 100, 2)
                        if 0 <= dist_20d <= 2.5:
                            win_l, trades_l = quick_historical_edge(df, side="LONG")
                            score_l = round(
                                min(
                                    100,
                                    (atr_pct * 8)
                                    + (win_l * 0.55)
                                    + (2.5 - dist_20d) * 10,
                                ),
                                1,
                            )
                            if (
                                trades_l >= MIN_BACKTEST_TRADES
                                and win_l >= MIN_WINNABLE_PCT
                                and score_l > MIN_SCORE
                            ):
                                results.append(
                                    {
                                        "ticker": ticker,
                                        "name": f"{comp_name} ({cap_label})",
                                        "sector": sector,
                                        "capCategory": cap_label,
                                        "marketCapCr": mcap_cr,
                                        "tradeStyle": "INTRADAY",
                                        "side": "LONG",
                                        "strategyLabel": "LONG: Inside Coil",
                                        "setupScore": score_l,
                                        "histWinRate": win_l,
                                        "backtestTrades": trades_l,
                                        "atrPct": atr_pct,
                                        "close": close,
                                        "changePct": round(
                                            (
                                                (close - float(prev["Close"]))
                                                / float(prev["Close"])
                                            )
                                            * 100,
                                            2,
                                        ),
                                        "status": "FORMING",
                                        "contractions": [round(prev_range_pct, 1)],
                                        "pivot": round(float(curr["High"]), 2),
                                        "stopLoss": round(float(curr["Low"]), 2),
                                        "distToPivot": round(
                                            (
                                                (float(curr["High"]) - close)
                                                / float(curr["High"])
                                            )
                                            * 100,
                                            2,
                                        ),
                                        "volRatio": round(
                                            float(curr["Volume"] / curr["Vol20"]), 2
                                        ),
                                        "rsRating": int(min(99, 75 + score_l * 0.24)),
                                        "trendScore": 8,
                                        "sma50": round(float(curr["SMA50"]), 2),
                                        "sma150": round(float(curr["SMA150"]), 2),
                                        "sma200": round(float(curr["SMA200"]), 2),
                                        "high52w": high_52w,
                                        "low52w": low_52w,
                                        "candles": candles_daily,
                                    }
                                )
                    elif curr["Close"] < curr["SMA50"]:
                        low_20d = round(float(df["Low"].tail(20).min()), 2)
                        dist_20d = round(((close - low_20d) / low_20d) * 100, 2)
                        if 0 <= dist_20d <= 2.5:
                            win_s, trades_s = quick_historical_edge(df, side="SHORT")
                            score_s = round(
                                min(
                                    100,
                                    (atr_pct * 8)
                                    + (win_s * 0.55)
                                    + (2.5 - dist_20d) * 10,
                                ),
                                1,
                            )
                            if (
                                trades_s >= MIN_BACKTEST_TRADES
                                and win_s >= MIN_WINNABLE_PCT
                                and score_s > MIN_SCORE
                            ):
                                results.append(
                                    {
                                        "ticker": ticker,
                                        "name": f"{comp_name} ({cap_label})",
                                        "sector": sector,
                                        "capCategory": cap_label,
                                        "marketCapCr": mcap_cr,
                                        "tradeStyle": "INTRADAY",
                                        "side": "SHORT",
                                        "strategyLabel": "SHORT: Inside Breakdown",
                                        "setupScore": score_s,
                                        "histWinRate": win_s,
                                        "backtestTrades": trades_s,
                                        "atrPct": atr_pct,
                                        "close": close,
                                        "changePct": round(
                                            (
                                                (close - float(prev["Close"]))
                                                / float(prev["Close"])
                                            )
                                            * 100,
                                            2,
                                        ),
                                        "status": "FORMING",
                                        "contractions": [round(prev_range_pct, 1)],
                                        "pivot": round(float(curr["Low"]), 2),
                                        "stopLoss": round(float(curr["High"]), 2),
                                        "distToPivot": round(
                                            (
                                                (close - float(curr["Low"]))
                                                / float(curr["Low"])
                                            )
                                            * 100,
                                            2,
                                        ),
                                        "volRatio": round(
                                            float(curr["Volume"] / curr["Vol20"]), 2
                                        ),
                                        "rsRating": int(min(99, 75 + score_s * 0.24)),
                                        "trendScore": 3,
                                        "sma50": round(float(curr["SMA50"]), 2),
                                        "sma150": round(float(curr["SMA150"]), 2),
                                        "sma200": round(float(curr["SMA200"]), 2),
                                        "high52w": high_52w,
                                        "low52w": low_52w,
                                        "candles": candles_daily,
                                    }
                                )
    except Exception:
        continue

print(f"Scan complete: {len(results)} qualified setups found.")
if len(results) > 0:
    results.sort(
        key=lambda x: (x["status"] == "BREAKOUT", x["setupScore"]), reverse=True
    )
    with open("vcp_results.json", "w") as f:
        json.dump({"data": results}, f)
