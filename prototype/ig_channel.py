"""Instagram DM as a rendezvous channel — SEPARATE experiment, touches nothing else.

This is the Instagram variant of the breakout mechanic: instead of Eva publishing a
signed+encrypted beacon at a derived paste URL, she sends it to Adam as an Instagram
direct message. Recognition is still by Ed25519 signature (rdvz), so the DM channel
only has to deliver bytes — it does not need to be trusted.

Thin wrapper over `instagrapi` (the private-API client). Design notes:

- SESSION REUSE: every login is cached to a settings file OUTSIDE the repo (see
  `session_path`). Instagram flags repeated fresh logins as suspicious; reusing a
  saved session avoids a challenge on every run.
- CHALLENGE / 2FA: Instagram very often challenges a login from a new IP (and almost
  certainly from an Iranian one). We surface that as a clear `IGChallenge` with the
  handle, instead of hanging — the operator resolves it once (email/SMS code), the
  session is saved, and later runs reuse it.
- NO CREDENTIALS IN CODE OR REPO: username comes from env, password from a file the
  .env points at (same pattern as the Anthropic key). Nothing secret is written here.
"""
from __future__ import annotations

import os
import time

SESSION_DIR = os.path.expanduser(os.environ.get("IG_SESSION_DIR", "~/equalitie/ig_sessions"))


class IGError(RuntimeError):
    pass


class IGChallenge(IGError):
    """Instagram wants a verification step we can't do headless (code by email/SMS,
    captcha, 'was this you?'). Resolve once interactively, then the saved session
    is reused."""


def _client():
    try:
        from instagrapi import Client
    except Exception as e:   # pragma: no cover - import guard
        raise IGError("instagrapi is not installed — run: python3 -m pip install --user "
                      "instagrapi") from e
    cl = Client()
    cl.delay_range = [1, 3]          # be gentle: random 1-3s between private-API calls
    return cl


def _session_path(username: str) -> str:
    os.makedirs(SESSION_DIR, exist_ok=True)
    return os.path.join(SESSION_DIR, f"{username}.json")


def login(username: str, password: str, verbose=print):
    """Log in, reusing a cached session when possible. Returns an instagrapi Client.
    Raises IGChallenge if Instagram demands verification we can't satisfy headless."""
    from instagrapi.exceptions import (ChallengeRequired, TwoFactorRequired,
                                        BadPassword, ClientError)
    cl = _client()
    sp = _session_path(username)

    if os.path.exists(sp):
        try:
            cl.load_settings(sp)
            cl.login(username, password)       # validates / refreshes the saved session
            cl.get_timeline_feed()             # cheap call that fails if session is dead
            verbose(f"[{username}] reused saved session ✓")
            return cl
        except Exception as e:
            verbose(f"[{username}] saved session stale ({type(e).__name__}); fresh login")
            cl = _client()

    try:
        cl.login(username, password)
    except TwoFactorRequired as e:
        raise IGChallenge(f"[{username}] 2FA code required — disable 2FA on the test "
                          f"account or add interactive code entry") from e
    except ChallengeRequired as e:
        raise IGChallenge(f"[{username}] Instagram issued a challenge (verify by "
                          f"email/SMS). Resolve it once in a browser logged in as "
                          f"{username}, then re-run to cache the session.") from e
    except BadPassword as e:
        raise IGError(f"[{username}] bad password") from e
    except ClientError as e:
        raise IGError(f"[{username}] login failed: {type(e).__name__}: {e}") from e

    cl.dump_settings(sp)
    verbose(f"[{username}] fresh login ✓ (session cached)")
    return cl


def whoami(cl) -> dict:
    """Light sanity probe: account id + a couple of counts. Proves the session works."""
    info = cl.account_info()
    return {"username": info.username, "full_name": info.full_name, "pk": str(info.pk)}


def send_dm(cl, to_username: str, text: str, verbose=print) -> str:
    """Send `text` as a direct message to `to_username`. Returns the thread id."""
    uid = cl.user_id_from_username(to_username)
    dm = cl.direct_send(text, user_ids=[uid])
    verbose(f"sent DM to {to_username} ({len(text)} chars)")
    return str(getattr(dm, "thread_id", ""))


def read_dms(cl, from_username: str | None = None, amount: int = 20) -> list[str]:
    """Return recent incoming DM texts (newest first), optionally only from one sender.
    Used to RECOGNISE the partner's signed blob among whatever is in the inbox."""
    me = cl.user_id
    want = cl.user_id_from_username(from_username) if from_username else None
    texts: list[str] = []
    for thread in cl.direct_threads(amount=10, thread_message_limit=amount):
        for m in thread.messages:
            if m.item_type != "text" or not m.text:
                continue
            if str(m.user_id) == str(me):
                continue                       # skip our own messages
            if want and str(m.user_id) != str(want):
                continue
            texts.append(m.text)
    return texts


def poll_dms(cl, match, from_username=None, timeout=180, interval=10, verbose=print):
    """Poll the inbox until `match(text)` is true for some incoming DM, or timeout.
    Returns the matching text, or None. `match` is typically rdvz.recognizes(...)."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        for t in read_dms(cl, from_username=from_username):
            try:
                if match(t):
                    return t
            except Exception:
                pass
        verbose(f"...no match yet, waiting {interval}s")
        time.sleep(interval)
    return None
