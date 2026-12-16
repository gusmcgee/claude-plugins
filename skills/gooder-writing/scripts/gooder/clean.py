"""Strips other people's text and boilerplate from a writing sample (DESIGN.md Setup step 2).

Removes quoted replies, forwarded blocks and signature blocks (the `-- ` block, contact lines,
footers) and keeps the closing line and name, which are voice (principle 5). Everything kept is
the person's exact characters; only blank lines at the seams of a removal are collapsed.
"""
from __future__ import annotations

import email.policy
import re
from email.message import EmailMessage
from email.parser import BytesParser, Parser
from html.parser import HTMLParser
from typing import List, NamedTuple, Optional, Tuple, cast

from .errors import GWError
from .textutil import normalize


class Cleaned(NamedTuple):
    text: str
    quoted: int
    forwarded: int
    signature: int


QUOTE, FORWARD, SIG = "quoted", "forwarded", "signature"

# --- .eml input -------------------------------------------------------------------------------

_HEADER = re.compile(r"^([A-Za-z][A-Za-z0-9-]*):[ \t]")
_MAIL_HEADERS = frozenset({
    "from", "to", "cc", "bcc", "subject", "date", "message-id", "mime-version", "received", "return-path",
    "delivered-to", "reply-to", "content-type", "content-transfer-encoding", "in-reply-to", "references",
})


def looks_like_eml(text: str) -> bool:
    """A header block at the top, ended by a blank line. Outlook's quoted "Sent:" header isn't one."""
    names: List[str] = []
    for line in normalize(text).split("\n"):
        if not line.strip():
            break
        if line[0] in " \t" and names:
            continue
        m = _HEADER.match(line)
        if not m:
            return False
        names.append(m.group(1).lower())
    else:
        return False
    known = [n for n in names if n in _MAIL_HEADERS or n.startswith("x-")]
    return len(known) >= 2 and "sent" not in names


def _body_of(msg: EmailMessage) -> str:
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    content = part.get_content()
    if not isinstance(content, str):
        return ""
    content = normalize(content)
    return html_to_text(content) if part.get_content_subtype() == "html" else content


def eml_body(text: str) -> str:
    return _body_of(cast(EmailMessage, Parser(policy=email.policy.default).parsestr(text)))


def eml_body_bytes(data: bytes) -> str:
    return _body_of(cast(EmailMessage, BytesParser(policy=email.policy.default).parsebytes(data)))


def unpack(text: str) -> str:
    """The body of a raw .eml or .eml-derived text (headers on top); any other text as it is."""
    text = normalize(text)
    return eml_body(text) if looks_like_eml(text) else text


def read_sample(data: bytes) -> str:
    """The sample's text: UTF-8, or a raw .eml in whatever charset it declares, unpacked."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        if looks_like_eml(data.decode("latin-1")):
            return eml_body_bytes(data)
        raise GWError("invalid-file", "the file isn't UTF-8 text or an email") from None
    if "\x00" in text:
        raise GWError("invalid-file", "the file isn't text")
    return unpack(text)


# --- HTML email bodies ------------------------------------------------------------------------

_BLOCK_TAGS = frozenset({"div", "p", "li", "tr", "table", "ul", "ol", "pre", "h1", "h2", "h3", "h4", "h5", "h6",
                         "blockquote", "hr"})
_VOID_TAGS = frozenset({"br", "img", "hr", "meta", "input", "link", "wbr", "col", "area", "base", "source"})
_SKIP_TAGS = frozenset({"script", "style", "head", "title"})
_QUOTE_CLASSES = ("gmail_quote", "yahoo_quoted", "moz-cite-prefix", "protonmail_quote")


class _HTMLText(HTMLParser):
    """Text of an HTML body, with quoted parts prefixed "> " and a signature div after a "-- " line."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: List[str] = []
        self.buf = ""
        self.buf_quoted = False
        self.stack: List[Tuple[str, bool, bool]] = []

    def _depth(self, idx: int) -> int:
        return sum(1 for entry in self.stack if entry[idx])

    def _flush(self, force: bool = False) -> None:
        if self.buf.strip() or force:
            line = self.buf.strip()
            quoted = self.buf_quoted or self._depth(1) > 0
            self.lines.append(("> " + line).rstrip() if quoted else line)
        self.buf = ""
        self.buf_quoted = False

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        a = {k: v or "" for k, v in attrs}
        classes = a.get("class", "")
        if tag == "br":
            self._flush(force=True)
            return
        if tag in _BLOCK_TAGS:
            self._flush()
        if tag in _VOID_TAGS:
            return
        is_quote = tag == "blockquote" or any(c in classes for c in _QUOTE_CLASSES)
        is_sig = "gmail_signature" in classes or a.get("id", "") == "Signature"
        is_skip = tag in _SKIP_TAGS
        if is_sig:
            self._flush()
            self.lines.append("-- ")
        self.stack.append((tag, is_quote, is_skip))

    def handle_endtag(self, tag: str) -> None:
        if tag in _VOID_TAGS:
            return
        if tag in _BLOCK_TAGS:
            self._flush()
        for k in range(len(self.stack) - 1, -1, -1):
            if self.stack[k][0] == tag:
                del self.stack[k:]
                break
        if tag == "p":
            self.lines.append("")

    def handle_data(self, data: str) -> None:
        if self._depth(2):
            return
        text = re.sub(r"[ \t\r\n]+", " ", data)
        if not self.buf:
            text = text.lstrip()
        if text:
            self.buf += text
            if self._depth(1):
                self.buf_quoted = True

    def text(self) -> str:
        self._flush()
        return "\n".join(self.lines)


def html_to_text(html: str) -> str:
    parser = _HTMLText()
    parser.feed(html)
    parser.close()
    return re.sub(r"\n{3,}", "\n\n", parser.text()).strip("\n")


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


def _attribution(lines: List[str], i: int) -> int:
    """How many lines an "On ... wrote:" attribution starting at line i spans (0 if none)."""
    s = lines[i].strip()
    if _ON_WROTE.match(s):
        return 1
    if _ANY_WROTE.match(s) and not s.startswith(">"):
        nxt = _next_nonblank(lines, i + 1)
        return 1 if nxt is not None and lines[nxt].lstrip().startswith(">") else 0
    if s.startswith("On ") and i + 1 < len(lines) and _ON_WROTE.match(s + " " + lines[i + 1].strip()):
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


def _tag_dash_signature(lines: List[str], tags: List[Optional[str]]) -> int:
    marks = [k for k, line in enumerate(lines) if tags[k] is None and (line == "-- " or line.strip() == "--")]
    if not marks:
        return 0
    k = marks[-1]
    while k < len(lines) and tags[k] is None:
        tags[k] = SIG
        k += 1
    return 1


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
    return False


def _strip_contact_block(lines: List[str], tags: List[Optional[str]]) -> bool:
    kept = _kept_tail(lines, tags)
    region: List[int] = []
    strong = False
    above: Optional[str] = None
    for k in reversed(kept):
        s = lines[k].strip()
        if not s:
            region.append(k)
            continue
        kind = _contact_kind(s)
        if kind is None and not _is_title(s):
            above = s
            break
        strong = strong or kind == "strong"
        region.append(k)
    region.reverse()
    content = [k for k in region if lines[k].strip()]
    if not content or len(content) > _MAX_SIG_LINES:
        return False
    if above is not None and _is_closing(above):
        # The line right after a closing is the name, even when it reads like a title ("The Events Team").
        if _contact_kind(lines[content[0]].strip()) is None:
            content = content[1:]
    elif not (strong or (above is not None and _is_name(above))):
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
