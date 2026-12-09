# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2026 Ouinex
"""Public-data check, run INSIDE an OctoBot environment (PYTHONPATH or venv) where ccxt-ouinex is installed.
No key, no private call, no order. Exit code 0 = every line OK.

    python scripts/check_octobot_sees_ouinex.py
"""
import asyncio
import importlib.util
import pathlib
import sys

import ccxt  # BEFORE ccxt_ouinex is imported anywhere: the .pth hook registers ccxt.ouinex when ccxt finishes importing
import octobot_trading.enums as trading_enums
import octobot_trading.exchanges.connectors.ccxt.ccxt_client_util as ccxt_client_util

SRC = pathlib.Path(__file__).resolve().parents[1] / "tentacles/Trading/Exchange/ouinex/ouinex_exchange.py"
SYMBOL = "BTC/USD:USD"
failures = []


def check(label, ok, detail=""):
    print("%-4s %s %s" % ("OK" if ok else "FAIL", label, detail))
    if not ok:
        failures.append(label)


async def main():
    spec = importlib.util.spec_from_file_location("ouinex_exchange", SRC)
    tentacle = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tentacle)

    check("ccxt version", True, ccxt.__version__)
    check("ccxt.async_support.ouinex registered (no OctoBot patch)", hasattr(ccxt.async_support, "ouinex"))
    cls = ccxt_client_util.ccxt_exchange_class_factory("ouinex")
    check("OctoBot's class factory resolves ouinex", cls.__module__.startswith("ccxt_ouinex"), cls.__module__)
    check("tentacle declares FUTURE only",
          tentacle.Ouinex.get_supported_exchange_types() == [trading_enums.ExchangeTypes.FUTURE])

    client = cls()
    try:
        await client.load_markets()
        swaps = [m for m in client.markets.values() if m.get("swap")]
        check("load_markets", SYMBOL in client.markets, "%d markets, %d swaps" % (len(client.markets), len(swaps)))
        raw = await client.fetch_ohlcv(SYMBOL, "1h", limit=5)
        check("fetch_ohlcv raw", len(raw) > 0 and raw[0][5] is None, "volume is %r" % (raw[0][5],))
        adapter = tentacle.OuinexCCXTAdapter(None)
        parsed = adapter.adapt_ohlcv([list(bar) for bar in raw], time_frame="1h")
        check("OctoBot adapter accepts the candles", len(parsed) == len(raw) and parsed[0][5] == 0.0,
              "last candle %r" % (parsed[-1],))
        book = await client.fetch_order_book(SYMBOL, limit=5)
        check("fetch_order_book", bool(book["bids"]) and bool(book["asks"]),
              "bid %s ask %s" % (book["bids"][0][0], book["asks"][0][0]))
    finally:
        await client.close()


asyncio.run(main())
sys.exit(1 if failures else 0)
