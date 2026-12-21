"""Offline test with canned responses (the sandbox cannot reach Polymarket)."""
import gzip, os, tempfile, sys
import stocks_history as H

INST = [{"instrument_id": 7, "symbol": "NVDA-USD", "category": "equity", "max_leverage": 10}, {"instrument_id": 1, "symbol": "BTC-USD"}]
def fake_get(path, params, weight):
    if path.endswith("instruments"): return {"data": INST}
    if path.endswith("funding"):
        return {"data": [{"timestamp": 3000, "funding_rate": 0.1}, {"timestamp": 2000, "funding_rate": 0.2}] if "end_timestamp" not in params else [], "more": False}
    s = params["start_timestamp"]
    if s == 0: return {"data": [[0, 1, 2, 0.5, 1.5, 9, 3], [300000, 1.5, 2, 1, 1.2, 4, 2]], "more": True}
    return {"data": [[600000, 1.2, 1.3, 1.1, 1.2, 1, 1]], "more": False}
H.get = fake_get
d = tempfile.mkdtemp(); sys.argv = ["x", "--out", d, "--start", "1970-01-01"]; H.main()
k = list(gzip.open(os.path.join(d, "klines_5m", "NVDA-USD.csv.gz"), "rt")); assert len(k) == 4, k          # header + 3 rows, paged
assert not os.path.exists(os.path.join(d, "klines_5m", "BTC-USD.csv.gz"))                                    # crypto excluded
f = list(gzip.open(os.path.join(d, "funding", "NVDA-USD.csv.gz"), "rt")); assert len(f) == 3 and f[1].startswith("2000"), f
H.main()                                                                                                      # re-run resumes without error
print("ok")
