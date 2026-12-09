# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Ouinex
"""check.py helper: runs the example strategy and returns a one-line summary."""
import backtrader as bt
from ouinex_store import make_store, history_feed, reset_singleton

class SmaCross(bt.Strategy):
    def __init__(self):
        fast, slow = bt.ind.SMA(period=10), bt.ind.SMA(period=50)
        self.cross_up, self.cross_down = bt.ind.CrossUp(fast, slow), bt.ind.CrossDown(fast, slow)
        self.trades = 0
    def next(self):
        if not self.position and self.cross_up > 0: self.buy()
        elif self.position and self.cross_down > 0: self.close()
    def notify_trade(self, trade):
        if trade.isclosed: self.trades += 1

def run():
    reset_singleton(); store = make_store(0.0)
    c = bt.Cerebro(); c.broker.setcash(10_000); c.addsizer(bt.sizers.PercentSizer, percents=95); c.broker.setcommission(commission=0.0005)  # placeholder fee rate
    c.adddata(history_feed(store)); c.addstrategy(SmaCross)
    s = c.run()[0]
    v = c.broker.getvalue()
    assert v > 0 and s.trades > 0
    return f"{s.trades} closed trades, final value {v:.2f} from 10000"
