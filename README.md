# Terminal_Telegram

**Language / ภาษา:** [English](#english) · [ภาษาไทย](#ภาษาไทย)

---

<a id="english"></a>

## English

A lightweight, pure-Python private Telegram bridge for **macOS `Terminal.app`** (and iTerm / Warp / Ghostty / WezTerm) with a built-in **Windows mode** (`Windows Terminal` / `PowerShell` / `cmd.exe`).

Designed for driving local CLI AI agents (such as **Claude Code**, **Codex CLI**, or **Antigravity CLI**) from your phone over a private 1-on-1 Telegram bot chat — supporting text, photos, multi-photo albums, files, Markdown replies, streaming MP4 video (`+faststart`), and optional passcode / kill-switch protection.

> **Zero required third-party dependencies** (Python 3.10+ stdlib only; optional `telegramify-markdown` for rich Telegram Markdown entities, optional `ffmpeg`/`ffprobe` for streaming MP4 thumbnails).

### Features

- **Cross-Platform Backend Architecture (`mode: "auto" | "macos" | "windows"`):**
  - **macOS (`MacOSTerminalBackend`):**
    - Defaults to built-in macOS **`Terminal.app`** (configurable to `iTerm`, `Warp`, `Ghostty`, `WezTerm`, etc.).
    - Pastes via `pbcopy`/`pbpaste` (saving & restoring your clipboard) + **physical `key code 9` (`Cmd+V`)** instead of `keystroke "v"` — so non-US keyboard layouts (such as Thai Kedmanee/Pattachote) never break paste into `Cmd+A` or garbled ASCII.
  - **Windows (`WindowsTerminalBackend`):**
    - Pure Python `ctypes` (`user32.dll` / `kernel32.dll`) — zero pip packages required.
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
  - Flattens Markdown tables into clean Telegram bullets, chunks long replies safely, and uploads photos/videos/audio/documents (auto-remuxes MP4 with `+faststart` and thumbnail when `ffmpeg` is available).
- **Telegram Slash Commands:**
  - `/screenshot` — capture and send the main screen
  - `/focus` — bring the configured terminal to the front and send a screenshot
  - `/enter` / `/esc` — send physical Enter or Escape to the terminal and send a screenshot
  - `/usage` — send `/usage` to the CLI, screenshot the overlay, then press Escape
  - `/remote_control` — send `/remote-control` to the CLI and send a screenshot

### Quick Start (English)

1. **Create a Telegram Bot & Find Your Chat ID:**
   - Message `@BotFather` -> `/newbot` -> copy the bot token.
   - Send a message to your bot, then check `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates` for your numeric `chat.id`.
2. **Install & Run on macOS:**
   ```bash
   ./install_macos.sh
   terminal-telegram setup --mode macos --app Terminal
   terminal-telegram run
   ```
   Grant **Accessibility** (for paste/Enter/Esc) and **Screen Recording** (for `/screenshot`) to `Terminal` / Python in **System Settings -> Privacy & Security**.
3. **Install & Run on Windows (PowerShell):**
   ```powershell
   .\install_windows.ps1
   $env:TERMINAL_TELEGRAM_BOT_TOKEN = "123456:YOUR_BOT_TOKEN"
   terminal-telegram setup --mode windows
   terminal-telegram run
   ```
   Or install with pip on either OS:
   ```bash
   pip install -e .
   # Optional rich Markdown entities:
   pip install -e ".[markdown]"
   ```
4. **Reply from Your Terminal / CLI Agent:**
   ```bash
   terminal-telegram-reply "Done! **All tests passed.**"
   terminal-telegram-reply "Here is the chart" --file ./chart.png --caption "Q4 results"
   echo "Output from pipe" | terminal-telegram-reply
   ```

### Configuration & Extending

Default config path:
- macOS: `~/.local/share/terminal_telegram/config.json`
- Windows: `%LOCALAPPDATA%\Terminal_Telegram\config.json`

See [`config.example.json`](config.example.json). To add another OS or terminal adapter, implement `TerminalBackend` in [`terminal_telegram/backends/base.py`](terminal_telegram/backends/base.py) and register it in [`terminal_telegram/backends/__init__.py`](terminal_telegram/backends/__init__.py).

### Running Tests

```bash
python3 -m unittest discover -s tests -v
```

---

<a id="ภาษาไทย"></a>

## ภาษาไทย

สะพานเชื่อม Telegram ส่วนตัวเข้ากับ **macOS `Terminal.app`** (รวมถึง iTerm / Warp / Ghostty / WezTerm) พร้อม **โหมด Windows ในตัว** (`Windows Terminal` / `PowerShell` / `cmd.exe`) เขียนด้วย Python 3.10+ ล้วน ไม่บังคับลงไลบรารีเสริม

ออกแบบมาเพื่อสั่งงาน CLI AI Agent บนเครื่อง (เช่น **Claude Code**, **Codex CLI**, หรือ **Antigravity CLI**) จากมือถือผ่านแชตส่วนตัว 1-on-1 กับบอท Telegram — รองรับข้อความ รูปภาพ อัลบั้มหลายรูป ไฟล์แนบ ตอบกลับแบบ Markdown ส่งวิดีโอแบบสตรีมได้ (`+faststart`) พร้อมระบบล็อกรหัสผ่านและสวิตช์ตัดการทำงาน (cut-out)

> **ไม่ต้องลง dependency เสริม** (ใช้ Python 3.10+ stdlib ล้วน; ลง `telegramify-markdown` เพิ่มได้ถ้าต้องการจัดรูปแบบ Markdown สวยงาม และใช้ `ffmpeg`/`ffprobe` อัตโนมัติเมื่อส่งวิดีโอ MP4)

### ความสามารถหลัก

- **สถาปัตยกรรมแยก Backend ตามระบบปฏิบัติการ (`mode: "auto" | "macos" | "windows"`):**
  - **macOS (`MacOSTerminalBackend`):**
    - ค่าเริ่มต้นใช้ **`Terminal.app`** ของ macOS โดยตรง (เปลี่ยนเป็น `iTerm`, `Warp`, `Ghostty`, `WezTerm` ได้ผ่าน `config.json` หรือ `--app`)
    - วางข้อความผ่าน `pbcopy`/`pbpaste` (เก็บและคืน clipboard เดิมให้ทุกครั้ง) ร่วมกับ **physical `key code 9` (`Cmd+V`)** แทน `keystroke "v"` — แก้ปัญหาคีย์บอร์ดภาษาไทยทำให้ `Cmd+V` เพี้ยนเป็น `Cmd+A` หรือตัวอักษรเพี้ยน
  - **Windows (`WindowsTerminalBackend`):**
    - ใช้ Python `ctypes` (`user32.dll` / `kernel32.dll`) ล้วน ไม่ต้องลง pip package เพิ่ม
    - ค้นหาและโฟกัสหน้าต่าง `Windows Terminal` / `PowerShell` / `Command Prompt` จากชื่อหน้าต่าง, เก็บและคืน Unicode clipboard (`CF_UNICODETEXT`), วางด้วย physical `SendInput` (`Ctrl+V` หรือ `Ctrl+Shift+V`) + `Enter` (รองรับคีย์บอร์ดไทย) และแคปหน้าจอผ่าน PowerShell ในตัว
- **ปลอดภัยแบบ Owner-Only:**
  - รับคำสั่งเฉพาะจาก `chat_id` ส่วนตัวของเจ้าของเพียงคนเดียวเท่านั้น
  - ตัดข้อความเก่าเกิน `max_age_seconds` (ค่าเริ่มต้น 120 วินาที) อัตโนมัติ
  - **Passcode Gate (PBKDF2-SHA256)** แบบเปิดใช้เพิ่มได้ (`terminal-telegram set-passcode`): ล็อกอัตโนมัติเมื่อไม่ได้ใช้งาน ล็อกชั่วคราวเมื่อใส่ผิดครบ 5 ครั้ง และลบข้อความรหัสผ่านออกจากแชตอัตโนมัติ
  - **Cut-out Switch (Fail-Closed)** แบบเปิดใช้เพิ่มได้ (`cutout_file`): ชี้ไปที่ไฟล์ JSON ที่มี `{"enabled": true}` หากไฟล์หายหรือเป็น `false` จะหยุดส่งต่อข้อความเข้าเครื่องทันที
- **รับไฟล์แนบและอัลบั้ม:**
  - ดาวน์โหลดรูป เอกสาร วิดีโอ เสียง และข้อความเสียงเก็บใน `inbox/` (ลบอัตโนมัติเมื่อครบ 48 ชม.) แล้วแนบ path เข้าไปในข้อความที่ส่งเข้า Terminal
  - รวมอัลบั้มหลายรูป/หลายไฟล์ (`media_group_id`) ให้ส่งเข้า Terminal ในคำสั่งเดียว
- **ตอบกลับแบบ Markdown และส่งไฟล์ (`terminal-telegram-reply`):**
  - แปลงตาราง Markdown เป็น bullet ที่อ่านง่ายบน Telegram แบ่งข้อความยาวอัตโนมัติ และส่งรูป/วิดีโอ/เสียง/เอกสารได้ (ถ้ามี `ffmpeg` จะ remux MP4 เป็น `+faststart` พร้อมภาพปกให้อัตโนมัติ)
- **คำสั่งเมนู `/` ใน Telegram:**
  - `/screenshot` — แคปภาพหน้าจอหลักส่งกลับมา
  - `/focus` — ดึงหน้าต่าง Terminal ขึ้นมาด้านหน้าแล้วแคปจอส่ง
  - `/enter` / `/esc` — กดปุ่ม Enter หรือ Esc จริงใน Terminal แล้วแคปจอส่ง
  - `/usage` — ส่ง `/usage` เข้า CLI แคปภาพหน้าจอ แล้วกด Esc ปิดให้
  - `/remote_control` — ส่ง `/remote-control` เข้า CLI แล้วแคปจอส่ง

### เริ่มต้นใช้งาน (ภาษาไทย)

1. **สร้างบอท Telegram และหา Chat ID ของคุณ:**
   - ทัก `@BotFather` -> พิมพ์ `/newbot` -> เก็บ Bot Token ไว้
   - ส่งข้อความหาบอทของคุณ 1 ครั้ง แล้วเปิด `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates` เพื่อดูเลข `chat.id` ของคุณ
2. **ติดตั้งและรันบน macOS:**
   ```bash
   ./install_macos.sh
   terminal-telegram setup --mode macos --app Terminal
   terminal-telegram run
   ```
   เปิดสิทธิ์ **Accessibility** (สำหรับวางข้อความ/กดปุ่ม) และ **Screen Recording** (สำหรับ `/screenshot`) ให้ `Terminal` / Python ใน **System Settings -> Privacy & Security**
3. **ติดตั้งและรันบน Windows (PowerShell):**
   ```powershell
   .\install_windows.ps1
   $env:TERMINAL_TELEGRAM_BOT_TOKEN = "123456:YOUR_BOT_TOKEN"
   terminal-telegram setup --mode windows
   terminal-telegram run
   ```
   หรือติดตั้งผ่าน pip ได้ทั้งสองระบบ:
   ```bash
   pip install -e .
   # ลงเพิ่มถ้าต้องการ Markdown entities สวยงาม:
   pip install -e ".[markdown]"
   ```
4. **ส่งคำตอบหรือไฟล์จาก Terminal / CLI Agent กลับเข้า Telegram:**
   ```bash
   terminal-telegram-reply "เสร็จเรียบร้อยครับ **ทดสอบผ่านทั้งหมด**"
   terminal-telegram-reply "แนบกราฟผลลัพธ์" --file ./chart.png --caption "สรุปผล Q4"
   echo "ผลลัพธ์จากคำสั่ง" | terminal-telegram-reply
   ```

### การตั้งค่าและต่อยอด

ตำแหน่งไฟล์ตั้งค่าเริ่มต้น:
- macOS: `~/.local/share/terminal_telegram/config.json`
- Windows: `%LOCALAPPDATA%\Terminal_Telegram\config.json`

ดูตัวอย่างทุกค่าได้ที่ [`config.example.json`](config.example.json) และหากต้องการเพิ่มโหมดของ OS หรือ Terminal อื่น สามารถ implement `TerminalBackend` ใน [`terminal_telegram/backends/base.py`](terminal_telegram/backends/base.py) แล้วลงทะเบียนใน [`terminal_telegram/backends/__init__.py`](terminal_telegram/backends/__init__.py) ได้ทันที

### รันชุดทดสอบ

```bash
python3 -m unittest discover -s tests -v
```

---

## License

MIT — see [`LICENSE`](LICENSE).
