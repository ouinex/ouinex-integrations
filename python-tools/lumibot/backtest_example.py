# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Ouinex
"""Lumibot backtest on Ouinex candles (public data, no key). Run:  python backtest_example.py

Lumibot's CcxtBacktesting builds the symbol as BASE/QUOTE from the two assets of the tuple, so the candles are the Ouinex
SPOT BTC/USD series (spot candles are public). Perpetual candles are the same price within the basis; see GUIDE.md.
Set LUMIBOT_CACHE_FOLDER before the import if you want the DuckDB cache somewhere specific."""
import os
import sys
import warnings
from datetime import datetime

warnings.filterwarnings("ignore")
os.environ.setdefault("LUMIBOT_CACHE_FOLDER", os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache"))

from lumibot.backtesting import CcxtBacktesting
from lumibot.entities import Asset, Order
from lumibot.strategies.strategy import Strategy


class SmaCross(Strategy):
    def initialize(self, asset=None, fast=10, slow=30):
        self.set_market("24/7")
        self.sleeptime = "1D"
        self.base, self.quote = asset
        self.asset = asset
        self.fast, self.slow = fast, slow
        self.orders_sent = 0

    def on_trading_iteration(self):
        bars = self.get_historical_prices(self.asset, self.slow + 1, timestep="day", quote=self.quote)
        if bars is None or len(bars.df) < self.slow:
            return
        close = bars.df["close"]
        f, s = close.tail(self.fast).mean(), close.tail(self.slow).mean()
        pos = self.get_position(self.base)
        cash = self.get_cash()
        last = close.iloc[-1]
        if f > s and pos is None and cash > 0:
            qty = round(cash * 0.95 / last, 4)
            if qty > 0:
                self.submit_order(self.create_order(self.base, qty, Order.OrderSide.BUY, quote=self.quote))
                self.orders_sent += 1
        elif f < s and pos is not None and pos.quantity > 0:
            self.submit_order(self.create_order(self.base, pos.quantity, Order.OrderSide.SELL, quote=self.quote))
            self.orders_sent += 1


if __name__ == "__main__":
    start, end = datetime(2026, 1, 15), datetime(2026, 10, 20)
    pair = (Asset("BTC", asset_type="crypto"), Asset("USD", asset_type="crypto"))
    CcxtBacktesting.MIN_TIMESTEP = "day"   # execution bars; with "hour"/"minute" Lumibot downloads far more data and fills on minute bars
    results, strat = SmaCross.run_backtest(
        CcxtBacktesting, start, end,
        exchange_id="ouinex",
        quote_asset=Asset("USD", asset_type="crypto"),
        budget=10_000, benchmark_asset=None,
        parameters={"asset": pair},
        show_plot=False, show_tearsheet=False, save_tearsheet=False, show_indicators=False, show_progress_bar=False,
    )
    print("orders sent:", strat.orders_sent)
    print({k: results[k] for k in list(results)[:6]} if isinstance(results, dict) else results)
