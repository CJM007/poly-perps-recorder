"""One-off pull of company fundamentals from SEC EDGAR 'companyfacts' (XBRL) for the stock research. Writes only to stocks_fundamentals/.
  stocks_fundamentals/<TICKER>.csv.gz   columns: tag,unit,start,end,val,form,filed,fy,fp   (10-K / 10-Q facts only, ALL restatements kept, so 'filed' gives point-in-time)
  stocks_fundamentals/cik_map.csv       ticker,cik,name
Universe: tickers in stocks_longhist/tickers.csv.  Politeness: SEC fair-access limit is 10 requests/s; we stay at about 5/s with a descriptive User-Agent.
"""
import argparse, os, time, json
import pandas as pd, requests

UA = {"User-Agent": "Chitambala Sikazwe chitambalaemail@gmail.com", "Accept-Encoding": "gzip, deflate"}
TAGS = """Revenues RevenueFromContractWithCustomerExcludingAssessedTax RevenueFromContractWithCustomerIncludingAssessedTax SalesRevenueNet SalesRevenueGoodsNet
CostOfRevenue CostOfGoodsAndServicesSold GrossProfit OperatingIncomeLoss NetIncomeLoss ProfitLoss IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest
IncomeTaxExpenseBenefit InterestExpense InterestExpenseDebt ResearchAndDevelopmentExpense SellingGeneralAndAdministrativeExpense DepreciationDepletionAndAmortization DepreciationAndAmortization
EarningsPerShareBasic EarningsPerShareDiluted WeightedAverageNumberOfDilutedSharesOutstanding WeightedAverageNumberOfSharesOutstandingBasic
Assets AssetsCurrent Liabilities LiabilitiesCurrent StockholdersEquity StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest
CashAndCashEquivalentsAtCarryingValue CashCashEquivalentsAndShortTermInvestments MarketableSecuritiesCurrent ShortTermInvestments AccountsReceivableNetCurrent InventoryNet
LongTermDebt LongTermDebtNoncurrent LongTermDebtCurrent DebtCurrent ShortTermBorrowings OperatingLeaseLiability Goodwill IntangibleAssetsNetExcludingGoodwill PropertyPlantAndEquipmentNet
NetCashProvidedByUsedInOperatingActivities NetCashProvidedByUsedInInvestingActivities NetCashProvidedByUsedInFinancingActivities PaymentsToAcquirePropertyPlantAndEquipment
PaymentsOfDividends PaymentsForRepurchaseOfCommonStock StockIssuedDuringPeriodValueNewIssues ShareBasedCompensation CommonStockSharesOutstanding CommonStockSharesIssued
DeferredRevenue RetainedEarningsAccumulatedDeficit""".split()
FORMS = {"10-K", "10-Q", "10-K/A", "10-Q/A", "10-KT", "20-F", "40-F"}


def parse(js):
    rows = []
    facts = js.get("facts", {})
    for tax, want in (("us-gaap", set(TAGS)), ("dei", {"EntityCommonStockSharesOutstanding", "EntityPublicFloat"})):
        for tag, d in facts.get(tax, {}).items():
            if tag not in want: continue
            for unit, arr in d.get("units", {}).items():
                for f in arr:
                    if f.get("form") not in FORMS: continue
                    rows.append((tag, unit, f.get("start", ""), f.get("end", ""), f.get("val"), f.get("form"), f.get("filed"), f.get("fy"), f.get("fp")))
    return pd.DataFrame(rows, columns=["tag", "unit", "start", "end", "val", "form", "filed", "fy", "fp"])


def get(url, tries=4):
    for a in range(tries):
        try:
            r = requests.get(url, headers=UA, timeout=90)
            if r.status_code == 403 and a == 0: print('  403 body:', r.text[:200].replace(chr(10), ' '), flush=True)
            if r.status_code == 200: return r.json()
            print("  http", r.status_code, url[-30:], flush=True)
            if r.status_code == 404: return None
        except Exception as e: print("  err", str(e)[:80], flush=True)
        time.sleep(3 * (a + 1))
    return None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="stocks_fundamentals"); ap.add_argument("--tickers", default="stocks_longhist/tickers.csv"); a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    tk = pd.read_csv(a.tickers).ticker.tolist()
    m = get("https://www.sec.gov/files/company_tickers.json")
    if not m: raise SystemExit("cannot fetch company_tickers.json")
    cm = {v["ticker"].upper(): (int(v["cik_str"]), v["title"]) for v in m.values()}
    out = []; t0 = time.time(); ok = 0
    for i, t in enumerate(tk):
        key = t.upper().replace("-", "-")
        hit = cm.get(key) or cm.get(key.replace("-", "."))  # BRK-B vs BRK.B
        if not hit: print("no CIK", t, flush=True); continue
        cik, name = hit; out.append((t, cik, name))
        p = f"{a.out}/{t}.csv.gz"
        if os.path.exists(p): continue
        js = get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json")
        time.sleep(0.2)
        if not js: continue
        df = parse(js)
        if len(df): df.to_csv(p, index=False); ok += 1
        if i % 25 == 0: print(i, t, len(df), round(time.time() - t0), "s", flush=True)
    pd.DataFrame(out, columns=["ticker", "cik", "name"]).to_csv(f"{a.out}/cik_map.csv", index=False)
    print("done", ok, "files")


if __name__ == "__main__": main()
