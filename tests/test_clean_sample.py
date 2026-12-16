import unittest
from pathlib import Path

from tests.support.harness import GWTestCase
from gooder import clean
from gooder.errors import GWError
from gooder.textutil import word_count

BODY = """Hey Tomas,

The quote for the deck repair came back at about what we guessed. I'd rather go with the second
contractor since they can start in March. Can you call them before Friday?"""

SIGNOFF = "Thanks,\nRuth"


def cleaned(text: str) -> clean.Cleaned:
    return clean.clean(text)


class QuotedReplyTest(unittest.TestCase):
    def test_gmail_top_post(self) -> None:
        text = f"""{BODY}

{SIGNOFF}

On Mon, Dec 14, 2026 at 3:02 PM Tomas Reyes <tomas@example.com> wrote:

> Hi Ruth,
> Any word on the deck?
>
> T
"""
        out = cleaned(text)
        self.assertEqual(out.text, f"{BODY}\n\n{SIGNOFF}\n")
        self.assertEqual((out.quoted, out.forwarded, out.signature), (1, 0, 0))

    def test_gmail_attribution_wrapped_over_two_lines(self) -> None:
        text = f"""{SIGNOFF}

On Mon, Dec 14, 2026 at 3:02 PM Tomas Reyes <
tomas@example.com> wrote:
> Any word on the deck?
"""
        out = cleaned(text)
        self.assertEqual(out.text, f"{SIGNOFF}\n")
        self.assertEqual(out.quoted, 1)

    def test_apple_mail_attribution(self) -> None:
        text = f"Sounds good.\n\n{SIGNOFF}\n\n> On Dec 14, 2026, at 3:02 PM, Tomas <tomas@example.com> wrote:\n>\n> Deck?\n"
        out = cleaned(text)
        self.assertEqual(out.text, f"Sounds good.\n\n{SIGNOFF}\n")
        self.assertEqual(out.quoted, 1)

    def test_outlook_header_block_without_prefix(self) -> None:
        text = f"""{BODY}

{SIGNOFF}

________________________________
From: Tomas Reyes <tomas@example.com>
Sent: Monday, December 14, 2026 3:02 PM
To: Ruth Adler <ruth@example.com>
Subject: RE: deck repair

Hi Ruth, any word on the deck? I can call them myself if that's easier.
"""
        out = cleaned(text)
        self.assertEqual(out.text, f"{BODY}\n\n{SIGNOFF}\n")
        self.assertEqual((out.quoted, out.forwarded), (1, 0))

    def test_original_message_marker(self) -> None:
        text = f"Yes, Thursday works.\n\n{SIGNOFF}\n\n-----Original Message-----\nFrom: Tomas\nSent: Monday\n\nThursday?\n"
        out = cleaned(text)
        self.assertEqual(out.text, f"Yes, Thursday works.\n\n{SIGNOFF}\n")
        self.assertEqual(out.quoted, 1)

    def test_interleaved_reply_keeps_answers(self) -> None:
        text = """Tomas Reyes <tomas@example.com> wrote:
> Can they start in March?

Yes, the second week.

> And the price?

About what we guessed.

Ruth
"""
        out = cleaned(text)
        self.assertEqual(out.text, "Yes, the second week.\n\nAbout what we guessed.\n\nRuth\n")
        self.assertEqual(out.quoted, 2)

    def test_attribution_without_prefix_cuts_to_end(self) -> None:
        text = "Done, sent it.\n\nRuth\n\nOn Tue, Dec 15, 2026 at 9:00 AM Tomas <t@example.com> wrote:\nDid you send it?\n"
        out = cleaned(text)
        self.assertEqual(out.text, "Done, sent it.\n\nRuth\n")
        self.assertEqual(out.quoted, 1)


    def test_attribution_needs_a_date_time_or_address(self) -> None:
        text = "Hi Ana,\n\nOn Monday the team lead wrote:\nwe ship Friday. I think that's too soon.\n\nBest,\nSam\n"
        out = cleaned(text)
        self.assertEqual((out.text, out.quoted), (text, 0))

    def test_sentence_ending_in_wrote_is_kept(self) -> None:
        text = "I agree. As my teacher wrote:\n> brevity is the soul\nSo true.\n"
        out = cleaned(text)
        self.assertEqual((out.text, out.quoted), ("I agree. As my teacher wrote:\nSo true.\n", 1))


class ForwardTest(unittest.TestCase):
    def test_gmail_forward(self) -> None:
        text = """Mom, see below. Can you check if this is the same plumber from last year?

R

---------- Forwarded message ---------
From: Pipe Pros <office@pipepros.example>
Date: Mon, Dec 14, 2026 at 10:15 AM
Subject: Your estimate
To: <ruth@example.com>

Dear customer, your estimate is attached.
"""
        out = cleaned(text)
        self.assertEqual(out.text,
                         "Mom, see below. Can you check if this is the same plumber from last year?\n\nR\n")
        self.assertEqual((out.quoted, out.forwarded), (0, 1))

    def test_apple_forward(self) -> None:
        text = "FYI\n\nBegin forwarded message:\n\nFrom: Someone <s@example.com>\nSubject: Hi\n\nHello there.\n"
        out = cleaned(text)
        self.assertEqual((out.text, out.forwarded), ("FYI\n", 1))

    def test_outlook_forward_header_counts_as_forward(self) -> None:
        text = ("Passing this along.\n\nFrom: Dana Wu <dana@example.com>\nSent: Friday, December 11, 2026 4:40 PM\n"
                "To: Team <team@example.com>\nSubject: FW: parking changes\n\nThe lot closes Monday.\n")
        out = cleaned(text)
        self.assertEqual((out.text, out.quoted, out.forwarded), ("Passing this along.\n", 0, 1))


class SignatureTest(unittest.TestCase):
    def test_dash_dash_space_block(self) -> None:
        text = f"{BODY}\n\nCheers,\nRuth\n\n-- \nRuth Adler | Adler Design Studio\n+1 (555) 201-3344\n"
        out = cleaned(text)
        self.assertEqual(out.text, f"{BODY}\n\nCheers,\nRuth\n")
        self.assertEqual(out.signature, 1)

    def test_contact_block_after_signoff(self) -> None:
        text = f"""{BODY}

Best regards,
Ruth Adler
Senior Project Manager | Adler Design Studio
m: +1 (555) 201-3344
ruth@adlerdesign.example
www.adlerdesign.example
412 Elm Street, Suite 3
Portland, OR 97205
"""
        out = cleaned(text)
        self.assertEqual(out.text, f"{BODY}\n\nBest regards,\nRuth Adler\n")
        self.assertEqual(out.signature, 1)

    def test_name_kept_without_closing(self) -> None:
        text = "Can you send the file tonight?\n\nJordan\n(555) 123-4567\n"
        out = cleaned(text)
        self.assertEqual(out.text, "Can you send the file tonight?\n\nJordan\n")

    def test_group_signoff_name_is_kept(self) -> None:
        text = "Got it, thanks!\n\nThanks,\nThe Events Team\nevents@venue.example\n"
        self.assertEqual(cleaned(text).text, "Got it, thanks!\n\nThanks,\nThe Events Team\n")

    def test_title_and_pronouns_after_name(self) -> None:
        text = "Works for me.\n\nJordan\nProduct Lead, Acme Corp\n(she/her)\n"
        out = cleaned(text)
        self.assertEqual((out.text, out.signature), ("Works for me.\n\nJordan\n", 1))

    def test_own_signature_above_outlook_quote(self) -> None:
        text = """Sure thing, I can bring the projector.

Ruth Adler
Senior PM | Adler Design
m: 555-201-3344

From: Tomas Reyes <tomas@example.com>
Sent: Monday, December 14, 2026 3:02 PM
To: Ruth Adler <ruth@example.com>
Subject: RE: offsite

Can anyone bring a projector?

Tomas Reyes
Sent from my iPhone
"""
        out = cleaned(text)
        self.assertEqual(out.text, "Sure thing, I can bring the projector.\n\nRuth Adler\n")
        self.assertEqual((out.quoted, out.signature), (1, 1))

    def test_from_line_in_ordinary_notes_is_kept(self) -> None:
        text = "Notes from the meeting\n\nFrom: the design team, about the launch.\nWe agreed to push to March.\n"
        self.assertEqual(cleaned(text).text, text)

    def test_bare_double_dash_is_not_a_delimiter_before_prose(self) -> None:
        text = "Hi Ana,\n\nThe list:\n--\nitem one\nitem two\n\nBest,\nSam\n"
        out = cleaned(text)
        self.assertEqual((out.text, out.signature), (text, 0))

    def test_bare_double_dash_before_contact_block(self) -> None:
        text = "See you then.\n\nSam\n--\nSam Lee | Acme Inc\n555-201-3344\n"
        self.assertEqual(cleaned(text).text, "See you then.\n\nSam\n")

    def test_closing_and_name_after_delimiter_are_kept(self) -> None:
        text = "See you then.\n\n-- \nBest,\nSam\nSam Lee | Acme Inc\n555-201-3344\n"
        self.assertEqual(cleaned(text).text, "See you then.\n\nBest,\nSam\n")

    def test_own_contact_lines_in_the_text_are_kept(self) -> None:
        for text in ("Hey,\n\nmy number is 555 123 4567\n",
                     "Notes from today:\n- Ship Friday\n- Email ana@example.com\n- Call 555-123-4567\n",
                     "Hi team,\n\nThe new site is live at www.example.com\n"):
            with self.subTest(text=text):
                out = cleaned(text)
                self.assertEqual((out.text, out.signature), (text, 0))

    def test_mobile_footer_right_after_name(self) -> None:
        out = cleaned("Text.\n\nThanks,\nSam\nSent from my iPhone\n")
        self.assertEqual((out.text, out.signature), ("Text.\n\nThanks,\nSam\n", 1))

    def test_mobile_footer(self) -> None:
        text = f"On my way, ten minutes.\n\n{SIGNOFF}\n\nSent from my iPhone\n"
        out = cleaned(text)
        self.assertEqual((out.text, out.signature), (f"On my way, ten minutes.\n\n{SIGNOFF}\n", 1))

    def test_legal_footer_and_contacts(self) -> None:
        text = f"""Attached is the signed lease.

{SIGNOFF}
Office: 555.201.3344 | Fax: 555.201.3345

CONFIDENTIALITY NOTICE: This e-mail and any attachments are confidential and intended solely for the
addressee. If you are not the intended recipient, please delete it.
"""
        out = cleaned(text)
        self.assertEqual(out.text, f"Attached is the signed lease.\n\n{SIGNOFF}\n")
        self.assertEqual(out.signature, 1)

    def test_phone_in_a_sentence_is_kept(self) -> None:
        text = "Call me at 555-123-4567 if anything changes before the closing.\n\nThanks,\nRuth\n"
        out = cleaned(text)
        self.assertEqual(out.text, text)
        self.assertEqual(out.signature, 0)

    def test_postscript_after_name_is_kept(self) -> None:
        text = f"See you Sunday.\n\n{SIGNOFF}\n\nP.S. Bring the folding chairs if you still have them.\n"
        self.assertEqual(cleaned(text).text, text)

    def test_plain_essay_is_untouched(self) -> None:
        text = ("Why I still walk to work\n\nEvery morning I leave at seven. The bridge is quiet then, and the\n"
                "river looks like hammered tin. People ask why I don't drive.\n\nThe honest answer is that I like it.\n"
                "\nSee https://example.com/walking for the route.\n")
        out = cleaned(text)
        self.assertEqual(out.text, text)
        self.assertEqual((out.quoted, out.forwarded, out.signature), (0, 0, 0))

    def test_trailing_link_alone_in_an_essay_is_kept(self) -> None:
        text = "That is the whole method, and it has worked for ten years.\n\nhttps://example.com/notes\n"
        self.assertEqual(cleaned(text).text, text)


def cleaned_eml(raw: str) -> clean.Cleaned:
    return clean.clean(clean.read_sample(raw.encode("utf-8")))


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
        out = cleaned_eml(raw)
        self.assertEqual(out.text, "Let\u2019s go with the second contractor, they can start in March and the "
                                   "price is fine.\n\nThanks,\nRuth\n")
        self.assertEqual(out.quoted, 1)

    def test_multipart_prefers_plain(self) -> None:
        raw = (
            "From: Ruth <ruth@example.com>\nTo: t@example.com\nSubject: hi\nMIME-Version: 1.0\n"
            "Content-Type: multipart/alternative; boundary=\"XX\"\n\n"
            "--XX\nContent-Type: text/plain; charset=utf-8\n\nPlain version here.\n\nRuth\n"
            "--XX\nContent-Type: text/html; charset=utf-8\n\n<p>HTML version here.</p>\n--XX--\n"
        )
        self.assertEqual(cleaned_eml(raw).text, "Plain version here.\n\nRuth\n")

    def test_html_only_with_gmail_quote_and_signature(self) -> None:
        raw = (
            "From: Ruth <ruth@example.com>\nTo: t@example.com\nSubject: Re: hi\nMIME-Version: 1.0\n"
            "Content-Type: text/html; charset=utf-8\n\n"
            "<div dir=\"ltr\"><div>Works for me, see you then.</div><div><br></div><div>Ruth</div>"
            "<div class=\"gmail_signature\">Ruth Adler<br>555-201-3344</div></div><br>"
            "<div class=\"gmail_quote\"><div class=\"gmail_attr\">On Mon, Dec 14, 2026 Tomas wrote:<br></div>"
            "<blockquote class=\"gmail_quote\">Lunch at noon?</blockquote></div>\n"
        )
        out = cleaned_eml(raw)
        self.assertEqual(out.text, "Works for me, see you then.\n\nRuth\n")
        self.assertEqual((out.quoted, out.signature), (1, 1))

    def test_html_outlook_reply(self) -> None:
        raw = (
            "From: Ruth <ruth@example.com>\nTo: t@example.com\nSubject: RE: offsite\nMIME-Version: 1.0\n"
            "Content-Type: text/html; charset=utf-8\n\n"
            "<html><body><div>Sounds good, see you Monday.</div><div><br></div><div>R</div><hr>"
            "<div id=\"divRplyFwdMsg\"><b>From:</b> Tomas Reyes &lt;t@example.com&gt;<br><b>Sent:</b> Monday, "
            "December 14, 2026 3:02 PM<br><b>To:</b> Ruth<br><b>Subject:</b> RE: offsite</div><div>Monday?</div>"
            "</body></html>\n"
        )
        out = cleaned_eml(raw)
        self.assertEqual((out.text, out.quoted), ("Sounds good, see you Monday.\n\nR\n", 1))

    def test_plain_text_with_header_lines_is_eml_derived(self) -> None:
        text = ("From: Ruth Adler <ruth@example.com>\nTo: Tomas <tomas@example.com>\nSubject: deck\n"
                "Date: Tue, 15 Dec 2026 09:12:00 -0800\n\nShort one: March works.\n\nR\n")
        self.assertEqual(cleaned_eml(text).text, "Short one: March works.\n\nR\n")


class EmlDecodingTest(unittest.TestCase):
    HDR = b"From: Sam <s@example.com>\r\nTo: Ana <a@example.com>\r\nSubject: hi\r\n"

    def body(self, headers: bytes, payload: bytes) -> str:
        return clean.read_sample(self.HDR + headers + b"\r\n\r\n" + payload)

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


class CleanCliTest(GWTestCase):
    def test_writes_output_and_counts(self) -> None:
        src = self.write("in.txt", f"{BODY}\r\n\r\n{SIGNOFF}\r\n\r\n-- \r\nRuth Adler\r\n555-201-3344\r\n")
        out = self.root / "intake" / "out.md"
        out.parent.mkdir()
        data = self.assert_ok(self.run_script("clean_sample.py", "--in", str(src), "--out", str(out)))
        self.assertEqual(data["out"], str(out))
        self.assertEqual(data["removed"], {"quoted": 0, "forwarded": 0, "signature": 1})
        self.assertEqual(out.read_text(encoding="utf-8"), f"{BODY}\n\n{SIGNOFF}\n")
        self.assertEqual(data["words_before"], word_count(src.read_text(encoding="utf-8")))
        self.assertEqual(data["words_after"], word_count(f"{BODY}\n\n{SIGNOFF}"))

    def test_in_place_refuses_files_outside_staging(self) -> None:
        mine = self.project / "letter.txt"
        mine.write_text(f"{BODY}\n\n-- \nRuth\n", encoding="utf-8")
        self.assert_error(self.run_script("clean_sample.py", "--in-place", str(mine)), "refused")
        self.assertEqual(mine.read_text(encoding="utf-8"), f"{BODY}\n\n-- \nRuth\n")

    def test_in_place_writes_nothing_when_one_file_fails(self) -> None:
        good = self.root / ".intake" / "run" / "good.txt"
        good.parent.mkdir(parents=True)
        good.write_text(f"{BODY}\n\n-- \nRuth\n", encoding="utf-8")
        bad = good.parent / "bad.txt"
        bad.write_bytes(b"\xff\xfe\x00")
        self.assert_error(self.run_script("clean_sample.py", "--in-place", str(good), str(bad)), "invalid-file")
        self.assertEqual(good.read_text(encoding="utf-8"), f"{BODY}\n\n-- \nRuth\n")

    def test_in_place_cleans_every_file_in_one_call(self) -> None:
        staged = self.root / "profile" / ".intake" / "run-1" / "files"
        a = self.write("a.txt", f"{BODY}\n\n{SIGNOFF}\n\n-- \nRuth Adler\n555-201-3344\n", base=staged)
        b = self.write("b.txt", f"{BODY}\n", base=staged)
        data = self.assert_ok(self.run_script("clean_sample.py", "--in-place", str(a), str(b)))
        self.assertEqual([f["path"] for f in data["files"]], [str(a.absolute()), str(b.absolute())])
        self.assertEqual(data["files"][0]["removed"], {"quoted": 0, "forwarded": 0, "signature": 1})
        self.assertEqual(a.read_text(encoding="utf-8"), f"{BODY}\n\n{SIGNOFF}\n")
        self.assertEqual(b.read_text(encoding="utf-8"), f"{BODY}\n")
        self.assertEqual(self.run_script("clean_sample.py", "--in-place", str(a), "--out", str(b)).code, 2)

    def test_without_out_writes_a_fresh_scratch_file(self) -> None:
        src = self.write("in.txt", f"{BODY}\n\n{SIGNOFF}\n")
        first = self.assert_ok(self.run_script("clean_sample.py", "--in", str(src)))
        second = self.assert_ok(self.run_script("clean_sample.py", "--in", "-", stdin=f"{BODY}\n"))
        self.assertNotEqual(first["out"], second["out"])
        for data, text in ((first, f"{BODY}\n\n{SIGNOFF}\n"), (second, f"{BODY}\n")):
            out = Path(data["out"])
            self.assertTrue(out.is_absolute())
            self.assertTrue(str(out).startswith(str(self.scratch)))
            self.assertEqual(out.read_text(encoding="utf-8"), text)
            self.assertEqual(out.stat().st_mode & 0o077, 0)

    def test_latin1_eml_bytes(self) -> None:
        src = self.project / "old.eml"
        src.write_bytes(b"From: R <r@example.com>\nSubject: hi\nDate: Tue, 15 Dec 2026 09:12:00 -0800\n"
                        b"Content-Type: text/plain; charset=iso-8859-1\nContent-Transfer-Encoding: 8bit\n\n"
                        b"Caf\xe9 at noon.\n")
        out = self.root / "out.md"
        self.assert_ok(self.run_script("clean_sample.py", "--in", str(src), "--out", str(out)))
        self.assertEqual(out.read_text(encoding="utf-8"), "Caf\u00e9 at noon.\n")

    def test_stdin_keeps_exact_bytes(self) -> None:
        out = self.root / "out.md"
        eml = (b"From: R <r@example.com>\nSubject: hi\nContent-Type: text/plain; charset=iso-8859-1\n"
               b"Content-Transfer-Encoding: 8bit\n\nCaf\xe9 at noon.\n")
        self.assert_ok(self.run_script("clean_sample.py", "--in", "-", "--out", str(out), stdin=eml))
        self.assertEqual(out.read_text(encoding="utf-8"), "Caf\u00e9 at noon.\n")
        self.assert_error(self.run_script("clean_sample.py", "--in", "-", "--out", str(out), stdin=b"\xff\xfe\x00"),
                          "invalid-file")

    def test_bogus_charset_is_a_json_error(self) -> None:
        src = self.project / "bogus.eml"
        src.write_bytes(b"From: a@example.com\r\nTo: b@example.com\r\nSubject: hi\r\n"
                        b"Content-Type: text/plain; charset=x-bogus\r\n\r\ncaf\xe9\r\n")
        result = self.run_script("clean_sample.py", "--in", str(src), "--out", str(self.root / "o"))
        self.assert_error(result, "invalid-file")
        self.assertEqual(result.stderr, "")

    def test_missing_input(self) -> None:
        result = self.run_script("clean_sample.py", "--in", str(self.project / "x.txt"), "--out", str(self.root / "o"))
        self.assert_error(result, "not-found")

    def test_binary_input(self) -> None:
        src = self.project / "x.bin"
        src.write_bytes(b"\x00\xff\xfe\x80garbage")
        result = self.run_script("clean_sample.py", "--in", str(src), "--out", str(self.root / "o"))
        self.assert_error(result, "invalid-file")


if __name__ == "__main__":
    unittest.main()
