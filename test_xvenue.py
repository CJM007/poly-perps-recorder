"""Offline test with canned responses (assumed shapes; verify on first host run). python test_xvenue.py"""
import os, tempfile, xvenue as X
hl = [{"universe": [{"name": "BTC"}, {"name": "kPEPE"}, {"name": "DOGE2"}]}, [{"funding": "0.0000125", "openInterest": "100", "markPx": "50000", "oraclePx": "50001", "premium": "0.0001", "dayNtlVlm": "1e9"}, {"funding": "0.00001", "openInterest": "5e9", "markPx": "0.01", "oraclePx": "0.01", "premium": "0", "dayNtlVlm": "1e8"}, {"funding": "0", "openInterest": "1", "markPx": "1", "oraclePx": "1", "premium": "0", "dayNtlVlm": "1"}]]
r = X.parse_hl(hl, 111); assert [x[1] for x in r] == ["BTC", "kPEPE"] and r[0][3] == "100", r
oi = {"data": [{"instId": "BTC-USDT-SWAP", "oi": "1", "oiCcy": "2", "ts": "5"}, {"instId": "BTC-USD-SWAP", "oi": "9", "oiCcy": "9", "ts": "5"}, {"instId": "XYZ-USDT-SWAP", "oi": "9", "oiCcy": "9", "ts": "5"}]}
r = X.parse_okx_oi(oi, 111); assert len(r) == 1 and r[0][1] == "BTC-USDT-SWAP", r
liq = {"data": [{"instId": "ETH-USDT-SWAP", "details": [{"posSide": "long", "side": "sell", "sz": "10", "bkPx": "1800", "bkLoss": "0", "ts": "1700000000000"}, {"posSide": "short", "side": "buy", "sz": "3", "bkPx": "1850", "bkLoss": "0", "ts": "1700000001000"}]}]}
rows = X.parse_okx_liq(liq); assert len(rows) == 2
d = tempfile.mkdtemp(); p = f"{d}/l.csv"; cols = ["ts_ms", "inst_id", "pos_side", "side", "sz", "bk_px", "bk_loss"]
assert X.append(p, cols, rows, key=(0, 1, 2, 4, 5)) == 2 and X.append(p, cols, rows, key=(0, 1, 2, 4, 5)) == 0, "dedupe"
liq["data"][0]["details"].append({"posSide": "long", "side": "sell", "sz": "7", "bkPx": "1790", "bkLoss": "0", "ts": "1700000002000"}); assert X.append(p, cols, X.parse_okx_liq(liq), key=(0, 1, 2, 4, 5)) == 1
assert sum(1 for _ in open(p)) == 4; print("XVENUE OFFLINE TESTS PASSED")
