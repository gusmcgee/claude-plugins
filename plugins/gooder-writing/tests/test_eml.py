import unittest

from tests.support import harness  # noqa: F401
from gooder import eml
from gooder.errors import GWError


def text_of(raw: str) -> str:
    return eml.text_or_body(raw.encode("utf-8"), email=True)


class EmlTest(unittest.TestCase):
    def test_raw_eml_quoted_printable(self) -> None:
        raw = (
            "Return-Path: <ruth@example.com>\n"
            "From: Ruth Adler <ruth@example.com>\n"
            "To: Tomas Reyes <tomas@example.com>\n"
            "Subject: Re: deck\n"
            "Date: Tue, 15 Dec 2026 09:12:00 -0800\n"
            "MIME-Version: 1.0\n"
            "Content-Type: text/plain; charset=\"utf-8\"\n"
            "Content-Transfer-Encoding: quoted-printable\n"
            "\n"
            "Let=E2=80=99s go with the second contractor, they can start in March and the =\n"
            "price is fine.\n"
            "\n"
            "Thanks,\n"
            "Ruth\n"
            "\n"
            "On Mon, Dec 14, 2026 at 3:02 PM Tomas Reyes <tomas@example.com> wrote:\n"
            "> Which one?\n"
        )
        self.assertEqual(text_of(raw), "Let\u2019s go with the second contractor, they can start in March and the "
                                       "price is fine.\n\nThanks,\nRuth\n\nOn Mon, Dec 14, 2026 at 3:02 PM Tomas Reyes "
                                       "<tomas@example.com> wrote:\n> Which one?\n")

    def test_multipart_prefers_plain(self) -> None:
        raw = (
            "From: Ruth <ruth@example.com>\nTo: t@example.com\nSubject: hi\nMIME-Version: 1.0\n"
            "Content-Type: multipart/alternative; boundary=\"XX\"\n\n"
            "--XX\nContent-Type: text/plain; charset=utf-8\n\nPlain version here.\n\nRuth\n"
            "--XX\nContent-Type: text/html; charset=utf-8\n\n<p>HTML version here.</p>\n--XX--\n"
        )
        self.assertEqual(text_of(raw), "Plain version here.\n\nRuth")

    def test_html_marks_gmail_quote_and_signature(self) -> None:
        raw = (
            "From: Ruth <ruth@example.com>\nTo: t@example.com\nSubject: Re: hi\nMIME-Version: 1.0\n"
            "Content-Type: text/html; charset=utf-8\n\n"
            "<div dir=\"ltr\"><div>Works for me, see you then.</div><div><br></div><div>Ruth</div>"
            "<div class=\"gmail_signature\">Ruth Adler<br>555-201-3344</div></div><br>"
            "<div class=\"gmail_quote\"><div class=\"gmail_attr\">On Mon, Dec 14, 2026 Tomas wrote:<br></div>"
            "<blockquote class=\"gmail_quote\">Lunch at noon?</blockquote></div>\n"
        )
        self.assertEqual(text_of(raw), "Works for me, see you then.\n\nRuth\n-- \nRuth Adler\n555-201-3344\n\n"
                                       "> On Mon, Dec 14, 2026 Tomas wrote:\n> Lunch at noon?")

    def test_html_outlook_reply_is_kept_for_the_cuts(self) -> None:
        raw = (
            "From: Ruth <ruth@example.com>\nTo: t@example.com\nSubject: RE: offsite\nMIME-Version: 1.0\n"
            "Content-Type: text/html; charset=utf-8\n\n"
            "<html><body><div>Sounds good, see you Monday.</div><div><br></div><div>R</div><hr>"
            "<div id=\"divRplyFwdMsg\"><b>From:</b> Tomas Reyes &lt;t@example.com&gt;<br><b>Sent:</b> Monday, "
            "December 14, 2026 3:02 PM<br><b>To:</b> Ruth<br><b>Subject:</b> RE: offsite</div><div>Monday?</div>"
            "</body></html>\n"
        )
        text = text_of(raw)
        self.assertTrue(text.startswith("Sounds good, see you Monday.\n\nR\n"))
        self.assertIn("From: Tomas Reyes <t@example.com>", text)

    def test_header_lines_are_dropped_only_from_an_email_file(self) -> None:
        text = ("From: Ruth Adler <ruth@example.com>\nTo: Tomas <tomas@example.com>\nSubject: deck\n"
                "Date: Tue, 15 Dec 2026 09:12:00 -0800\n\nShort one: March works.\n\nR\n")
        self.assertEqual(text_of(text), "Short one: March works.\n\nR\n")
        self.assertEqual(eml.text_or_body(text.encode("utf-8"), email=False), text)


class EmlDecodingTest(unittest.TestCase):
    HDR = b"From: Sam <s@example.com>\r\nTo: Ana <a@example.com>\r\nSubject: hi\r\n"

    def body(self, headers: bytes, payload: bytes) -> str:
        return eml.text_or_body(self.HDR + headers + b"\r\n\r\n" + payload, email=True)

    def test_utf8_under_a_weak_label_is_utf8(self) -> None:
        payload = b"It\xe2\x80\x99s caf\xc3\xa9\r\n"
        for headers in (b"Content-Type: text/plain; charset=iso-8859-1\r\nContent-Transfer-Encoding: 8bit",
                        b"Content-Type: text/plain", b"MIME-Version: 1.0"):
            with self.subTest(headers=headers):
                self.assertEqual(self.body(headers, payload), "It\u2019s caf\u00e9\n")

    def test_cp1252_quotes_under_latin1_label(self) -> None:
        text = self.body(b"Content-Type: text/plain; charset=iso-8859-1\r\nContent-Transfer-Encoding: quoted-printable",
                         b"It=92s =93fine=94 caf=E9\r\n")
        self.assertEqual(text, "It\u2019s \u201cfine\u201d caf\u00e9\n")

    def test_format_flowed_is_unflowed(self) -> None:
        text = self.body(b"Content-Type: text/plain; charset=utf-8; format=flowed",
                         b"This line is long \r\nand flows on.\r\n")
        self.assertEqual(text, "This line is long and flows on.\n")

    def test_undecodable_body_is_an_error(self) -> None:
        for headers, payload in ((b"Content-Type: text/plain; charset=utf-8\r\nContent-Transfer-Encoding: 8bit",
                                  b"caf\xe9\r\n"),
                                 (b"Content-Type: text/plain; charset=x-bogus", b"caf\xe9\r\n")):
            with self.subTest(headers=headers):
                with self.assertRaises(GWError) as cm:
                    self.body(headers, payload)
                self.assertEqual(cm.exception.code, "invalid-file")

    def test_unknown_charset_that_is_utf8_falls_back(self) -> None:
        self.assertEqual(self.body(b"Content-Type: text/plain; charset=x-bogus", b"cafe\r\n"), "cafe\n")


QP_SENT = (b"From: Ruth Adler <ruth@example.com>\r\nTo: Tomas <tomas@example.com>\r\nSubject: deck\r\n"
           b"MIME-Version: 1.0\r\nContent-Type: text/plain; charset=utf-8\r\n"
           b"Content-Transfer-Encoding: quoted-printable\r\n\r\nLet=E2=80=99s go with March.\r\n\r\nR\r\n")
MEMO = (b"Memo No. 4 for Dec. 3, 2026\n\nTO: Garden board\nFROM: Priya\nDATE: Dec. 3\nSUBJECT: Seeds\n\n"
        b"We have $140 left.\n")


class IsEmailTest(unittest.TestCase):
    def test_a_mime_header_block_on_top_is_email(self) -> None:
        self.assertTrue(eml.is_email(QP_SENT, "sent.txt"))
        self.assertTrue(eml.is_email(b"\xef\xbb\xbf" + QP_SENT, "sent.txt"))
        folded = b"Content-Type: text/plain;\n charset=utf-8\nFrom: a@example.com\n\nhi\n"
        self.assertTrue(eml.is_email(folded, "-"))
        self.assertEqual(eml.text_or_body(QP_SENT, email=True), "Let\u2019s go with March.\n\nR\n")

    def test_from_and_to_lines_alone_are_not_email(self) -> None:
        sent = b"From: Ruth <ruth@example.com>\nTo: t@example.com\nSubject: deck\nDate: Tue\n\nMarch works.\n"
        for data in (sent, MEMO, b"TO: Board\nFROM: Priya\n\nWe have $140 left.\n"):
            with self.subTest(data=data):
                self.assertFalse(eml.is_email(data, "memo.txt"))

    def test_mime_fields_count_only_in_an_opening_header_block(self) -> None:
        for data in (b"Notes on email\n\nContent-Type: text/plain\n\nbody\n",
                     b"Content-Type: text/plain\nno blank line after\n",
                     b"Content-Type: text/plain\n",
                     b"\nContent-Type: text/plain\n\nbody\n",
                     b" Content-Type: text/plain\n\nbody\n"):
            with self.subTest(data=data):
                self.assertFalse(eml.is_email(data, "notes.txt"))

    def test_an_eml_file_is_always_email(self) -> None:
        self.assertTrue(eml.is_email(MEMO, "memo.EML"))


class PlainTextTest(unittest.TestCase):
    def test_plain_text_is_kept_as_is(self) -> None:
        self.assertEqual(eml.text_or_body(b"\xef\xbb\xbfHi,\r\nsee you.\r\n", email=False), "Hi,\nsee you.\n")

    def test_binary_or_bad_bytes_are_refused(self) -> None:
        for data in (b"\x00\xff\xfe\x80garbage", b"caf\xe9\n", b"a\x00b"):
            with self.subTest(data=data), self.assertRaises(GWError) as cm:
                eml.text_or_body(data, email=False)
            self.assertEqual(cm.exception.code, "invalid-file")


if __name__ == "__main__":
    unittest.main()
