"""Strips other people's text and boilerplate from a writing sample (DESIGN.md Setup step 2).

Removes quoted replies, forwarded blocks and signature blocks (the `-- ` block, contact lines,
footers) and keeps the closing line and name, which are voice (principle 5). Everything kept is
the person's exact characters; only blank lines at the seams of a removal are collapsed.
"""
from __future__ import annotations

import re
from typing import List, NamedTuple, Optional, Tuple

from . import eml
from .errors import GWError
from .textutil import normalize


class Cleaned(NamedTuple):
    text: str
    quoted: int
    forwarded: int
    signature: int


QUOTE, FORWARD, SIG = "quoted", "forwarded", "signature"

def read_sample(data: bytes) -> str:
    """The sample's text: UTF-8 text, or the body of a raw or header-topped .eml."""
    if eml.looks_like_eml(data):
        text, _, reason = eml.parse(data, allow_html=True)
        if text is None:
            raise GWError("invalid-file", f"the email {reason}")
        return text
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise GWError("invalid-file", "the file isn't UTF-8 text or an email") from None
    if "\x00" in text:
        raise GWError("invalid-file", "the file isn't text")
    return normalize(text)


# --- line classification ----------------------------------------------------------------------

_FORWARD_MARKER = re.compile(
    r"^(?:-{2,}\s*Forwarded message\s*-{2,}|Begin forwarded message:?|-{2,}\s*Original Forwarded Message\s*-{2,})$",
    re.I)
_ORIGINAL_MESSAGE = re.compile(r"^-{2,}\s*Original Message\s*-{2,}$", re.I)
_UNDERSCORES = re.compile(r"^_{8,}$")
_HDR_FROM = re.compile(r"^\*?From:\*?\s+\S", re.I)
_HDR_SENT = re.compile(r"^\*?(?:Sent|Date):\*?\s", re.I)
_HDR_TO = re.compile(r"^\*?(?:To|Subject):\*?\s", re.I)
_HDR_FW_SUBJECT = re.compile(r"^\*?Subject:\*?\s*(?:FW|Fwd|Fw)\s*:", re.I)
_ON_WROTE = re.compile(r"^On\b.{4,250}\bwrote:$")
_ANY_WROTE = re.compile(r"^.{1,200}\bwrote:$")
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_ATTRIBUTION_TOKEN = re.compile(
    r"@|<[^>]+>|\b\d{1,2}:\d{2}\b|\b\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4}\b|\b(?:19|20)\d{2}\b"
    r"|\b" + _MONTH + r"\s+\d{1,2}\b|\b\d{1,2}\s+" + _MONTH + r"(?!\w)", re.I)
_SENTENCE_BREAK = re.compile(r"[.!?]\s+[A-Z]")
_LIST_ITEM = re.compile(r"^(?:[-*+\u2022]|\d+[.)])\s")

_CLOSING = re.compile(
    r"^(?:thanks|thank you|thanks again|thanks so much|many thanks|much appreciated|best|best wishes|"
    r"best regards|kind regards|warm regards|warmest regards|regards|cheers|sincerely|sincerely yours|yours|"
    r"yours truly|yours sincerely|all the best|talk soon|take care|love|lots of love|warmly|respectfully|"
    r"cordially|with gratitude|gratefully|see you|speak soon|xo|xoxo|hugs)\b[ \w']{0,15}[,.!]*$", re.I)
_NAME = re.compile(
    r"^[-~\u2013\u2014]?\s*(?:[A-Z][\w.'\u2019-]*(?:\s+[A-Z][\w.'\u2019-]*){0,3}(?:,\s*[A-Z][A-Za-z.]{1,6})?"
    r"|[a-z]{1,12})$")
_PHONE = re.compile(r"(?<![\d\w])(?:\+\d{1,3}[\s.-]?)?(?:\(\d{2,5}\)|\d{2,5})[\s.-]?\d{3,4}[\s.-]\d{3,4}"
                    r"(?:\s*(?:x|ext\.?)\s*\d+)?(?!\d)", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_URL = re.compile(r"(?:https?://|www\.)\S+|\b[\w-]+\.(?:com|org|net|io|co|edu|gov|example)(?:/\S*)?\b", re.I)
_CONTACT_LABEL = re.compile(
    r"\b(?:tel|phone|ph|mobile|mob|cell|office|fax|direct|main|m|p|t|f|o|e|w|email|e-mail|web|website|linkedin|"
    r"twitter|x|github|instagram|skype|ext|extension)\b\.?\s*:?", re.I)
_SOCIAL_LINE = re.compile(r"^(?:linkedin|twitter|github|instagram|mastodon|bluesky|website|web)\s*:", re.I)
_STREET = re.compile(
    r"^\d+\s+[\w .'-]+?\b(?:street|st|avenue|ave|road|rd|boulevard|blvd|lane|ln|drive|dr|way|court|ct|place|pl|"
    r"square|sq|parkway|pkwy|highway|hwy)\b\.?(?:,?\s*(?:suite|ste|unit|apt|floor|fl|#)\.?\s*\w+)?\.?$", re.I)
_CITY = re.compile(r"^[A-Z][A-Za-z .'-]+,\s*[A-Z]{2}\s+\d{5}(?:-\d{4})?$")
_TITLE_WORDS = re.compile(
    r"\b(?:manager|director|engineer|founder|co-founder|ceo|cto|cfo|coo|vp|vice president|president|"
    r"coordinator|specialist|analyst|consultant|officer|associate|assistant|professor|lecturer|candidate|intern|"
    r"lead|head of|partner|principal|owner|designer|developer|architect|administrator|advisor|counsel|attorney|"
    r"realtor|team|department|dept|inc|llc|llp|ltd|gmbh|corp|corporation|company|group|university|college|"
    r"studio|agency|foundation|associates|clinic)\b", re.I)
_PRONOUNS = re.compile(r"\((?:she|he|they)/(?:her|him|them)(?:/\w+)?\)|^pronouns\s*:", re.I)
_SEPARATORS = re.compile(r"[|\u2022\u00b7/,;<>()\[\]\u2013\u2014-]")
_MOBILE_FOOTER = re.compile(
    r"^(?:sent from my\b|sent from (?:mail|yahoo|outlook|gmail|proton)|get outlook for\b|sent via\b|sent with\b)",
    re.I)
_LEGAL_LABEL = re.compile(r"^(?:confidentiality notice|confidential|disclaimer|legal notice|privileged)\b", re.I)
_LEGAL_TOPIC = re.compile(r"\b(?:confidential|privileged)\b", re.I)
_LEGAL_DETAIL = re.compile(r"intended recipient|addressee|disclos|if you have received this", re.I)
_OTHER_FOOTER = re.compile(r"unsubscribe|consider the environment before printing", re.I)
_MAX_SIG_LINES = 12


def _is_closing(s: str) -> bool:
    return bool(_CLOSING.match(s)) and len(s.split()) <= 6


def _is_name(s: str) -> bool:
    return bool(_NAME.match(s)) and not _is_closing(s)


def _contact_kind(s: str) -> Optional[str]:
    """'strong' (phone, email, address), 'weak' (a link or social handle) or None."""
    if not s or len(s.split()) > 14:
        return None
    if _STREET.match(s) or _CITY.match(s):
        return "strong"
    strong = bool(_PHONE.search(s) or _EMAIL.search(s))
    weak = bool(_URL.search(s)) or bool(_SOCIAL_LINE.match(s))
    if not (strong or weak):
        return None
    rest = _PHONE.sub(" ", s)
    rest = _EMAIL.sub(" ", rest)
    rest = _URL.sub(" ", rest)
    rest = _CONTACT_LABEL.sub(" ", rest)
    rest = _SEPARATORS.sub(" ", rest)
    if len(rest.split()) > 3:
        return None
    return "strong" if strong else "weak"


def _is_title(s: str) -> bool:
    if not s or len(s.split()) > 10:
        return False
    if s[-1] in ".?!" and not re.search(r"\b(?:inc|ltd|co|corp|llc)\.$", s, re.I):
        return False
    return bool(_TITLE_WORDS.search(s) or _PRONOUNS.search(s) or re.search(r"\s[|\u2022\u00b7]\s", s))


def _is_footer(paragraph: str) -> bool:
    words = len(paragraph.split())
    if _MOBILE_FOOTER.match(paragraph) and words <= 15:
        return True
    if _LEGAL_LABEL.match(paragraph) and words >= 8:
        return True
    if words >= 15 and _LEGAL_TOPIC.search(paragraph) and _LEGAL_DETAIL.search(paragraph):
        return True
    return bool(_OTHER_FOOTER.search(paragraph)) and words <= 60


def _reply_header(lines: List[str], i: int) -> Optional[str]:
    """QUOTE or FORWARD when an unprefixed quoted message (Outlook style) starts at line i."""
    s = lines[i].strip()
    start = i
    if _ORIGINAL_MESSAGE.match(s) or _UNDERSCORES.match(s):
        nxt = _next_nonblank(lines, i + 1)
        if nxt is None or (_UNDERSCORES.match(s) and not _HDR_FROM.match(lines[nxt].strip())):
            return None
        start = nxt
    elif not _HDR_FROM.match(s):
        return None
    block = [line.strip() for line in lines[start:start + 7]]
    if not (_ORIGINAL_MESSAGE.match(s) or (any(_HDR_SENT.match(b) for b in block[1:])
                                           and any(_HDR_TO.match(b) for b in block[1:]))):
        return None
    return FORWARD if any(_HDR_FW_SUBJECT.match(b) for b in block) else QUOTE


def _is_attribution(s: str) -> bool:
    """A line that is nothing but an attribution: it names a date, time or address, not a sentence."""
    return bool(_ATTRIBUTION_TOKEN.search(s)) and not _SENTENCE_BREAK.search(s)


def _attribution(lines: List[str], i: int) -> int:
    """How many lines an "On ... wrote:" attribution starting at line i spans (0 if none)."""
    s = lines[i].strip()
    if _ON_WROTE.match(s) and _is_attribution(s):
        return 1
    if _ANY_WROTE.match(s) and not s.startswith(">") and _is_attribution(s):
        nxt = _next_nonblank(lines, i + 1)
        return 1 if nxt is not None and lines[nxt].lstrip().startswith(">") else 0
    if s.startswith("On ") and i + 1 < len(lines):
        joined = s + " " + lines[i + 1].strip()
        if _ON_WROTE.match(joined) and _is_attribution(joined):
            return 2
    return 0


def _next_nonblank(lines: List[str], i: int) -> Optional[int]:
    for k in range(i, len(lines)):
        if lines[k].strip():
            return k
    return None


# --- the cleaner ------------------------------------------------------------------------------

def _tag_quotes(lines: List[str], tags: List[Optional[str]]) -> Tuple[int, int]:
    """Tag quoted and forwarded lines; return (quoted blocks, forwarded blocks)."""
    n = len(lines)
    forwarded = 0

    def cut(start: int, kind: str) -> None:
        for k in range(start, n):
            tags[k] = tags[k] or kind

    i = 0
    while i < n:
        s = lines[i].strip()
        if s.startswith(">"):
            tags[i] = QUOTE
            i += 1
            continue
        if _FORWARD_MARKER.match(s):
            cut(i, FORWARD)
            forwarded += 1
            break
        kind = _reply_header(lines, i)
        if kind:
            cut(i, kind)
            forwarded += kind == FORWARD
            break
        span = _attribution(lines, i)
        if span:
            nxt = _next_nonblank(lines, i + span)
            if nxt is not None and lines[nxt].lstrip().startswith(">"):
                for k in range(i, i + span):
                    tags[k] = QUOTE
                i += span
                continue
            cut(i, QUOTE)
            break
        i += 1
    return _count_runs(lines, tags, QUOTE), forwarded


def _count_runs(lines: List[str], tags: List[Optional[str]], kind: str) -> int:
    runs = 0
    inside = False
    for line, tag in zip(lines, tags):
        if tag is None and not line.strip():
            continue
        if tag == kind and not inside:
            runs += 1
        inside = tag == kind
    return runs


def _is_sig_line(s: str) -> bool:
    return bool(_contact_kind(s)) or _is_title(s) or _is_name(s)


def _tag_dash_signature(lines: List[str], tags: List[Optional[str]]) -> int:
    """The `-- ` block. A bare "--" counts only before a short contact or title block."""
    for start in range(len(lines) - 1, -1, -1):
        if tags[start] is not None or lines[start].strip() != "--":
            continue
        end = start + 1
        while end < len(lines) and tags[end] is None:
            end += 1
        content = [k for k in range(start + 1, end) if lines[k].strip()]
        if lines[start] != "-- " and not (
                0 < len(content) <= 8 and all(_is_sig_line(lines[k].strip()) for k in content)
                and any(_contact_kind(lines[k].strip()) or _is_title(lines[k].strip()) for k in content)):
            continue
        keep = set()
        closing = next((k for k in content if _is_closing(lines[k].strip())), None)
        if closing is not None:
            keep = {k for k in content if k >= closing}
            keep = set(sorted(keep)[:2])
        for k in range(start, end):
            if k not in keep:
                tags[k] = SIG
        return 1
    return 0


def _kept_tail(lines: List[str], tags: List[Optional[str]]) -> List[int]:
    """Indexes of kept lines, trailing blank lines dropped."""
    kept = [k for k in range(len(lines)) if tags[k] is None]
    while kept and not lines[kept[-1]].strip():
        kept.pop()
    return kept


def _strip_footer(lines: List[str], tags: List[Optional[str]]) -> bool:
    kept = _kept_tail(lines, tags)
    para: List[int] = []
    for k in reversed(kept):
        if not lines[k].strip():
            break
        para.append(k)
    if para and _is_footer(" ".join(lines[k].strip() for k in reversed(para))):
        for k in para:
            tags[k] = SIG
        return True
    if len(para) > 1 and _is_footer(lines[para[0]].strip()):
        tags[para[0]] = SIG
        return True
    return False


def _strip_contact_block(lines: List[str], tags: List[Optional[str]]) -> bool:
    kept = _kept_tail(lines, tags)
    region: List[int] = []
    above: Optional[str] = None
    for k in reversed(kept):
        s = lines[k].strip()
        if not s:
            region.append(k)
            continue
        if _LIST_ITEM.match(s) or (_contact_kind(s) is None and not _is_title(s)):
            above = s
            break
        region.append(k)
    region.reverse()
    content = [k for k in region if lines[k].strip()]
    if not content or len(content) > _MAX_SIG_LINES:
        return False
    if above is not None and _is_closing(above):
        # The line right after a closing is the name, even when it reads like a title ("The Events Team").
        if _contact_kind(lines[content[0]].strip()) is None:
            content = content[1:]
    elif above is None or not _is_name(above):
        return False
    if not content:
        return False
    for k in range(content[0], region[-1] + 1):
        if tags[k] is None:
            tags[k] = SIG
    return True


def _tag_tail_signature(lines: List[str], tags: List[Optional[str]]) -> int:
    removed = False
    while _strip_footer(lines, tags) or _strip_contact_block(lines, tags):
        removed = True
    return int(removed)


def _assemble(lines: List[str], tags: List[Optional[str]]) -> str:
    out: List[str] = []
    gap = False
    for line, tag in zip(lines, tags):
        if tag is not None:
            gap = True
            continue
        if not line.strip():
            if not out or (gap and not out[-1].strip()):
                continue
        else:
            gap = False
        out.append(line)
    while out and not out[-1].strip():
        out.pop()
    return "\n".join(out) + "\n" if out else ""


def clean(text: str) -> Cleaned:
    """Clean a sample's text, already unpacked if it was an email (see unpack)."""
    lines = normalize(text).split("\n")
    tags: List[Optional[str]] = [None] * len(lines)
    quoted, forwarded = _tag_quotes(lines, tags)
    signature = _tag_dash_signature(lines, tags)
    signature += _tag_tail_signature(lines, tags)
    return Cleaned(_assemble(lines, tags), quoted, forwarded, signature)
