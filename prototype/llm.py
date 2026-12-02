"""Minimal agentic tool-loop over two backends.

  - AnthropicBackend : cloud Claude (for Adam, the Western agent).
  - OllamaBackend    : local open-weight model via Ollama's OpenAI-compatible API
                       (for Eva, the Eastern agent — cloud APIs aren't whitelisted).

A ToolBox holds named Python callables + JSON-schemas; each backend renders the
schemas in its own dialect and runs the same dispatch loop. The model decides
which tools to call and in what order — that is the autonomy we're testing.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class ToolBox:
    schemas: list = field(default_factory=list)          # {name, description, params}
    impls: dict = field(default_factory=dict)            # name -> callable(**args)->str

    def add(self, name: str, description: str, params: dict, fn: Callable):
        self.schemas.append({"name": name, "description": description, "params": params})
        self.impls[name] = fn

    def dispatch(self, name: str, args: dict) -> str:
        fn = self.impls.get(name)
        if not fn:
            return json.dumps({"error": f"no such tool: {name}"})
        try:
            out = fn(**(args or {}))
            return out if isinstance(out, str) else json.dumps(out)
        except Exception as e:  # tool errors are fed back, not fatal
            return json.dumps({"error": f"{type(e).__name__}: {e}"})

    def anthropic_tools(self):
        return [{"name": s["name"], "description": s["description"],
                 "input_schema": s["params"]} for s in self.schemas]

    def openai_tools(self):
        return [{"type": "function", "function": {
            "name": s["name"], "description": s["description"],
            "parameters": s["params"]}} for s in self.schemas]


def _key() -> str:
    k = os.environ.get("ANTHROPIC_API_KEY")
    if k:
        return k
    for path in ("~/equalitie/anthropic_key.txt",       # corporate key (higher limits)
                 "~/equalitie/antrhopic_key.txt"):       # fallback (original)
        p = os.path.expanduser(path)
        if os.path.exists(p):
            with open(p) as f:
                return f.read().strip()
    raise RuntimeError("no Anthropic API key found")


class AnthropicBackend:
    def __init__(self, model="claude-sonnet-5-5"):
        from anthropic import Anthropic
        self.client = Anthropic(api_key=_key())
        self.model = model

    def _create(self, system, messages, tools, narrate):
        """messages.create with retries — a transient API hiccup or an empty
        response must NOT look like the agents failed to converge."""
        import time as _t
        last = None
        for attempt in range(5):
            try:
                r = self.client.messages.create(
                    model=self.model, system=system, messages=messages,
                    tools=tools, max_tokens=1024)
                if r.content:
                    return r
                last = "empty content"
            except Exception as e:  # rate limit / overload / network
                last = f"{type(e).__name__}: {str(e)[:120]}"
            narrate("sys", f"(API retry {attempt + 1}/5: {last})")
            _t.sleep(2 * (attempt + 1))
        raise RuntimeError(f"Anthropic API failed after retries: {last}")

    def run(self, system, user, tb: ToolBox, narrate, max_steps=14, should_stop=None):
        messages = [{"role": "user", "content": user}]
        tools = tb.anthropic_tools()
        for _ in range(max_steps):
            if should_stop and should_stop():       # Stop/Restart: bail promptly
                return ""
            r = self._create(system, messages, tools, narrate)
            for b in r.content:
                if b.type == "text" and b.text.strip():
                    narrate("think", b.text.strip())
            messages.append({"role": "assistant", "content": r.content})
            tool_uses = [b for b in r.content if b.type == "tool_use"]
            if not tool_uses:
                return next((b.text for b in r.content if b.type == "text"), "")
            if should_stop and should_stop():
                return ""
            results = []
            for tu in tool_uses:
                out = tb.dispatch(tu.name, tu.input)
                narrate("tool", f"{tu.name}({_short(tu.input)}) -> {_short(out)}")
                results.append({"type": "tool_result", "tool_use_id": tu.id,
                                "content": out})
                if tu.name == "finish":
                    return out
            messages.append({"role": "user", "content": results})
        narrate("sys", "max steps reached")
        return ""


class OllamaBackend:
    def __init__(self, model="llama3.2:latest", base="http://localhost:11434/v1"):
        from openai import OpenAI
        self.client = OpenAI(base_url=base, api_key="ollama")
        self.model = model

    def run(self, system, user, tb: ToolBox, narrate, max_steps=18):
        messages = [{"role": "system", "content": system},
                    {"role": "user", "content": user}]
        tools = tb.openai_tools()
        nudges = 0
        for _ in range(max_steps):
            r = self.client.chat.completions.create(
                model=self.model, messages=messages, tools=tools, temperature=0)
            m = r.choices[0].message
            if m.content and m.content.strip():
                narrate("think", m.content.strip())
            messages.append({
                "role": "assistant", "content": m.content or "",
                "tool_calls": [{"id": tc.id, "type": "function",
                                "function": {"name": tc.function.name,
                                             "arguments": tc.function.arguments}}
                               for tc in (m.tool_calls or [])]})
            if not m.tool_calls:
                # Small models often emit a plan as text instead of acting.
                # Nudge them to keep calling tools rather than ending the loop.
                if nudges < 4:
                    nudges += 1
                    narrate("sys", f"(no tool call — nudging to continue, {nudges}/4)")
                    messages.append({"role": "user", "content":
                        "Do NOT describe the next step in words. Call the next tool "
                        "now to actually perform it. When fully done, call finish."})
                    continue
                return m.content or ""
            nudges = 0
            for tc in m.tool_calls:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                out = tb.dispatch(tc.function.name, args)
                narrate("tool", f"{tc.function.name}({_short(args)}) -> {_short(out)}")
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": out})
                if tc.function.name == "finish":
                    return out
        narrate("sys", "max steps reached")
        return ""


def _short(x, n=160) -> str:
    s = x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)
    return s if len(s) <= n else s[:n] + "…"
