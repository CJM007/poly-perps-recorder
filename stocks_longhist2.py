"""One-off SECOND data pull for the stock research swarm (Yahoo Finance via yfinance). Writes only to stocks_longhist2/.
  daily_ohlcv/<TICKER>.csv.gz      daily OHLCV, split-adjusted only (auto_adjust False, plus Adj Close), 1999 onward
  hourly_1h/<TICKER>.csv.gz        real 1-hour bars with timestamps (UTC), last ~730 days (Yahoo limit)
  min5/<TICKER>.csv.gz             real 5-minute bars, last ~60 days (Yahoo limit)
  macro_daily.csv.gz               VIX, VVIX, yields, dollar, gold, oil, bitcoin, sector ETFs (adjusted close)
  earnings_dates.csv               best effort: earnings dates and EPS surprise for the Polymarket stocks and S&P 500 names
  actions.csv                      dividends and splits
Universe: Polymarket stocks + ETFs for intraday; S&P 500 constituents for daily OHLCV and earnings dates (best effort, throttled).
"""
import argparse, io, os, time
import pandas as pd
import requests

SP500_URL = "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"
POLY = "AAPL AMD AMZN ARM ASML AVGO BABA COIN CRCL CRWV DELL GOOGL HOOD INTC META MRVL MSFT MSTR MU NBIS NET NVDA ORCL PLTR QCOM RKLB SNDK TSLA TSM ZM".split()
ETFS = "SPY QQQ IWM DIA SMH SOXX SOXL XLK XLF XLE XLV XLY XLP XLI XLU XLB XLC XLRE EWY GLD SLV USO TLT HYG KRE ARKK".split()
MACRO = ["^VIX", "^VVIX", "^TNX", "^FVX", "^IRX", "DX-Y.NYB", "GC=F", "SI=F", "CL=F", "BZ=F", "BTC-USD", "ETH-USD", "^GSPC", "^IXIC", "^SOX", "^N225", "^KS11", "^HSI", "^GDAXI"] + ETFS
SLEEP = 8


def retry(fn, tries=3):
    for a in range(tries):
        try:
            r = fn()
            if r is not None and len(r): return r
        except Exception as e: print("  err", str(e)[:100], flush=True)
        time.sleep(SLEEP * (a + 1))
    return None


def save(df, path):
    os.makedirs(os.path.dirname(path), exist_ok=True); df.to_csv(path)


def main():
    import yfinance as yf
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="stocks_longhist2"); a = ap.parse_args()
    r = requests.get(SP500_URL, timeout=60); r.raise_for_status(); sp = sorted({s.strip().replace(".", "-") for s in pd.read_csv(io.StringIO(r.text))["Symbol"]})
    intra = sorted(set(POLY) | set(ETFS)); t0 = time.time()
    # macro
    m = retry(lambda: yf.download(MACRO, start="1999-01-01", auto_adjust=True, progress=False, threads=False)["Close"])
    if m is not None: save(m, f"{a.out}/macro_daily.csv.gz"); print("macro", m.shape, flush=True)
    # intraday
    for t in intra:
        h = retry(lambda: yf.Ticker(t).history(period="730d", interval="1h", auto_adjust=False, actions=False))
        if h is not None: h.index = h.index.tz_convert("UTC"); save(h, f"{a.out}/hourly_1h/{t}.csv.gz")
        f = retry(lambda: yf.Ticker(t).history(period="60d", interval="5m", auto_adjust=False, actions=False))
        if f is not None: f.index = f.index.tz_convert("UTC"); save(f, f"{a.out}/min5/{t}.csv.gz")
        print("intraday", t, None if h is None else len(h), None if f is None else len(f), flush=True); time.sleep(1)
    # daily OHLCV (unadjusted prices + adj close) and corporate actions
    acts = []
    for t in sorted(set(POLY) | set(sp)):
        d = retry(lambda: yf.Ticker(t).history(start="1999-01-01", interval="1d", auto_adjust=False, actions=True))
        if d is None: continue
        if d.index.tz is not None: d.index = d.index.tz_localize(None)
        ac = d[(d.get("Dividends", 0) != 0) | (d.get("Stock Splits", 0) != 0)][[c for c in ("Dividends", "Stock Splits") if c in d]].copy(); ac["ticker"] = t; acts.append(ac)
        save(d.drop(columns=[c for c in ("Dividends", "Stock Splits") if c in d]), f"{a.out}/daily_ohlcv/{t}.csv.gz")
        time.sleep(0.5)
    if acts: pd.concat(acts).to_csv(f"{a.out}/actions.csv")
    print("daily done", round(time.time() - t0), "s", flush=True)
    # earnings dates (best effort; stops after a time budget)
    rows = []; budget = 70 * 60
    for t in sorted(set(POLY)) + [x for x in sp if x not in POLY]:
        if time.time() - t0 > budget: print("earnings time budget reached", flush=True); break
        try:
            e = yf.Ticker(t).get_earnings_dates(limit=100)
            if e is not None and len(e): e = e.reset_index(); e.insert(0, "ticker", t); rows.append(e)
        except Exception as ex: print("  earn err", t, str(ex)[:60], flush=True)
        time.sleep(1.5)
        if len(rows) % 25 == 0 and rows: pd.concat(rows).to_csv(f"{a.out}/earnings_dates.csv", index=False)
    if rows: pd.concat(rows).to_csv(f"{a.out}/earnings_dates.csv", index=False); print("earnings", len(rows), "tickers", flush=True)


if __name__ == "__main__": main()
