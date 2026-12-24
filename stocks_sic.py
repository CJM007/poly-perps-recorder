"""One-off: SIC industry code and basic profile per ticker from SEC EDGAR submissions. Writes stocks_fundamentals/sic.csv (additive)."""
import time, requests, pandas as pd
UA = {"User-Agent": "Chitambala Sikazwe chitambalaemail@gmail.com", "Accept-Encoding": "gzip, deflate"}
cm = pd.read_csv("stocks_fundamentals/cik_map.csv"); rows = []
for t, cik, name in cm.itertuples(index=False):
    for a in range(3):
        try:
            r = requests.get(f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json", headers=UA, timeout=60)
            if r.status_code == 200:
                j = r.json(); rows.append((t, cik, j.get("sic"), j.get("sicDescription"), j.get("category"), j.get("fiscalYearEnd"), ",".join(j.get("exchanges") or []))); break
        except Exception as e: print("err", str(e)[:60])
        time.sleep(2 * (a + 1))
    time.sleep(0.2)
pd.DataFrame(rows, columns=["ticker", "cik", "sic", "sic_desc", "filer_category", "fye", "exchanges"]).to_csv("stocks_fundamentals/sic.csv", index=False); print("rows", len(rows))
