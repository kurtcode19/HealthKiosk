#!/usr/bin/env bash
# Cleanly restart the Health Kiosk GUI on the Raspberry Pi display (:0)
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${DIR}"

echo "Stopping previous kiosk UI instances..."
systemctl --user stop kiosk-ui 2>/dev/null || true
pkill -f '[v]env/bin/python main.py' 2>/dev/null || true
sleep 1

echo "Starting Health Kiosk UI..."
systemctl --user reset-failed kiosk-ui 2>/dev/null || true
systemd-run --user --unit=kiosk-ui /bin/bash -c "cd ${DIR} && DISPLAY=:0 exec ./venv/bin/python main.py"
sleep 2

if systemctl --user is-active --quiet kiosk-ui; then
    echo "✓ Kiosk UI running successfully (unit: kiosk-ui.service)"
else
    echo "⚠ Warning: kiosk-ui service is not active"
    exit 1
fi
