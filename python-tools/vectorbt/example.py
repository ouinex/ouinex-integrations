"""vectorbt on Ouinex: 90 days of 1h BTC/USD:USD through vbt.CCXTData, then a dual-moving-average backtest.
No key, public data only. Run:  python example.py [SYMBOL] [DAYS] [TIMEFRAME]"""
import sys
import warnings
import pandas as pd
import vectorbt as vbt

symbol = sys.argv[1] if len(sys.argv) > 1 else "BTC/USD:USD"
days = int(sys.argv[2]) if len(sys.argv) > 2 else 90
timeframe = sys.argv[3] if len(sys.argv) > 3 else "1h"

# 'ouinex' resolves because the connector's .pth registered ccxt.ouinex. limit=10000 = the connector's default cap per call (vbt default is 500).
data = vbt.CCXTData.download(
    symbol, exchange="ouinex", timeframe=timeframe, limit=10000,
    start=f"{days} days ago UTC", end="now UTC", show_progress=False,
)
df = data.get()
print(df.shape, df.index[0], "->", df.index[-1])
print(df.dtypes.to_dict())
print("Volume all NaN:", bool(df["Volume"].isna().all()))

close = df["Close"]
fast = vbt.MA.run(close, 10)
slow = vbt.MA.run(close, 50)
pf = vbt.Portfolio.from_signals(close, fast.ma_crossed_above(slow), fast.ma_crossed_below(slow),
                                init_cash=10_000, fees=0.0005,  # placeholder: set your account's fee rate
                                freq=timeframe)
print(pf.stats()[["Start", "End", "Total Return [%]", "Total Trades", "Max Drawdown [%]"]])
