#!/bin/bash
# Install timemachine.service and gizzstream-update.service for the current user and venv
# (Raspberry Pi OS Trixie).
#
# Usage, with your venv active:
#   source ~/tm-env/bin/activate
#   ~/gizzstream/timemachine/bin/trixie/install_service.sh
#
# It only installs the two units and enables timemachine.service. Start it yourself with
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
if [ ! -x "$VIRTUAL_ENV/bin/gizzstream-update" ]; then
    echo "$VIRTUAL_ENV/bin/gizzstream-update not found. Run 'pip install -e .' in the repo first."
    exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

install_unit() {
    local target="/etc/systemd/system/$1"
    sed -e "s|__USER__|$USER|g" -e "s|__HOME__|$HOME|g" -e "s|__VENV__|$VIRTUAL_ENV|g" \
        "$SCRIPT_DIR/$1" | sudo tee "$target" > /dev/null
    echo "Wrote $target for user $USER, venv $VIRTUAL_ENV"
}

install_unit timemachine.service
install_unit gizzstream-update.service

sudo systemctl daemon-reload
# The update unit is started on demand, so only the program is enabled
sudo systemctl enable timemachine.service
echo "Enabled: it will start at every boot. Start it now with: sudo systemctl start timemachine"
