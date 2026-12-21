"""One-off long history of REAL US stock prices (daily, split and dividend adjusted) for the stock research.

Separate from record.py, stocks_record.py and stocks_history.py (nothing imported). Writes only to stocks_longhist/:
  daily_close_adj.csv.gz   date x ticker, adjusted close
  daily_open_adj.csv.gz    date x ticker, adjusted open
  tickers.csv              ticker, in_sp500, in_polymarket
Universe: current S&P 500 constituents (public list on GitHub) plus the stocks Polymarket lists, plus ^GSPC as the market reference.
Known bias: current constituents are survivors. This is stated in the pre-registration.
Data source: Yahoo Finance through the yfinance package. If Yahoo refuses the runner, run this file on your own computer instead.
  pip install yfinance pandas requests ; python stocks_longhist.py --out stocks_longhist
"""
import argparse, io, os, time
import pandas as pd
import requests

SLEEP = 10
SP500_URL = "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"
POLY = "AAPL AMD AMZN ARM ASML AVGO BABA COIN CRCL CRWV DELL GOOGL HOOD INTC META MRVL MSFT MSTR MU NBIS NET NVDA ORCL PLTR QCOM RKLB SNDK TSLA TSM ZM".split()


def universe():
    r = requests.get(SP500_URL, timeout=60); r.raise_for_status()
    sp = [s.strip().replace(".", "-") for s in pd.read_csv(io.StringIO(r.text))["Symbol"]]
    allt = sorted(set(sp) | set(POLY)); return allt, set(sp), set(POLY)


def download(batch, start):
    import yfinance as yf
    return yf.download(batch, start=start, auto_adjust=True, progress=False, threads=False, group_by="column")


def pull(tickers, start, batch=40, dl=download):
    closes, opens, failed = [], [], []
    for i in range(0, len(tickers), batch):
        b = tickers[i:i + batch]; df = None
        for attempt in range(4):
            try:
                df = dl(b, start)
                if df is not None and len(df): break
            except Exception as e: print("  error", e, flush=True)
            time.sleep(SLEEP * (attempt + 1))
        if df is None or not len(df): failed += b; print("batch failed", b[:3], "...", flush=True); continue
        closes.append(df["Close"].dropna(axis=1, how="all")); opens.append(df["Open"].dropna(axis=1, how="all")); print(f"batch {i // batch + 1}: {closes[-1].shape[1]} tickers", flush=True)
        time.sleep(2)
    return (pd.concat(closes, axis=1) if closes else pd.DataFrame()), (pd.concat(opens, axis=1) if opens else pd.DataFrame()), failed


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="stocks_longhist"); ap.add_argument("--start", default="1999-01-01"); a = ap.parse_args()
    tickers, sp, poly = universe(); tickers = tickers + ["^GSPC"]; print(len(tickers), "tickers", flush=True)
    c, o, failed = pull(tickers, a.start); os.makedirs(a.out, exist_ok=True)
    if c.empty: raise SystemExit("no data downloaded")
    c = c.loc[:, ~c.columns.duplicated()]; o = o.loc[:, ~o.columns.duplicated()]
    c.round(6).to_csv(os.path.join(a.out, "daily_close_adj.csv.gz")); o.round(6).to_csv(os.path.join(a.out, "daily_open_adj.csv.gz"))
    pd.DataFrame({"ticker": list(c.columns), "in_sp500": [t in sp for t in c.columns], "in_polymarket": [t in poly for t in c.columns]}).to_csv(os.path.join(a.out, "tickers.csv"), index=False)
    print(f"saved {c.shape[1]} tickers x {c.shape[0]} days, {c.index.min().date()} to {c.index.max().date()}; failed: {len(failed)}", flush=True)
    if c.shape[1] < 0.5 * len(tickers): raise SystemExit("under half of tickers downloaded")


if __name__ == "__main__": main()
