---
name: book-insights
description: Extract the benefits (فوائد), key ideas, rulings, quotes and lessons from a long book (100 to 3000+ pages; PDF incl. scanned Arabic, EPUB, DOCX), each with its page number, and deliver them as a Word file. Use for "طلّع لي الفوائد من الكتاب", "لخّص هذا الكتاب", "استخرج الفوائد", "أهم الأفكار في الكتاب", "ابحث في الكتاب عن", or any summary, benefits list or search over a book too long to read in one pass.
---

# book-insights: benefits from a long book, with page numbers

A 1000-page book is ~2–3 million characters: far more than one context. So: extract the text once with page
markers, split it into chunks, have parallel subagents read the chunks, then merge. Every benefit keeps its page
number, so the user can check it in the book. Never state a benefit that is not in the text.

## 1. Extract

```bash
B=~/.claude/skills/book-insights/scripts
python3 $B/extract.py "BOOK.pdf" --out WORK        # WORK = a new folder in the scratchpad
```

- PDF: text layer via poppler (keeps Arabic in reading order); pages with almost no text are OCR'd
  (tesseract ara+eng, ~1 s/page/core). `--ocr all` if the text layer is garbage (reversed words, boxes, Latin
  mojibake); `--ocr none` to skip OCR.
- EPUB/DOCX/HTML: MarkItDown; markers are `[ق N]` (part N) instead of `[ص N]` (page N). Say so in the output.
- Read `WORK/report.json`, then open 2–3 pages of `WORK/pages.jsonl` from different parts of the book (one OCR'd
  if any). Arabic reversed or broken? Re-run with `--ocr all`. Many `empty_pages`? Tell the user which.
- Book page numbers can differ from PDF page numbers (front matter). Check one page: if the printed number
  differs, say "ص = رقم صفحة ملف PDF" in the output, and give the offset if constant.

## 2. Agree on what to extract (one short question, only if the request is vague)

Default output for "الفوائد": benefits grouped by theme. Other modes the user may want: a chapter-by-chapter
summary, answers to specific questions ("ابحث في الكتاب عن …"), quotes, rulings (أحكام), definitions,
stories/examples, or teaching material (quiz questions). For a search question, skip to step 3 with the question
as the brief, and tell each reader to return "nothing relevant" rather than stretch.

## 3. Read in parallel

Chunks are ~60k chars (~20–40 pages). Launch one subagent (Agent tool, general-purpose) per chunk, up to ~8 at a
time, each in the background; start the next batch as earlier ones finish. Prompt for each:

> Read WORK/chunks/chunk_NNN.md completely (it covers ص A–B of "TITLE"). Extract every genuine benefit (فائدة):
> a lesson, ruling, definition, rule of thumb, striking quote, useful fact or practical advice. Brief from the
> user: BRIEF. Rules: only what the text says, no outside knowledge; the page is the nearest `[ص N]` marker above
> the passage; quote the key words exactly (≤ 25 words); write the benefit itself in clear Arabic (or the book's
> language) in one or two sentences; skip filler, repetition, prefaces and indexes. Write JSON lines to
> WORK/out/chunk_NNN.jsonl, one object per benefit:
> {"page": N, "theme": "short theme", "benefit": "...", "quote": "...", "weight": 1-3}
> (weight 3 = central to the book). Reply with only the count and the 3 strongest benefits.

For a book under ~3 chunks, read the chunks yourself instead.

## 4. Merge

```bash
python3 $B/merge.py WORK --title "TITLE" --out "OUT.docx" [--min-weight 1]
```

`merge.py` drops near-duplicate benefits (keeps the one with the higher weight, earliest page), groups by theme
(themes ordered by first page), writes `WORK/benefits.md` and the RTL Word file. Then read `benefits.md` and
improve it by hand where needed: merge themes that are the same thing under different names (edit the jsonl
`theme` fields and re-run), and write a 5–10 line "أهم الفوائد" opening from the weight-3 items. Do not add
anything not in the jsonl files.

## 5. Check and deliver

- Spot-check 5 benefits against `pages.jsonl`: is the page right, is the quote there? Fix or drop any that fail.
- Send the .docx (SendUserFile). Report: pages read, how many were OCR'd, number of benefits and themes, any empty
  or unreadable pages, and whether ص is the PDF page or the printed page.
