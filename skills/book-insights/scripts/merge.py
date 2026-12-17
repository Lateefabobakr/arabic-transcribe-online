"""Merge per-chunk benefits -> benefits.md + RTL .docx.

  python3 merge.py WORK --title "TITLE" --out OUT.docx [--min-weight 1] [--marker ص]

Reads WORK/out/*.jsonl ({"page","theme","benefit","quote","weight"}), drops near-duplicates
(same theme, similar wording: keeps the higher weight, then the earlier page), groups by theme.
"""
import argparse, difflib, json, re, subprocess
from pathlib import Path

DIAC = re.compile(r"[\u064B-\u0652\u0670\u0640]")


def norm(s):
    s = DIAC.sub("", s or "")
    s = re.sub("[إأآ]", "ا", s).replace("ة", "ه").replace("ى", "ي")
    return re.sub(r"\W+", " ", s).strip().lower()


def load(work):
    items = []
    for f in sorted((work / "out").glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            if d.get("benefit"):
                d["page"] = int(d.get("page") or 0); d["weight"] = int(d.get("weight") or 1)
                d["theme"] = (d.get("theme") or "متفرقات").strip()
                items.append(d)
    return items


def dedupe(items, thr=0.82):
    items = sorted(items, key=lambda d: (-d["weight"], d["page"]))
    kept, seen_exact, by_theme = [], set(), {}
    for d in items:
        n = norm(d["benefit"])
        if n in seen_exact:
            continue
        # shortcut: fuzzy match only within a theme, O(n^2) per theme; fine for a few thousand items
        if any(difflib.SequenceMatcher(None, n, o).ratio() >= thr for o in by_theme.get(norm(d["theme"]), [])):
            continue
        seen_exact.add(n); by_theme.setdefault(norm(d["theme"]), []).append(n); kept.append(d)
    return kept


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("work"); ap.add_argument("--title", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--min-weight", type=int, default=1); ap.add_argument("--marker", default=None)
    a = ap.parse_args()
    work = Path(a.work)
    mark = a.marker
    if not mark:
        rep = work / "report.json"
        mark = json.loads(rep.read_text(encoding="utf-8")).get("marker", "ص") if rep.exists() else "ص"
    raw = load(work)
    items = [d for d in dedupe(raw) if d["weight"] >= a.min_weight]
    themes = {}
    for d in sorted(items, key=lambda d: d["page"]):
        themes.setdefault(d["theme"], []).append(d)
    order = sorted(themes, key=lambda t: themes[t][0]["page"])
    md = [f"# فوائد كتاب: {a.title}", "",
          f"عدد الفوائد: {len(items)} في {len(order)} موضوعاً. الرقم بين القوسين = ({mark} رقم الصفحة).", ""]
    for t in order:
        md += [f"## {t}", ""]
        for d in themes[t]:
            star = " ★" if d["weight"] >= 3 else ""
            q = f"\\\n  *«{d['quote'].strip()}»*" if d.get("quote") else ""  # pandoc hard break, quote in italics
            md.append(f"- {d['benefit']}{star} ({mark} {d['page']}){q}")
        md.append("")
    (work / "benefits.md").write_text("\n".join(md), encoding="utf-8")
    subprocess.run(["pandoc", str(work / "benefits.md"), "-o", a.out, "-M", "dir=rtl", "-M", "lang=ar"], check=True)
    print(json.dumps({"read": len(raw), "kept": len(items), "themes": len(order), "md": str(work / "benefits.md"),
                      "docx": a.out}, ensure_ascii=False))


if __name__ == "__main__":
    main()
