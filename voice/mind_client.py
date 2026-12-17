"""Client for the mind sidecar: starts it if needed and streams turns over SSE."""

from __future__ import annotations

import http.client
import json
import os
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Iterator

ROOT = Path(__file__).resolve().parent.parent
BRIDGE = ROOT / "mind" / "bundle.mjs"
DEFAULT_PORT = int(os.environ.get("NORA_PORT", "8765"))


class Mind:
    def __init__(self, port: int = DEFAULT_PORT, model: str | None = None, autostart: bool = True):
        self.port = port
        self.model = model
        self.proc: subprocess.Popen | None = None
        self.log_path = ROOT / "state" / "mind.log"
        if autostart and not self.healthy():
            self.start()

    # -- process ------------------------------------------------------------
    def healthy(self) -> dict | None:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health", timeout=0.5) as r:
                return json.loads(r.read().decode())
        except Exception:
            return None

    def start(self) -> None:
        node = shutil.which("node") or "node"
        if not BRIDGE.exists():
            raise RuntimeError(f"mind bundle missing at {BRIDGE}; run ./build.sh first")
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env["NORA_PORT"] = str(self.port)
        if self.model:
            env["NORA_MODEL"] = self.model
        log = open(self.log_path, "ab")
        self.proc = subprocess.Popen(
            [node, str(BRIDGE)], cwd=str(ROOT), env=env,
            stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
        )
        deadline = time.time() + 12
        while time.time() < deadline:
            h = self.healthy()
            if h:
                return
            if self.proc.poll() is not None:
                break
            time.sleep(0.15)
        tail = self.log_path.read_text(errors="ignore")[-600:]
        raise RuntimeError(f"mind sidecar did not start. Log tail:\n{tail}")

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)
            except Exception:
                self.proc.kill()
        self.proc = None

    # -- API ----------------------------------------------------------------
    def health(self) -> dict:
        h = self.healthy()
        if not h:
            raise RuntimeError("mind sidecar is not answering")
        return h

    def reset(self, session: str = "local") -> None:
        body = json.dumps({"id": session}).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/reset", data=body,
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=5):
            pass

    def get_control(self) -> bool:
        """Whether the dashboard wants the microphone open (default true)."""
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/control", timeout=0.8) as r:
            return bool(json.loads(r.read().decode()).get("listening", True))

    def push_log(self, line: str) -> None:
        """Send one app log line to the sidecar so the dashboard Logs panel shows it too."""
        body = json.dumps({"line": line}).encode()
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/log", data=body,
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with urllib.request.urlopen(req, timeout=1.0):
            pass

    def announce_mouth(self, tone: str, prompt: str) -> None:
        """Tell the sidecar what Caramel was handed, so the dashboard can show it."""
        body = json.dumps({"tone": tone, "prompt": prompt}).encode()
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/mouth", data=body,
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with urllib.request.urlopen(req, timeout=1.0):
            pass

    def stream_turn(self, text: str, session: str = "local", timeout: float = 45.0
                    ) -> Iterator[tuple[str, dict]]:
        """POST /turn and yield ('turn'|'bubble'|'meta'|'done', data) as they arrive."""
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        body = json.dumps({"text": text, "id": session}).encode()
        try:
            conn.request("POST", "/turn", body=body, headers={"Content-Type": "application/json"})
            resp = conn.getresponse()
            if resp.status != 200:
                detail = resp.read().decode(errors="ignore")[:300]
                raise RuntimeError(f"mind HTTP {resp.status}: {detail}")
            event = None
            while True:
                raw = resp.readline()
                if not raw:
                    break
                line = raw.decode("utf-8", errors="ignore").rstrip("\r\n")
                if line.startswith("event:"):
                    event = line[6:].strip()
                elif line.startswith("data:"):
                    try:
                        data = json.loads(line[5:].strip())
                    except Exception:
                        data = {}
                    yield (event or "message"), data
                # blank line ends an event; we already yielded on data
        finally:
            try:
                conn.close()
            except Exception:
                pass
