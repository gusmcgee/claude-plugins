# Test corpus

Real human writing to stand in for "the person's writing" in end-to-end tests, skill evals and
judge checks, so the tests never touch the owner's own writing.

## Personas

Each folder is one named author, so the pieces in it share a voice.

- `don-pettit/`: NASA astronaut Don Pettit. 18 pieces, about 14,100 words. Science essays and one
  observation log from his "Space Chronicles" on the Expedition 6 site (2003), blog posts from his
  "Letters to Earth" blog on blogs.nasa.gov (2012), and one diary he wrote in the voice of a
  zucchini plant he grew on the station (2012). Modern, informal to semiformal.
- `abraham-lincoln/`: Abraham Lincoln. 15 pieces, about 10,000 words. Letters, short telegrams,
  speeches and a one-line note, 1838 to 1865. An older, more formal voice with some very short
  pieces.

`manifest.json` in each folder lists every file with its title, author, date, genre, audience, word
count, source URL and license.

## Rules for adding pieces

- Public domain only: US federal government works (written by a federal employee as part of the
  job) or works published in the US before 1929. No CC BY-SA, news sites, blogs other than federal
  ones, forum posts, private or leaked email, or anything about or by private individuals.
- Written before 2022, so no AI could have helped write it. Record the date.
- One named author per folder.
- Keep the text exactly as published, including curly quotes, dashes and accents. Strip only page
  chrome (navigation, image captions, footers, "Related" links, the "Don's blog also appears at
  airspacemag.com" tagline). No edits, summaries or paraphrase.
- Skip a piece whose text can't be pulled cleanly.

## Format

- One piece per file, UTF-8, body text only, one paragraph per line with a blank line between
  paragraphs. A line break inside a paragraph (the observation log's day and date lines) stays as a
  single newline.
- The title lives in the manifest, not the file. Letters keep their dateline, salutation and
  signature.
- HTML whitespace is collapsed the way a browser shows it, so non-breaking spaces become plain
  spaces.
- The Lincoln texts come from Project Gutenberg's copy of the 1905-06 Constitutional Edition (ebook
  3253). Gutenberg's hard line wraps were joined back into paragraphs, and its "--" for a dash is
  kept as is. Editor headings were dropped; the one editor bracket inside a dateline ("October 24
  [25?]") was kept.

## Sources and dates

Every piece is public domain and its source is in the manifest. The NASA pages are gone from the
live site, so their `source_url` points at the Wayback Machine capture the text came from. The
Space Chronicles pages carry no posting date, so their date is the page's "Updated" stamp, the day
it was on the site by. The Lincoln dates are when he wrote or gave each piece, as precise as known.

Pieces left out: Pettit blog posts whose published HTML runs words together ("andspices",
"thatin"), and Lincoln's Last Public Address, which the Gutenberg copy prints as one 1,700-word
paragraph.
