"""Deterministic unit tests for Terminal_Telegram (macOS, Windows, security, media buffer, bridge, reply CLI)."""
from __future__ import annotations

import io
import json
import os
import pathlib
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from terminal_telegram.backends import MacOSTerminalBackend, WindowsTerminalBackend, create_backend
from terminal_telegram.backends.base import TerminalBackend
from terminal_telegram.bridge import TerminalTelegramBridge, extract_attachment
from terminal_telegram.config import BridgeConfig, MacOSConfig, WindowsConfig, load_config
from terminal_telegram import fmt, reply as reply_mod
from terminal_telegram.media_buffer import MediaGroupBuffer
from terminal_telegram.security import CutoutGate, PasscodeGate, passcode_hash, passcode_matches


class FakeBackend(TerminalBackend):
    def __init__(self, *, inject_result: str = "pasted", focus_result: str = "ok", key_result: str = "ok") -> None:
        self.inject_result = inject_result
        self.focus_result = focus_result
        self.key_result = key_result
        self.injected: list[str] = []
        self.keys: list[tuple[str, bool]] = []
        self.focused = 0
        self.screenshots = 0

    @property
    def name(self) -> str:
        return "Fake Terminal"

    def is_running(self) -> bool:
        return True

    def focus(self) -> str:
        self.focused += 1
        return self.focus_result

    def inject(self, text: str) -> str:
        self.injected.append(text)
        return self.inject_result

    def press_key(self, key_name: str, *, activate: bool = True) -> str:
        self.keys.append((key_name, activate))
        return self.key_result

    def screenshot(self, dest: pathlib.Path) -> str:
        self.screenshots += 1
        dest.write_bytes(b"\x89PNG\r\n\x1a\nfake")
        return ""


class FakeTelegramClient:
    def __init__(self) -> None:
        self.sent_text: list[tuple[str, bool]] = []
        self.sent_files: list[tuple[str, str]] = []
        self.deleted: list[int] = []
        self.downloaded: list[tuple[str, pathlib.Path]] = []

    def send_text(self, text: str, markdown: bool = True) -> bool:
        self.sent_text.append((text, markdown))
        return True

    def send_file(self, path, caption: str = "") -> bool:
        self.sent_files.append((str(path), caption))
        return True

    def delete_message(self, message_id: int | None) -> bool:
        if message_id:
            self.deleted.append(int(message_id))
        return True

    def download(self, file_id: str, dest: pathlib.Path) -> bool:
        self.downloaded.append((file_id, dest))
        dest.write_bytes(b"filedata")
        return True


class ConfigAndBackendFactoryTests(unittest.TestCase):
    def test_mode_resolution_auto_macos_and_windows(self) -> None:
        cfg = BridgeConfig(mode="auto", chat_id="12345")
        self.assertEqual(cfg.resolved_mode("darwin"), "macos")
        self.assertEqual(cfg.resolved_mode("win32"), "windows")
        self.assertIsInstance(create_backend(cfg, platform_name="darwin"), MacOSTerminalBackend)
        self.assertIsInstance(create_backend(cfg, platform_name="win32"), WindowsTerminalBackend)

        win_cfg = BridgeConfig(mode="windows", chat_id="12345")
        self.assertIsInstance(create_backend(win_cfg, platform_name="darwin"), WindowsTerminalBackend)

        mac_cfg = BridgeConfig(mode="macos", chat_id="12345", macos=MacOSConfig(terminal_app="iTerm"))
        backend = create_backend(mac_cfg, platform_name="win32")
        self.assertIsInstance(backend, MacOSTerminalBackend)
        self.assertEqual(backend.name, "macOS iTerm")

    def test_load_config_from_file(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "config.json"
            p.write_text(
                json.dumps(
                    {
                        "mode": "windows",
                        "chat_id": "999",
                        "windows": {"paste_shortcut": "ctrl+shift+v", "window_title_hints": ["PowerShell"]},
                        "macos": {"terminal_app": "Warp"},
                    }
                ),
                encoding="utf-8",
            )
            cfg = load_config(p)
            self.assertEqual(cfg.mode, "windows")
            self.assertEqual(cfg.require_chat_id(), "999")
            self.assertEqual(cfg.windows.paste_shortcut, "ctrl+shift+v")
            self.assertEqual(cfg.windows.window_title_hints, ["PowerShell"])
            self.assertEqual(cfg.macos.terminal_app, "Warp")


class SecurityTests(unittest.TestCase):
    def test_passcode_hash_and_gate_lifecycle(self) -> None:
        h = passcode_hash("4242")
        self.assertTrue(passcode_matches("4242", h))
        self.assertFalse(passcode_matches("0000", h))

        gate = PasscodeGate(enabled=True, idle_s=10.0, max_fail=2, lockout_s=60.0, load_hash=lambda: h)
        self.assertEqual(gate.state(100.0), "locked")
        self.assertEqual(gate.try_code("1111", 100.0), "bad")
        self.assertEqual(gate.tries_left(), 1)
        self.assertEqual(gate.try_code("2222", 101.0), "lockout")
        self.assertEqual(gate.state(102.0), "lockout")
        self.assertEqual(gate.state(165.0), "locked")
        self.assertEqual(gate.try_code("4242", 165.0), "ok")
        gate.touch(165.0)
        self.assertEqual(gate.state(170.0), "open")
        self.assertEqual(gate.state(176.0), "locked")
        self.assertTrue(gate.consume_lock_notice(176.0))
        self.assertFalse(gate.consume_lock_notice(177.0))

    def test_cutout_gate_fail_closed_and_open(self) -> None:
        self.assertTrue(CutoutGate("").is_enabled())
        with tempfile.TemporaryDirectory() as td:
            f = pathlib.Path(td) / "switch.json"
            gate = CutoutGate(str(f))
            self.assertFalse(gate.is_enabled(), "missing cutout file must fail closed")
            f.write_text('{"enabled": false}', encoding="utf-8")
            self.assertFalse(gate.is_enabled())
            f.write_text('{"enabled": true}', encoding="utf-8")
            self.assertTrue(gate.is_enabled())


class FormatterAndMediaBufferTests(unittest.TestCase):
    def test_flatten_tables_converts_markdown_table_to_bullets(self) -> None:
        md = "| Name | Score |\n|---|---|\n| Alpha | 95 |\n| Beta | 88 |"
        out = fmt.flatten_tables(md)
        self.assertIn("• **Alpha**", out)
        self.assertIn("Score: 95", out)
        self.assertIn("• **Beta**", out)

    def test_media_group_buffer_batches_album(self) -> None:
        buf = MediaGroupBuffer(window_s=1.0, min_wait_s=2.0, max_wait_s=5.0, max_items=3)
        buf.add("g1", update_id=10, date=1000, caption="album", path="/tmp/a.jpg", now=10.0)
        buf.add("g1", update_id=11, date=1001, caption="", path="/tmp/b.jpg", now=10.5)
        self.assertEqual(buf.pop_ready(now=11.0), [])
        ready = buf.pop_ready(now=12.5)
        self.assertEqual(len(ready), 1)
        self.assertEqual(ready[0]["files"], ["/tmp/a.jpg", "/tmp/b.jpg"])
        self.assertEqual(ready[0]["text"], "album")


class BackendAdapterUnitTests(unittest.TestCase):
    def test_macos_backend_uses_physical_key_code_9_and_restores_clipboard(self) -> None:
        backend = MacOSTerminalBackend(MacOSConfig(terminal_app="Terminal", paste_delay_seconds=0.1))
        calls: list[tuple[list[str], bytes | None]] = []

        def fake_run(argv, **kwargs):
            calls.append((list(argv), kwargs.get("input")))
            if argv[0] == "pbpaste":
                return subprocess.CompletedProcess(argv, 0, stdout=b"prev-clip", stderr=b"")
            if argv[0] == "osascript" and "exists process" in argv[-1]:
                return subprocess.CompletedProcess(argv, 0, stdout="true\n", stderr="")
            if argv[0] == "osascript" and "frontmost" in argv[-1]:
                return subprocess.CompletedProcess(argv, 0, stdout="Terminal\n", stderr="")
            return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

        with mock.patch("subprocess.run", side_effect=fake_run), mock.patch("time.sleep"):
            res = backend.inject("สวัสดีครับ")
        self.assertEqual(res, "pasted")
        osascripts = [c[0][-1] for c in calls if c[0][0] == "osascript"]
        self.assertTrue(any("key code 9 using command down" in s and "key code 36" in s for s in osascripts))
        pbcopy_inputs = [c[1] for c in calls if c[0][0] == "pbcopy"]
        self.assertEqual(pbcopy_inputs, ["สวัสดีครับ".encode("utf-8"), b"prev-clip"])

    def test_windows_backend_inject_restores_clipboard_and_uses_configured_shortcut(self) -> None:
        backend = WindowsTerminalBackend(WindowsConfig(paste_shortcut="ctrl+shift+v", paste_delay_seconds=0.0))
        combos: list[list[int]] = []
        clips: list[str] = []
        with (
            mock.patch.object(backend, "focus", return_value="ok"),
            mock.patch.object(backend, "_clipboard_get", return_value="old-win-clip"),
            mock.patch.object(backend, "_clipboard_set", side_effect=lambda s: clips.append(s) or True),
            mock.patch.object(backend, "_send_vk_combo", side_effect=lambda vks: combos.append(list(vks)) or True),
            mock.patch("time.sleep"),
        ):
            res = backend.inject("hello windows")
        self.assertEqual(res, "pasted")
        self.assertEqual(clips, ["hello windows", "old-win-clip"])
        self.assertEqual(combos, [[0x11, 0x10, 0x56], [0x0D]])


class BridgeEndToEndTests(unittest.TestCase):
    def _make_bridge(self, td: str, **cfg_kw) -> tuple[TerminalTelegramBridge, FakeTelegramClient, FakeBackend]:
        cfg = BridgeConfig(
            mode="macos",
            chat_id="777",
            data_dir=pathlib.Path(td),
            max_age_seconds=120,
            **cfg_kw,
        )
        client = FakeTelegramClient()
        backend = FakeBackend()
        transcript = pathlib.Path(td) / "history.jsonl"
        bridge = TerminalTelegramBridge(cfg, client=client, backend=backend, transcript_paths=[transcript])
        return bridge, client, backend

    def test_non_owner_chat_is_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bridge, client, backend = self._make_bridge(td)
            bridge.handle_update({"update_id": 1, "message": {"chat": {"id": 999}, "date": time.time(), "text": "hi"}})
            self.assertEqual(backend.injected, [])
            self.assertEqual(client.sent_text, [])

    def test_owner_message_is_injected_and_confirmed_via_transcript(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bridge, client, backend = self._make_bridge(td)
            transcript = pathlib.Path(td) / "history.jsonl"

            orig_inject = backend.inject

            def inject_and_record(text: str) -> str:
                res = orig_inject(text)
                transcript.write_text(text + "\n", encoding="utf-8")
                return res

            backend.inject = inject_and_record  # type: ignore[method-assign]
            bridge.handle_update({"update_id": 50042, "message": {"chat": {"id": 777}, "date": time.time(), "text": "run tests"}})
            self.assertEqual(len(backend.injected), 1)
            self.assertIn("[Terminal channel #50042] run tests", backend.injected[0])
            self.assertTrue(any("✅" in t for t, _ in client.sent_text))

    def test_slash_commands_focus_enter_esc_usage_and_screenshot(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bridge, client, backend = self._make_bridge(td)
            with mock.patch("time.sleep"):
                for cmd in ("/screenshot", "/focus", "/enter", "/esc", "/usage"):
                    bridge.handle_update({"update_id": 100, "message": {"chat": {"id": 777}, "date": time.time(), "text": cmd}})
            self.assertEqual(backend.focused, 1)
            self.assertEqual(backend.screenshots, 5)
            self.assertIn(("enter", True), backend.keys)
            self.assertIn(("esc", True), backend.keys)
            self.assertIn(("esc", False), backend.keys)
            self.assertIn("/usage", backend.injected)
            self.assertEqual(len(client.sent_files), 5)

    def test_extract_attachment_handles_photo_and_document(self) -> None:
        self.assertEqual(extract_attachment({"photo": [{"file_id": "s"}, {"file_id": "big"}]}), {"id": "big", "name": "photo.jpg"})
        self.assertEqual(extract_attachment({"document": {"file_id": "d1", "file_name": "a.pdf"}}), {"id": "d1", "name": "a.pdf"})

    def test_reply_cli_reads_args_and_sends(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_file = pathlib.Path(td) / "config.json"
            cfg_file.write_text(json.dumps({"chat_id": "777", "bot_token": "tok123"}), encoding="utf-8")
            with mock.patch.object(reply_mod, "TelegramClient") as cls:
                inst = cls.return_value
                inst.send_text.return_value = True
                rc = reply_mod.main(["--config", str(cfg_file), "hello", "world"])
                self.assertEqual(rc, 0)
                inst.send_text.assert_called_once_with("hello world", markdown=True)


if __name__ == "__main__":
    unittest.main()
