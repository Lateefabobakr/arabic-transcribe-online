"""Record each take of script.json with Gemini TTS -> audio/takes/<take>.wav (24 kHz mono), then re-time the film.

The API key is never read here: the cloud proxy adds the saved network secret for
generativelanguage.googleapis.com. On your own computer, set GEMINI_API_KEY instead.
  python3 gemini_tts.py [--voice Charon]
"""
import argparse, base64, json, os, pathlib, sys, time, urllib.request, wave

P = pathlib.Path(__file__).parent
MODEL = "gemini-2.5-flash-preview-tts"
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
STYLE = ("اقرأ هذه القصة للأطفال بالعربية الفصحى بصوت راوٍ دافئ ومعبّر، بإيقاع هادئ واضح، "
         "مع وقفة قصيرة بعد كل جملة، وحماس عند المغامرة والزئير:\n\n")


def tts(text, voice):
    body = {"contents": [{"parts": [{"text": STYLE + text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
    # no env key: send none, the proxy adds the saved secret as Authorization
    hdr = {"Content-Type": "application/json"}
    if os.environ.get("GEMINI_API_KEY"): hdr["x-goog-api-key"] = os.environ["GEMINI_API_KEY"]
    req = urllib.request.Request(URL, json.dumps(body).encode(), hdr)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                d = json.load(r)
            return base64.b64decode(d["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 503) and attempt < 3:
                time.sleep(10 * (attempt + 1)); continue
            sys.exit(f"Gemini TTS failed: HTTP {e.code} {e.read()[:300]!r}")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--voice", default="Charon"); ap.add_argument("--take", help="record only this take"); a = ap.parse_args()
    script = json.load(open(P / "script.json"))
    out = P / "audio/takes"; out.mkdir(parents=True, exist_ok=True)
    for take in script["takes"]:
        if a.take and take["take"] != a.take: continue
        text = "\n".join(l["spoken"] for l in take["lines"])
        pcm = tts(text, a.voice)                     # 16-bit little-endian PCM, 24 kHz mono
        with wave.open(str(out / f"{take['take']}.wav"), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)
        print(f"{take['take']}: {len(pcm) / 48000:.1f}s")


if __name__ == "__main__":
    main()
