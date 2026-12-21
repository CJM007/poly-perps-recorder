"""Offline test: fake downloader, no network."""
import numpy as np, pandas as pd
import stocks_longhist as L
L.SLEEP = 0

def fake(batch, start):
    idx = pd.bdate_range("2020-01-01", periods=30)
    cols = pd.MultiIndex.from_product([["Close", "Open"], batch])
    return pd.DataFrame(np.random.rand(30, 2 * len(batch)) + 1, index=idx, columns=cols)

c, o, failed = L.pull(["A", "B", "C", "D", "E"], "2020-01-01", batch=2, dl=fake)
assert c.shape == (30, 5) and o.shape == (30, 5) and not failed, (c.shape, failed)
c2, o2, f2 = L.pull(["A", "B"], "2020", batch=2, dl=lambda b, s: pd.DataFrame())
import time; assert c2.empty and f2 == ["A", "B"]
print("ok")
