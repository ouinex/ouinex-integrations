#  SPDX-License-Identifier: LGPL-3.0-or-later
#  Copyright (c) 2026 Ouinex
#
#  Ouinex tentacle for OctoBot (not part of OctoBot-Tentacles).
#
#  This library is free software; you can redistribute it and/or
#  modify it under the terms of the GNU Lesser General Public
#  License as published by the Free Software Foundation; either
#  version 3.0 of the License, or (at your option) any later version.
#
#  This library is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
#  Lesser General Public License for more details.
#
#  You should have received a copy of the GNU Lesser General Public
#  License along with this library.
import decimal
import os

import octobot_trading.enums as trading_enums
import octobot_trading.constants as trading_constants
import octobot_trading.exchanges as exchanges


class Ouinex(exchanges.RestExchange):
    """
    Ouinex perpetuals (BASE/USD:USD) through the ccxt-ouinex connector (auto-registered as ccxt.async_support.ouinex).

    Venue quirks handled here:
    - without this class OctoBot only allows SPOT for an exchange it has no tentacle for, and the connector
      has no spot orders: the futures type has to be declared;
    - OHLCV volume is None (the venue publishes none): OctoBot casts every candle value with float(), which
      raises on None and drops the whole candle list. The volume is set to 0.0;
    - no public trade tape (fetch_trades is not supported): OctoBot's recent-trades poller would log an ERROR with a
      stack trace every start, so get_recent_trades answers an empty list without sending a request.
    - ccxt options of the connector (`walletId` = sub-wallet NAME or id, `defaultLeverage`, ...) come from the
      `options` dict of the exchange entry in OctoBot's config.json (`exchanges.ouinex.options`, no secret in it);
      the environment variable OUINEX_WALLET_ID overrides `walletId`. Without either, the key's MAIN wallet is traded.
    - futures contract settings: the stock RestExchange has no way to read them (NotImplementedError) and falls back on the open
      positions, so with no position the contract of the pair is never created and every order is refused ("future contract
      doesn't exist", reproduced on a live run). The venue margin is cross per wallet, one-way, linear perpetuals; the leverage
      is the connector's emulated one (set by OctoBot, else options.defaultLeverage, else 1).
    Handled by the connector itself (nothing to do here): leverage sent with each order, reduce-only emulated,
    no position mode to change, sub-wallet through the `walletId` ccxt option, request pace (4 a second by default).
    """

    @classmethod
    def get_name(cls) -> str:
        return "ouinex"

    @classmethod
    def get_supported_exchange_types(cls) -> list:
        # the connector trades perpetuals only; spot is readable but has no orders
        return [trading_enums.ExchangeTypes.FUTURE]

    def get_additional_connector_config(self):
        options = dict(((self.config or {}).get("exchanges", {}).get(self.get_name(), {}) or {}).get("options") or {})
        wallet = os.environ.get("OUINEX_WALLET_ID")
        if wallet:
            options["walletId"] = wallet
        return {"options": options} if options else {}

    async def get_symbol_leverage(self, symbol: str, **kwargs: dict):
        row = await self.connector.client.fetch_leverage(symbol)
        value = (row or {}).get("longLeverage")
        return decimal.Decimal(str(value if value else 1))

    async def get_margin_type(self, symbol: str):
        return trading_enums.MarginType.CROSS

    async def get_position_mode(self, symbol: str):
        return trading_enums.PositionMode.ONE_WAY

    async def get_maintenance_margin_rate(self, symbol: str):
        return trading_constants.DEFAULT_SYMBOL_MAINTENANCE_MARGIN_RATE

    def get_contract_type(self, symbol: str):
        return trading_enums.FutureContractType.LINEAR_PERPETUAL

    async def set_symbol_position_mode(self, symbol: str, one_way: bool):
        return None  # one-way only, nothing to change on the venue

    async def get_position(self, symbol: str, **kwargs: dict):
        # the connector has no fetch_position (NotSupported): OctoBot's periodic position refresh failed on it after every fill
        positions = await self.get_positions(symbols=[symbol], **kwargs)
        return positions[0] if positions else None

    def get_adapter_class(self):
        return OuinexCCXTAdapter

    async def get_recent_trades(self, symbol: str, limit: int = 50, **kwargs: dict) -> list:
        return []


class OuinexCCXTAdapter(exchanges.CCXTAdapter):
    VOLUME_INDEX = 5  # [time, open, high, low, close, volume]

    @classmethod
    def _zero_missing_volume(cls, candle: list) -> None:
        if len(candle) > cls.VOLUME_INDEX and candle[cls.VOLUME_INDEX] is None:
            candle[cls.VOLUME_INDEX] = 0.0

    def fix_ohlcv(self, raw, **kwargs):
        for candle in raw:
            self._zero_missing_volume(candle)
        return super().fix_ohlcv(raw, **kwargs)

    def fix_kline(self, raw, **kwargs):
        for candle in raw:
            self._zero_missing_volume(candle)
        return super().fix_kline(raw, **kwargs)
