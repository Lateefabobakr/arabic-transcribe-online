"""Transcribe audio/video online (ElevenLabs Scribe or Groq Whisper). Standard library only.

python transcribe_online.py <media> [--lang ar] [--provider auto|elevenlabs|groq] [--out DIR]
Writes <name>.txt, <name>.srt, <name>.words.json next to the media (or in --out).
API keys come from ELEVENLABS_API_KEY / GROQ_API_KEY (environment or ./.env). Keys are never printed.
"""
import argparse, json, mimetypes, os, pathlib, subprocess, sys, tempfile, urllib.error, urllib.request, uuid


def load_env():
    cands = [d / ".env" for d in [pathlib.Path.cwd(), *pathlib.Path.cwd().parents]]
    for p in (*cands, pathlib.Path(__file__).resolve().parent.parent / ".env"):
        if p.is_file():
            for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def multipart(fields, file_field, file_path):
    b = uuid.uuid4().hex
    parts = []
    for k, v in fields:
        parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    mime = mimetypes.guess_type(file_path)[0] or "application/octet-stream"
    parts.append((f'--{b}\r\nContent-Disposition: form-data; name="{file_field}"; '
                  f'filename="{pathlib.Path(file_path).name}"\r\nContent-Type: {mime}\r\n\r\n').encode())
    parts.append(pathlib.Path(file_path).read_bytes())
    parts.append(f"\r\n--{b}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={b}"


def post(url, headers, body, ctype):
    req = urllib.request.Request(url, data=body, method="POST", headers={**headers, "Content-Type": ctype,
                                                                       "User-Agent": "transcribe-online/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", "ignore")[:500]
        sys.exit(f"{url.split('/')[2]} returned HTTP {e.code}: {msg}")


def elevenlabs(path, lang):
    fields = [("model_id", "scribe_v3"), ("timestamps_granularity", "word"), ("tag_audio_events", "false")]
    if lang:
        fields.append(("language_code", lang))
    body, ct = multipart(fields, "file", path)
    r = post("https://api.elevenlabs.io/v1/speech-to-text", {"xi-api-key": os.environ["ELEVENLABS_API_KEY"]}, body, ct)
    words = [{"w": w["text"], "start": w.get("start", 0), "end": w.get("end", 0)}
             for w in r.get("words", []) if w.get("type", "word") == "word"]
    return r.get("text", ""), words


def groq(path, lang):
    fields = [("model", "whisper-large-v3"), ("response_format", "verbose_json"),
              ("timestamp_granularities[]", "word"), ("timestamp_granularities[]", "segment")]
    if lang:
        fields.append(("language", lang))
    body, ct = multipart(fields, "file", path)
    r = post("https://api.groq.com/openai/v1/audio/transcriptions",
             {"Authorization": "Bearer " + os.environ["GROQ_API_KEY"]}, body, ct)
    words = [{"w": w["word"], "start": w["start"], "end": w["end"]} for w in r.get("words", [])]
    return r.get("text", ""), words


def ts(t):
    ms = int(round(t * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def cues(words, max_chars=42, max_dur=5.0, gap=0.6):
    out, cur = [], []
    for w in words:
        if cur and (len(" ".join(x["w"].strip() for x in cur + [w])) > max_chars
                    or w["end"] - cur[0]["start"] > max_dur or w["start"] - cur[-1]["end"] > gap):
            out.append(cur); cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("media")
    ap.add_argument("--lang", default="ar")
    ap.add_argument("--provider", default="auto", choices=["auto", "elevenlabs", "groq"])
    ap.add_argument("--out")
    a = ap.parse_args()
    load_env()

    prov = a.provider
    if prov == "auto":
        prov = "elevenlabs" if os.environ.get("ELEVENLABS_API_KEY") else "groq" if os.environ.get("GROQ_API_KEY") else None
    if not prov or not os.environ.get({"elevenlabs": "ELEVENLABS_API_KEY", "groq": "GROQ_API_KEY"}[prov]):
        sys.exit("No API key found. Set ELEVENLABS_API_KEY or GROQ_API_KEY in the environment or in a .env file "
                 "(the user does this; never paste keys into chat).")

    src = pathlib.Path(a.media).resolve()
    if not src.is_file():
        sys.exit(f"File not found: {src}")
    out = pathlib.Path(a.out).resolve() if a.out else src.parent
    out.mkdir(parents=True, exist_ok=True)

    tmp = pathlib.Path(tempfile.mkdtemp()) / (src.stem + ".mp3")
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000",
                        "-b:a", "48k", str(tmp)], capture_output=True, text=True)
    if r.returncode:
        sys.exit("ffmpeg failed: " + r.stderr[-400:])
    if prov == "groq" and tmp.stat().st_size > 24 * 1024 * 1024:
        sys.exit("Audio is over Groq's 25 MB limit even after compression; use ElevenLabs or split the file.")

    print(f"Uploading {tmp.stat().st_size / 1e6:.1f} MB to {prov}...")
    text, words = (elevenlabs if prov == "elevenlabs" else groq)(str(tmp), a.lang)
    tmp.unlink(missing_ok=True)

    stem = out / src.stem
    stem.with_suffix(".txt").write_text(text.strip() + "\n", encoding="utf-8")
    stem.with_suffix(".words.json").write_text(json.dumps(words, ensure_ascii=False, indent=1), encoding="utf-8")
    srt = []
    for i, c in enumerate(cues(words), 1):
        srt += [str(i), f"{ts(c[0]['start'])} --> {ts(c[-1]['end'])}", " ".join(x["w"].strip() for x in c), ""]
    stem.with_suffix(".srt").write_text("\n".join(srt), encoding="utf-8")
    print(f"{len(words)} words. Wrote {stem}.txt / .srt / .words.json")


if __name__ == "__main__":
    main()
