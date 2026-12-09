#!/usr/bin/env bash
set -euo pipefail

# Install Terminal_Telegram into ~/.local/share/terminal_telegram (outside ~/Desktop
# so macOS launchd can run it without Desktop TCC prompts) and symlink CLI helpers.

SRC="$(cd "$(dirname "$0")" && pwd)"
DST="$HOME/.local/share/terminal_telegram"
BIN="$HOME/.local/bin"
PYTHON_BIN="${PYTHON_BIN:-$(command -v python3)}"

mkdir -p "$DST/app" "$BIN" "$DST/state" "$DST/inbox"
rm -rf "$DST/app/terminal_telegram"
cp -R "$SRC/terminal_telegram" "$DST/app/terminal_telegram"

cat > "$BIN/terminal-telegram" <<EOF
#!/usr/bin/env bash
PYTHONPATH="$DST/app" exec "$PYTHON_BIN" -m terminal_telegram "\$@"
EOF
cat > "$BIN/terminal-telegram-reply" <<EOF
#!/usr/bin/env bash
PYTHONPATH="$DST/app" exec "$PYTHON_BIN" -m terminal_telegram.reply "\$@"
EOF
chmod +x "$BIN/terminal-telegram" "$BIN/terminal-telegram-reply"

echo "Installed CLI wrappers:"
echo "  $BIN/terminal-telegram"
echo "  $BIN/terminal-telegram-reply"
echo ""
echo "Next steps:"
echo "  1. terminal-telegram setup"
echo "  2. Grant Accessibility & Screen Recording permissions to Terminal / Python if needed."
echo "  3. terminal-telegram run"
