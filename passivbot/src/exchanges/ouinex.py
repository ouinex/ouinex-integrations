# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Ouinex
"""Ouinex perpetual-futures adapter for Passivbot v8.

Built on the ``ccxt-ouinex`` connector (REST only, no ``ccxt.pro`` class), so:

* order updates come from REST polling (``ws_enabled = False``);
* positions are ONE-WAY (netting per instrument and per wallet): ``hedge_mode = False``;
* leverage travels with each order (no ``set_leverage``, no position-mode call);
* the venue has no client order id on derivatives: Passivbot's ``custom_id`` is kept in a small
  persisted registry (exchange order id -> custom id, price, position side, close-only flag) so
  that its order ownership / reconciliation contracts keep working across restarts;
* ``reduceOnly`` is emulated by the connector (capped at the position, never flips it).

One wallet = one Passivbot instance (the connector's write lock is per process).
"""

from __future__ import annotations

import json
import math
import os
import tempfile
import time

from ccxt_ouinex.async_support import ouinex as _AsyncOuinexBase

from exchanges.ccxt_bot import CCXTBot
from passivbot import logging
from passivbot_exceptions import FatalBotException
from utils import make_get_filepath

REGISTRY_MAX_ENTRIES = 5000
REGISTRY_MAX_AGE_MS = 45 * 24 * 60 * 60 * 1000


class AsyncOuinex(_AsyncOuinexBase):
    """``ccxt_ouinex`` async client with candle volume filled (None -> 0.0).

    The venue publishes no candle volume (the connector returns ``None``). Passivbot's candle
    normalisation drops every row whose volume is not a finite float, so without this wrapper no
    candle would ever be stored. Volume-based features (forager volume score, volume filters,
    ``volume_normalization``) are meaningless on this venue and must be disabled in the config.
    """

    async def fetch_ohlcv(self, symbol, timeframe="1m", since=None, limit=None, params={}):
        rows = await super().fetch_ohlcv(symbol, timeframe, since, limit, params)
        return [
            [r[0], r[1], r[2], r[3], r[4], 0.0 if (len(r) < 6 or r[5] is None) else r[5]]
            for r in rows
        ]


class OuinexOrderRegistry:
    """Persisted map: Ouinex order id -> what Passivbot knew when it sent the order.

    The venue returns neither a client order id nor (after a restart) the price of a resting limit
    order. Passivbot must be able to prove ownership and read the price of its own orders after a
    restart ("trading behavior must be reproducible after restart from exchange state and
    config"), so the connector's missing fields are re-attached from this file. The file only ever
    holds Passivbot-generated data (no secret); writes are atomic.
    """

    def __init__(self, path: str | None):
        self.path = path
        self.entries: dict[str, dict] = {}
        self._dirty = False
        if path and os.path.exists(path):
            try:
                with open(path) as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict) and isinstance(loaded.get("orders"), dict):
                    self.entries = loaded["orders"]
            except Exception as exc:  # corrupt file: start empty, the orphan guard stays active
                logging.warning(
                    "[ouinex] order registry unreadable (%s); starting empty", type(exc).__name__
                )

    def get(self, order_id) -> dict | None:
        return self.entries.get(str(order_id))

    def record(self, order_id, **fields) -> None:
        if order_id in (None, ""):
            return
        entry = dict(fields)
        entry["ts"] = int(time.time() * 1000)
        self.entries[str(order_id)] = entry
        self._dirty = True
        self.save()

    def prune(self, open_ids: set[str]) -> None:
        """Bound the file: drop entries older than the age limit that no longer rest; cap size.

        Entries of closed orders are kept for a while on purpose: the fill-event fetcher reads
        them to recover ``pb_order_type`` for fills that arrive after the order left the book.
        """
        now = int(time.time() * 1000)
        for oid in [
            oid
            for oid, e in self.entries.items()
            if oid not in open_ids and now - int(e.get("ts", 0)) > REGISTRY_MAX_AGE_MS
        ]:
            del self.entries[oid]
            self._dirty = True
        if len(self.entries) > REGISTRY_MAX_ENTRIES:
            ordered = sorted(self.entries.items(), key=lambda kv: int(kv[1].get("ts", 0)))
            for oid, _ in ordered[: len(self.entries) - REGISTRY_MAX_ENTRIES]:
                if oid not in open_ids:
                    del self.entries[oid]
                    self._dirty = True
        if self._dirty:
            self.save()

    def save(self) -> None:
        if not self.path:
            self._dirty = False
            return
        directory = os.path.dirname(self.path) or "."
        os.makedirs(directory, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".ouinex_registry_", dir=directory)
        try:
            with os.fdopen(fd, "w") as f:
                json.dump({"version": 1, "orders": self.entries}, f)
            os.replace(tmp, self.path)
            self._dirty = False
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise


class OuinexBot(CCXTBot):
    """Passivbot connector for Ouinex USD perpetuals (BASE/USD:USD), one wallet per instance."""

    def __init__(self, config: dict):
        super().__init__(config)
        self.quote = "USD"
        self.hedge_mode = False  # one-way: netting per instrument and per wallet
        self.ws_enabled = False  # the Python connector has no ccxt.pro class: REST polling
        self.custom_id_max_length = 36
        self._ouinex_position_leverage = {}
        wallet = (self.user_info.get("options") or {}).get("walletId")
        if str(wallet or "").strip().lower() == "all":
            raise ValueError("ouinex: options.walletId='all' is for reads only; name one wallet")

    _ouinex_position_leverage: dict = {}

    @property
    def order_registry(self) -> OuinexOrderRegistry:
        registry = self.__dict__.get("_order_registry")
        if registry is None:
            registry = self._order_registry = OuinexOrderRegistry(self._registry_path())
        return registry

    @order_registry.setter
    def order_registry(self, value) -> None:
        self._order_registry = value

    @property
    def _ouinex_cancel_orphans(self) -> bool:
        return bool((getattr(self, "user_info", {}) or {}).get("cancel_orphan_orders", False))

    # ------------------------------------------------------------------ sessions

    def _registry_path(self) -> str | None:
        user = str(getattr(self, "user", "") or "").strip()
        if not user:
            return None
        safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in user)
        return make_get_filepath(os.path.join("caches", "ouinex", f"order_registry_{safe}.json"))

    def _build_ccxt_options(self, overrides=None) -> dict:
        options = super()._build_ccxt_options(overrides)
        # the venue is authenticated by a session token, nothing is signed with a timestamp
        options.pop("adjustForTimeDifference", None)
        options.pop("recvWindow", None)
        return options

    def create_ccxt_sessions(self):
        """REST client only. ``options.walletId`` (name or id) in api-keys.json selects the wallet."""
        from exchanges import ouinex_fill_events

        ouinex_fill_events.require_history_tiles()  # the fills are read through the connector: it must slice long histories
        # load_user_info() adds empty legacy credential fields; the connector needs only apiKey/secret
        ccxt_config = {k: v for k, v in self._build_ccxt_config().items() if v != ""}
        user_options = self.user_info.get("options", {}) or {}
        self.cca = AsyncOuinex(ccxt_config)
        self.cca.options.update(self._build_ccxt_options())
        self.cca.options.update(user_options)
        self.cca.options["defaultType"] = "swap"
        self._apply_endpoint_override(self.cca)
        self.ccp = None
        self.ws_enabled = False
        wallet = user_options.get("walletId") or "MAIN"
        logging.info(
            "ouinex: REST polling (no websocket); one-way positions; wallet=%s", wallet
        )
        if str(wallet).upper() == "MAIN":
            logging.info(
                "ouinex: this instance trades the main wallet: fine for a single strategy. Passivbot treats every position "
                "on the coins it is configured to trade as its own, so do not trade those coins by hand in this wallet. "
                "For several strategies, give each one its own sub-wallet."
            )
        if self._config_hedge_mode:
            logging.info(
                "ouinex: live.hedge_mode=true is ignored (one-way venue): effective hedge_mode=false"
            )
        if require_post_only(self.config):
            logging.warning(
                "ouinex: time_in_force=post_only is NOT enforced by the venue (the connector "
                "ignores postOnly); a limit order that crosses the book will take liquidity"
            )

    async def validate_websocket_support(self):
        logging.info("ouinex: WebSocket not available in the Python connector; using REST polling")

    def can_watch_orders(self) -> bool:
        return False

    # ------------------------------------------------------------------ exchange config

    async def update_exchange_config(self):
        """No account-level configuration: no position mode, no margin mode, no set_leverage."""
        logging.debug("[config] ouinex: one-way, cross per wallet, leverage sent with each order")

    async def update_exchange_config_by_symbols(self, symbols):
        logging.debug("[config] ouinex: leverage is sent with each order (%d symbols)", len(symbols))

    def _should_set_margin_mode(self, symbol: str) -> bool:
        return False

    # The class does not read the fee rates (the schedule is on https://ouinex.com/en/fees) and Passivbot's live order planner refuses a market without maker/taker fees (found in the
    # first live run: "missing maker_fee"). Same assumed values as the backtest example; override per user with "maker_fee" /
    # "taker_fee" in that user's api-keys.json entry (fractions, e.g. 0.0004).
    DEFAULT_MAKER_FEE = 0.0004
    DEFAULT_TAKER_FEE = 0.0006

    def set_market_specific_settings(self):
        super().set_market_specific_settings()
        maker_default = float(self.user_info.get("maker_fee", self.DEFAULT_MAKER_FEE))
        taker_default = float(self.user_info.get("taker_fee", self.DEFAULT_TAKER_FEE))
        for symbol in sorted(self.symbols_requiring_market_sizing()):
            market = self.markets_dict[symbol]
            if market.get("maker_fee") is None and market.get("maker") is None:
                market["maker"] = maker_default
            if market.get("taker_fee") is None and market.get("taker") is None:
                market["taker"] = taker_default
            self.c_mults[symbol] = 1.0
            raw = ((market.get("limits") or {}).get("leverage") or {}).get("max")
            try:
                max_lev = float(raw)
            except (TypeError, ValueError):
                max_lev = float("nan")
            if math.isfinite(max_lev) and max_lev >= 1.0:
                self.max_leverage[symbol] = int(max_lev)

    # ------------------------------------------------------------------ positions

    def _normalize_positions(self, fetched: list) -> list:
        positions = super()._normalize_positions(fetched)
        seen: dict[str, float] = {}
        for elm in fetched:
            try:
                if float(elm.get("contracts") or 0.0) == 0.0:
                    continue
                lev = elm.get("leverage")
                if lev not in (None, ""):
                    seen[elm["symbol"]] = float(lev)
            except (TypeError, ValueError):
                continue
        self._ouinex_position_leverage = seen
        return positions

    # ------------------------------------------------------------------ open orders

    async def _do_fetch_open_orders(self, symbol: str = None) -> list:
        fetched = await super()._do_fetch_open_orders(symbol=symbol)
        orphans = [
            row for row in fetched if self._row_price(row) is None and self._is_unrecoverable(row)
        ]
        if not orphans:
            return fetched
        ids = [str(row.get("id")) for row in orphans]
        if not self._ouinex_cancel_orphans:
            raise FatalBotException(
                "ouinex: %d resting limit order(s) have no price (the venue returns none after a "
                "restart) and are not in the order registry: %s. Cancel them in the Ouinex app, or "
                'set "cancel_orphan_orders": true in this user\'s api-keys.json entry.' % (
                    len(ids),
                    ", ".join(ids[:10]),
                )
            )
        for row in orphans:
            logging.warning("[ouinex] cancelling orphan resting order %s (price unknown)", row.get("id"))
            await self.cca.cancel_order(row["id"], symbol=row.get("symbol"))
        gone = {str(row.get("id")) for row in orphans}
        return [row for row in fetched if str(row.get("id")) not in gone]

    def _row_price(self, row: dict):
        price = row.get("price")
        if price in (None, ""):
            entry = self.order_registry.get(row.get("id"))
            price = entry.get("price") if entry else None
        try:
            price = float(price)
        except (TypeError, ValueError):
            return None
        return price if math.isfinite(price) and price > 0.0 else None

    def _is_unrecoverable(self, row: dict) -> bool:
        return self._row_price(row) is None

    def _position_state(self, symbol: str) -> str:
        """'long' | 'short' | 'flat' from the last positions snapshot."""
        pos = (getattr(self, "positions", {}) or {}).get(symbol, {})
        try:
            if float(pos.get("long", {}).get("size", 0.0) or 0.0) != 0.0:
                return "long"
            if float(pos.get("short", {}).get("size", 0.0) or 0.0) != 0.0:
                return "short"
        except (TypeError, ValueError):
            pass
        return "flat"

    def _derive_unregistered_semantics(self, row: dict) -> tuple[str, bool]:
        """(position_side, reduce_only) of a resting order Passivbot did not register.

        One-way: an order on the opposite side of the position reduces it; with no position, a
        buy opens a long and a sell opens a short. Such orders carry no Passivbot marker, so
        Passivbot treats them as manual (never cancels them as its own).
        """
        side = str(row.get("side") or "").lower()
        if side not in {"buy", "sell"}:
            raise ValueError("ouinex order without buy/sell side")
        state = self._position_state(row.get("symbol"))
        if state == "long":
            return ("long", side == "sell")
        if state == "short":
            return ("short", side == "buy")
        return ("long", False) if side == "buy" else ("short", False)

    def _normalize_open_orders(self, fetched: list) -> list:
        open_ids: set[str] = set()
        for row in fetched:
            oid = str(row.get("id"))
            open_ids.add(oid)
            entry = self.order_registry.get(oid)
            price = self._row_price(row)
            if price is not None:
                row["price"] = price
            if entry:
                row["position_side"] = entry["pside"]
                row["_ouinex_reduce_only"] = bool(entry["reduce_only"])
                if entry.get("custom_id"):
                    row["clientOrderId"] = entry["custom_id"]
                    row["custom_id"] = entry["custom_id"]
            else:
                pside, reduce_only = self._derive_unregistered_semantics(row)
                row["position_side"] = pside
                row["_ouinex_reduce_only"] = reduce_only
            row["qty"] = row["amount"]
        self.order_registry.prune(open_ids)
        return sorted(fetched, key=lambda x: x["timestamp"])

    def _canonical_open_order_reduce_only(self, order: dict):
        value = order.get("_ouinex_reduce_only")
        return value if isinstance(value, bool) else None

    def _get_position_side_for_order(self, order: dict) -> str:
        entry = self.order_registry.get(order.get("id"))
        if entry:
            return entry["pside"]
        return self._derive_unregistered_semantics(order)[0]

    # ------------------------------------------------------------------ order creation

    def _build_order_params(self, order: dict) -> dict:
        """Only what the venue understands: leverage (mandatory) and reduceOnly.

        ``positionSide``, ``clientOrderId`` and ``postOnly`` are ignored by the connector and are
        not sent. Leverage: ``live.leverage`` (per coin overridable), capped at the instrument's
        maximum; when a position already exists the venue rejects a different leverage, so the
        position's own leverage is reused.
        """
        symbol = order["symbol"]
        leverage = self._ouinex_position_leverage.get(symbol)
        if leverage is None:
            leverage = self._calc_leverage_for_symbol(symbol)
        params = {"leverage": leverage}
        if order.get("reduce_only"):
            params["reduceOnly"] = True
        return params

    async def execute_order(self, order: dict):
        executed = await super().execute_order(order)
        if isinstance(executed, dict) and executed.get("id") not in (None, ""):
            self.order_registry.record(
                executed["id"],
                custom_id=order.get("custom_id") or "",
                price=order.get("price"),
                pside=order.get("position_side"),
                reduce_only=bool(order.get("reduce_only")),
                symbol=order.get("symbol"),
            )
        return executed

    # ------------------------------------------------------------------ misc hooks

    def _get_position_side_from_trade(self, trade: dict) -> str:  # pragma: no cover - fetcher is used
        raise NotImplementedError("ouinex realized PnL is computed by OuinexFetcher")


def require_post_only(config: dict) -> bool:
    try:
        return str(config["live"].get("time_in_force", "")).lower() == "post_only"
    except Exception:
        return False
