#!/usr/bin/env bash
# Video Studio on macOS and Linux: checks what the app needs, makes .venv and installs the Python parts.
set -euo pipefail
cd "$(dirname "$0")"
mac=false; [ "$(uname)" = Darwin ] && mac=true
pkg() { if $mac; then echo "brew install $1"; else echo "sudo apt install $1"; fi; }
missing=0
need() { echo "MISSING: $1. Install: $2"; missing=1; }

if command -v python3 >/dev/null && python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))'; then
  python3 -c 'import venv, ensurepip' 2>/dev/null || need "python3 venv" "$(pkg python3-venv)"  # Debian/Ubuntu split it out
else need "python3 >= 3.12" "$(pkg python3)"; fi
command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null || need "ffmpeg and ffprobe" "$(pkg ffmpeg)"
command -v claude >/dev/null || need "Claude Code (claude)" "curl -fsSL https://claude.ai/install.sh | bash   (or: npm install -g @anthropic-ai/claude-code)"
[ "$missing" = 0 ] || { echo "Install the missing items, then run ./install.sh again."; exit 1; }

python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
# the app window: macOS uses its own WebKit; Linux gets Qt's web view from pip (no system packages needed)
$mac || .venv/bin/python -m pip install "pywebview[qt]" || echo "No app window on this PC: Video Studio opens in your browser instead."
.venv/bin/python -m playwright install chromium || echo "Chromium needs system libraries here: sudo .venv/bin/python -m playwright install-deps chromium"
cat > start.sh <<'EOF'
#!/usr/bin/env bash
cd "$(dirname "$0")" && exec .venv/bin/python app.py "$@"
EOF
chmod +x start.sh
echo "Done. Start Video Studio with: ./start.sh   (add --browser to use your browser instead of the app window)"
