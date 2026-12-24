import numpy as np, pandas as pd, stocks_small as s
def test_universe_and_select():
    js={"fields":["cik","name","ticker","exchange"],"data":[[1,"Acme Corp","ACME","Nasdaq"],[2,"Big Co","BIG","NYSE"],[3,"Some ETF Trust","ETFX","NYSE"],[4,"Pink Co","PNK","OTC"],[5,"Warrant Holdings Warrants","WWW","Nasdaq"],[6,"Foo Inc","FOO","NYSE"]]}
    u=s.universe(js,{"BIG"}); assert set(u.ticker)=={"ACME","FOO"}
    idx=pd.RangeIndex(300); c=pd.DataFrame({"A":10.0,"B":0.5,"C":20.0,"D":5.0},index=idx); v=pd.DataFrame({"A":1000.0,"B":1e9,"C":10.0,"D":500.0},index=idx); c.loc[:200,"D"]=np.nan
    assert s.select(c,v,2)==["A","C"]
if __name__=="__main__": test_universe_and_select(); print("ok")
