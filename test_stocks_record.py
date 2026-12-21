"""Offline test with canned responses (the sandbox cannot reach Polymarket)."""
import os, tempfile, csv
import stocks_record as R

TICK = [{"instrument_id": 7, "symbol": "NVDA-USD"}, {"instrument_id": 9, "symbol": "OPENAI-USD"}, {"instrument_id": 1, "symbol": "BTC-USD"}]
BOOK = {"timestamp": 1797811203264, "instrument_id": 7, "sequence": 5, "bids": [["100", "2"], ["99", "1"]], "asks": [["100.1", "3"], ["101", "1"]]}

def fake_get(path, params=None, tries=6):
    return TICK if path.endswith("tickers") else dict(BOOK, instrument_id=params["instrument_id"])

R.get = fake_get
ids = R.stock_ids()
assert [s for _, s in ids] == ["NVDA-USD", "OPENAI-USD"], ids   # BTC excluded, unlisted names skipped
d = tempfile.mkdtemp()
assert R.poll(d, ids) == 2
rows = list(csv.DictReader(open(os.path.join(d, os.listdir(d)[0]))))
assert rows[0]["grp"] == "listed" and rows[1]["grp"] == "preipo", rows
assert abs(float(rows[0]["spread_bp"]) - 9.995) < 0.01
assert R.parse_book({"bids": [], "asks": []}, "NVDA-USD") is None
print("ok")
