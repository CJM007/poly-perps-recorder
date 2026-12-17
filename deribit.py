"""Deribit options-implied volatility (DVOL) history + options book snapshot. Public endpoints, no key, read-only.
  python deribit.py --out deribit            (first run backfills from 2021-03-24; later runs only append)
Files: dvol_BTC_1h.csv, dvol_ETH_1h.csv (ts_ms, open, high, low, close; DVOL is annualised implied vol in percent)
       options_snapshot.csv (one row per run and currency: put/call open interest and 24h volume, summed over listed options)"""
import argparse, os, sys, time
import requests
API = "https://www.deribit.com/api/v2/public"; START_MS = 1616544000000   # 2021-03-24, DVOL launch; earlier requests simply return nothing
HOUR = 3_600_000


def get(path, **params):
    for i in range(4):
        try:
            r = requests.get(f"{API}/{path}", params=params, timeout=30); r.raise_for_status(); j = r.json()
            if "result" in j: return j["result"]
            raise RuntimeError(str(j)[:200])
        except Exception as e:
            if i == 3: raise
            time.sleep(2 * (i + 1))


def dvol(cur, since_ms, now_ms):
    rows = {}; t = since_ms; step = 700 * HOUR   # < 1000 points per call
    while t < now_ms:
        res = get("get_volatility_index_data", currency=cur, start_timestamp=t, end_timestamp=min(t + step, now_ms), resolution="3600")
        for r in res.get("data", []): rows[int(r[0])] = r[1:5]
        t += step; time.sleep(0.2)
    return rows


def update_dvol(out, cur, now_ms):
    path = f"{out}/dvol_{cur}_1h.csv"; have = {}
    if os.path.exists(path):
        for ln in open(path).read().splitlines()[1:]:
            p = ln.split(","); have[int(p[0])] = p[1:]
    since = (max(have) - 48 * HOUR) if have else START_MS     # overlap two days so late revisions are picked up
    new = dvol(cur, since, now_ms)
    for k, v in new.items(): have[k] = [str(x) for x in v]
    with open(path, "w") as f:
        f.write("ts_ms,open,high,low,close\n")
        for k in sorted(have): f.write(f"{k},{','.join(have[k])}\n")
    return len(new), len(have)


def snapshot(out, cur, now_ms):
    res = get("get_book_summary_by_currency", currency=cur, kind="option"); agg = dict(put_oi=0.0, call_oi=0.0, put_vol=0.0, call_vol=0.0, n=0)
    for r in res:
        side = "put" if r["instrument_name"].endswith("-P") else "call"; agg[side + "_oi"] += float(r.get("open_interest") or 0); agg[side + "_vol"] += float(r.get("volume") or 0); agg["n"] += 1
    path = f"{out}/options_snapshot.csv"; new = not os.path.exists(path)
    with open(path, "a") as f:
        if new: f.write("ts_ms,currency,put_oi,call_oi,put_vol,call_vol,n_instruments\n")
        f.write(f"{now_ms},{cur},{agg['put_oi']},{agg['call_oi']},{agg['put_vol']},{agg['call_vol']},{agg['n']}\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="deribit"); a = ap.parse_args(); os.makedirs(a.out, exist_ok=True); now = int(time.time() * 1000); bad = 0
    for cur in ("BTC", "ETH"):
        try: print(cur, "dvol new/total", update_dvol(a.out, cur, now))
        except Exception as e: print(cur, "dvol failed", str(e)[:200]); bad += 1
        try: snapshot(a.out, cur, now)
        except Exception as e: print(cur, "snapshot failed", str(e)[:200]); bad += 1
    sys.exit(1 if bad == 4 else 0)
