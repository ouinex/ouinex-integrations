#!/usr/bin/env python3
"""Backtest proof on PUBLIC Ouinex candles (no key, no private call, no order).

Runs four scenarios through Passivbot's own backtester with ``backtest.exchanges = ["ouinex"]``
(candles are downloaded by the ccxt-ouinex connector through Passivbot's candle manager):

  long_only    one-way long instance                      (wallet A of the two-wallet pattern)
  short_only   one-way short instance                     (wallet B of the two-wallet pattern)
  both_oneway  long AND short enabled, hedge_mode=false   (one wallet; never both sides on one coin)
  both_hedge   long AND short enabled, hedge_mode=true    (what a hedge-mode venue would do; the
                                                           patched backtester REFUSES it for Ouinex)

and reports, from ``fills.csv``, whether a coin ever held a long and a short at the same time.

Usage (from a Passivbot checkout with the Ouinex files installed, venv active):

    python /path/to/scripts/run_backtests.py --workdir /tmp/pb_ouinex_bt --days 60 --coins BTC,ETH
"""

from __future__ import annotations

import argparse
import copy
import csv
import datetime as dt
import glob
import json
import os
import subprocess


def base_config(coins, start, end, balance):
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "..", "configs", "ouinex_backtest.json")) as f:
        cfg = json.load(f)
    cfg["backtest"].update(start_date=start, end_date=end, starting_balance=balance)
    cfg["live"]["approved_coins"] = {"long": coins, "short": coins}
    for side in ("long", "short"):
        cfg["bot"][side]["risk"]["n_positions"] = len(coins)
    return cfg


def scenario(cfg, name):
    c = copy.deepcopy(cfg)
    if name == "long_only":
        c["live"]["approved_coins"]["short"] = []
        c["bot"]["short"]["risk"].update(n_positions=0, total_wallet_exposure_limit=0)
        c["live"]["hedge_mode"] = False
    elif name == "short_only":
        c["live"]["approved_coins"]["long"] = []
        c["bot"]["long"]["risk"].update(n_positions=0, total_wallet_exposure_limit=0)
        c["live"]["hedge_mode"] = False
    elif name == "both_oneway":
        c["live"]["hedge_mode"] = False
    elif name == "both_hedge":
        c["live"]["hedge_mode"] = True
    else:
        raise SystemExit(name)
    return c


def overlap(fills_path):
    """Largest simultaneous (long, short) holding on one coin, rebuilt from the fills."""
    pos = {}
    worst = {}
    with open(fills_path) as f:
        for row in csv.DictReader(f):
            coin, qty, typ = row["coin"], float(row["qty"]), row["type"]
            side = "short" if typ.endswith("_short") else "long"
            p = pos.setdefault(coin, {"long": 0.0, "short": 0.0})
            p[side] += qty if side == "long" else -qty
            if abs(p["long"]) > 1e-9 and abs(p["short"]) > 1e-9:
                worst[coin] = max(worst.get(coin, 0.0), min(abs(p["long"]), abs(p["short"])))
    return worst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--days", type=int, default=60)
    ap.add_argument("--coins", default="BTC,ETH")
    ap.add_argument("--balance", type=float, default=1000.0)
    ap.add_argument("--scenarios", default="long_only,short_only,both_oneway,both_hedge")
    a = ap.parse_args()
    os.makedirs(a.workdir, exist_ok=True)
    end = dt.datetime.now(dt.timezone.utc).date()
    start = end - dt.timedelta(days=a.days)
    cfg = base_config(a.coins.split(","), start.isoformat(), end.isoformat(), a.balance)
    cfg["backtest"]["base_dir"] = os.path.join(os.path.abspath(a.workdir), "backtests")
    summary = {}
    for name in a.scenarios.split(","):
        path = os.path.join(a.workdir, f"{name}.json")
        with open(path, "w") as f:
            json.dump(scenario(cfg, name), f, indent=1)
        print(f"== {name}", flush=True)
        proc = subprocess.run(
            ["passivbot", "backtest", os.path.abspath(path), "-dp"], cwd=a.workdir,
            capture_output=True, text=True,
        )
        if proc.returncode != 0:
            # both_hedge is EXPECTED to be refused on Ouinex (one-way venue)
            last = [line for line in proc.stderr.splitlines() if line.strip()][-1:]
            summary[name] = {"refused": True, "reason": last[0] if last else ""}
            print(json.dumps(summary[name]), flush=True)
            if name != "both_hedge":
                raise SystemExit(proc.stderr[-2000:])
            continue
        newest = max(glob.glob(os.path.join(a.workdir, "backtests", "ouinex", "*", "analysis.json")), key=os.path.getmtime)
        an = json.load(open(newest))
        fills = os.path.join(os.path.dirname(newest), "fills.csv")
        summary[name] = {
            "gain_usd": an.get("gain_usd"),
            "drawdown_worst_usd": an.get("drawdown_worst_usd"),
            "fills": an.get("fills_count"),
            "fills_long": an.get("fills_count_long"),
            "fills_short": an.get("fills_count_short"),
            "simultaneous_long_and_short_on_one_coin": overlap(fills) if os.path.exists(fills) else None,
            "run": os.path.basename(os.path.dirname(newest)),
        }
    print(json.dumps(summary, indent=1))
    with open(os.path.join(a.workdir, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1)


if __name__ == "__main__":
    main()
