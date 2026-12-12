#!/bin/bash
# Install timemachine.service for the current user and venv (Raspberry Pi OS Trixie).
#
# Usage, with your venv active:
#   source ~/tm-env/bin/activate
#   ~/gizzstream/timemachine/bin/trixie/install_service.sh
#
# It only installs and enables the service. Start it yourself with
#   sudo systemctl start timemachine
set -e

if [ -z "$VIRTUAL_ENV" ]; then
    echo "Activate your venv first, for example: source ~/tm-env/bin/activate"
    exit 1
fi
if [ ! -x "$VIRTUAL_ENV/bin/timemachine" ]; then
    echo "$VIRTUAL_ENV/bin/timemachine not found. Run 'pip install -e .' in the repo first."
    exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET=/etc/systemd/system/timemachine.service

sed -e "s|__USER__|$USER|g" -e "s|__HOME__|$HOME|g" -e "s|__VENV__|$VIRTUAL_ENV|g" \
    "$SCRIPT_DIR/timemachine.service" | sudo tee "$TARGET" > /dev/null
echo "Wrote $TARGET for user $USER, venv $VIRTUAL_ENV"

sudo systemctl daemon-reload
sudo systemctl enable timemachine.service
echo "Enabled: it will start at every boot. Start it now with: sudo systemctl start timemachine"
