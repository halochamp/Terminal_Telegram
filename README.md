# Terminal_Telegram

A lightweight, pure-Python private Telegram bridge for **macOS `Terminal.app`** (and iTerm / Warp / Ghostty) with a built-in **Windows mode** (`Windows Terminal` / `PowerShell` / `cmd.exe`).

Designed for driving local CLI AI agents (such as **Claude Code**, **Codex CLI**, or **Antigravity CLI**) from your phone over a private 1-on-1 Telegram bot chat — with text, photos, multi-photo albums, files, Markdown replies, video streaming (`faststart`), and optional passcode / kill-switch protection.

> **Zero required third-party dependencies** (Python 3.10+ stdlib only; optional `telegramify-markdown` for rich Telegram Markdown entities, optional `ffmpeg`/`ffprobe` for streaming MP4 thumbnails).

---

## Features

- **Cross-Platform Backend Architecture (`mode: "auto" | "macos" | "windows"`):**
  - **macOS (`TerminalBackend` -> `MacOSTerminalBackend`):**
    - Defaults to built-in macOS **`Terminal.app`** (configurable to `iTerm`, `Warp`, `Ghostty`, `WezTerm`, etc.).
    - Pastes via `pbcopy`/`pbpaste` (saving & restoring your clipboard) + **physical `key code 9` (`Cmd+V`)** instead of `keystroke "v"` — so non-US keyboard layouts (such as Thai Kedmanee/Pattachote) never break paste into `Cmd+A` or garbled ASCII.
  - **Windows (`TerminalBackend` -> `WindowsTerminalBackend`):**
    - Pure Python `ctypes` (`user32.dll` / `kernel32.dll`) — zero pip installs required.
    - Focuses Windows Terminal / PowerShell / Command Prompt by title hint, preserves Unicode clipboard (`CF_UNICODETEXT`), and pastes via physical `SendInput` (`Ctrl+V` or `Ctrl+Shift+V`) + `Enter`.
    - Captures screenshots via built-in PowerShell (`System.Windows.Forms.Screen`).
- **Owner-Only & Safe by Default:**
  - Accepts messages **only** from your single configured private `chat_id`.
  - Drops stale messages older than `max_age_seconds` (default 120s).
  - Optional **PBKDF2-SHA256 Passcode Gate** (`terminal-telegram set-passcode`): idle auto-lock + 5-try lockout + automatic deletion of the passcode message from chat.
  - Optional **Fail-Closed Cutout Switch** (`cutout_file`): point to a JSON file containing `{"enabled": true}`; anything else pauses forwarding immediately.
- **Attachments & Albums:**
  - Downloads incoming photos, documents, videos, audio, and voice notes to `inbox/` (auto-cleaned after 48 h) and appends paths to the terminal prompt.
  - Buffers multi-photo/file albums (`media_group_id`) so an album arrives as a single prompt.
- **Markdown & Media Replies (`terminal-telegram-reply`):**
  - Converts Markdown tables into clean Telegram bullets, chunks long replies safely, and uploads photos/videos/audio/documents (auto-remuxes MP4 with `+faststart` and thumbnail when `ffmpeg` is available).
- **Slash Commands in Telegram:**
  - `/screenshot` — capture and send the main screen
  - `/focus` — bring the configured terminal to the front and send a screenshot
  - `/enter` / `/esc` — send physical Enter or Escape to the terminal and send a screenshot
  - `/usage` — send `/usage` to the CLI, screenshot the overlay, then press Escape
  - `/remote_control` — send `/remote-control` to the CLI and send a screenshot

---

## Quick Start

### 1. Create a Telegram Bot & Find Your Chat ID
1. Message `@BotFather` on Telegram -> `/newbot` -> copy the bot token.
2. Send any message to your new bot, then open `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates` to find your numeric `chat.id`.

### 2. Install

**macOS:**
```bash
./install_macos.sh
terminal-telegram setup --mode macos --app Terminal
terminal-telegram run
```
On macOS, grant **Accessibility** (for paste/Enter/Esc) and **Screen Recording** (for `/screenshot`) to `Terminal` / Python in **System Settings -> Privacy & Security**.

**Windows (PowerShell):**
```powershell
.\install_windows.ps1
$env:TERMINAL_TELEGRAM_BOT_TOKEN = "123456:YOUR_BOT_TOKEN"
terminal-telegram setup --mode windows
terminal-telegram run
```

**Or install with pip (either OS):**
```bash
pip install -e .
# Optional rich Markdown entities:
pip install -e ".[markdown]"
```

### 3. Reply from Your Terminal / CLI Agent
```bash
terminal-telegram-reply "Done! **All tests passed.**"
terminal-telegram-reply "Here is the chart" --file ./chart.png --caption "Q4 results"
echo "Output from pipe" | terminal-telegram-reply
```

---

## Configuration (`config.json`)

Default location:
- macOS: `~/.local/share/terminal_telegram/config.json`
- Windows: `%LOCALAPPDATA%\Terminal_Telegram\config.json`

See [`config.example.json`](config.example.json) for all fields. Key options:
- `"mode"`: `"auto"` (detects macOS vs Windows), `"macos"`, or `"windows"`
- `"macos.terminal_app"`: `"Terminal"` (default), `"iTerm"`, `"Warp"`, `"Ghostty"`, etc.
- `"windows.window_title_hints"`: ordered substrings used to find your terminal window (`["Windows Terminal", "PowerShell", "Command Prompt", "cmd.exe"]`)
- `"windows.paste_shortcut"`: `"ctrl+v"` (default) or `"ctrl+shift+v"`
- `"passcode_enabled"`: `true` / `false` (run `terminal-telegram set-passcode`)
- `"cutout_file"`: optional path to a JSON file `{"enabled": true}`

---

## Adding Another OS / Terminal Backend

Implement `TerminalBackend` in [`terminal_telegram/backends/base.py`](terminal_telegram/backends/base.py) (`is_running`, `focus`, `inject`, `press_key`, `screenshot`) and register it in `terminal_telegram/backends/__init__.py`.

---

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

---

## License

MIT — see [`LICENSE`](LICENSE).
