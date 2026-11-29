import json
import os
import queue
import socket
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


class SheetsPoster:
    def __init__(self, webhook_url="", token="", fallback_file="logs/sheets_login_ok_pending.jsonl"):
        self.webhook_url = (webhook_url or "").strip()
        self.token = (token or "").strip()
        self.fallback_path = Path(fallback_file)
        self.fallback_path.parent.mkdir(parents=True, exist_ok=True)

        self.lock = threading.RLock()
        self.queue = queue.Queue()
        self._seen = set()
        self._stop_event = threading.Event()
        self.device_name = os.environ.get("COMPUTERNAME") or socket.gethostname() or "unknown-pc"

        self._load_pending()
        self._thread = threading.Thread(target=self._run, name="SheetsPosterThread", daemon=True)
        self._thread.start()

    def _load_pending(self):
        with self.lock:
            if not self.fallback_path.exists():
                return
            try:
                lines = self.fallback_path.read_text(encoding="utf-8").splitlines()
                self.fallback_path.write_text("", encoding="utf-8")
                for line in lines:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        item = json.loads(line)
                        if str(item.get("status", "login_ok")).lower() == "login_ok":
                            self.queue.put(item)
                    except json.JSONDecodeError:
                        continue
            except OSError:
                pass

    def _save_pending(self, item: dict):
        with self.lock:
            try:
                with self.fallback_path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(item, ensure_ascii=False) + "\n")
            except OSError:
                pass

    def enqueue_login_ok(self, payload: dict):
        if not self.webhook_url or not isinstance(payload, dict):
            return

        status = str(payload.get("status", "login_ok")).strip().lower()
        if status != "login_ok":
            return

        result_val = str(payload.get("result", "")).strip()
        if not result_val:
            return

        copy_item = {
            "token": self.token,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "device": self.device_name,
            "status": "login_ok",
            "university": str(payload.get("university", "")).strip(),
            "cne": str(payload.get("cne", "")).strip(),
            "cni": str(payload.get("cni", "")).strip(),
            "result": result_val,
            "saved_path": str(payload.get("saved_path", "")).strip(),
            "session_token": str(payload.get("session_token", "")).strip(),
        }

        dedup_key = f"{copy_item['university']}|{copy_item['cne']}|{copy_item['result']}".lower()
        with self.lock:
            if dedup_key in self._seen:
                return
            self._seen.add(dedup_key)

        self.queue.put(copy_item)

    def _post_once(self, item: dict) -> bool:
        body = json.dumps(item).encode("utf-8")
        req = urllib.request.Request(
            self.webhook_url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw = resp.read().decode("utf-8", errors="ignore")
                if resp.status in (200, 201, 204):
                    try:
                        parsed = json.loads(raw) if raw else {"ok": True}
                        return bool(parsed.get("ok", True))
                    except ValueError:
                        return True
                return False
        except (urllib.error.URLError, TimeoutError, OSError):
            return False

    def _run(self):
        while not self._stop_event.is_set() or not self.queue.empty():
            try:
                item = self.queue.get(timeout=0.4)
            except queue.Empty:
                continue

            ok = False
            for attempt in range(3):
                if self._post_once(item):
                    ok = True
                    break
                time.sleep(1.5 * (attempt + 1))

            if not ok:
                self._save_pending(item)

            self.queue.task_done()

    def stop(self, timeout: float = 3.0):
        self._stop_event.set()
        deadline = time.time() + timeout
        while not self.queue.empty() and time.time() < deadline:
            time.sleep(0.1)