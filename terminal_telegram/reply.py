"""CLI to send Markdown text and/or files back to the configured owner Telegram chat.

Usage:
  terminal-telegram-reply "Markdown reply" [--file PATH ...] [--caption TEXT]
  echo "hello" | terminal-telegram-reply
"""
from __future__ import annotations

import argparse
import sys

from .config import load_config
from .telegram_api import TelegramClient


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Send a Markdown message and/or files back to the owner Telegram chat.")
    ap.add_argument("text", nargs="*", help="Message text (Markdown supported; reads stdin if omitted and no --file)")
    ap.add_argument("--file", action="append", default=[], help="File to attach (repeatable)")
    ap.add_argument("--caption", default="", help="Optional caption for attached file(s)")
    ap.add_argument("--config", default=None, help="Path to config.json")
    ap.add_argument("--plain", action="store_true", help="Send as plain text without Markdown conversion")
    args = ap.parse_args(argv)

    text = " ".join(args.text) if args.text else ("" if args.file else sys.stdin.read())
    if not text.strip() and not args.file:
        print("error: empty message", file=sys.stderr)
        return 2

    cfg = load_config(args.config)
    client = TelegramClient(cfg.load_bot_token(), cfg.require_chat_id())
    ok = True
    for f in args.file:
        if not client.send_file(f, args.caption):
            print(f"file not sent: {f}", file=sys.stderr)
            ok = False
    if text.strip():
        ok &= client.send_text(text.strip(), markdown=not args.plain)
    return 0 if ok else 5


if __name__ == "__main__":
    raise SystemExit(main())
