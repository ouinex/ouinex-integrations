# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Ouinex
"""Backtrader + bt-ccxt-store on Ouinex: 90 days of 1h BTC/USD:USD, SMA(10/50) cross. Public data only, no key.
Run:  python example.py"""
import warnings
warnings.filterwarnings("ignore")
import backtrader as bt
from ouinex_store import make_store, history_feed


class SmaCross(bt.Strategy):
    def __init__(self):
        fast, slow = bt.ind.SMA(period=10), bt.ind.SMA(period=50)
        self.cross_up = bt.ind.CrossUp(fast, slow)       # 1 on the bar where fast crosses above slow
        self.cross_down = bt.ind.CrossDown(fast, slow)   # 1 on the bar where fast crosses below slow
        self.bars = 0

    def next(self):
        self.bars += 1
        if not self.position and self.cross_up > 0:
            self.buy()
        elif self.position and self.cross_down > 0:
            self.close()

    def stop(self):
        print(f"bars={self.bars} final value={self.broker.getvalue():.2f}")


store = make_store(volume_fill=0.0)          # public data: no apiKey/secret in the config
cerebro = bt.Cerebro()                        # the BACKTEST broker (not CCXTBroker): paper money
cerebro.broker.setcash(10_000)
cerebro.addsizer(bt.sizers.PercentSizer, percents=95)   # bt's default size is 1 unit = 1 BTC
cerebro.broker.setcommission(commission=0.0005)   # placeholder: set your account's fee rate
cerebro.adddata(history_feed(store, "BTC/USD:USD", days=90, minutes=60))
cerebro.addstrategy(SmaCross)
cerebro.run()
