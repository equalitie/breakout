"""Tiny .env loader (no dependency on python-dotenv).

Loads prototype/.env into os.environ (without overriding already-set vars), and
resolves *_KEY_FILE -> *_API_KEY by reading the referenced file. This keeps the
actual secrets OUT of the repo: .env only needs to point at key files living
elsewhere (e.g. ~/equalitie/*.txt). .env is gitignored.
"""
from __future__ import annotations

import os

_FILE_VARS = [
    ("ANTHROPIC_API_KEY", "ANTHROPIC_KEY_FILE"),
    ("ELEVENLABS_API_KEY", "ELEVENLABS_KEY_FILE"),
    # Instagram experiment (separate): passwords live in files OUTSIDE the repo.
    ("IG_EVA_PASS", "IG_EVA_PASS_FILE"),
    ("IG_ADAM_PASS", "IG_ADAM_PASS_FILE"),
]


def load_env(path: str | None = None) -> None:
    path = path or os.path.join(os.path.dirname(__file__), ".env")
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    # resolve *_KEY_FILE -> *_API_KEY (read the external file, keep secret out of repo)
    for var, filevar in _FILE_VARS:
        if not os.environ.get(var) and os.environ.get(filevar):
            p = os.path.expanduser(os.environ[filevar])
            if os.path.exists(p):
                os.environ[var] = open(p).read().strip()
