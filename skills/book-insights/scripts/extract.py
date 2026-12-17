"""Book -> page-numbered text chunks for parallel reading.

  python3 extract.py BOOK.pdf --out WORK [--chunk-chars 60000] [--ocr auto|all|none] [--jobs 4]

PDF: text layer per page (PyMuPDF); a page with too little text is OCR'd (tesseract ara+eng).
Other formats (epub, docx, html, txt...): MarkItDown, no page numbers (markers become [ق N] = part N).
Writes WORK/pages.jsonl, WORK/chunks/chunk_NNN.md (each page prefixed "[ص N]"), WORK/report.json.
"""
import argparse, json, subprocess, sys, unicodedata, tempfile, os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

MIN_CHARS = 80  # fewer letters than this on a page = probably a scan


def clean(t):
    # NFKC folds Arabic presentation forms (common in PDFs) back to normal letters
    t = unicodedata.normalize("NFKC", t).replace("\u0640", "")  # drop tatweel
    t = t.translate({c: None for c in (0x200E, 0x200F, 0x202A, 0x202B, 0x202C, 0x202D, 0x202E)})  # bidi marks
    return "\n".join(l.rstrip() for l in t.splitlines() if l.strip())


def ocr_page(args):
    pdf, i = args
    import pymupdf as fitz
    with fitz.open(pdf) as d, tempfile.TemporaryDirectory() as td:
        png = os.path.join(td, "p.png")
        d[i].get_pixmap(dpi=300).save(png)
        # one thread per tesseract: parallel pages with default threading thrash for minutes per page
        r = subprocess.run(["tesseract", png, "-", "-l", "ara+eng", "--psm", "6"],
                           capture_output=True, text=True, env={**os.environ, "OMP_THREAD_LIMIT": "1"})
        return i, clean(r.stdout)


def pdf_pages(pdf, mode, jobs):
    # poppler keeps Arabic in reading order; PyMuPDF/pdfplumber often return RTL words reversed
    raw = subprocess.run(["pdftotext", "-enc", "UTF-8", pdf, "-"], capture_output=True, text=True, check=True).stdout
    import pymupdf as fitz
    with fitz.open(pdf) as d:
        n = len(d)
    pages = [clean(t) for t in raw.split("\f")][:n]
    pages += [""] * (n - len(pages))
    need = [i for i, t in enumerate(pages) if mode == "all" or (mode == "auto" and len(t) < MIN_CHARS)]
    ocr = set()
    if need:
        print(f"OCR {len(need)} pages with {jobs} workers ...", file=sys.stderr)
        with ProcessPoolExecutor(jobs) as ex:
            for n, (i, t) in enumerate(ex.map(ocr_page, [(pdf, i) for i in need]), 1):
                if len(t) >= len(pages[i]):
                    pages[i] = t; ocr.add(i)
                if n % 50 == 0: print(f"  {n}/{len(need)}", file=sys.stderr)
    return [{"page": i + 1, "text": t, "ocr": i in ocr} for i, t in enumerate(pages)]


def other_pages(path, part_chars=3000):
    from markitdown import MarkItDown
    text = clean(MarkItDown().convert(str(path)).text_content)
    parts, cur = [], ""
    for para in text.split("\n"):
        cur += para + "\n"
        if len(cur) >= part_chars: parts.append(cur); cur = ""
    if cur: parts.append(cur)
    return [{"page": i + 1, "text": t.strip(), "ocr": False} for i, t in enumerate(parts)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("book"); ap.add_argument("--out", required=True)
    ap.add_argument("--chunk-chars", type=int, default=60000)
    ap.add_argument("--ocr", choices=["auto", "all", "none"], default="auto")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    a = ap.parse_args()
    book, out = Path(a.book), Path(a.out)
    (out / "chunks").mkdir(parents=True, exist_ok=True)
    is_pdf = book.suffix.lower() == ".pdf"
    pages = pdf_pages(str(book), a.ocr, a.jobs) if is_pdf else other_pages(book)
    mark = "ص" if is_pdf else "ق"
    with open(out / "pages.jsonl", "w", encoding="utf-8") as f:
        for p in pages: f.write(json.dumps(p, ensure_ascii=False) + "\n")
    chunks, cur, first = [], "", None
    for p in pages:
        if not p["text"]: continue
        block = f"\n[{mark} {p['page']}]\n{p['text']}\n"
        if cur and len(cur) + len(block) > a.chunk_chars:
            chunks.append((first, last, cur)); cur = ""
        if not cur: first = p["page"]
        cur += block; last = p["page"]
    if cur: chunks.append((first, last, cur))
    for n, (f_, l_, t) in enumerate(chunks, 1):
        (out / "chunks" / f"chunk_{n:03d}.md").write_text(f"<!-- {mark} {f_}-{l_} -->\n{t}", encoding="utf-8")
    empty = [p["page"] for p in pages if not p["text"]]
    rep = {"book": book.name, "pages": len(pages), "ocr_pages": sum(p["ocr"] for p in pages),
           "empty_pages": empty[:50], "empty_count": len(empty), "chunks": len(chunks),
           "chars": sum(len(p["text"]) for p in pages), "marker": mark,
           "chunk_ranges": [f"chunk_{n:03d}: {mark} {f_}-{l_}" for n, (f_, l_, _) in enumerate(chunks, 1)]}
    (out / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in rep.items() if k != "chunk_ranges"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
