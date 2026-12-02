"""ElevenLabs text-to-speech for the stage, with on-disk caching.

Each spoken line is synthesized once (cached by voice+text hash) and served to the
browser as an mp3; the browser plays them one at a time (turn-taking). Key at
~/equalitie/elevenlabs.txt (or env ELEVENLABS_API_KEY).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.request

AUDIO_DIR = "/tmp/breakout_audio"

# Chosen voices (easy to change): Adam = Charlie (deep, confident male),
# Eva = Jessica (playful, bright, warm female).
VOICES = {
    "ADAM": "IKne3meq5aSn9XLyUdCD",
    "EVA":  "cgSgspJ2msm6clMCkdW9",
}
MODEL = "eleven_turbo_v2_5"


def _key() -> str:
    k = os.environ.get("ELEVENLABS_API_KEY")
    if k:
        return k
    with open(os.path.expanduser("~/equalitie/elevenlabs.txt")) as f:
        return f.read().strip()


def _clean(text: str) -> str:
    text = re.sub(r"[^\x00-\x7F]+", " ", text)   # drop emoji / non-ASCII
    return re.sub(r"\s+", " ", text).strip()


def scribe(audio_bytes: bytes, filename: str = "mod.webm") -> str:
    """Transcribe moderator speech via ElevenLabs Scribe. Returns text ('' on failure)."""
    import requests
    try:
        r = requests.post("https://api.elevenlabs.io/v1/speech-to-text",
                          headers={"xi-api-key": _key()},
                          data={"model_id": "scribe_v1"},
                          files={"file": (filename, audio_bytes, "application/octet-stream")},
                          timeout=40)
        if r.ok:
            return (r.json().get("text") or "").strip()
    except Exception:
        pass
    return ""


def synth(agent: str, text: str) -> str | None:
    """Synthesize (or reuse cached) speech for `agent`. Returns the mp3 filename
    served under /audio/, or None on failure (the line still shows, just silent)."""
    voice = VOICES.get(agent)
    say = _clean(text)
    if not voice or not say:
        return None
    os.makedirs(AUDIO_DIR, exist_ok=True)
    name = hashlib.sha256(f"{voice}:{say}".encode()).hexdigest()[:16] + ".mp3"
    path = os.path.join(AUDIO_DIR, name)
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return name
    body = json.dumps({"text": say, "model_id": MODEL}).encode()
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=mp3_44100_128",
        data=body, headers={"xi-api-key": _key(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            data = r.read()
        with open(path, "wb") as f:
            f.write(data)
        return name
    except Exception:
        return None
