"""The pass rule (DESIGN.md "Scoring"). Kept to one function so the rule can be swapped."""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from . import config


def score_round(scores: List[Dict[str, int]]) -> Tuple[List[bool], Optional[float], str]:
    """Each judge's p_ai by role (draft, human, negative) to (valid flags, round gap, verdict).

    A judge is valid when it scores the negative control at least the validity margin above the
    human control. The round's gap is the mean draft-minus-human gap of its valid judges; with no
    valid judge the verdict is "invalid".
    """
    valid = [s["negative"] - s["human"] >= config.VALIDITY_MARGIN for s in scores]
    gaps = [float(s["draft"] - s["human"]) for s, ok in zip(scores, valid) if ok]
    if not gaps:
        return valid, None, "invalid"
    gap = round(sum(gaps) / len(gaps), 1)
    return valid, gap, "pass" if gap <= config.PASS_GAP else "fail"
