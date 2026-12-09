"""Unified CLI for Terminal_Telegram (`run`, `reply`, `setup`, `set-passcode`)."""
from __future__ import annotations

import argparse
import getpass
import json
import pathlib
import sys

from .bridge import TerminalTelegramBridge
from .config import default_config_path, load_config, macos_keychain_set
from . import reply as reply_mod
from .security import PASSCODE_PATTERN, passcode_hash


def _cmd_run(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    if args.mode:
        cfg.mode = args.mode
    if args.app:
        cfg.macos.terminal_app = args.app
    bridge = TerminalTelegramBridge(cfg)
    bridge.run_forever()
    return 0


def _cmd_setup(args: argparse.Namespace) -> int:
    cfg_path = pathlib.Path(args.config).expanduser() if args.config else default_config_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    existing = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.is_file() else {}

    chat_id = args.chat_id or input(f"Owner Telegram chat_id [{existing.get('chat_id', '')}]: ").strip() or existing.get("chat_id", "")
    mode = args.mode or existing.get("mode", "auto")
    app = args.app or (existing.get("macos") or {}).get("terminal_app", "Terminal")

    token = args.token or getpass.getpass("Telegram Bot Token (leave blank to keep env/keychain): ").strip()
    stored_in_keychain = False
    if token and sys.platform == "darwin" and not args.no_keychain:
        service = existing.get("keychain_service", "terminal-telegram-bot-token")
        stored_in_keychain = macos_keychain_set(service, token)
        if stored_in_keychain:
            print(f"Saved bot token to macOS Keychain ('{service}').")

    data = {
        **existing,
        "mode": mode,
        "chat_id": str(chat_id),
        "macos": {**(existing.get("macos") or {}), "terminal_app": app},
        "windows": {
            "window_title_hints": ["Windows Terminal", "PowerShell", "Command Prompt", "cmd.exe"],
            "paste_shortcut": "ctrl+v",
            **(existing.get("windows") or {}),
        },
    }
    if token and not stored_in_keychain:
        print("Tip: Prefer setting TERMINAL_TELEGRAM_BOT_TOKEN env var instead of storing tokens in config.json.")
        data["bot_token"] = token

    cfg_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if sys.platform != "win32":
        cfg_path.chmod(0o600)
    print(f"Wrote config to {cfg_path}")
    return 0


def _cmd_set_passcode(args: argparse.Namespace) -> int:
    cfg_path = pathlib.Path(args.config).expanduser() if args.config else default_config_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    existing = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.is_file() else {}

    code = getpass.getpass("New 4-8 digit passcode: ").strip()
    if not PASSCODE_PATTERN.fullmatch(code):
        print("error: passcode must be 4-8 digits", file=sys.stderr)
        return 2
    hashed = passcode_hash(code)

    if sys.platform == "darwin" and not args.no_keychain:
        service = existing.get("passcode_keychain_service", "terminal-telegram-passcode")
        if macos_keychain_set(service, hashed):
            existing["passcode_enabled"] = True
            cfg_path.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"Saved PBKDF2 passcode hash to macOS Keychain ('{service}') and enabled passcode lock.")
            return 0

    existing["passcode_enabled"] = True
    existing["passcode_hash"] = hashed
    cfg_path.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if sys.platform != "win32":
        cfg_path.chmod(0o600)
    print(f"Saved PBKDF2 passcode hash to {cfg_path} and enabled passcode lock.")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="terminal-telegram", description="Private Telegram <-> Terminal bridge (macOS & Windows).")
    sub = ap.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Start the Telegram <-> Terminal bridge")
    p_run.add_argument("--config", default=None, help="Path to config.json")
    p_run.add_argument("--mode", choices=("auto", "macos", "windows"), default=None, help="Override OS backend mode")
    p_run.add_argument("--app", default=None, help="Override macOS terminal app name (e.g. Terminal, iTerm, Warp)")

    p_setup = sub.add_parser("setup", help="Create/update config.json and optionally store bot token in Keychain")
    p_setup.add_argument("--config", default=None)
    p_setup.add_argument("--chat-id", default=None)
    p_setup.add_argument("--token", default=None)
    p_setup.add_argument("--mode", choices=("auto", "macos", "windows"), default=None)
    p_setup.add_argument("--app", default=None)
    p_setup.add_argument("--no-keychain", action="store_true")

    p_pass = sub.add_parser("set-passcode", help="Enable and set a 4-8 digit PBKDF2 idle-lock passcode")
    p_pass.add_argument("--config", default=None)
    p_pass.add_argument("--no-keychain", action="store_true")

    p_rep = sub.add_parser("reply", help="Send a Markdown message and/or files back to Telegram")
    p_rep.add_argument("reply_args", nargs=argparse.REMAINDER)

    args = ap.parse_args(argv)
    if args.command == "run":
        return _cmd_run(args)
    if args.command == "setup":
        return _cmd_setup(args)
    if args.command == "set-passcode":
        return _cmd_set_passcode(args)
    if args.command == "reply":
        return reply_mod.main(args.reply_args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
