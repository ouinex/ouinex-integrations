#!/usr/bin/env python3
"""Install the Ouinex exchange class into a Passivbot checkout (copy files + apply the wiring patch).

    python scripts/install.py /path/to/passivbot            # install
    python scripts/install.py /path/to/passivbot --check    # only report the state

Never touches anything but the Passivbot checkout you name. Idempotent.
"""

import argparse
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BASE_SHA = "772abadc10a5bbf258a84aa8209a9084699fa1bd"  # Passivbot commit the patch was made against (8.2.0.dev0)
FILES = {
    "src/exchanges/ouinex.py": "src/exchanges/ouinex.py",
    "src/exchanges/ouinex_fill_events.py": "src/exchanges/ouinex_fill_events.py",
}
PATCH = os.path.join(ROOT, "patches", "0001-wire-ouinex-into-passivbot.patch")


def git(pb, *args, check=True):
    return subprocess.run(["git", "-C", pb, *args], capture_output=True, text=True, check=check)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("passivbot")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    pb = os.path.abspath(a.passivbot)
    if not os.path.isfile(os.path.join(pb, "src", "passivbot.py")):
        sys.exit(f"{pb} is not a Passivbot checkout")
    head = git(pb, "rev-parse", "HEAD").stdout.strip()
    if head != BASE_SHA:
        print(f"note: checkout is at {head[:12]}, the patch was made on {BASE_SHA[:12]}; `git apply --check` decides")
    applied = git(pb, "apply", "--reverse", "--check", PATCH, check=False).returncode == 0
    clean = git(pb, "apply", "--check", PATCH, check=False)
    print("wiring patch:", "already applied" if applied else ("applies cleanly" if clean.returncode == 0 else "DOES NOT APPLY\n" + clean.stderr))
    if a.check:
        return
    if not applied:
        if clean.returncode != 0:
            sys.exit(1)
        git(pb, "apply", PATCH)
        print("patch applied")
    for src, dst in FILES.items():
        target = os.path.join(pb, dst)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, src), target)
        print("copied", dst)
    print('next: pip install "ccxt-ouinex==0.9.4" (if not done yet), then follow QUICKSTART.md')


if __name__ == "__main__":
    main()
