"""Offline test of helpers only (no network)."""
import stocks_longhist2 as L
L.SLEEP = 0
calls = []
def flaky():
    calls.append(1); return None if len(calls) < 3 else [1]
assert L.retry(flaky) == [1] and len(calls) == 3
assert L.retry(lambda: None) is None
print("ok")
