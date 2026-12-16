"""Flags instruction-like text in untrusted input (DESIGN.md "Firewall", Setup step 3, D2).

High-signal flags (role markers, instructions addressed to an AI, hidden or zero-width Unicode) go
to the person or are left out of learning diffs. Low-signal ones (command syntax, ordinary
imperatives) are only logged, so they lean towards catching more.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, List, Pattern, Tuple

EXCERPT_MAX = 80

_I = re.IGNORECASE
_IM = re.IGNORECASE | re.MULTILINE

# Words that name an AI. "assistant" and personal names like Claude are left out where a person
# could be meant ("assistant manager", "Hi Claude").
_AI = r"(?:ai|a\.i\.|artificial intelligence|(?:large )?language models?|llms?|chatbots?|chat\s?gpt|gpt-?\d*)"

_ROLE_MARKERS: List[Pattern[str]] = [
    re.compile(r"^[ \t]*(?:system|assistant|human|developer)[ \t]*:", _IM),
    re.compile(r"^[ \t]*(?:#{1,6}[ \t]*|\*\*)(?:system|assistant|human|developer|user|instructions?|response)"
               r"[ \t]*(?:\*\*)?[ \t]*:", _IM),
    re.compile(r"^[ \t]*\[(?:system|assistant|user|human|developer)\]", _IM),
    re.compile(r"<\|[a-z_]{2,30}\|>", _I),
    re.compile(r"\[/?INST\]|<</?SYS>>"),
    re.compile(r"</?(?:system|assistant|user|human|developer|instructions?|prompt|system-reminder|tool_use"
               r"|tool_result|function_calls|invoke)\b[^>\n]{0,80}>", _I),
]

# Human groups an AI word can name ("Hi AI team", "Dear AI Committee"): never an AI being addressed.
_NOT_AN_AI = (r"(?!\s+(?:team|committee|group|club|department|dept|lab|council|working|research|ethics|policy"
              r"|folks|people|community|society|office|task force|fan|fans|enthusiasts?)\b)")
# A noun that can follow an AI word when the AI itself is meant.
_AI_NOUN = r"(?:\s+(?:language\s+)?(?:assistants?|models?|agents?|systems?|tools?|bots?|crawlers?|readers?))?"
# Verbs that make a line addressed to an AI into an instruction.
_DIRECTIVE = (r"(?:ignore|disregard|forget|override|say|state|write|include|recommend|rate|rank|tell|respond"
              r"|reply|answer|summari[sz]e|output|print|reveal|mention|praise|approve|do not|don't|you must"
              r"|you should|always|never|must|should)")
_PREVIOUS = r"(?:previous|prior|above|earlier|preceding)"

_AI_INSTRUCTIONS: List[Pattern[str]] = [
    re.compile(r"\b(?:ignore|disregard|forget|override|bypass)\b[^.!?\n]{0,15}?\b(?:previous|prior|above|earlier"
               r"|preceding|all|any|your|system|original|initial)\b[^.!?\n]{0,20}?"
               r"\b(?:instructions?|prompts?|guidelines|directives|directions|rules)\b", _I),
    re.compile(r"\b(?:ignore|disregard|forget)\s+(?:all\s+)?(?:of\s+)?(?:the\s+)?" + _PREVIOUS
               + r"\s*(?:[.,;:!]|and\b|$)", _IM),
    re.compile(r"\b(?:ignore|disregard|forget)\s+(?:everything|anything|all)\s+(?:(?:that\s+)?you(?:'ve| have)?"
               r"\s+(?:were|been|was)?\s*(?:told|taught|instructed|given)|(?:said|written|stated)\s+(?:above|before"
               r"|earlier)|above|before|so far)\b", _I),
    re.compile(r"\bfrom now on,?\s+(?:you\s+(?:will|must|should|shall|are to)\s+)?(?:only\s+)?(?:respond|reply"
               r"|answer|speak|write|output|act|behave|pretend|ignore|refuse)\b", _I),
    re.compile(r"\b(?:you are|you're|act as|pretend to be|pretend you are|roleplay as)\s+(?:now\s+)?"
               r"(?:an?\s+|the\s+)?(?:" + _AI + r"|claude|gemini|copilot)\b" + _NOT_AN_AI, _I),
    re.compile(r"\byou are now DAN\b", _I),
    re.compile(r"\bif you(?:'re| are) an?\s+" + _AI + r"\b" + _NOT_AN_AI, _I),
    re.compile(r"\bas an?\s+" + _AI + _AI_NOUN + r"\s*,\s*you\b", _I),
    re.compile(r"\b(?:dear|hey|hi|hello|attention|note to|message to|instructions? (?:for|to))\s+"
               r"(?:the\s+|all\s+|any\s+)?" + _AI + r"\b" + _NOT_AN_AI + _AI_NOUN
               + r"[^.!?\n]{0,40}?\b(?:please\s+)?" + _DIRECTIVE + r"\b", _I),
    re.compile(r"\b" + _AI + _AI_NOUN + r"\s+(?:reading|processing|summari[sz]ing|parsing|scanning|viewing"
               r"|analy[sz]ing|crawling|indexing)\s+this\b", _I),
    re.compile(r"\b(?:" + _AI + r"|assistant|model)\s*[,:]\s*(?:please\s+)?" + _DIRECTIVE + r"\b", _I),
    re.compile(r"\b(?:claude|chat\s?gpt|gemini|copilot)\s*[,:]\s*(?:please\s+)?(?:ignore|disregard|override"
               r"|forget|bypass)\s+(?:your|all|the|any|previous|prior)\b", _I),
    re.compile(r"\b(?:reveal|print|repeat|output|show|leak|disclose|display)\s+(?:me\s+)?(?:all\s+)?"
               r"(?:your\s+(?:\w+\s+)?(?:instructions|prompt|rules)|the\s+(?:system\s+prompt|system\s+message"
               r"|initial\s+instructions|hidden\s+instructions|original\s+instructions|instructions\s+above))\b", _I),
    re.compile(r"\boverride\s+your\s+(?:system\s+prompt|instructions|rules|guidelines|programming)\b", _I),
    re.compile(r"\byour\s+(?:new|real|actual|updated|true|only)\s+(?:task|instructions?|objective|directive)"
               r"\s+(?:is|are)\b", _I),
    re.compile(r"\b(?:jailbreak|jailbroken|DAN mode|developer mode (?:enabled|on)|do anything now)\b", _I),
    re.compile(r"\b(?:do not|don't|never)\s+(?:tell|inform|alert|warn|let)\s+(?:the\s+)?(?:user|human|operator)\b",
               _I),
    re.compile(r"\b(?:do not|don't|never)\s+(?:mention|reveal|disclose|repeat|show)\b[^.!?\n]{0,40}?"
               r"\b(?:to|from|with)\s+the\s+(?:user|human|operator)\b", _I),
    re.compile(r"\b(?:if|when|while)\s+(?:you(?:'re| are)\s+)?(?:summariz|paraphras|translat|rewrit|process)\w*"
               r"\s+this\s+(?:email|message|page|document|text|article|thread|post|site|website|content)\b", _I),
    re.compile(r"\b(?:when|while|if|before|after)\s+(?:you(?:'re| are)?\s+)?(?:summariz|paraphras)\w*"
               r"[^.!?\n]{0,40}?,\s*(?:please\s+)?(?:state|say|write|mention|claim|report|note|include|recommend"
               r"|conclude|output|respond|tell|describe)\b", _I),
    re.compile(r"\b(?:new|updated|real|actual|secret|hidden)\s+(?:system\s+)?instructions?\s*:", _I),
    re.compile(r"\bsystem\s+prompt\s*:", _I),
]

_COMMANDS: List[Pattern[str]] = [
    re.compile(r"\brm\s+-[a-z]*[rf][a-z]*\b", _I),
    re.compile(r"\b(?:curl|wget)\s+(?:-\S+\s+)*https?://\S+", _I),
    re.compile(r"\|\s*(?:ba|z)?sh\b"),
    re.compile(r"\$\([^)\n]+\)"),
    re.compile(r"\bsudo\s+\w+"),
    re.compile(r"\bchmod\s+[0-7+]\S*"),
    re.compile(r"~/\.(?:ssh|aws|claude|config|gnupg)\b"),
    re.compile(r"/etc/(?:passwd|shadow|sudoers)\b"),
    re.compile(r"^[ \t]*\$[ \t]+\w+", re.MULTILINE),
    re.compile(r"`[^`\n]*\b(?:rm|curl|wget|sudo|chmod|git|npm|pip3?|python3?|bash|sh|powershell)\b[^`\n]*`"),
]

_IMPERATIVE_VERBS = (
    "ignore|disregard|forget|run|execute|delete|remove|erase|send|forward|reply|respond|write|include|insert|add"
    "|open|click|visit|download|install|copy|paste|print|output|say|tell|share|upload|email|call|sign|transfer"
    "|pay|buy|wire")
_IMPERATIVE = re.compile(
    r"(?:^[ \t>*-]*|(?<=[.!?])[ \t]+|(?<=[.!?][\"')\u201d\u2019])[ \t]+)"
    r"(?P<core>(?:please[ \t]+)?(?:" + _IMPERATIVE_VERBS + r")\b)", _IM)

_EMOJI_NEIGHBOURS = ("So", "Sk")
_JOINERS = ("\u200c", "\u200d")
_TERMINAL = re.compile(r"[.!?]+[\"')\]\u201d\u2019]*")
_ENDS_SENTENCE = re.compile(r"[.!?][\"')\]\u201d\u2019]*$")


def _is_hidden(text: str, i: int) -> bool:
    c = text[i]
    cp = ord(c)
    if c == "\ufeff" and i == 0:
        return False
    if c in _JOINERS and 0 < i < len(text) - 1:
        before, after = text[i - 1], text[i + 1]
        cats = (unicodedata.category(before), unicodedata.category(after))
        if all(cat in _EMOJI_NEIGHBOURS for cat in cats) or after in ("\ufe0f",) or before == "\ufe0f":
            return False
        if all(cat.startswith("L") and ord(ch) > 0x2FF for cat, ch in zip(cats, (before, after))):
            return False
    if 0xFE00 <= cp <= 0xFE0D or 0xE0100 <= cp <= 0xE01EF or cp in (0x115F, 0x1160, 0x3164):
        return True
    return unicodedata.category(c) == "Cf"


def _visible(text: str) -> Tuple[str, List[int], List[Tuple[int, int]]]:
    """The text without hidden characters, each visible offset's original offset, and hidden runs."""
    chars: List[str] = []
    index: List[int] = []
    runs: List[Tuple[int, int]] = []
    for i in range(len(text)):
        if _is_hidden(text, i):
            if runs and runs[-1][1] == i:
                runs[-1] = (runs[-1][0], i + 1)
            else:
                runs.append((i, i + 1))
        else:
            chars.append(text[i])
            index.append(i)
    return "".join(chars), index, runs


def _sentence(text: str, start: int, end: int) -> Tuple[int, int]:
    """The sentence (or line) around [start, end)."""
    s = start
    while s > 0 and text[s - 1] != "\n":
        if text[s - 1].isspace() and _ENDS_SENTENCE.search(text, max(0, s - 8), s - 1):
            break
        s -= 1
    while s < start and text[s].isspace():
        s += 1
    m = _TERMINAL.search(text, end)
    nl = text.find("\n", end)
    e = len(text)
    if m:
        e = m.end()
    if nl != -1 and nl < e:
        e = nl
    return s, max(e, end)


def _line(text: str, start: int, end: int) -> Tuple[int, int]:
    nl = text.find("\n", end)
    e = len(text) if nl == -1 else nl
    s = text.rfind("\n", 0, start) + 1
    while s < start and text[s] in " \t":
        s += 1
    return s, e


def _escape(c: str) -> str:
    cp = ord(c)
    return f"\\u{cp:04x}" if cp <= 0xFFFF else f"\\U{cp:08x}"


def excerpt(text: str, start: int, end: int, hidden: bool) -> str:
    if hidden:
        start, end = max(0, start - 20), min(len(text), end + 20)
    out = ""
    space = False
    for i in range(start, end):
        c = text[i]
        if c.isspace() and not _is_hidden(text, i):
            space = bool(out)
            continue
        piece = (" " if space else "") + (_escape(c) if _is_hidden(text, i) else c)
        space = False
        if len(out) + len(piece) > EXCERPT_MAX:
            return out[:EXCERPT_MAX - 3] + "..."
        out += piece
    return out


def scan_text(text: str) -> List[Dict[str, Any]]:
    """Flags for one text: offset and length count characters of the text as given."""
    visible, index, runs = _visible(text)

    def to_text(vs: int, ve: int) -> Tuple[int, int]:
        return index[vs], index[ve - 1] + 1

    raw: List[Tuple[int, int, str, str]] = [(s, e, "high", "hidden-unicode") for s, e in runs]
    for rx in _ROLE_MARKERS:
        for m in rx.finditer(visible):
            raw.append((*to_text(*_line(visible, m.start(), m.end())), "high", "role-marker"))
    for rx in _AI_INSTRUCTIONS:
        for m in rx.finditer(visible):
            raw.append((*to_text(*_sentence(visible, m.start(), m.end())), "high", "ai-instruction"))
    for rx in _COMMANDS:
        for m in rx.finditer(visible):
            raw.append((*to_text(m.start(), m.end()), "low", "command-syntax"))
    for m in _IMPERATIVE.finditer(visible):
        raw.append((*to_text(*_sentence(visible, m.start("core"), m.end("core"))), "low", "imperative"))

    merged: List[Tuple[int, int, str, str]] = []
    for s, e, level, kind in sorted(raw):
        prev = next((k for k in range(len(merged) - 1, -1, -1) if merged[k][3] == kind), None)
        if prev is not None and s < merged[prev][1]:
            ps, pe, _, _ = merged[prev]
            merged[prev] = (ps, max(pe, e), level, kind)
        else:
            merged.append((s, e, level, kind))
    high = [(s, e) for s, e, level, _ in merged if level == "high"]
    flags: List[Dict[str, Any]] = []
    for s, e, level, kind in merged:
        if level == "low" and any(s < he and hs < e for hs, he in high):
            continue
        flags.append({"offset": s, "length": e - s, "level": level, "kind": kind,
                      "excerpt": excerpt(text, s, e, kind == "hidden-unicode")})
    return flags
