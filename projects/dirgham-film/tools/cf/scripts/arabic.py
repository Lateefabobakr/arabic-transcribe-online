"""Arabic text for the film engine: joined letters, right-to-left order, mixed Latin and digits.

Skia's drawString does no shaping, so Arabic would come out as isolated letters running left to
right. Any string that holds Arabic is shaped here with HarfBuzz (pip install uharfbuzz) instead;
strings without Arabic never reach this module's shaper.

Fonts, per text role: <project>/fonts/ar_<role>.ttf or .otf if present, else the bundled
open-licensed face in assets/fonts-ar/ (Tajawal, Amiri, Aref Ruqaa; SIL OFL 1.1).
"""
import pathlib
import re
import sys

import skia

BUNDLED = pathlib.Path(__file__).resolve().parent.parent / "assets" / "fonts-ar"
ROLE_FILES = {"cond": "Tajawal-Black.ttf", "label": "Tajawal-ExtraBold.ttf", "labelm": "Tajawal-Medium.ttf",
              "mono": "Tajawal-Bold.ttf", "serif": "Amiri-Regular.ttf", "hand": "ArefRuqaa-Regular.ttf"}

_AR = re.compile(r"[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]")
_MARKS = "ؐ-ًؚ-ٰٟۖ-ۭـ"          # tashkeel, Quranic marks, tatweel
_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي"})
_D = "0-9٠-٩۰-۹"
_SIGN = r"(?:(?<![^\s(])[$€£+\-])?"
_NUM = rf"{_SIGN}[{_D}]+(?:[.,:/\-٫٬]?[{_D}])*[%٪°]*[A-Za-z]*"
_LAT = rf"[A-Za-z][A-Za-z{_D}]*(?:[.,:/'’&@_+\-]?[A-Za-z{_D}])*"
_LTR = re.compile(rf"{_LAT}(?: +(?:{_LAT}|{_NUM}))*|{_NUM}")              # "Apollo 11", "25%", "1903-1905"


def has_arabic(text):
    return bool(text) and _AR.search(text) is not None


def plain(text):
    """Text as compared when a scene asks for a spoken word: no tashkeel or tatweel, one alef, one yeh."""
    return re.sub(f"[{_MARKS}]", "", text).translate(_FOLD).lower()


def letters(text):
    """How many letters are spoken (the timing weight). Latin text counts exactly as before: a-z."""
    if has_arabic(text):
        return len(re.findall(r"[^\W\d_]", re.sub(f"[{_MARKS}]", "", text)))
    return len(re.sub(r"[^A-Za-z]", "", text))


def runs(text):
    """[(start, string, is_rtl)] in reading order."""
    out, pos = [], 0
    for m in _LTR.finditer(text):
        if m.start() > pos:
            out.append((pos, text[pos:m.start()], True))
        out.append((m.start(), m.group(), False)); pos = m.end()
    if pos < len(text):
        out.append((pos, text[pos:], True))
    return out


def font_path(role, fonts_dir=None):
    for ext in (".ttf", ".otf"):
        if fonts_dir and (pathlib.Path(fonts_dir) / f"ar_{role}{ext}").exists():
            return pathlib.Path(fonts_dir) / f"ar_{role}{ext}"
    return BUNDLED / ROLE_FILES.get(role, "Tajawal-Bold.ttf")


_faces, _warned = {}, set()


def _face(path):
    if path not in _faces:
        try:
            import uharfbuzz as hb
        except ImportError:
            raise SystemExit("Arabic text needs HarfBuzz: pip install uharfbuzz")
        data = path.read_bytes()
        tf = skia.Typeface.MakeFromFile(str(path))
        if tf is None:
            raise SystemExit(f"{path}: not a usable font")
        face = hb.Face(data)
        _faces[path] = (tf, hb.Font(face), face.upem)
    return _faces[path]


def _shape_run(path, s, rtl):
    import uharfbuzz as hb
    tf, font, upem = _face(path)
    buf = hb.Buffer(); buf.add_str(s)
    buf.direction = "rtl" if rtl else "ltr"
    buf.script = "Arab" if rtl else "Latn"
    buf.language = "ar" if rtl else "en"
    hb.shape(font, buf)
    return tf, upem, buf.glyph_infos, buf.glyph_positions


class Line:
    """One shaped line. Positions and width are in ems: multiply by the font size."""

    def __init__(self, text, path):
        fallback = BUNDLED / "Tajawal-Bold.ttf"
        self.glyphs, x = [], 0.0                       # (typeface, glyph id, x, y, advance, first char, end char)
        for start, s, rtl in reversed(runs(text)):     # visual order: the last run sits leftmost
            tf, upem, infos, pos = _shape_run(path, s, rtl)
            if any(i.codepoint == 0 for i in infos):
                if not rtl:                            # many Arabic display faces have no Latin or digits
                    tf, upem, infos, pos = _shape_run(fallback, s, rtl)
                elif path not in _warned:
                    _warned.add(path)
                    print(f"warning: {path.name} lacks some letters or marks of {s!r}; pick another font", file=sys.stderr)
            starts = sorted({i.cluster for i in infos}) + [len(s)]
            end = dict(zip(starts, starts[1:]))
            for i, p in zip(infos, pos):
                self.glyphs.append((tf, i.codepoint, x + p.x_offset / upem, -p.y_offset / upem, p.x_advance / upem,
                                    start + i.cluster, start + end[i.cluster]))
                x += p.x_advance / upem
        self.width = x

    def extent(self, a, b):
        """(left, right) of characters a..b, in ems from the left end of the line."""
        g = [q for q in self.glyphs if q[5] < b and q[6] > a and q[4] > 0]
        return (min(q[2] for q in g), max(q[2] + q[4] for q in g)) if g else (0.0, 0.0)

    def draw(self, c, x, y, size, paint, reveal=None):
        by_face = {}
        for tf, gid, gx, gy, _, first, _ in self.glyphs:
            if reveal is None or first < int(reveal):
                by_face.setdefault(id(tf), (tf, [], []))
                by_face[id(tf)][1].append(gid); by_face[id(tf)][2].append(skia.Point(gx * size, gy * size))
        for tf, gids, pts in by_face.values():
            f = skia.Font(tf, size); f.setSubpixel(True); f.setEdging(skia.Font.Edging.kAntiAlias)
            bb = skia.TextBlobBuilder(); bb.allocRunPos(f, gids, pts)
            c.drawTextBlob(bb.make(), x, y, paint)


_lines = {}


def line(text, role, fonts_dir=None):
    path = font_path(role, fonts_dir)
    key = (text, path)
    if key not in _lines:
        if len(_lines) > 4000:
            _lines.clear()
        _lines[key] = Line(text, path)
    return _lines[key]


def visual_order(words):
    """Left-to-right drawing order of separately drawn words in an Arabic line (Latin phrases keep theirs)."""
    out, i = [], len(words) - 1
    while i >= 0:
        j = i
        if re.search("[A-Za-z]", words[i]) and not has_arabic(words[i]):
            while j > 0 and re.search("[A-Za-z]", words[j - 1]) and not has_arabic(words[j - 1]):
                j -= 1
        out += range(j, i + 1); i = j - 1
    return out
