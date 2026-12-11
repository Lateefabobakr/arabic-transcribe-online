---
name: arabic-transcribe-online
description: Transcribe Arabic (any dialect - Iraqi, Gulf, Egyptian, Levantine) or other speech from a local audio/video file or a YouTube link using an ONLINE service (ElevenLabs Scribe, or Groq Whisper as a fallback), with nothing heavy installed locally. Produces .txt, .srt and .words.json (word timestamps) ready for rewriting the script, captions, and timing After Effects / Premiere edits. Use whenever the user wants a voiceover, video or YouTube clip transcribed, subtitled, or turned into a script to rewrite in another dialect.
---

# Online Arabic transcription (no local model)

Speech is sent to an online API; only ffmpeg (already used for media work) and Python's standard
library run locally. Nothing large is downloaded.

## 1. Key (the user sets it, never you)
The script reads `ELEVENLABS_API_KEY` (preferred) or `GROQ_API_KEY` from the environment, or from a
`.env` file in the current folder. Never ask the user to paste a key into the chat, never print,
echo, or log a key, and never type one into any field. If no key is found:
- ElevenLabs: run `npx -y @elevenlabs/cli@latest onboard init` in the project folder (it signs the
  user in and stores a key; see the `elevenlabs-onboarding` / `elevenlabs-setup-api-key` skills), or
  tell the user to put `ELEVENLABS_API_KEY=...` in a `.env` file themselves.
- Groq (free tier, weaker on dialects): user creates a key at console.groq.com and puts
  `GROQ_API_KEY=...` in `.env`.

## 2. Get the audio
YouTube link: `python -m yt_dlp -x --audio-format mp3 -o "voice.%(ext)s" <url>`
(only for content the user has the right to use).

## 3. Transcribe
```
python "<this skill folder>/scripts/transcribe_online.py" <file> [--lang ar] [--provider auto|elevenlabs|groq] [--out DIR]
```
- Compresses to mono 16 kHz MP3 first (fast upload, fits Groq's 25 MB limit).
- Writes `<name>.txt`, `<name>.srt`, `<name>.words.json` (`[{"w","start","end"}]`, seconds).
- `--lang ar` covers all Arabic dialects; omit for auto-detect.

## 4. After transcribing
Read the `.txt` yourself. Dialect conversion (e.g. Iraqi -> Egyptian), fact-checking and fixing
errors, and splitting into scenes are your job, not the API's. Keep `.words.json` for timing:
map each rewritten line back to the original timestamps when building the edit.
