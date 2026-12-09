#!/usr/bin/env python3
"""Exercise OuinexBot against the LIVE PUBLIC Ouinex API: no key used, no private call, no order.

A dummy api-keys.json entry is created in a temp dir (the credentials are never sent: only public
queries are made). Checks: market loading + Passivbot's market filter, market-specific settings,
tickers, 1m candles through the bot, order-parameter construction.

    python public_smoke.py            # from a Passivbot checkout with the Ouinex files installed
"""

import asyncio
import json
import os
import sys
import tempfile

SRC = os.environ.get("PASSIVBOT_SRC") or os.path.join(os.getcwd(), "src")
sys.path.insert(0, SRC)


async def main():
    from config import load_input_config, prepare_config
    import passivbot
    from passivbot import Passivbot
    from unittest.mock import patch
    from utils import filter_markets

    tmp = tempfile.mkdtemp(prefix="pb_ouinex_smoke_")
    os.chdir(tmp)
    json.dump(
        {"smoke": {"exchange": "ouinex", "apiKey": "unused", "secret": "unused", "quote": "USD",
                   "options": {"walletId": "MAIN"}}},
        open("api-keys.json", "w"),
    )
    cfg, base, raw = load_input_config(None)
    cfg = prepare_config(cfg, base_config_path=base, verbose=False, target="live", runtime="live", raw_snapshot=raw)
    cfg["live"]["user"] = "smoke"
    bot = passivbot.setup_bot(cfg)
    bot.create_ccxt_sessions()
    try:
        markets = await bot.cca.load_markets()
        eligible, ineligible, reasons = filter_markets(markets, "ouinex", quote="USD")
        print("markets:", len(markets), "eligible BASE/USD:USD swaps:", len(eligible))
        bot.markets_dict = eligible
        bot.coin_overrides = {}  # normally filled by the bot startup
        bot.eligible_symbols = set(eligible)
        with patch.object(Passivbot, "set_market_specific_settings", lambda self: None):
            bot.set_market_specific_settings()
        for sym in ("BTC/USD:USD", "ETH/USD:USD", "SOL/USD:USD"):
            print(sym, "step", bot.qty_steps[sym], "tick", bot.price_steps[sym], "min_qty", bot.min_qtys[sym],
                  "max_lev", bot.max_leverage[sym], "c_mult", bot.c_mults[sym])
        tickers = await bot.fetch_tickers()
        print("tickers:", len(tickers), "BTC", tickers["BTC/USD:USD"])
        assert tickers["BTC/USD:USD"]["bid"] > 0 and tickers["BTC/USD:USD"]["last"] > 0
        candles = await bot.fetch_ohlcvs_1m("BTC/USD:USD", limit=5)
        print("candles:", len(candles), candles[-1])
        assert all(c[5] == 0.0 for c in candles)  # volume None -> 0.0
        print("order params (entry):", bot._build_order_params(
            {"symbol": "BTC/USD:USD", "reduce_only": False, "position_side": "long", "custom_id": "0x0000x"}))
        print("OK")
    finally:
        await bot.cca.close()


asyncio.run(main())
