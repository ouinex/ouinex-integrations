# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Ouinex
# This adapter subclasses classes that run on backtrader (GPL-3.0); see COPYING in this folder.
"""bt-ccxt-store adapter for Ouinex.

Why it exists: ccxtbt.CCXTFeed._fetch_ohlcv() does `if None in ohlcv: continue`, and the connector returns volume=None
(volume is not provided by default). Stock CCXTFeed therefore DROPS EVERY BAR: 0 bars, no error.
This subclass fills the volume column on the way in. `volume_fill` = 0.0 (default) or float('nan').
"""
import backtrader as bt
from ccxtbt import CCXTStore, CCXTFeed


class OuinexCCXTStore(CCXTStore):
    volume_fill = 0.0

    PAGE = 1000  # the connector caps a window at 1000 bars

    def fetch_ohlcv(self, symbol, timeframe, since, limit, params={}):
        """Paginates. Stock CCXTFeed._fetch_ohlcv() asks ONCE (it never moves `since` inside its loop), so a history is
        capped at `ohlcv_limit` bars: with limit<=1000 that is 1000 bars (~41 days of 1h). With since + a large limit we
        page here, 1000 bars at a time, until `limit` bars or the present."""
        if since is None or limit is None or limit <= self.PAGE:
            rows = super().fetch_ohlcv(symbol, timeframe, since, limit, params)
        else:
            rows, step, now = [], self.exchange.parse_timeframe(timeframe) * 1000, self.exchange.milliseconds()
            while len(rows) < limit and since < now:
                page = super().fetch_ohlcv(symbol, timeframe, since, self.PAGE, params)
                page = [r for r in page if not rows or r[0] > rows[-1][0]]
                if page:
                    rows += page
                    since = page[-1][0] + step
                else:                               # a hole as long as the whole window: jump over it
                    since += self.PAGE * step
        fill = type(self).volume_fill
        return [[r[0], r[1], r[2], r[3], r[4], fill if r[5] is None else r[5]] for r in rows]


def make_store(volume_fill=0.0, config=None, currency="USD", retries=3):
    """Create the (singleton) store and point CCXTFeed at it. Call once per process."""
    OuinexCCXTStore.volume_fill = volume_fill
    store = OuinexCCXTStore(exchange="ouinex", currency=currency, config=config or {"enableRateLimit": True}, retries=retries)
    # CCXTFeed and CCXTBroker both do `CCXTStore(**kwargs)` on the BASE class, which is a singleton: make the base class
    # hand back OUR instance, otherwise the broker builds a second, stock store (second exchange object, no volume fill).
    CCXTStore._singleton = store
    CCXTFeed._store = CCXTStore
    return store


def reset_singleton():
    OuinexCCXTStore._singleton = None
    CCXTStore._singleton = None


def history_feed(store, symbol="BTC/USD:USD", days=90, minutes=60, **kw):
    """Historical (non-live) data feed of `days` days. ohlcv_limit is large on purpose: OuinexCCXTStore.fetch_ohlcv pages
    through it (stock CCXTFeed asks once; with the default 20 it would load 20 bars)."""
    from datetime import datetime, timedelta
    return store.getdata(dataname=symbol, name=symbol.split("/")[0], timeframe=bt.TimeFrame.Minutes, compression=minutes,
                         fromdate=datetime.utcnow() - timedelta(days=days), ohlcv_limit=1_000_000, historical=True, **kw)
