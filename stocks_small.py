"""One-off pull of a SMALL/MID-CAP US universe (the names EasyEquities users can buy) for the stock research. Writes only to stocks_small/.
Stage 'prices':  SEC ticker list (NYSE/Nasdaq) -> drop S&P-500 names already covered, funds/warrants/SPACs -> Yahoo daily OHLCV from 2009 ->
                 keep the top --keep names by median dollar volume of the last year (price >= $1).  Writes stocks_small/{open,close,adjclose,volume,splits}.csv.gz (wide) and universe.csv.
Stage 'fund':    SEC companyfacts for the kept names (same format as stocks_fundamentals/) -> stocks_small/fund/<TICKER>.csv.gz and fund/cik_map.csv.
Known limit: only CURRENTLY listed names are available, so survivorship bias remains (delisted companies are missing).
"""
import argparse, os, re, time
import numpy as np, pandas as pd
import stocks_fundamentals as sf

BAD = re.compile(r"\b(?:ETF|ETN|FUND|TRUST|WARRANT|ACQUISITION|ADR|NOTES?|PREFERRED|UNITS?|RIGHTS?|PORTFOLIO|INDEX|BDC|L\.?P\.?)\b", re.I)


def universe(sec_json, exclude):
    """sec_json: company_tickers_exchange.json ({fields:[cik,name,ticker,exchange], data:[...]}); returns DataFrame ticker,cik,name,exchange."""
    f = sec_json["fields"]; df = pd.DataFrame(sec_json["data"], columns=f)
    df = df[df.exchange.isin(["NYSE", "Nasdaq"])].copy()
    df["ticker"] = df.ticker.str.upper()
    df = df[~df.ticker.isin(exclude) & ~df.name.fillna("").str.contains(BAD) & df.ticker.str.fullmatch(r"[A-Z]{1,5}(-[A-Z])?")]
    return df.drop_duplicates("ticker")[["ticker", "cik", "name", "exchange"]].reset_index(drop=True)


def select(close, volume, keep, last=250):
    """Top `keep` tickers by median dollar volume over the last `last` rows, with median price >= $1 and >= 120 rows of data in that window."""
    c, v = close.iloc[-last:], volume.iloc[-last:]
    dv = (c * v).median(); ok = (c.median() >= 1) & (c.count() >= 120)
    return dv[ok].sort_values(ascending=False).head(keep).index.tolist()


def stage_prices(a):
    import yfinance as yf
    sp = set(pd.read_csv(a.sp500).ticker.str.upper())
    js = sf.get("https://www.sec.gov/files/company_tickers_exchange.json")
    if not js: raise SystemExit("cannot fetch SEC ticker list")
    u = universe(js, sp); print("candidates", len(u), flush=True)
    fields = {"Open": {}, "Close": {}, "Adj Close": {}, "Volume": {}, "Stock Splits": {}}
    tk = u.ticker.tolist(); t0 = time.time()
    for i in range(0, len(tk), a.chunk):
        ch = tk[i:i + a.chunk]
        for att in range(3):
            try:
                d = yf.download(ch, start="2009-01-01", auto_adjust=False, actions=True, progress=False, threads=True, group_by="column"); break
            except Exception as e: print("  err", str(e)[:80], flush=True); time.sleep(10 * (att + 1)); d = None
        if d is None or d.empty: continue
        for k in fields:
            if k in d.columns.get_level_values(0):
                x = d[k]
                if isinstance(x, pd.Series): x = x.to_frame(ch[0])
                for c in x.columns:
                    if x[c].notna().sum() > 0: fields[k][c] = x[c].astype("float32")
        print(i, len(fields["Close"]), round(time.time() - t0), "s", flush=True)
    W = {k: pd.DataFrame(v).sort_index() for k, v in fields.items()}
    if W["Close"].empty: raise SystemExit("no prices")
    sel = select(W["Close"], W["Volume"], a.keep); print("selected", len(sel), flush=True)
    os.makedirs(a.out, exist_ok=True)
    for k, name in (("Open", "open"), ("Close", "close"), ("Adj Close", "adjclose"), ("Volume", "volume"), ("Stock Splits", "splits")):
        w = W[k].reindex(columns=sel)
        if k == "Stock Splits": w = w.where(w > 0).dropna(how="all")
        w.round(4).to_csv(f"{a.out}/{name}.csv.gz")
    u[u.ticker.isin(sel)].assign(rank_dv=lambda d: d.ticker.map({t: n + 1 for n, t in enumerate(sel)})).to_csv(f"{a.out}/universe.csv", index=False)


def stage_fund(a):
    u = pd.read_csv(f"{a.out}/universe.csv"); os.makedirs(f"{a.out}/fund", exist_ok=True); t0 = time.time(); ok = 0
    for i, r in u.iterrows():
        p = f"{a.out}/fund/{r.ticker}.csv.gz"
        if os.path.exists(p): continue
        js = sf.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{int(r.cik):010d}.json"); time.sleep(0.2)
        if not js: continue
        df = sf.parse(js)
        if len(df): df.to_csv(p, index=False); ok += 1
        if i % 50 == 0: print(i, r.ticker, len(df), round(time.time() - t0), "s", flush=True)
    u[["ticker", "cik", "name"]].to_csv(f"{a.out}/fund/cik_map.csv", index=False); print("done", ok, "files")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--stage", choices=["prices", "fund", "both"], default="both"); ap.add_argument("--out", default="stocks_small")
    ap.add_argument("--sp500", default="stocks_longhist/tickers.csv"); ap.add_argument("--keep", type=int, default=2000); ap.add_argument("--chunk", type=int, default=150); a = ap.parse_args()
    if a.stage in ("prices", "both"): stage_prices(a)
    if a.stage in ("fund", "both"): stage_fund(a)


if __name__ == "__main__": main()
