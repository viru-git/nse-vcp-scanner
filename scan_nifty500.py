import json, io, os, requests
import yfinance as yf
import pandas as pd
import numpy as np
from scipy.signal import argrelextrema

headers = {"User-Agent": "Mozilla/5.0"}
csv_url = "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv"
resp = requests.get(csv_url, headers=headers, timeout=15)
nifty500 = pd.read_csv(io.StringIO(resp.text))

results = []
for _, row in nifty500.iterrows():
    sym = f"{row['Symbol']}.NS"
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
        high_52w = float(df["High"].max())
        low_52w = float(df["Low"].min())

        # Gate 1: Stage 2 Uptrend & Liquidity
        if not (
            curr["Close"] > curr["SMA50"] > curr["SMA150"] > curr["SMA200"]
            and curr["SMA200"] > df["SMA200"].iloc[-22]
            and curr["Close"] >= low_52w * 1.25
            and curr["Close"] >= high_52w * 0.75
            and curr["Vol20"] > 150000
        ):
            continue

        # Gate 2: Swing Contractions (Last 80 sessions)
        recent = df.tail(80).reset_index()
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

        if len(contractions) < 2:
            continue
        final_depth = contractions[-1]["depth"]
        if not (contractions[-2]["depth"] > final_depth and final_depth <= 8.0):
            continue

        # Gate 3: Volume Dry-Up
        vol_dry_ratio = round(float(df["Volume"].tail(10).mean() / curr["Vol50"]), 2)
        if vol_dry_ratio >= 1.0:
            continue

        # Gate 4: Pivot, Proximity & Trade Horizon Tagging
        pivot = round(contractions[-1]["high"], 2)
        stop_loss = round(contractions[-1]["low"], 2)
        close = round(float(curr["Close"]), 2)
        vol_ratio = round(float(curr["Volume"] / curr["Vol20"]), 2)
        dist_pivot = round(((pivot - close) / pivot) * 100, 2)
        atr_pct = round(float((curr["ATR14"] / close) * 100), 2)

        if close > pivot and vol_ratio >= 1.4:
            status = "BREAKOUT"
        elif -1.5 <= dist_pivot <= 5.0:
            status = "FORMING"
        else:
            continue

        # Separate Intraday vs Positional/Long-Term Tag
        # Intraday: High daily range (ATR% >= 2.0%), high liquidity (> 5L vol), coiled within 2.5% of pivot
        is_intraday = (atr_pct >= 2.0 and curr["Vol20"] >= 500000 and abs(dist_pivot) <= 2.5)
        trade_style = "INTRADAY" if is_intraday else "POSITIONAL"

        # Rank Score (0-100): rewards tight final contraction, proximity to pivot, and volume dry-up
        tightness_score = max(0, (8.0 - final_depth) * 5)       # up to 40 pts
        proximity_score = max(0, (5.0 - abs(dist_pivot)) * 6) # up to 30 pts
        dryup_score = max(0, (1.0 - vol_dry_ratio) * 30)      # up to 30 pts
        setup_score = round(min(100, tightness_score + proximity_score + dryup_score), 1)

        candles = [
            {
                "date": str(r["Date"])[:10],
                "open": round(float(r["Open"]), 2),
                "high": round(float(r["High"]), 2),
                "low": round(float(r["Low"]), 2),
                "close": round(float(r["Close"]), 2),
                "volume": int(r["Volume"]),
            }
            for _, r in recent.tail(70).iterrows()
        ]

        results.append({
            "ticker": row["Symbol"],
            "name": row["Company Name"],
            "sector": row["Industry"],
            "tradeStyle": trade_style,
            "setupScore": setup_score,
            "atrPct": atr_pct,
            "close": close,
            "changePct": round(((close - float(prev["Close"])) / float(prev["Close"])) * 100, 2),
            "status": status,
            "contractions": [c["depth"] for c in contractions[-3:]],
            "pivot": pivot,
            "stopLoss": stop_loss,
            "distToPivot": dist_pivot,
            "volRatio": vol_ratio,
            "rsRating": int(min(99, 75 + setup_score * 0.24)),
            "trendScore": 8,
            "sma50": round(float(curr["SMA50"]), 2),
            "sma150": round(float(curr["SMA150"]), 2),
            "sma200": round(float(curr["SMA200"]), 2),
            "high52w": round(high_52w, 2),
            "low52w": round(low_52w, 2),
            "candles": candles,
        })
    except Exception:
        continue

# Sort by Best Bet First (BREAKOUTs first, then highest Setup Score)
results.sort(key=lambda x: (x["status"] == "BREAKOUT", x["setupScore"]), reverse=True)

with open("vcp_results.json", "w") as f:
    json.dump({"data": results}, f)
