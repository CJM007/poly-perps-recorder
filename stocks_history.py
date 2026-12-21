"""One-off history download of Polymarket Perps data for the STOCK markets (read-only public endpoints, no keys).

Separate from record.py and stocks_record.py (nothing imported from them). Writes only to stocks_history/ as .csv.gz:
  stocks_history/klines_5m/<SYM>.csv.gz   open_time_ms, open, high, low, close, volume, trades   (candles exist only when a trade happened)
  stocks_history/mark_5m/<SYM>.csv.gz     open_time_ms, mark_price
  stocks_history/funding/<SYM>.csv.gz     timestamp_ms, funding_rate
  stocks_history/instruments.csv, coverage.csv
Safe to re-run: finished files are skipped. A failure on one market is logged and skipped, never fatal.
Rate budget is kept low (default 600 weighted tokens/min of the 1,000 limit) so the live recorders sharing the limit are not starved.
"""
import argparse, csv, datetime as dt, gzip, json, os, sys, time
import requests

BASE = "https://api.perpetuals.polymarket.com"
IV = 300_000
W_KLINES, W_MARK, W_FUND, W_INST = 5, 5, 10, 20
GROUPS = {
    "listed": "AAPL AMD AMZN ARM ASML AVGO BABA COIN CRCL CRWV DELL GOOG HOOD INTC META MRVL MSFT MSTR MU NBIS NET NVDA ORCL PLTR QCOM RKLB SNDK TSLA TSM ZM".split(),
    "preipo": "OPENAI STRIPE ANDURIL DATABRICKS PERPLEXITY COGNITION REVOLUT DEEPSEEK UNITREE ANT".split(),
    "gpu": "H100 H200 B200 B300".split(),
    "other_equity": "SOXL EWY SKHY SKHYNIX SAMSUNG CXMT DRAM NCLD RAMP CBRS SPCX".split(),
}
SYMBOLS = {f"{s}-USD": g for g, L in GROUPS.items() for s in L}


class Limiter:
    def __init__(self, budget): self.budget, self.events = budget, []
    def wait(self, weight):
        while True:
            now = time.time(); self.events = [(t, w) for t, w in self.events if now - t < 60]
            if sum(w for _, w in self.events) + weight <= self.budget: self.events.append((now, weight)); return
            time.sleep(max(0.5, 60 - (now - self.events[0][0])))


LIM = Limiter(600); S = requests.Session()


def get(path, params, weight):
    for attempt in range(10):
        LIM.wait(weight)
        try: r = S.get(BASE + path, params=params, timeout=30)
        except requests.RequestException as e: print("  network error", e, flush=True); time.sleep(3 + attempt * 2); continue
        if r.status_code == 200: return r.json()
        if r.status_code == 429: time.sleep(float(r.headers.get("Retry-After", 5)) + 1); continue
        if r.status_code >= 500: time.sleep(2 + attempt * 2); continue
        raise RuntimeError(f"{r.status_code} {path} {params}: {r.text[:200]}")
    raise RuntimeError(f"gave up on {path} {params}")


def fetch_forward(path, iid, start_ms, weight):
    rows, start = [], start_ms
    while True:
        js = get(path, {"instrument_id": iid, "interval": "5m", "start_timestamp": start}, weight); data = js.get("data") or []
        if not data: break
        rows.extend(data)
        if not js.get("more"): break
        nxt = data[-1][0] + IV
        if nxt <= start: break
        start = nxt
    seen, out = set(), []
    for r in rows:
        if r[0] not in seen: seen.add(r[0]); out.append(r)
    return sorted(out, key=lambda r: r[0])


def fetch_funding(iid, start_ms):
    rows, end = [], None
    while True:
        p = {"instrument_id": iid, "start_timestamp": start_ms}
        if end is not None: p["end_timestamp"] = end
        js = get("/v1/info/funding", p, W_FUND); data = js.get("data") or []
        if not data: break
        rows.extend(data); oldest = min(d["timestamp"] for d in data)
        if not js.get("more") or oldest <= start_ms: break
        end = oldest - 1
    seen, out = set(), []
    for d in rows:
        if d["timestamp"] not in seen: seen.add(d["timestamp"]); out.append(d)
    return sorted(out, key=lambda d: d["timestamp"])


def write_gz(path, header, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True); tmp = path + ".tmp"
    with gzip.open(tmp, "wt", newline="") as f: w = csv.writer(f); w.writerow(header); w.writerows(rows)
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="stocks_history"); ap.add_argument("--start", default="2026-04-01")
    ap.add_argument("--budget", type=int, default=600); a = ap.parse_args(); LIM.budget = a.budget
    start_ms = int(dt.datetime.strptime(a.start, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp() * 1000)
    inst = get("/v1/info/instruments", {}, W_INST); inst = inst.get("data", inst) if isinstance(inst, dict) else inst
    inst = [i for i in inst if i["symbol"] in SYMBOLS]; print(len(inst), "stock markets of", len(SYMBOLS), "listed", flush=True)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "instruments.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["instrument_id", "symbol", "grp", "category", "max_leverage", "funding_interval", "min_notional", "max_market_notional", "liquidation_fee", "ui_live_time", "risk_tiers_json"])
        for i in inst: w.writerow([i["instrument_id"], i["symbol"], SYMBOLS[i["symbol"]], i.get("category"), i.get("max_leverage"), i.get("funding_interval"), i.get("min_notional"), i.get("max_market_notional"), i.get("liquidation_fee"), i.get("ui_live_time"), json.dumps(i.get("risk_tiers"))])
    cov = []
    for n, i in enumerate(sorted(inst, key=lambda x: x["instrument_id"]), 1):
        sym, iid = i["symbol"], i["instrument_id"]; print(f"[{n}/{len(inst)}] {sym}", flush=True); c = [sym, 0, 0, 0]
        for k, (sub, path, w, hdr, conv) in enumerate([
                ("klines_5m", "/v1/info/klines", W_KLINES, ["open_time_ms", "open", "high", "low", "close", "volume", "trades"], lambda r: r[:7]),
                ("mark_5m", "/v1/info/mark-history", W_MARK, ["open_time_ms", "mark_price"], lambda r: r[:2])]):
            p = os.path.join(a.out, sub, f"{sym}.csv.gz")
            try:
                if not os.path.exists(p): write_gz(p, hdr, [conv(r) for r in fetch_forward(path, iid, start_ms, w)])
                c[1 + k] = sum(1 for _ in gzip.open(p, "rt")) - 1
            except Exception as e: print("  FAILED", sub, sym, e, flush=True)
        p = os.path.join(a.out, "funding", f"{sym}.csv.gz")
        try:
            if not os.path.exists(p): write_gz(p, ["timestamp_ms", "funding_rate"], [[d["timestamp"], d["funding_rate"]] for d in fetch_funding(iid, start_ms)])
            c[3] = sum(1 for _ in gzip.open(p, "rt")) - 1
        except Exception as e: print("  FAILED funding", sym, e, flush=True)
        cov.append(c)
        with open(os.path.join(a.out, "coverage.csv"), "w", newline="") as f: w = csv.writer(f); w.writerow(["symbol", "kline_rows", "mark_rows", "funding_rows"]); w.writerows(cov)
    print("done", flush=True)


if __name__ == "__main__": main()
