#!/bin/sh
# Isolated judge, auditor, rewrite and self-test runs. Modes: docs/contracts.md "judge.sh".
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PYTHONPATH="$here${PYTHONPATH:+:$PYTHONPATH}" exec python3 -m gooder.judge "$@"
