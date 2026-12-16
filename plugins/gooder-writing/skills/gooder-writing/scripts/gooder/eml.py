"""Reading email files: one strict decoder for setup's intake and clean_sample.py.

A sample must keep the person's exact characters, so a body that can't be decoded is refused rather
than patched with replacement characters.
"""
from __future__ import annotations

import re
from email import policy
from email.parser import BytesParser
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from typing import List, Optional, Tuple

from .textutil import normalize

_HEADER = re.compile(r"^([A-Za-z][A-Za-z0-9-]*):[ \t]")
_MAIL_HEADERS = frozenset({
    "from", "to", "cc", "bcc", "subject", "date", "message-id", "mime-version", "received", "return-path",
    "delivered-to", "reply-to", "content-type", "content-transfer-encoding", "in-reply-to", "references",
})


def looks_like_eml(raw: bytes) -> bool:
    """A header block at the top, ended by a blank line. Outlook's quoted "Sent:" header isn't one."""
    names: List[str] = []
    for line in normalize(raw[:65536].decode("latin-1")).split("\n"):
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


WEAK_CHARSETS = frozenset({"us-ascii", "ascii", "latin-1", "latin1", "iso-8859-1", "iso8859-1"})


def parse(raw: bytes, allow_html: bool = False) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """(body text, date written as YYYY-MM-DD, reason it can't be read) for a raw .eml.

    The body is the plain part, or with allow_html the HTML part as text when there is no plain one.
    """
    try:
        msg = BytesParser(policy=policy.default).parsebytes(raw)
        body = msg.get_body(preferencelist=("plain", "html") if allow_html else ("plain",))
        if body is None:
            if msg.get_body(preferencelist=("html",)) is not None:
                return None, None, "has only an HTML body; export it as plain text"
            return None, None, "has no text body"
        html = body.get_content_subtype() == "html"
        payload = body.get_payload(decode=True)
        charset = (body.get_content_charset() or "").lower()
        flowed = str(body.get_param("format") or "").lower() == "flowed"
        delsp = str(body.get_param("delsp") or "").lower() == "yes"
    except Exception:  # the email package raises many types on malformed input
        return None, None, "couldn't be read as an email"
    if not isinstance(payload, bytes):
        return None, None, "has no text body"
    text = decode_strict(payload, charset)
    if text is None:
        return None, None, f"uses a text encoding that can't be read (declared {charset or 'none'})"
    text = normalize(text)
    if html:
        text = html_to_text(text)
    elif flowed:
        text = unflow(text, delsp)
    date: Optional[str] = None
    try:
        when = parsedate_to_datetime(str(msg.get("Date", "")))
        date = when.strftime("%Y-%m-%d")
    except (TypeError, ValueError, IndexError):
        pass
    return text, date, None


def decode_strict(payload: bytes, charset: str) -> Optional[str]:
    """Never substitutes U+FFFD: a sample must keep the person's exact characters."""
    if not charset or charset in WEAK_CHARSETS:
        # Mail clients label UTF-8 and Windows text as ASCII or Latin-1 all the time. Valid UTF-8 is
        # almost never meant as cp1252, and cp1252 is the superset of Latin-1 such text really uses.
        attempts = ["utf-8", "cp1252"]
    else:
        attempts = [charset, "utf-8"]
    for codec in attempts:
        try:
            return payload.decode(codec)
        except (LookupError, UnicodeDecodeError):
            continue
    return None


def unflow(text: str, delsp: bool) -> str:
    """Joins RFC 3676 format=flowed soft breaks and removes space-stuffing."""
    out: List[str] = []
    pending: Optional[str] = None
    pending_depth = 0
    for line in text.split("\n"):
        depth = len(line) - len(line.lstrip(">"))
        content = line[depth:]
        if content.startswith(" "):
            content = content[1:]
        soft = content.endswith(" ") and content != "-- "
        if soft and delsp:
            content = content[:-1]
        if pending is not None and depth != pending_depth:
            out.append(_quoted(pending, pending_depth))
            pending = None
        if pending is None:
            pending, pending_depth = content, depth
        else:
            pending += content
        if not soft:
            out.append(_quoted(pending, pending_depth))
            pending = None
    if pending is not None:
        out.append(_quoted(pending, pending_depth))
    return "\n".join(out)


def _quoted(content: str, depth: int) -> str:
    return (">" * depth + " " + content) if depth else content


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
