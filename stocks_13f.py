"""One-off: aggregate SEC Form 13F data sets into per-quarter, per-CUSIP institutional ownership features.
Writes stocks_13f/agg_<period>.csv.gz  (cusip, issuer, shares, value_usd, n_rows, n_mgr, famous_shares, famous_n)  and stocks_13f/log.txt.
'famous' = a short list of concentrated, reputable investors matched by filing-manager name. 13F is public ~45 days after quarter end (use period + 50d as availability).
Needs a descriptive User-Agent; stays well under SEC rate limits."""
import io, os, re, sys, time, zipfile, requests, pandas as pd
UA = {"User-Agent": "Chitambala Sikazwe chitambalaemail@gmail.com", "Accept-Encoding": "gzip, deflate"}
PAGE = "https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets"
FAMOUS = ["BERKSHIRE HATHAWAY", "PERSHING SQUARE", "BAUPOST", "THIRD POINT", "APPALOOSA", "GREENLIGHT CAPITAL", "TIGER GLOBAL", "COATUE", "SOROS FUND", "DUQUESNE", "SCION ASSET", "ICAHN CARL", "LONE PINE", "VIKING GLOBAL", "FAIRHOLME", "RUANE CUNNIFF", "RENAISSANCE TECHNOLOGIES", "BRIDGEWATER", "D. E. SHAW", "D E SHAW", "TWO SIGMA INVESTMENTS", "ELLIOTT", "TREASURY WEALTH", "ABRAMS CAPITAL", "MARKEL", "WEDGEWOOD", "AKRE CAPITAL", "POLEN CAPITAL", "DODGE & COX", "HARRIS ASSOCIATES", "FUNDSMITH", "LOEWS"]
FRE = re.compile("|".join(re.escape(x) for x in FAMOUS))


def agg_zip(z, label):
    names = {n.upper().split("/")[-1]: n for n in z.namelist()}
    def rd(n, **k): return pd.read_csv(z.open(names[n]), sep="\t", dtype=str, **k)
    sub = rd("SUBMISSION.TSV", usecols=["ACCESSION_NUMBER", "SUBMISSIONTYPE", "PERIODOFREPORT"])
    cov = rd("COVERPAGE.TSV", usecols=["ACCESSION_NUMBER", "FILINGMANAGER_NAME"])
    sub = sub[sub.SUBMISSIONTYPE == "13F-HR"].merge(cov, on="ACCESSION_NUMBER")
    sub["fam"] = sub.FILINGMANAGER_NAME.fillna("").str.upper().map(lambda s: bool(FRE.search(s)))
    sub["period"] = pd.to_datetime(sub.PERIODOFREPORT, format="%d-%b-%Y", errors="coerce")
    meta = sub.set_index("ACCESSION_NUMBER")[["fam", "period"]]
    parts = {}
    for ch in pd.read_csv(z.open(names["INFOTABLE.TSV"]), sep="\t", dtype=str, chunksize=400000,
                          usecols=["ACCESSION_NUMBER", "NAMEOFISSUER", "CUSIP", "VALUE", "SSHPRNAMT", "SSHPRNAMTTYPE", "PUTCALL"]):
        ch = ch[(ch.SSHPRNAMTTYPE == "SH") & ch.PUTCALL.isna()]
        ch = ch.join(meta, on="ACCESSION_NUMBER", how="inner")
        ch["sh"] = pd.to_numeric(ch.SSHPRNAMT, errors="coerce"); ch["val"] = pd.to_numeric(ch.VALUE, errors="coerce")
        ch["fsh"] = ch.sh.where(ch.fam, 0.0)
        g = ch.groupby(["period", "CUSIP"]).agg(issuer=("NAMEOFISSUER", "first"), shares=("sh", "sum"), value_usd=("val", "sum"), n_rows=("sh", "size"),
                                                n_mgr=("ACCESSION_NUMBER", "nunique"), famous_shares=("fsh", "sum"), famous_n=("fam", "sum"))
        for k, r in g.iterrows():
            if k in parts:
                p = parts[k]; p[1] += r.shares; p[2] += r.value_usd; p[3] += r.n_rows; p[4] += r.n_mgr; p[5] += r.famous_shares; p[6] += r.famous_n
            else: parts[k] = [r.issuer, r.shares, r.value_usd, r.n_rows, r.n_mgr, r.famous_shares, r.famous_n]
    rows = [(k[0], k[1], *v) for k, v in parts.items()]
    return pd.DataFrame(rows, columns=["period", "cusip", "issuer", "shares", "value_usd", "n_rows", "n_mgr", "famous_shares", "famous_n"])


def main():
    out = "stocks_13f"; os.makedirs(out, exist_ok=True); log = open(f"{out}/log.txt", "a")
    html = requests.get(PAGE, headers=UA, timeout=60).text
    links = sorted(set(re.findall(r'href="([^"]*form13f[^"]*\.zip)"', html, flags=re.I)))
    print("zip links", len(links), flush=True); log.write(f"links {len(links)}\n")
    lim = int(sys.argv[1]) if len(sys.argv) > 1 else 999
    for u in links[-lim:]:
        url = u if u.startswith("http") else "https://www.sec.gov" + u
        tag = os.path.basename(url).replace(".zip", "")
        p = f"{out}/agg_{tag}.csv.gz"
        if os.path.exists(p): continue
        for a in range(3):
            try:
                t0 = time.time(); r = requests.get(url, headers=UA, timeout=600)
                if r.status_code != 200: print("http", r.status_code, tag, flush=True); time.sleep(5); continue
                z = zipfile.ZipFile(io.BytesIO(r.content)); df = agg_zip(z, tag); df.to_csv(p, index=False)
                print(tag, len(df), round(time.time() - t0), "s", flush=True); log.write(f"{tag} {len(df)}\n"); break
            except Exception as e: print("err", tag, str(e)[:100], flush=True); time.sleep(5)
        time.sleep(1)


if __name__ == "__main__": main()
