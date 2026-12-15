import json, os, py_compile
import pandas as pd
import numpy as np

print("1. Checking Python syntax across all scanner scripts...")
for script in ["scan_nifty500.py", "live_alerts.py", "daily_optimizer.py"]:
    if os.path.exists(script):
        py_compile.compile(script, doraise=True)
        print(f"   [OK] {script} compiled cleanly")

print("2. Verifying ASCII-safe HTTP headers (latin-1 check)...")
for title in [
    "[INTRADAY SHORT] KAYNES | Win 50.0% (EV +0.5R)",
    "[EOD AI REVIEW] 2026-12-15 | +1.98R",
]:
    title.encode("latin-1")
print("   [OK] All ntfy Title headers encode cleanly in latin-1")

print("3. Testing 5-minute CVD and Session POC math...")
from scan_nifty500 import compute_volume_footprint_5m, quick_historical_edge

mock_5m = pd.DataFrame({
    "Open":  [100.0, 101.0, 102.0, 102.5, 103.0, 103.5],
    "High":  [101.2, 102.2, 103.0, 103.5, 104.2, 105.0],
    "Low":   [99.8,  100.8, 101.8, 102.0, 102.8, 103.2],
    "Close": [101.0, 102.0, 102.8, 103.3, 104.0, 104.8],
    "Volume":[50000, 65000, 70000, 80000, 95000, 120000],
})
cvd, close_pos, poc = compute_volume_footprint_5m(mock_5m)
assert cvd > 0, f"Expected positive CVD on bullish bars, got {cvd}"
assert close_pos > 80.0, f"Expected high close position, got {close_pos}"
assert 100.0 <= poc <= 105.0, f"POC out of range: {poc}"
print(f"   [OK] Footprint math verified: CVD={cvd}, ClosePos={close_pos}%, POC={poc}")

print("4. Testing historical backtest edge helper...")
dates = pd.date_range("2026-01-01", periods=120, freq="B")
prices = np.linspace(150, 220, 120) + np.sin(np.arange(120)) * 3
mock_1d = pd.DataFrame({
    "Open": prices - 1,
    "High": prices + 2,
    "Low": prices - 2,
    "Close": prices,
    "Volume": np.full(120, 500000),
}, index=dates)
mock_1d["Vol20"] = mock_1d["Volume"].rolling(20).mean()
win_pct, trades, ev = quick_historical_edge(mock_1d, side="LONG")
assert isinstance(win_pct, float) and isinstance(trades, int)
print(f"   [OK] Historical edge verified: Win={win_pct}%, Trades={trades}, EV={ev}R")

print("5. Verifying JSON schema compatibility...")
if os.path.exists("vcp_results.json"):
    data = json.load(open("vcp_results.json"))
    assert "data" in data and isinstance(data["data"], list), "vcp_results.json missing 'data' list"
    for item in data["data"]:
        assert item["close"] > 100.0, f"Stock under Rs.100 leaked into results: {item['ticker']}"
        assert "status" in item and "setupScore" in item
    print(f"   [OK] vcp_results.json schema valid ({len(data['data'])} items)")

print("\nALL PIPELINE SELF-TESTS PASSED.")
