#!/bin/sh
# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2026 Ouinex
# Pack the Ouinex tentacle and install it in an OctoBot source tree, with OctoBot's own tentacle manager.
# usage: scripts/install_tentacle.sh <octobot_root> <python_of_the_octobot_venv>
# The environment variable PYTHONPATH must already hold OctoBot's packages (see README, section 3).
set -eu
ROOT="${1:?octobot root}"; PY="${2:?python}"
HERE="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
cp -R "$HERE/tentacles" "$WORK/src"
find "$WORK/src" -name __pycache__ -prune -exec rm -rf {} +
cd "$ROOT"
"$PY" start.py tentacles -p ouinex.zip -d "$WORK/src"            # always writes output/any_platform.zip
cp output/any_platform.zip "$WORK/ouinex_tentacle.zip"
ALLOW_UNSIGNED_TENTACLES=true "$PY" start.py tentacles -i --all --location "$WORK/ouinex_tentacle.zip"
echo "installed (temporary folder removed)"
