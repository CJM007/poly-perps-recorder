"""Forward recorder for Polymarket Perps public data (read-only, no login, no keys). Runs on YOUR computer, not in the cloud sandbox.

  pip install requests
  python record.py --out forward_data                 # all markets' tickers every 5 min, order-book for the 20 most liquid every 5 min
  python record.py --out forward_data --every 60      # faster (about 5x the disk)
  python record.py --once --out /tmp/x                # one poll, then exit (for testing)

Writes daily CSVs:  tickers_YYYYMMDD.csv  (open interest, funding, last/mark/mid/index price)
                    book_YYYYMMDD.csv     (best bid/ask, spread in bp, resting notional in the top 10 levels each side)
Disk: roughly 3-4 MB per day at the default cadence. Stop with Ctrl+C; safe to restart (it appends).
Endpoints from https://docs.polymarket.com/perps/market-data.md: /v1/info/tickers and /v1/info/book. Rate-limit weights are not documented
there, so the script assumes 20 per tickers call and 10 per book call and stays far below 1,000 tokens/minute.
"""
import argparse, csv, datetime as dt, os, time
import requests

BASE = "https://api.perpetuals.polymarket.com"
TICK_COLS = ["ts_ms", "instrument_id", "symbol", "index_price", "mark_price", "last_price", "mid_price", "open_interest", "funding_rate", "next_funding"]
BOOK_COLS = ["ts_ms", "instrument_id", "symbol", "best_bid", "best_ask", "spread_bp", "bid_notional_10lvl", "ask_notional_10lvl", "sequence"]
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


def parse_tickers(js):
    data = js if isinstance(js, list) else js.get("data", js)
    rows = []
    for d in data:
        rows.append([d.get("timestamp"), d.get("instrument_id"), d.get("symbol"), d.get("index_price"), d.get("mark_price"), d.get("last_price"),
                     d.get("mid_price"), d.get("open_interest"), d.get("funding_rate"), d.get("next_funding")])
    return rows


def parse_book(js, symbol):
    bids, asks = js.get("bids") or [], js.get("asks") or []
    if not bids or not asks: return None
    bb, ba = float(bids[0][0]), float(asks[0][0]); mid = (bb + ba) / 2
    bn = sum(float(p) * float(q) for p, q in bids[:10]); an = sum(float(p) * float(q) for p, q in asks[:10])
    return [js.get("timestamp"), js.get("instrument_id"), symbol, bb, ba, (ba - bb) / mid * 1e4, round(bn, 2), round(an, 2), js.get("sequence")]


def poll(out, n_book, liquid):
    js = get("/v1/info/tickers")
    if js is None: return liquid
    rows = parse_tickers(js)
    if not rows: return liquid
    ts = rows[0][0] or int(time.time() * 1000)
    append(out, f"tickers_{day(ts)}.csv", TICK_COLS, rows)
    if not liquid:  # liquid set = highest open interest among current tickers, frozen for the session
        ranked = sorted(rows, key=lambda r: -(float(r[7]) if r[7] not in (None, "") else 0.0)); liquid = [(r[1], r[2]) for r in ranked[:n_book]]
    brows = []
    for iid, sym in liquid:
        b = get("/v1/info/book", {"instrument_id": iid, "depth": 10})
        if b:
            r = parse_book(b, sym)
            if r: brows.append(r)
    if brows: append(out, f"book_{day(int(brows[0][0] or ts))}.csv", BOOK_COLS, brows)
    return liquid


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="forward_data"); ap.add_argument("--every", type=int, default=300)
    ap.add_argument("--book-markets", type=int, default=20); ap.add_argument("--once", action="store_true"); ap.add_argument("--duration", type=float, default=0, help="stop after this many minutes (0 = run until stopped)"); a = ap.parse_args(); t_end = time.time() + a.duration * 60 if a.duration else None
    os.makedirs(a.out, exist_ok=True); liquid = []
    while True:
        t0 = time.time(); liquid = poll(a.out, a.book_markets, liquid); print(time.strftime("%H:%M:%S"), "polled", len(liquid), "book markets", flush=True)
        if a.once or (t_end and time.time() + a.every > t_end): break
        time.sleep(max(1, a.every - (time.time() - t0)))
