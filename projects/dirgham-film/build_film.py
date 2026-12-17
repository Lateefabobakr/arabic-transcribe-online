"""Storybook render: full-frame illustrations with slow camera moves, crossfades, narration, music and Earshot SFX.

Timing comes from audio/timing.json (build_narration.py), so a new voice re-times the whole film.
  python3 build_film.py            -> out/film.mp4 (picture) + audio/mix.wav (soundtrack)
"""
import json, os, subprocess
from pathlib import Path

P = Path(__file__).parent
T = json.load(open(P / "audio/timing.json"))
SEG = {s["id"]: s for s in T["segments"]}
DUR = T["total_duration"]
FPS, XF = 30, 0.8                                  # crossfade length (s)
IMG = P / "assets/photos"
SFX = P / "audio/sfx"
TMP = P / "out/tmp"; TMP.mkdir(parents=True, exist_ok=True)

# (first line, image, zoom from -> to, focus x,y as fractions)
SHOTS = [(1, "p02", 1.00, 1.12, .5, .5), (2, "p03", 1.10, 1.00, .5, .45), (3, "p04", 1.00, 1.18, .72, .5),
         (4, "sA", 1.00, 1.12, .45, .4), (5, "p06", 1.02, 1.15, .38, .5), (6, "sB", 1.12, 1.00, .5, .5),
         (8, "p08", 1.00, 1.12, .5, .55), (9, "sC", 1.00, 1.15, .5, .55), (11, "sD", 1.05, 1.20, .5, .45),
         (13, "p02", 1.15, 1.00, .5, .5), (14, "p11", 1.10, 1.00, .5, .5)]

def start(i):
    return 0.0 if i == 0 else SEG[SHOTS[i][0]]["start"] - 0.3

def sh(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def render_picture():
    clips = []
    for i, (line, key, z0, z1, fx, fy) in enumerate(SHOTS):
        end = start(i + 1) if i + 1 < len(SHOTS) else DUR
        d = end - start(i) + (XF if i + 1 < len(SHOTS) else 0)
        n = int(round(d * FPS))
        # zoompan on a 2x upscale keeps the motion smooth; eased zoom between z0 and z1
        z = f"{z0}+({z1}-{z0})*(1-cos(PI*on/{n}))/2"
        vf = (f"scale=3840:2160,zoompan=z='{z}':x='(iw-iw/zoom)*{fx}':y='(ih-ih/zoom)*{fy}'"
              f":d={n}:s=1920x1080:fps={FPS},format=yuv420p")
        out = TMP / f"shot{i:02d}.mp4"
        sh(["ffmpeg", "-y", "-loop", "1", "-i", str(IMG / f"{key}.png"), "-vf", vf, "-frames:v", str(n),
            "-c:v", "libx264", "-crf", "16", "-preset", "veryfast", str(out)])
        clips.append((out, d))
    # chain crossfades
    inputs, fc, prev, t = [], [], "0:v", 0.0
    for k, (c, d) in enumerate(clips):
        inputs += ["-i", str(c)]
    for k in range(1, len(clips)):
        t += clips[k - 1][1] - XF
        fc.append(f"[{prev}][{k}:v]xfade=transition=fade:duration={XF}:offset={t:.3f}[v{k}]")
        prev = f"v{k}"
    fc.append(f"[{prev}]fade=t=in:st=0:d=0.8,fade=t=out:st={DUR-1.2:.3f}:d=1.2[vout]")
    sh(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[vout]", "-t", f"{DUR:.3f}",
        "-c:v", "libx264", "-crf", "17", "-preset", "medium", "-pix_fmt", "yuv420p", str(P / "out/film.mp4")])

def W(i, frac):                                   # a moment inside line i, as a fraction of its length
    s = SEG[i]; return s["start"] + frac * s["duration"]

def render_sound():
    L = lambda i: SEG[i]["start"]
    E = lambda i: SEG[i]["end"]
    # (file, at, gain dB, length or None, fade s)
    cues = [("forest", 0, -8, L(2) + 1.5, 1.5), ("fog", L(2) - 0.5, -10, E(3) - L(2) + 1.5, 1.5),
            ("rumble", W(3, 0.85), -10, None, 0), ("hiss", W(5, 0.35), -10, None, 0),
            ("cave", L(8) - 0.3, -12, E(12) - L(8), 1.0), ("roar", W(11, 0.05), -2, None, 0),
            ("rumble", W(11, 0.1), -6, None, 0), ("sparkle", L(13) - 0.2, -10, 6, 1.5),
            ("forest", L(13), -9, DUR - L(13), 2.0)]
    cues += [("whoosh", start(i) + XF / 2 - 0.25, -6, None, 0) for i in range(1, len(SHOTS))]
    inputs = ["-i", str(P / "audio/narration.m4a"), "-stream_loop", "-1", "-i", str(SFX / "music.wav")]
    fc = ["[0:a]aresample=48000,aformat=channel_layouts=stereo,volume=2dB,asplit=2[vo][sc]",
          f"[1:a]aresample=48000,atrim=0:{DUR:.3f},volume=-17dB,afade=t=in:d=0.15,afade=t=out:st={DUR-3:.3f}:d=3[mus0]",
          "[mus0][sc]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=400[mus]"]
    mix = ["[vo]", "[mus]"]
    for k, (name, at, g, ln, fd) in enumerate(cues):
        loop = ["-stream_loop", "-1"] if ln else []
        inputs += [*loop, "-i", str(SFX / f"{name}.wav")]
        chain = f"[{k+2}:a]aresample=48000,volume={g}dB"
        if ln:
            chain += f",atrim=0:{ln:.3f},afade=t=in:d={fd},afade=t=out:st={max(ln-fd,0):.3f}:d={fd}"
        chain += f",adelay={int(max(at,0)*1000)}:all=1[s{k}]"
        fc.append(chain); mix.append(f"[s{k}]")
    fc.append(f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0,atrim=0:{DUR:.3f},"
              "loudnorm=I=-14:TP=-1.5:LRA=9[aout]")
    sh(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[aout]", "-ar", "48000",
        str(P / "audio/mix.wav")])

if __name__ == "__main__":
    render_sound(); print("sound ok")
    render_picture(); print("picture ok")
