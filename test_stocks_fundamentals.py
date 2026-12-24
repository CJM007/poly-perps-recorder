import stocks_fundamentals as s
def test_parse():
    js={"facts":{"us-gaap":{"NetIncomeLoss":{"units":{"USD":[{"start":"2020-01-01","end":"2020-03-31","val":5,"form":"10-Q","filed":"2020-05-01","fy":2020,"fp":"Q1"},{"end":"x","val":1,"form":"8-K","filed":"y"}]}},"Foo":{"units":{"USD":[{"val":1,"form":"10-K"}]}}},"dei":{"EntityCommonStockSharesOutstanding":{"units":{"shares":[{"end":"2020-04-20","val":100,"form":"10-Q","filed":"2020-05-01","fy":2020,"fp":"Q1"}]}}}}}
    d=s.parse(js); assert len(d)==2 and set(d.tag)=={"NetIncomeLoss","EntityCommonStockSharesOutstanding"}
if __name__=="__main__": test_parse(); print("ok")
