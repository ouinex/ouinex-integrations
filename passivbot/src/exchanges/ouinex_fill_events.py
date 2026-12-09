# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Ouinex
"""Canonical fill events for Ouinex (used by Passivbot's FillEventsManager).

The venue has no trades endpoint and no realized PnL per order. ``ccxt-ouinex`` emulates one trade
per executed order (``info.emulated = true``: cumulative executed quantity, executed price). This
fetcher turns those into Passivbot fill events and COMPUTES the realized PnL itself by replaying
the orders of the wallet through an average-cost inventory (one-way netting, per instrument):

* the replay is persisted (``caches/ouinex/pnl_ledger_<user>.json``) so an incremental refresh
  does not lose the entry price of a position opened before ``since``;
* a partially filled order that fills more later is applied as a DELTA (executed quantity minus
  what was already applied);
* the first run (no ledger) replays from the platform go-live (2025-12-01), so the entry price of
  any position of the wallet is known. A wallet that traded outside Passivbot is replayed too;
* the platform returns a long history list INCOMPLETE, with no error: the connector (``ccxt-ouinex`` 0.9.1) reads it in 3-day slices and
  this module refuses to run without it. A ledger stored by an earlier version may have been built from truncated reads (its gaps would
  stay forever, the watermark moves on): it carries no ``history_reader`` marker, so it is kept under a timestamped name and rebuilt once
  from the whole history;
* realized PnL excludes fees and funding (funding is accumulated on the position by the venue and
  settled at close; it is not visible per fill). Fees are reported in ``fees``.
"""

from __future__ import annotations

import json
import logging
import math
import os
import shutil
import tempfile
import time
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional, Tuple

from fill_events_manager import (
    BaseFetcher,
    FillEventDataError,
    _fill_datetime,
    _fill_float,
    _fill_int,
    custom_id_to_snake,
)
from passivbot_exceptions import FatalBotException
from utils import make_get_filepath

EXCHANGE_GO_LIVE_MS = int(datetime(2025, 12, 1, tzinfo=timezone.utc).timestamp() * 1000)
OVERLAP_MS = 6 * 60 * 60 * 1000
MAX_PROCESSED_IDS = 2000
HISTORY_READER = "tiles-3d"  # marker of a ledger built from complete (3-day sliced) history reads
CONNECTOR_REQUIRED = "0.9.1"
logger = logging.getLogger(__name__)


def connector_has_history_tiles() -> bool:
    try:
        import ccxt_ouinex
    except ImportError:
        return False
    return "history_tiles" in (getattr(ccxt_ouinex, "FEATURES", None) or ())


def require_history_tiles() -> None:
    """refuse to run on a connector that reads long histories in one piece (the platform then loses rows without an error)"""
    if not connector_has_history_tiles():
        raise FatalBotException(
            f"ouinex: ccxt-ouinex {CONNECTOR_REQUIRED} or later is required (history read in 3-day slices): the installed connector "
            "can return an incomplete fill history. Upgrade the connector, then restart."
        )


class PnlLedger:
    """Average-cost inventory per symbol; pure arithmetic, no I/O except load/save."""

    def __init__(self, path: Optional[str] = None):
        self.path = path
        self.inventory: Dict[str, Dict[str, float]] = {}  # symbol -> {"qty": signed, "avg": price}
        self.applied: Dict[str, float] = {}  # order id -> executed qty already applied
        self.watermark_ms: int = 0  # newest trade timestamp applied
        self.history_reader: Optional[str] = None  # HISTORY_READER once built from complete history reads
        self.loaded = False
        if path and os.path.exists(path):
            try:
                with open(path) as f:
                    data = json.load(f)
                self.inventory = {k: dict(v) for k, v in data["inventory"].items()}
                self.applied = {k: float(v) for k, v in data["applied"].items()}
                self.watermark_ms = int(data["watermark_ms"])
                self.history_reader = data.get("history_reader")
                self.loaded = True
            except Exception:
                self.inventory, self.applied, self.watermark_ms, self.loaded = {}, {}, 0, False
                self.history_reader = None

    def is_stale(self) -> bool:
        """a file is stored but was not built from complete history reads (no marker), or cannot be read at all"""
        return bool(self.path and os.path.exists(self.path) and (not self.loaded or self.history_reader != HISTORY_READER))

    def apply(self, symbol: str, side: str, qty: float, price: float) -> Tuple[float, str]:
        """Apply one fill; return (realized_pnl, position_side of the fill).

        Closing part -> pside of the position being reduced. Opening part only -> pside opened.
        A flip is booked as one event on the side that was closed (PnL realized on that part).
        """
        inv = self.inventory.setdefault(symbol, {"qty": 0.0, "avg": 0.0})
        q, avg = inv["qty"], inv["avg"]
        signed = qty if side == "buy" else -qty
        pnl = 0.0
        if q == 0.0 or (q > 0) == (signed > 0):
            new_q = q + signed
            inv["avg"] = (abs(q) * avg + qty * price) / abs(new_q) if new_q != 0.0 else 0.0
            inv["qty"] = new_q
            return 0.0, ("long" if signed > 0 else "short")
        closing = min(abs(signed), abs(q))
        pnl = (price - avg) * closing if q > 0 else (avg - price) * closing
        pside = "long" if q > 0 else "short"
        remainder = abs(signed) - closing
        if remainder > 1e-12:  # flipped: the remainder opens the opposite side at this price
            inv["qty"] = remainder if signed > 0 else -remainder
            inv["avg"] = price
        else:
            inv["qty"] = q + signed
            if abs(inv["qty"]) < 1e-12:
                inv["qty"], inv["avg"] = 0.0, 0.0
        return pnl, pside

    def save(self) -> None:
        if not self.path:
            return
        applied = self.applied
        if len(applied) > MAX_PROCESSED_IDS:
            applied = dict(list(applied.items())[-MAX_PROCESSED_IDS:])
            self.applied = applied
        directory = os.path.dirname(self.path) or "."
        os.makedirs(directory, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".ouinex_ledger_", dir=directory)
        with os.fdopen(fd, "w") as f:
            json.dump(
                {
                    "version": 1,
                    "inventory": self.inventory,
                    "applied": applied,
                    "watermark_ms": self.watermark_ms,
                    "history_reader": HISTORY_READER,
                },
                f,
            )
        os.replace(tmp, self.path)
        self.history_reader = HISTORY_READER


class OuinexFetcher(BaseFetcher):
    def __init__(
        self,
        api,
        *,
        registry=None,
        ledger_path: Optional[str] = None,
        now_func: Optional[Callable[[], int]] = None,
    ) -> None:
        self.api = api
        self.registry = registry
        self._now_func = now_func or (lambda: int(time.time() * 1000))
        self.ledger = PnlLedger(ledger_path)

    @staticmethod
    def default_ledger_path(user: str) -> str:
        safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in str(user))
        return make_get_filepath(os.path.join("caches", "ouinex", f"pnl_ledger_{safe}.json"))

    async def fetch(
        self,
        since_ms: Optional[int],
        until_ms: Optional[int],
        detail_cache: Dict[str, Tuple[str, str]],
        on_batch: Optional[Callable[[List[Dict[str, object]]], None]] = None,
    ) -> List[Dict[str, object]]:
        require_history_tiles()
        if not self.ledger.is_stale():
            return await self._fetch(since_ms, until_ms, detail_cache, on_batch)
        # a stored ledger without the marker may hold gaps from truncated reads: replay the whole history once into a fresh ledger;
        # the old file is copied aside (never deleted) just before the new one replaces it, and a failed read leaves everything as it was
        old = self.ledger
        self.ledger = PnlLedger(None)
        self.ledger.path = old.path
        try:
            return await self._fetch(since_ms, until_ms, detail_cache, on_batch, replaced=old)
        except BaseException:
            self.ledger = old
            raise

    @staticmethod
    def _keep_old_ledger(path: str, now_ms: int) -> str:
        stamp = datetime.fromtimestamp(now_ms / 1000, tz=timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        target = f"{path}.bak-{stamp}"
        n = 1
        while os.path.exists(target):
            n += 1
            target = f"{path}.bak-{stamp}-{n}"
        shutil.copy2(path, target)
        return target

    async def _fetch(
        self,
        since_ms: Optional[int],
        until_ms: Optional[int],
        detail_cache: Dict[str, Tuple[str, str]],
        on_batch: Optional[Callable[[List[Dict[str, object]]], None]] = None,
        replaced: Optional[PnlLedger] = None,
    ) -> List[Dict[str, object]]:
        end_ms = int(until_ms) if until_ms is not None else self._now_func()
        out_start = int(since_ms) if since_ms is not None else 0
        if self.ledger.loaded:
            fetch_start = max(EXCHANGE_GO_LIVE_MS, min(out_start, self.ledger.watermark_ms - OVERLAP_MS))
        else:
            fetch_start = EXCHANGE_GO_LIVE_MS  # no inventory yet: replay the whole wallet history
        trades = await self.api.fetch_my_trades(symbol=None, since=fetch_start)
        trades = sorted(trades, key=lambda t: (int(t.get("timestamp") or 0), str(t.get("id"))))
        events: List[Dict[str, object]] = []
        for trade in trades:
            ts = _fill_int(trade.get("timestamp") or 0)
            if ts <= 0 or ts > end_ms:
                continue
            oid = str(trade.get("order") or trade.get("id") or "")
            symbol = str(trade.get("symbol") or "")
            side = str(trade.get("side") or "").lower()
            if not oid or not symbol or side not in {"buy", "sell"}:
                raise FillEventDataError("ouinex trade lacks order id, symbol or side")
            cumulative = _fill_float(trade.get("amount") or 0.0)
            price = _fill_float(trade.get("price") or 0.0)
            if not (math.isfinite(cumulative) and math.isfinite(price)) or cumulative <= 0 or price <= 0:
                raise FillEventDataError("ouinex trade has non-positive or non-finite qty/price")
            already = self.ledger.applied.get(oid, 0.0)
            delta = cumulative - already
            if delta <= 1e-12:
                continue  # already applied (overlap window)
            pnl, pside = self.ledger.apply(symbol, side, delta, price)
            self.ledger.applied[oid] = cumulative
            self.ledger.watermark_ms = max(self.ledger.watermark_ms, ts)
            if ts < out_start:
                continue
            fee = trade.get("fee") or {}
            fee_cost = fee.get("cost") if isinstance(fee, dict) else None
            if fee_cost is not None and already > 0.0 and cumulative > 0.0:
                fee_cost = float(fee_cost) * (delta / cumulative)  # fee is cumulative per order
            custom_id, pb_type = self._identity(oid, detail_cache)
            event_id = oid if already == 0.0 else f"{oid}+{cumulative:g}"
            events.append(
                {
                    "id": event_id,
                    "order_id": oid,
                    "timestamp": ts,
                    "datetime": _fill_datetime(ts),
                    "symbol": symbol,
                    "side": side,
                    "qty": delta,
                    "price": price,
                    "pnl": pnl,
                    "fees": ({"currency": "USD", "cost": fee_cost} if fee_cost is not None else None),
                    "pb_order_type": pb_type,
                    "position_side": pside,
                    "client_order_id": custom_id,
                    "raw": [{"source": "fetch_my_trades", "data": dict(trade)}],
                    "c_mult": 1.0,
                }
            )
            detail_cache[event_id] = (custom_id, pb_type)
        self.ledger.loaded = True
        if replaced is not None:
            kept = self._keep_old_ledger(replaced.path, self._now_func())
            logger.info(
                "ouinex: pnl ledger rebuilt once from the complete history (3-day slices): orders before=%d after=%d; previous file kept as %s",
                len(replaced.applied), len(self.ledger.applied), os.path.basename(kept),
            )
        self.ledger.save()
        if on_batch and events:
            on_batch(events)
        return events

    def _identity(self, order_id: str, detail_cache) -> Tuple[str, str]:
        entry = self.registry.get(order_id) if self.registry is not None else None
        custom_id = (entry or {}).get("custom_id") or ""
        return custom_id, (custom_id_to_snake(custom_id) if custom_id else "unknown")
