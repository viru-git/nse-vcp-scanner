import json, io, os, requests
import yfinance as yf
import pandas as pd
import numpy as np
from scipy.signal import argrelextrema

def get_nifty500_symbols():
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "text/csv,text/html,application/xhtml+xml,*/*",
        "Referer": "https://www.nseindia.com/",
    }
    # Source 1: Official NSE Nifty 500 CSV
    try:
        csv_url = "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv"
        resp = requests.get(csv_url, headers=headers, timeout=15)
        resp.raise_for_status()
        if "Symbol" in resp.text:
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
                print(f"Loaded {len(syms)} symbols from NSE CSV")
                return syms
    except Exception as e:
        print(f"NSE CSV fetch skipped: {e}")

    # Source 2: Wikipedia NIFTY 500 table (reliable from GitHub Actions IPs)
    try:
        wiki_resp = requests.get(
            "https://en.wikipedia.org/wiki/NIFTY_500",
            headers={"User-Agent": headers["User-Agent"]},
            timeout=15,
        )
        wiki_tables = pd.read_html(io.StringIO(wiki_resp.text))
        for tbl in wiki_tables:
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
                    print(f"Loaded {len(syms)} symbols from Wikipedia NIFTY 500")
                    return syms
    except Exception as e:
        print(f"Wikipedia NIFTY 500 fallback failed: {e}")

    return []

symbols = get_nifty500_symbols()
print(f"Total symbols queued for scan: {len(symbols)}")

results = []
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

        is_intraday = (atr_pct >= 2.0 and curr["Vol20"] >= 500000 and abs(dist_pivot) <= 2.5)
        trade_style = "INTRADAY" if is_intraday else "POSITIONAL"

        tightness_score = max(0, (8.0 - final_depth) * 5)
        proximity_score = max(0, (5.0 - abs(dist_pivot)) * 6)
        dryup_score = max(0, (1.0 - vol_dry_ratio) * 30)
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
            "ticker": ticker,
            "name": comp_name,
            "sector": sector,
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
            "high52w": high_52w,
            "low52w": low_52w,
            "candles": candles,
        })
    except Exception:
        continue

print(f"VCP setups found: {len(results)}")

# Protect existing watchlist: only overwrite vcp_results.json when valid setups are returned
if len(results) > 0:
    results.sort(key=lambda x: (x["status"] == "BREAKOUT", x["setupScore"]), reverse=True)
    with open("vcp_results.json", "w") as f:
        json.dump({"data": results}, f)
else:
    print("0 setups returned — skipping write so existing vcp_results.json is preserved.")
