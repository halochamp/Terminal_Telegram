"""Platform-agnostic Telegram <-> Terminal bridge loop."""
from __future__ import annotations

import datetime
import pathlib
import re
import tempfile
import time

from .backends import TerminalBackend, create_backend
from .config import BridgeConfig
from .media_buffer import MediaGroupBuffer
from .security import CutoutGate, PASSCODE_PATTERN, PasscodeGate
from .telegram_api import TelegramClient

COMMANDS = [
    ("screenshot", "Capture and send a screenshot of the main display"),
    ("focus", "Focus the configured terminal window and send a screenshot"),
    ("usage", "Send /usage to the CLI, screenshot the overlay, then press Esc"),
    ("remote_control", "Send /remote-control to the CLI and send a screenshot"),
    ("enter", "Press physical Enter in the terminal and send a screenshot"),
    ("esc", "Press physical Esc in the terminal and send a screenshot"),
]
TO_CLI = {"usage": "/usage", "remote_control": "/remote-control"}


def extract_attachment(msg: dict) -> dict | None:
    if msg.get("photo"):
        return {"id": msg["photo"][-1]["file_id"], "name": "photo.jpg"}
    if msg.get("document"):
        doc = msg["document"]
        return {"id": doc["file_id"], "name": doc.get("file_name") or "file"}
    if msg.get("video"):
        vid = msg["video"]
        return {"id": vid["file_id"], "name": vid.get("file_name") or "video.mp4"}
    if msg.get("audio"):
        aud = msg["audio"]
        return {"id": aud["file_id"], "name": aud.get("file_name") or "audio.mp3"}
    if msg.get("voice"):
        return {"id": msg["voice"]["file_id"], "name": "voice.ogg"}
    if msg.get("animation"):
        ani = msg["animation"]
        return {"id": ani["file_id"], "name": ani.get("file_name") or "animation.mp4"}
    return None


class TerminalTelegramBridge:
    """Connects one private Telegram owner chat to a local TerminalBackend."""

    def __init__(
        self,
        cfg: BridgeConfig,
        *,
        client: TelegramClient | None = None,
        backend: TerminalBackend | None = None,
        transcript_paths: list[pathlib.Path] | None = None,
    ) -> None:
        self.cfg = cfg
        self.owner_chat_id = cfg.require_chat_id()
        self.client = client or TelegramClient(cfg.load_bot_token(), self.owner_chat_id)
        self.backend = backend or create_backend(cfg)
        self.cutout = CutoutGate(cfg.cutout_file)
        self.gate = PasscodeGate(
            enabled=cfg.passcode_enabled,
            idle_s=cfg.passcode_idle_seconds,
            load_hash=cfg.load_passcode_hash,
        )
        self.groups = MediaGroupBuffer()
        self._transcript_paths = transcript_paths
        self.cfg.state_dir.mkdir(parents=True, exist_ok=True)
        self.cfg.inbox_dir.mkdir(parents=True, exist_ok=True)

    def log(self, msg: str) -> None:
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"{ts} {msg}\n"
        try:
            with open(self.cfg.log_file, "a", encoding="utf-8") as fh:
                fh.write(line)
        except OSError:
            pass

    def ack(self, text: str) -> None:
        for attempt in (1, 2, 3):
            if self.client.send_text(text, markdown=False):
                return
            self.log(f"ack attempt {attempt} failed")
            time.sleep(1.5)

    def clean_inbox(self, max_age_s: float = 172_800.0) -> None:
        cutoff = time.time() - max_age_s
        for p in self.cfg.inbox_dir.iterdir():
            try:
                if p.is_file() and p.stat().st_mtime < cutoff:
                    p.unlink()
            except OSError:
                pass

    def _candidate_transcripts(self) -> list[pathlib.Path]:
        if self._transcript_paths is not None:
            return list(self._transcript_paths)
        home = pathlib.Path.home()
        paths = list((home / ".claude" / "projects").glob("*/*.jsonl"))
        agy = home / ".gemini" / "antigravity-cli" / "history.jsonl"
        if agy.is_file():
            paths.append(agy)
        return paths

    def confirmed(self, marker: str, since: float, wait: float = 15.0) -> bool:
        """True once Claude Code or Antigravity CLI records `marker` in its local transcript."""
        deadline = time.time() + wait
        needle = marker.encode("utf-8")
        while time.time() < deadline:
            for f in self._candidate_transcripts():
                try:
                    st = f.stat()
                    if st.st_mtime < since:
                        continue
                    with open(f, "rb") as fh:
                        fh.seek(max(0, st.st_size - 300_000))
                        if needle in fh.read():
                            return True
                except OSError:
                    pass
            time.sleep(1.0)
        return False

    def take_screenshot(self) -> str:
        with tempfile.TemporaryDirectory(prefix="ttg_shot_") as td:
            dest = pathlib.Path(td) / "screen.png"
            err = self.backend.screenshot(dest)
            if err:
                return err
            if not self.client.send_file(dest):
                return "Failed to upload screenshot to Telegram."
        return ""

    def run_command(self, name: str) -> str:
        if name == "screenshot":
            return self.take_screenshot()
        if name == "focus":
            st = self.backend.focus()
            if st != "ok":
                return self._error_for_state(st)
            time.sleep(0.8)
            return self.take_screenshot()
        if name in ("enter", "esc"):
            st = self.backend.press_key(name, activate=True)
            if st != "ok":
                return self._error_for_state(st)
            time.sleep(1.0)
            return self.take_screenshot()
        cli_cmd = TO_CLI.get(name)
        if not cli_cmd:
            return ""
        st = self.backend.inject(cli_cmd)
        if st != "pasted":
            return self._error_for_state(st)
        time.sleep(3.0)
        if name == "usage":
            try:
                err = self.take_screenshot()
            finally:
                self.backend.press_key("esc", activate=False)
            return err
        return self.take_screenshot()

    def _error_for_state(self, state: str) -> str:
        if state == "not_front":
            return f"Could not focus {self.backend.name} (window closed, minimized, or screen locked) ❌"
        return f"Could not control keyboard for {self.backend.name} (check OS permissions) ❌"

    def _cutout_blocked(self) -> bool:
        if self.cutout.is_enabled():
            return False
        self.log("blocked by cutout file")
        if self.cutout.notice_due(time.time()):
            self.client.send_text("🔴 Bridge is OFF (cutout switch disabled). Message not forwarded.", markdown=False)
        return True

    def _passcode_blocked(self, msg: dict) -> bool:
        now = time.monotonic()
        st = self.gate.state(now)
        if st == "open":
            self.gate.touch(now)
            return False
        text = (msg.get("text") or "").strip()
        msg_id = msg.get("message_id")
        if st == "lockout":
            self.ack(f"🔒 Too many wrong passcodes. Locked for {self.gate.lockout_minutes(now)} min.")
            return True
        if PASSCODE_PATTERN.fullmatch(text):
            if msg_id:
                self.client.delete_message(msg_id)
            res = self.gate.try_code(text, now)
            if res == "ok":
                self.gate.touch(now)
                self.ack("🔓 Unlocked. Ready to forward messages.")
                return True
            if res == "lockout":
                self.ack(f"🔒 Locked out for {self.gate.lockout_minutes(now)} min.")
                return True
            if res == "unset":
                self.ack("🔒 Passcode enabled but no hash configured. Run `terminal-telegram set-passcode`.")
                return True
            self.ack(f"❌ Wrong passcode ({self.gate.tries_left()} tries left).")
            return True
        self.ack("🔒 Bridge is locked. Reply with your passcode to unlock.")
        return True

    def build_prompt(self, update_id: int, text: str, files: list[str]) -> tuple[str, str]:
        line = " ".join(text.split())[: self.cfg.max_text_length]
        if files:
            line = f"{line} [attached: {' '.join(files)}]".strip()
        tag = f"#{update_id % 100000}"
        marker = f"{self.cfg.channel_label} {tag}]"
        hint = f' (reply via {self.cfg.reply_command}: {self.cfg.reply_command} "message")'
        prompt = f"[{self.cfg.channel_label} {tag}] {line}{hint}"
        return prompt, marker

    def deliver(self, update_id: int, text: str, files: list[str], msg_date: float) -> str:
        if not self.cutout.is_enabled():
            self.log(f"update {update_id} dropped by cutout")
            return "cutout"
        if msg_date and time.time() - msg_date > self.cfg.max_age_seconds:
            self.client.send_text(
                f"Message is older than {self.cfg.max_age_seconds}s; skipped. Please resend.",
                markdown=False,
            )
            return "expired"
        prompt, marker = self.build_prompt(update_id, text, files)
        t0 = time.time()
        state = self.backend.inject(prompt)
        got = state == "pasted" and self.confirmed(marker, t0)
        self.log(f"update {update_id} files={len(files)} state={state} confirmed={got}")
        if state == "pasted":
            self.ack(
                f"Delivered to {self.backend.name} ✅"
                if got
                else f"Pasted into {self.backend.name} (CLI transcript not confirmed yet) ❓"
            )
        else:
            self.ack(self._error_for_state(state))
        return state

    def handle_update(self, u: dict) -> None:
        m = u.get("message") or {}
        if str((m.get("chat") or {}).get("id")) != self.owner_chat_id:
            self.log("ignored update from non-owner chat")
            return
        if self._cutout_blocked():
            return
        if self._passcode_blocked(m):
            return

        text = (m.get("text") or m.get("caption") or "").strip()
        att = extract_attachment(m)
        mgid = m.get("media_group_id")
        files: list[str] = []

        if att:
            safe_name = re.sub(r"[^\w.\-]", "_", att["name"])[-80:] or "file"
            dest = self.cfg.inbox_dir / f"{datetime.datetime.now():%Y%m%d-%H%M%S}-{u['update_id']}-{safe_name}"
            downloaded = self.client.download(att["id"], dest)
            if mgid:
                self.groups.add(
                    str(mgid),
                    update_id=u["update_id"],
                    date=m.get("date", 0),
                    caption=text,
                    path=str(dest) if downloaded else None,
                )
                return
            if downloaded:
                files.append(str(dest))
            else:
                self.client.send_text("Failed to download attachment (>20 MB or Telegram error).", markdown=False)
                return

        if (not text and not files) or text == "/start":
            self.client.send_text(
                f"Ready. Messages, photos, and files will be forwarded to {self.backend.name}.",
                markdown=False,
            )
            return

        cmd = text.split()[0].split("@")[0].lower().lstrip("/") if text.startswith("/") and not files else ""
        if cmd in dict(COMMANDS):
            if m.get("date") and time.time() - m["date"] > self.cfg.max_age_seconds:
                self.ack(f"Command is older than {self.cfg.max_age_seconds}s; skipped.")
            else:
                err = self.run_command(cmd)
                self.log(f"command /{cmd}")
                if err:
                    self.ack(err)
            return

        self.deliver(u["update_id"], text, files, m.get("date", 0))

    def flush_albums(self) -> None:
        for batch in self.groups.pop_ready():
            if batch["files"] or batch["text"]:
                self.deliver(batch["update_id"], batch["text"], batch["files"], batch["date"])
            else:
                self.client.send_text("Failed to download album attachments (>20 MB).", markdown=False)

    def run_forever(self) -> None:
        off = int(self.cfg.offset_file.read_text(encoding="utf-8")) if self.cfg.offset_file.is_file() else 0
        self.log(f"bridge up backend={self.backend.name} offset={off}")
        self.client.api("setMyCommands", {"commands": [{"command": n, "description": d} for n, d in COMMANDS]})
        if self.gate.enabled:
            self.client.send_text("🔒 Bridge started (locked). Reply with your passcode to unlock.", markdown=False)

        while True:
            self.clean_inbox()
            if self.gate.consume_lock_notice(time.monotonic()):
                self.client.send_text("🔒 Bridge auto-locked after inactivity.", markdown=False)
            poll_timeout = 1 if self.groups.has_pending() else 50
            res = self.client.api(
                "getUpdates",
                {"offset": off, "timeout": poll_timeout, "allowed_updates": ["message"]},
                timeout=poll_timeout + 20,
            )
            if not res.get("ok"):
                self.log(f"getUpdates error {res.get('error_code') or res.get('error')}")
                time.sleep(2 if self.groups.has_pending() else 5)
                self.flush_albums()
                continue
            for u in res.get("result") or []:
                off = int(u["update_id"]) + 1
                self.cfg.offset_file.write_text(str(off), encoding="utf-8")
                self.handle_update(u)
            self.flush_albums()
