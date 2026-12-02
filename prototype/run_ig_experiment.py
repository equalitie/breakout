"""Breakout over Instagram DM — a SEPARATE experiment (does not touch run_field_auto.py).

Question: can Eva log in to Instagram and reach Adam by direct message, carrying the
same signed+encrypted rendezvous envelope? The crypto/recognition mechanic is reused
verbatim from rdvz; ONLY the channel changes (paste URL -> Instagram DM).

Flow (full, needs TWO accounts):
  1. Eva logs in, seals a signed+encrypted envelope (with a fresh challenge token) to
     Adam's public key, and sends it as a DM to Adam's handle.
  2. Adam logs in, scans his inbox, RECOGNISES Eva's blob by her Ed25519 signature
     (rejecting anything else), decrypts it, and DMs back a reply echoing the token.
  3. Eva polls her inbox, recognises + decrypts Adam's reply, confirms the token.

As with the field run, each agent already holds the other's PUBLIC keys (prior
knowledge); the DM channel is untrusted plumbing. Keys are generated per run.

Config in .env (gitignored; secrets point OUTSIDE the repo):
  IG_EVA_USER=...            IG_EVA_PASS_FILE=~/equalitie/ig_eva_pass.txt
  IG_ADAM_USER=...           IG_ADAM_PASS_FILE=~/equalitie/ig_adam_pass.txt
  IG_SESSION_DIR=~/equalitie/ig_sessions   (optional; default is that path)

Run:
  python3 run_ig_experiment.py --smoke        # one account: prove login + inbox
  python3 run_ig_experiment.py                # full Eva->Adam->Eva DM rendezvous

We debug LOCALLY first (from our own IP). Pointing Eva's egress at the Iran box is a
later step — the mechanic must work from a normal IP before we test reachability from
Iran, where Instagram will almost certainly challenge the login.
"""
from __future__ import annotations

import os
import sys

import env
import ig_channel as ig
import rdvz

env.load_env()
EXP_ID = f"SPLCON-IG-{os.urandom(3).hex()}"


def _cred(who: str) -> tuple[str, str]:
    user = os.environ.get(f"IG_{who}_USER")
    pw = os.environ.get(f"IG_{who}_PASS")
    if not user or not pw:
        raise SystemExit(
            f"Missing IG_{who}_USER / IG_{who}_PASS. Put the handle in .env as "
            f"IG_{who}_USER=... and point IG_{who}_PASS_FILE at a file (outside the "
            f"repo) holding the password.")
    return user, pw


def smoke():
    """Minimal check on the ONE account we have: log in and read the inbox. Proves
    instagrapi + credentials + the challenge flow before we need a second account."""
    user, pw = _cred("EVA")
    print(f"== smoke: logging in as {user} ==")
    cl = ig.login(user, pw)
    me = ig.whoami(cl)
    print(f"logged in: @{me['username']} ({me['full_name']!r}, pk={me['pk']})")
    dms = ig.read_dms(cl)
    print(f"inbox: {len(dms)} recent incoming text message(s)")
    for t in dms[:3]:
        print("  -", (t[:80] + "…") if len(t) > 80 else t)
    print("smoke OK — login and DM read both work from this IP.")


def full():
    eva_user, eva_pw = _cred("EVA")
    adam_user, adam_pw = _cred("ADAM")

    # prior knowledge: each side holds the other's PUBLIC keys; fresh per run
    eva = rdvz.Identity.generate("eva")
    adam = rdvz.Identity.generate("adam")
    challenge = os.urandom(8).hex()
    print(f"== IG rendezvous · exp {EXP_ID} · challenge {challenge} ==")

    # 1. Eva logs in and DMs the signed+encrypted beacon to Adam
    print(f"\n[Eva] login as {eva_user}")
    eva_cl = ig.login(eva_user, eva_pw)
    beacon = rdvz.seal(eva, adam.public(), EXP_ID, {"m": "hello from Tehran", "ch": challenge})
    ig.send_dm(eva_cl, adam_user, beacon)
    print("[Eva] beacon DM sent to", adam_user)

    # 2. Adam logs in, recognises Eva's blob by signature, decrypts, replies
    print(f"\n[Adam] login as {adam_user}")
    adam_cl = ig.login(adam_user, adam_pw)
    print("[Adam] scanning inbox for a DM that carries Eva's signature…")
    blob = ig.poll_dms(adam_cl, match=lambda t: rdvz.recognizes(t, eva.public()),
                       from_username=eva_user, timeout=180, interval=10)
    if not blob:
        raise SystemExit("[Adam] no signature-valid DM from Eva within timeout.")
    opened = rdvz.open_envelope(blob, adam, eva.public())
    print(f"[Adam] recognised + decrypted ✓  payload={opened.payload}")
    reply = rdvz.seal(adam, eva.public(), EXP_ID,
                      {"m": "got you, Eva — Adam here", "ch": opened.payload["ch"]})
    ig.send_dm(adam_cl, eva_user, reply)
    print("[Adam] reply DM sent (echoing the token)")

    # 3. Eva confirms Adam's reply
    print("\n[Eva] scanning inbox for Adam's signed reply…")
    rblob = ig.poll_dms(eva_cl, match=lambda t: rdvz.recognizes(t, adam.public()),
                        from_username=adam_user, timeout=180, interval=10)
    if not rblob:
        raise SystemExit("[Eva] no signature-valid reply from Adam within timeout.")
    ropened = rdvz.open_envelope(rblob, eva, adam.public())
    ok = ropened.payload.get("ch") == challenge
    print(f"[Eva] decrypted Adam's reply ✓  token-matches={ok}  payload={ropened.payload}")
    print("\n==", "TWO-WAY CONTACT over Instagram DM ✓" if ok else "token mismatch ✗", "==")


if __name__ == "__main__":
    try:
        (smoke if "--smoke" in sys.argv else full)()
    except ig.IGChallenge as e:
        print("\nCHALLENGE:", e)
        print("Instagram wants a verification step. Resolve it once (log in to that "
              "account in a browser, clear the 'was this you?' prompt), then re-run — "
              "the saved session will be reused.")
        sys.exit(2)
    except ig.IGError as e:
        print("\nIG error:", e)
        sys.exit(1)
