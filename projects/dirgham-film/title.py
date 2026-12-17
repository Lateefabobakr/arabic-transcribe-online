"""Title card overlay (transparent PNG) + bigger 'clean' captions, then the final render.
  python3 title.py   -> out/dirgham_final.mp4
"""
import pathlib, subprocess, sys
import skia

SK = pathlib.Path("/root/.claude/plugins/synced/083181c6-1e4e-4e65-bf7c-481a1180248a_32bb197b-b983-441b-b8ef-eb46e7aed8b9/cinematic-film/skills/cinematic-film/scripts")
sys.path.insert(0, str(SK))
from arabic import BUNDLED, Line   # noqa: E402

P = pathlib.Path(__file__).parent
W, H = 1920, 1080


def centered(cv, text, font, size, y, rgb, blur=None, a=1.0):
    ln = Line(text, BUNDLED / font)
    p = skia.Paint(AntiAlias=True, Color=skia.Color4f(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255, a))
    if blur:
        p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, blur))
    ln.draw(cv, W / 2 - ln.width * size / 2, y, size, p)


def make_title_png(out):
    surf = skia.Surface(W, H)
    cv = surf.getCanvas(); cv.clear(skia.ColorTRANSPARENT)
    # soft dark vignette behind the type so it reads on the bright forest
    g = skia.GradientShader.MakeRadial(skia.Point(W / 2, H * 0.42), W * 0.42,
                                       [skia.Color(0, 0, 0, 150), skia.Color(0, 0, 0, 0)])
    gp = skia.Paint(); gp.setShader(g); cv.drawRect(skia.Rect.MakeWH(W, H), gp)
    for dy, rgb, blur, a in ((10, (40, 20, 0), 14, 0.9), (0, (255, 214, 92), None, 1.0)):
        centered(cv, "ضرغام وسام", "Tajawal-Black.ttf", 230, H * 0.46 + dy, rgb, blur, a)
    centered(cv, "مغامرة في غابة السعادة", "Tajawal-Bold.ttf", 78, H * 0.58 + 4, (0, 0, 0), 8, 0.85)
    centered(cv, "مغامرة في غابة السعادة", "Tajawal-Bold.ttf", 78, H * 0.58, (255, 250, 238))
    surf.makeImageSnapshot().save(str(out), skia.kPNG)


if __name__ == "__main__":
    png = P / "out/title.png"; make_title_png(png)
    # title on 0.2-4.6 s, fades 0.6 s in / 0.8 s out, over the opening shot
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(P / "out/film.mp4"), "-loop", "1", "-t", "4.6", "-i", str(png),
                    "-filter_complex", "[1:v]format=rgba,fade=t=in:st=0.2:d=0.6:alpha=1,fade=t=out:st=3.8:d=0.8:alpha=1[t];"
                    "[0:v][t]overlay=0:0:eof_action=pass,format=yuv420p[v]",
                    "-map", "[v]", "-c:v", "libx264", "-crf", "17", "-preset", "medium", str(P / "out/film_title.mp4")], check=True)
    # bigger captions: tools/cf is a copy of the skill's scripts with the 'clean' size 52 -> 76 (workers are spawned,
    # so an in-memory patch would not reach them)
    subprocess.run([sys.executable, str(P / "tools/cf/scripts/burn_captions.py"), "--project", ".", "--video", "out/film_title.mp4",
                    "--audio", "audio/mix.m4a", "--style", "clean", "--out", "out/dirgham_final.mp4"], cwd=P, check=True)
