import io, requests
import yfinance as yf
import pandas as pd
import numpy as np
from scipy.signal import argrelextrema
from datetime import datetime, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30))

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
            return [str(s).strip() for s in df_list["Symbol"].dropna()]
    except Exception:
        pass

    wiki_resp = requests.get(
        "https://en.wikipedia.org/wiki/NIFTY_500",
        headers={"User-Agent": headers["User-Agent"]},
        timeout=15,
    )
    for tbl in pd.read_html(io.StringIO(wiki_resp.text)):
        if "Symbol" in tbl.columns:
            return [str(s).strip() for s in tbl["Symbol"].dropna()]
    return []

# Fetch Nifty 500 index benchmark for Market Regime check (Above vs Below 200-SMA)
bench = yf.download("^CRSLDX", period="3y", interval="1d", progress=False)
if isinstance(bench.columns, pd.MultiIndex):
    bench.columns = bench.columns.get_level_values(0)
bench["BENCH_SMA200"] = bench["Close"].rolling(200).mean()
bull_dates = set(bench[bench["Close"] > bench["BENCH_SMA200"]].index.strftime("%Y-%m-%d"))

symbols = get_nifty500_symbols()
intraday_trades = []
swing_trades = []

for ticker in symbols:
    try:
        df = yf.download(f"{ticker}.NS", period="3y", interval="1d", progress=False)
        if df.empty or len(df) < 250:
            continue
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)

        df["SMA50"] = df["Close"].rolling(50).mean()
        df["SMA150"] = df["Close"].rolling(150).mean()
        df["SMA200"] = df["Close"].rolling(200).mean()
        df["EMA10"] = df["Close"].ewm(span=10, adjust=False).mean()
        df["Vol20"] = df["Volume"].rolling(20).mean()
        df["Vol50"] = df["Volume"].rolling(50).mean()

        i = 200
        while i < len(df) - 21:
            curr = df.iloc[i]
            # Stage 2 & Liquidity Filter
            if not (
                curr["Close"] > curr["SMA50"] > curr["SMA150"] > curr["SMA200"]
                and curr["Vol20"] > 200000
            ):
                i += 1
                continue

            window = df.iloc[i - 70 : i].reset_index(drop=True)
            h_idx = argrelextrema(window["High"].values, np.greater_equal, order=4)[0]
            l_idx = argrelextrema(window["Low"].values, np.less_equal, order=4)[0]

            contractions = []
            for hi in h_idx:
                next_lows = [li for li in l_idx if li > hi]
                if next_lows:
                    sh = float(window["High"].iloc[hi])
                    sl = float(window["Low"].iloc[next_lows[0]])
                    depth = ((sh - sl) / sh) * 100
                    if depth >= 2.0:
                        contractions.append((sh, sl, depth))

            if len(contractions) >= 2 and contractions[-2][2] > contractions[-1][2] <= 8.0:
                pivot, sl_price, _ = contractions[-1]
                vol_dry = window["Volume"].tail(10).mean() / curr["Vol50"]

                # Breakout Trigger: High crosses Pivot and Volume >= 1.4x 20-day avg
                if vol_dry < 1.0 and curr["High"] > pivot and curr["Volume"] >= 1.4 * curr["Vol20"]:
                    trade_date = df.index[i].strftime("%Y-%m-%d")
                    regime = "BULL_MARKET" if trade_date in bull_dates else "BEAR_CHOP"
                    raw_entry = max(float(curr["Open"]), pivot)

                    # 1) INTRADAY SIMULATION (0.05% round-trip cost, exit at Close or intraday SL)
                    intra_entry = raw_entry * 1.00025
                    if curr["Low"] <= sl_price and curr["Open"] > sl_price:
                        intra_exit = sl_price * 0.99975
                    else:
                        intra_exit = float(curr["Close"]) * 0.99975
                    intra_ret = ((intra_exit - intra_entry) / intra_entry) * 100
                    intraday_trades.append({
                        "ticker": ticker, "date": trade_date, "regime": regime, "ret": intra_ret
                    })

                    # 2) CNC SWING SIMULATION (0.15% round-trip cost, trailing 10-EMA, max 20 days)
                    swing_entry = raw_entry * 1.00075
                    swing_exit = None
                    for j in range(1, 21):
                        bar = df.iloc[i + j]
                        if bar["Low"] <= sl_price:
                            swing_exit = sl_price * 0.99925
                            break
                        if j >= 5 and bar["Close"] < bar["EMA10"]:
                            swing_exit = float(bar["Close"]) * 0.99925
                            break
                    if swing_exit is None:
                        swing_exit = float(df.iloc[i + 20]["Close"]) * 0.99925

                    swing_ret = ((swing_exit - swing_entry) / swing_entry) * 100
                    swing_trades.append({
                        "ticker": ticker, "date": trade_date, "regime": regime, "ret": swing_ret
                    })

                    i += 15  # Cooldown to prevent overlapping signals on same base
                    continue
            i += 1
    except Exception:
        continue

def summarize(trades, label):
    if not trades:
        return f"### {label}\nNo trades matched.\n"
    tdf = pd.DataFrame(trades)
    lines = [f"### {label}"]
    for scope_name, sub in [
        ("All Market Conditions", tdf),
        ("Bull Regime (Nifty 500 > 200-SMA)", tdf[tdf["regime"] == "BULL_MARKET"]),
        ("Chop/Bear Regime (Nifty 500 < 200-SMA)", tdf[tdf["regime"] == "BEAR_CHOP"]),
    ]:
        if sub.empty:
            continue
        wins = sub[sub["ret"] > 0]
        losses = sub[sub["ret"] <= 0]
        wr = len(wins) / len(sub) * 100
        avg_w = wins["ret"].mean() if not wins.empty else 0.0
        avg_l = losses["ret"].mean() if not losses.empty else 0.0
        exp = (wr / 100) * avg_w + (1 - wr / 100) * avg_l
        pf = abs(wins["ret"].sum() / losses["ret"].sum()) if not losses.empty and losses["ret"].sum() != 0 else 0.0
        lines.append(
            f"- **{scope_name}:** {len(sub)} trades | Win Rate: **{wr:.1f}%** | "
            f"Avg Win: **+{avg_w:.2f}%** | Avg Loss: **{avg_l:.2f}%** | "
            f"Profit Factor: **{pf:.2f}** | Net Expectancy: **{exp:+.2f}% / trade**"
        )
    return "\n".join(lines) + "\n"

# Rank top VCP-performing tickers for Swing trades
top_tickers_md = ""
if swing_trades:
    sdf = pd.DataFrame(swing_trades)
    agg = sdf.groupby("ticker").agg(
        trades=("ret", "count"),
        win_rate=("ret", lambda x: (x > 0).mean() * 100),
        avg_ret=("ret", "mean"),
        total_ret=("ret", "sum"),
    )
    top = agg[agg["trades"] >= 3].sort_values("total_ret", ascending=False).head(15)
    rows = ["| Ticker | VCP Breakouts (3Y) | Win Rate | Avg Return | Cumulative Return |", "| :--- | :---: | :---: | :---: | :---: |"]
    for tk, r in top.iterrows():
        rows.append(f"| **{tk}** | {int(r['trades'])} | {r['win_rate']:.0f}% | {r['avg_ret']:+.2f}% | {r['total_ret']:+.1f}% |")
    top_tickers_md = "### Top 15 Historical Nifty 500 VCP Performers (3-Year Swing)\n" + "\n".join(rows) + "\n"

report = f"""# Nifty 500 VCP Strategy Backtest Report
*Generated: {datetime.now(IST).strftime('%Y-%m-%d %H:%M IST')} | Lookback: 3 Years | Universe: {len(symbols)} NSE Stocks*

{summarize(intraday_trades, "1. Intraday Breakout Performance (Same-Day 3:15 PM Exit)")}
{summarize(swing_trades, "2. Short-Term CNC Swing Performance (Trailing 10-EMA / 20-Day Max)")}
{top_tickers_md}"""

with open("backtest_report.md", "w") as f:
    f.write(report)
print("Saved backtest_report.md successfully.")
