#!/usr/bin/env bash
set -euo pipefail

# Install / manage macOS launchd LaunchAgents so Artha Backend (Autopilot + 8-Loop Beast)
# and Frontend start automatically on login/reboot and catch up immediately after laptop sleep.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
BACKEND_DIR="${REPO_DIR}/backend"
FRONTEND_DIR="${REPO_DIR}/frontend"
LAUNCH_DIR="${HOME}/Library/LaunchAgents"
LOG_DIR="${HOME}/Library/Logs"

BACKEND_LABEL="com.artha.backend"
FRONTEND_LABEL="com.artha.frontend"
BACKEND_PLIST="${LAUNCH_DIR}/${BACKEND_LABEL}.plist"
FRONTEND_PLIST="${LAUNCH_DIR}/${FRONTEND_LABEL}.plist"

NODE_BIN="$(command -v node || echo /opt/homebrew/bin/node)"
NPM_BIN="$(command -v npm || echo /opt/homebrew/bin/npm)"
PATH_ENV="$(dirname "${NODE_BIN}"):/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"

cmd="${1:-install}"

uninstall_agents() {
  launchctl bootout "gui/$(id -u)" "${BACKEND_PLIST}" 2>/dev/null || true
  launchctl bootout "gui/$(id -u)" "${FRONTEND_PLIST}" 2>/dev/null || true
  rm -f "${BACKEND_PLIST}" "${FRONTEND_PLIST}"
  echo "Uninstalled Artha LaunchAgents (${BACKEND_LABEL}, ${FRONTEND_LABEL})."
}

install_agents() {
  mkdir -p "${LAUNCH_DIR}" "${LOG_DIR}"

  cat > "${BACKEND_PLIST}" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>${BACKEND_LABEL}</string>
  <key>WorkingDirectory</key>
  <string>${BACKEND_DIR}</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/zsh</string>
    <string>-lc</string>
    <string>[ -f "$HOME/.zshrc" ] &amp;&amp; source "$HOME/.zshrc" >/dev/null 2>&1 || true; exec "${BACKEND_DIR}/venv/bin/uvicorn" app.main:app --host 127.0.0.1 --port 8000</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key>
    <string>${PATH_ENV}</string>
    <key>PYTHONUNBUFFERED</key>
    <string>1</string>
  </dict>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>ThrottleInterval</key>
  <integer>10</integer>
  <key>SoftResourceLimits</key>
  <dict>
    <key>NumberOfFiles</key>
    <integer>8192</integer>
  </dict>
  <key>HardResourceLimits</key>
  <dict>
    <key>NumberOfFiles</key>
    <integer>16384</integer>
  </dict>
  <key>StandardOutPath</key>
  <string>${LOG_DIR}/artha-backend.log</string>
  <key>StandardErrorPath</key>
  <string>${LOG_DIR}/artha-backend.log</string>
</dict>
</plist>
EOF

  cat > "${FRONTEND_PLIST}" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>${FRONTEND_LABEL}</string>
  <key>WorkingDirectory</key>
  <string>${FRONTEND_DIR}</string>
  <key>ProgramArguments</key>
  <array>
    <string>${NPM_BIN}</string>
    <string>run</string>
    <string>dev</string>
    <string>--</string>
    <string>--host</string>
    <string>127.0.0.1</string>
    <string>--port</string>
    <string>5174</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key>
    <string>${PATH_ENV}</string>
  </dict>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>ThrottleInterval</key>
  <integer>10</integer>
  <key>StandardOutPath</key>
  <string>${LOG_DIR}/artha-frontend.log</string>
  <key>StandardErrorPath</key>
  <string>${LOG_DIR}/artha-frontend.log</string>
</dict>
</plist>
EOF

  launchctl bootout "gui/$(id -u)" "${BACKEND_PLIST}" 2>/dev/null || true
  launchctl bootout "gui/$(id -u)" "${FRONTEND_PLIST}" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "${BACKEND_PLIST}"
  launchctl bootstrap "gui/$(id -u)" "${FRONTEND_PLIST}"
  echo "Installed & started macOS LaunchAgents:"
  echo "  - ${BACKEND_LABEL} -> http://127.0.0.1:8000 (logs: ${LOG_DIR}/artha-backend.log)"
  echo "  - ${FRONTEND_LABEL} -> http://127.0.0.1:5174 (logs: ${LOG_DIR}/artha-frontend.log)"
}

status_agents() {
  launchctl list | grep -E "com\.artha\." || echo "No Artha LaunchAgents loaded."
}

case "${cmd}" in
  install) install_agents ;;
  uninstall) uninstall_agents ;;
  status) status_agents ;;
  *)
    echo "Usage: $0 {install|uninstall|status}"
    exit 1
    ;;
esac
