"""Cross-venue context for the Polymarket-listed coins: Hyperliquid perp context (funding, open interest, premium, volume) and OKX perp open interest + recent liquidation orders.
Public endpoints, no key, read-only. One hourly snapshot per run, small files (about 25 coins).
  python xvenue.py --out xvenue            Files: hl_ctx.csv, okx_oi.csv, okx_liq.csv (liquidations de-duplicated, so a re-run never double counts)
Endpoints (UNVERIFIED from the research sandbox, which cannot reach them; the first host run is the check, see test_xvenue.py for the assumed shapes):
  POST https://api.hyperliquid.xyz/info {"type":"metaAndAssetCtxs"}            -> [ {"universe":[{"name":..}]}, [ {"funding","openInterest","markPx","oraclePx","premium","dayNtlVlm"}, ... ] ]
  GET  https://www.okx.com/api/v5/public/open-interest?instType=SWAP          -> {"data":[{"instId","oi","oiCcy","ts"}]}
  GET  https://www.okx.com/api/v5/public/liquidation-orders?instType=SWAP&uly=ETH-USDT&state=filled -> {"data":[{"details":[{"posSide","side","sz","bkPx","ts"}]}]}"""
import argparse, os, sys, time, csv
import requests
COINS = "AAVE ARB AVAX BNB BTC DOGE ENA ETH FARTCOIN HYPE JUP LINK MORPHO NEAR PUMP SOL UNI WLD XMR XRP ZEC ZRO".split(); HL_ALIAS = {"KPEPE": "kPEPE"}; HL_NAMES = set(COINS) | {"kPEPE"}
S = requests.Session(); S.headers["User-Agent"] = "perps-research-recorder"
def req(method, url, tries=4, **kw):
    for i in range(tries):
        try:
            r = S.request(method, url, timeout=25, **kw)
            if r.status_code == 200: return r.json()
            if r.status_code in (429,) or r.status_code >= 500: time.sleep(2 + 2 * i); continue
            raise RuntimeError(f"{r.status_code} {url[:60]} {r.text[:100]}")
        except requests.RequestException as e: time.sleep(2 + 2 * i)
    raise RuntimeError("no response " + url[:60])
def append(path, cols, rows, key=None):
    have = set()
    if key and os.path.exists(path):
        with open(path) as f:
            rd = csv.reader(f); next(rd, None); have = {tuple(r[i] for i in key) for r in rd}
    new = not os.path.exists(path); n = 0
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if new: w.writerow(cols)
        for r in rows:
            if key and tuple(str(r[i]) for i in key) in have: continue
            w.writerow(r); n += 1
    return n
def parse_hl(js, ts):
    names = [u["name"] for u in js[0]["universe"]]; rows = []
    for nm, c in zip(names, js[1]):
        if nm in HL_NAMES: rows.append([ts, nm, c.get("funding"), c.get("openInterest"), c.get("markPx"), c.get("oraclePx"), c.get("premium"), c.get("dayNtlVlm")])
    return rows
def parse_okx_oi(js, ts):
    rows = []
    for d in js.get("data", []):
        iid = d.get("instId", "")
        if iid.endswith("-USDT-SWAP") and iid.split("-")[0].upper() in set(COINS): rows.append([ts, iid, d.get("oi"), d.get("oiCcy"), d.get("ts")])
    return rows
def parse_okx_liq(js):
    rows = []
    for blk in js.get("data", []):
        iid = blk.get("instId", "")
        for d in blk.get("details", []): rows.append([d.get("ts"), iid, d.get("posSide"), d.get("side"), d.get("sz"), d.get("bkPx"), d.get("bkLoss")])
    return rows
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="xvenue"); a = ap.parse_args(); os.makedirs(a.out, exist_ok=True); ts = int(time.time() * 1000); ok = 0; msg = []
    try: n = append(f"{a.out}/hl_ctx.csv", ["ts_ms", "coin", "funding", "open_interest", "mark_px", "oracle_px", "premium", "day_ntl_vlm"], parse_hl(req("POST", "https://api.hyperliquid.xyz/info", json={"type": "metaAndAssetCtxs"}), ts)); ok += 1; msg.append(f"hl rows {n}")
    except Exception as e: msg.append("hl failed " + str(e)[:150])
    try: n = append(f"{a.out}/okx_oi.csv", ["ts_ms", "inst_id", "oi", "oi_ccy", "okx_ts"], parse_okx_oi(req("GET", "https://www.okx.com/api/v5/public/open-interest", params={"instType": "SWAP"}), ts)); ok += 1; msg.append(f"okx oi rows {n}")
    except Exception as e: msg.append("okx oi failed " + str(e)[:150])
    nl = 0; lf = 0
    for c in COINS:
        try: nl += append(f"{a.out}/okx_liq.csv", ["ts_ms", "inst_id", "pos_side", "side", "sz", "bk_px", "bk_loss"], parse_okx_liq(req("GET", "https://www.okx.com/api/v5/public/liquidation-orders", params={"instType": "SWAP", "uly": f"{c}-USDT", "state": "filled"}, tries=2)), key=(0, 1, 2, 4, 5))
        except Exception as e: lf += 1
        time.sleep(0.25)
    if lf < len(COINS): ok += 1
    msg.append(f"okx liq new {nl}, failed coins {lf}"); print("; ".join(msg)); sys.exit(0 if ok else 1)
