from __future__ import annotations

import json
import sys
from collections.abc import Callable
from typing import Any, NoReturn

CODES = frozenset({
    "no-profile", "setup-incomplete", "not-found", "pair-not-found", "pair-ambiguous",
    "invalid-file", "outside-profile", "git-failed", "budget-spent", "self-test-failed",
    "claude-failed", "missing-tool", "not-implemented", "refused", "interrupted",
})


class GWError(Exception):
    def __init__(self, code: str, message: str) -> None:
        if code not in CODES:
            raise ValueError(f"unknown error code {code!r}; add it to docs/contracts.md and CODES")
        super().__init__(message)
        self.code = code
        self.message = message


def emit(payload: dict[str, Any]) -> None:
    body = {"ok": True, **payload}
    sys.stdout.write(json.dumps(body, ensure_ascii=False, separators=(",", ":")) + "\n")


def emit_text(text: str) -> None:
    sys.stdout.write(text if text.endswith("\n") else text + "\n")


def fail(err: GWError) -> NoReturn:
    body = {"ok": False, "error": {"code": err.code, "message": err.message}}
    sys.stdout.write(json.dumps(body, ensure_ascii=False, separators=(",", ":")) + "\n")
    raise SystemExit(1)


def run_main(main: Callable[[list[str]], None], argv: list[str] | None = None) -> NoReturn:
    try:
        main(sys.argv[1:] if argv is None else argv)
    except GWError as err:
        fail(err)
    raise SystemExit(0)
