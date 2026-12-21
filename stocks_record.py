"""Stock-only order-book recorder for Polymarket Perps (read-only, public endpoints, no keys).

Separate from record.py on purpose: the crypto recorder is untouched. Writes to stocks_data/ only.
  python stocks_record.py --out stocks_data --every 300 --duration 340
Every poll: top-10-level book (best bid/ask, spread in bp, resting notional) for every market in the stock groups below.
Groups are fixed lists (not ranked by open interest) so a market cannot drop out because of its price level.
"""
import argparse, csv, datetime as dt, os, time
import requests

BASE = "https://api.perpetuals.polymarket.com"
BOOK_COLS = ["ts_ms", "instrument_id", "symbol", "grp", "best_bid", "best_ask", "spread_bp", "bid_notional_10lvl", "ask_notional_10lvl", "sequence"]
GROUPS = {
    "listed": "AAPL AMD AMZN ARM ASML AVGO BABA COIN CRCL CRWV DELL GOOG HOOD INTC META MRVL MSFT MSTR MU NBIS NET NVDA ORCL PLTR QCOM RKLB SNDK TSLA TSM ZM".split(),
    "preipo": "OPENAI STRIPE ANDURIL DATABRICKS PERPLEXITY COGNITION REVOLUT DEEPSEEK UNITREE ANT".split(),
    "gpu": "H100 H200 B200 B300".split(),
    "other_equity": "SOXL EWY SKHY SKHYNIX SAMSUNG CXMT DRAM NCLD RAMP CBRS SPCX".split(),
}
SYMBOLS = {f"{s}-USD": g for g, L in GROUPS.items() for s in L}
S = requests.Session()


def get(path, params=None, tries=6):
    for i in range(tries):
        try:
            r = S.get(BASE + path, params=params, timeout=20)
        except requests.RequestException as e:
            print("network error", e); time.sleep(2 + 2 * i); continue
        if r.status_code == 200: return r.json()
        if r.status_code in (429, 503) or r.status_code >= 500:
            time.sleep(float(r.headers.get("Retry-After", 2 + 2 * i))); continue
        raise RuntimeError(f"{r.status_code} {path} {r.text[:150]}")
    return None


def day(ts_ms): return dt.datetime.fromtimestamp(ts_ms / 1000, dt.timezone.utc).strftime("%Y%m%d")


def append(out, name, cols, rows):
    if not rows: return
    p = os.path.join(out, name); new = not os.path.exists(p)
    with open(p, "a", newline="") as f:
        w = csv.writer(f)
        if new: w.writerow(cols)
        w.writerows(rows)


def stock_ids():
    js = get("/v1/info/tickers")
    if js is None: return []
    data = js if isinstance(js, list) else js.get("data", js)
    found = [(d.get("instrument_id"), d.get("symbol")) for d in data if d.get("symbol") in SYMBOLS]
    missing = sorted(set(SYMBOLS) - {s for _, s in found})
    if missing: print("not listed (skipped):", ",".join(missing))
    return found


def parse_book(js, symbol):
    bids, asks = js.get("bids") or [], js.get("asks") or []
    if not bids or not asks: return None
    bb, ba = float(bids[0][0]), float(asks[0][0]); mid = (bb + ba) / 2
    bn = sum(float(p) * float(q) for p, q in bids[:10]); an = sum(float(p) * float(q) for p, q in asks[:10])
    return [js.get("timestamp"), js.get("instrument_id"), symbol, SYMBOLS[symbol], bb, ba, (ba - bb) / mid * 1e4, round(bn, 2), round(an, 2), js.get("sequence")]


def poll(out, ids):
    rows = []
    for iid, sym in ids:
        b = get("/v1/info/book", {"instrument_id": iid, "depth": 10})
        if b:
            r = parse_book(b, sym)
            if r: rows.append(r)
    if rows: append(out, f"book_{day(int(rows[0][0] or time.time() * 1000))}.csv", BOOK_COLS, rows)
    return len(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="stocks_data"); ap.add_argument("--every", type=int, default=300)
    ap.add_argument("--duration", type=float, default=0, help="stop after this many minutes (0 = until stopped)"); ap.add_argument("--once", action="store_true")
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True); t_end = time.time() + a.duration * 60 if a.duration else None; ids = []; t_ids = 0
    while True:
        t0 = time.time()
        if not ids or t0 - t_ids > 3600: ids = stock_ids() or ids; t_ids = t0
        n = poll(a.out, ids); print(time.strftime("%H:%M:%S"), "stock books", n, "of", len(ids), flush=True)
        if a.once or (t_end and time.time() + a.every > t_end): break
        time.sleep(max(1, a.every - (time.time() - t0)))
