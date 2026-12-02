"""Tiny thread-safe event bus for the live stage.

Agents (running in threads) publish events; the web UI subscribes and streams
them to the browser over SSE. History is replayed to late subscribers so a
viewer who opens the page mid-run still sees everything from the start.
"""
from __future__ import annotations

import itertools
import queue
import threading
import time


class Bus:
    def __init__(self):
        self._subs: list[queue.Queue] = []
        self._history: list[dict] = []
        self._lock = threading.Lock()
        self._ids = itertools.count(1)

    def publish(self, agent: str, kind: str, text: str, meta: dict | None = None):
        ev = {"id": next(self._ids), "agent": agent, "kind": kind,
              "text": text, "meta": meta or {}, "ts": round(time.time(), 3)}
        with self._lock:
            self._history.append(ev)
            subs = list(self._subs)
        for q in subs:
            q.put(ev)
        return ev

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue()
        with self._lock:
            for ev in self._history:   # replay so late joiners catch up
                q.put(ev)
            self._subs.append(q)
        return q

    def unsubscribe(self, q: queue.Queue):
        with self._lock:
            if q in self._subs:
                self._subs.remove(q)

    def reset(self):
        """Clear history and tell every open page to wipe its panels (for Restart)."""
        with self._lock:
            self._history.clear()
        self.publish("SYS", "reset", "")
