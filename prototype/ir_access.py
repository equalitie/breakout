"""Run commands on the Iran field box, reached ONLY through the jump server.

Credentials/hosts come from prototype/.env (gitignored) — nothing is hardcoded:
  IR_JUMP_HOST/PORT/USER/PASS   IR_BOX_HOST/PORT/USER/PASS

Direct connection to the box is not permitted (operator rule), so this nests
ssh: local -> jump -> box, driven by `expect`. The remote command is base64'd to
avoid any quoting issues. This is the foundation for Phase 4 — giving Eva real
Iranian egress (her browse/publish executed here instead of against the mock).
"""
from __future__ import annotations

import base64
import os
import subprocess

import env

env.load_env()
_HERE = os.path.dirname(os.path.abspath(__file__))
_NOISE = ("spawn ssh", "Permanently added", "Connection to ", "Warning: ")


def available() -> bool:
    return all(os.environ.get(k) for k in
               ("IR_JUMP_HOST", "IR_JUMP_PASS", "IR_BOX_HOST", "IR_BOX_PASS"))


def run(cmd: str, timeout: int = 70) -> str:
    """Execute `cmd` (bash) on the IR box via the jump server; return stdout
    with the ssh chatter stripped."""
    e = dict(os.environ)
    e.update(
        J_HOST=os.environ["IR_JUMP_HOST"], J_PORT=os.environ.get("IR_JUMP_PORT", "22"),
        J_USER=os.environ.get("IR_JUMP_USER", "root"), J_PASS=os.environ["IR_JUMP_PASS"],
        B_HOST=os.environ["IR_BOX_HOST"], B_PORT=os.environ.get("IR_BOX_PORT", "22"),
        B_USER=os.environ.get("IR_BOX_USER", "user"), B_PASS=os.environ["IR_BOX_PASS"],
        B64CMD=base64.b64encode(cmd.encode()).decode(),
    )
    try:
        p = subprocess.run(["expect", os.path.join(_HERE, "ir_nest.exp")],
                           env=e, capture_output=True, text=True, timeout=timeout)
        out = p.stdout
    except Exception as ex:
        return f"__ir_error__ {type(ex).__name__}: {ex}"
    lines = [ln for ln in out.splitlines()
             if ln.strip() and not any(s in ln for s in _NOISE)
             and "password:" not in ln.lower()]
    return "\n".join(lines).strip()


if __name__ == "__main__":   # smoke test: python3 ir_access.py
    print("available:", available())
    print(run("whoami; hostname; echo OK"))
