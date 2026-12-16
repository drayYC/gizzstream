#!/bin/bash
# Install timemachine.service and gizzstream-update.service for the current user and venv
# (Raspberry Pi OS Trixie), and the password-free sudo rule the updater and the menu need.
#
# Usage, with your venv active:
#   source ~/tm-env/bin/activate
#   ~/gizzstream/timemachine/bin/trixie/install_service.sh
#
# It installs /etc/sudoers.d/gizzstream first, then the Wi-Fi setup files (dnsmasq-base, a polkit
# rule, a dnsmasq file), then the two units, and enables timemachine.service. Start it yourself with
#   sudo systemctl start timemachine
#
# The rule lets your user run exactly five commands as root without a password: start the update,
# restart the program (two spellings), power off and restart the box. Nothing else. Run this
# script once on every existing box, and again on every box after the Wi-Fi setup release;
# an update never touches /etc.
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

# The name goes into a file that sudo reads as root, so only a plain login name is allowed.
# C locale: a range such as a-z must not match accented letters.
plain_user_name() {
    local LC_ALL=C
    [[ "$1" =~ ^[a-z_][a-z0-9_-]*$ ]] && [ "$1" != root ]
}
if ! plain_user_name "$USER"; then
    echo "The user name $(printf '%q' "$USER") is not allowed in the sudo rule: use lower-case letters, digits, _ and -, and not root."
    exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

RULE=/etc/sudoers.d/gizzstream

# The "" after poweroff and reboot allows no argument at all. No wildcards anywhere.
rule_text() {
    cat <<EOF
# Password-free update, restart and power off for $USER (written by install_service.sh)
$USER ALL=(root) NOPASSWD: /usr/bin/systemctl start --no-block gizzstream-update
$USER ALL=(root) NOPASSWD: /usr/bin/systemctl restart timemachine.service
$USER ALL=(root) NOPASSWD: /usr/bin/systemctl restart --no-block timemachine.service
$USER ALL=(root) NOPASSWD: /usr/sbin/poweroff ""
$USER ALL=(root) NOPASSWD: /usr/sbin/reboot ""
EOF
}

# sudo skips names with a dot, so a half-written file is never read. visudo checks it before
# the rename, and a rename in one folder leaves the old rule or the new one, never half of one.
write_rule() {
    rule_text | sudo tee "$RULE.new" > /dev/null &&
        sudo chmod 0440 "$RULE.new" &&
        sudo visudo -cf "$RULE.new" > /dev/null &&
        sudo mv -f "$RULE.new" "$RULE"
}
if ! write_rule; then
    sudo rm -f "$RULE.new" || true
    echo "The sudo rule was not installed and nothing else was changed."
    exit 1
fi
echo "Wrote $RULE for user $USER"

# Wi-Fi setup needs dnsmasq (NetworkManager starts it for the hotspot), a polkit rule so the
# program may drive NetworkManager, and a dnsmasq file that answers every name with the box.
# The package comes first, so a failure there changes nothing more.
if dpkg -s dnsmasq-base > /dev/null 2>&1; then
    echo "dnsmasq-base is already installed"
elif sudo apt-get install -y dnsmasq-base; then
    echo "Installed dnsmasq-base"
else
    echo "dnsmasq-base is not installed and could not be installed. Run 'sudo apt-get install dnsmasq-base', then run this script again."
    exit 1
fi

POLKIT_DIR=/etc/polkit-1/rules.d
POLKIT_NAME=50-gizzstream.rules
DNSMASQ_DIR=/etc/NetworkManager/dnsmasq-shared.d
DNSMASQ_NAME=gizzstream.conf

# Your user only, and exactly these five actions. The name passed plain_user_name, so it
# cannot break out of the string.
polkit_text() {
    cat <<EOF
// Lets $USER set up Wi-Fi through NetworkManager (written by install_service.sh)
polkit.addRule(function(action, subject) {
    var allowed = [
        "org.freedesktop.NetworkManager.network-control",
        "org.freedesktop.NetworkManager.settings.modify.system",
        "org.freedesktop.NetworkManager.wifi.share.open",
        "org.freedesktop.NetworkManager.wifi.scan",
        "org.freedesktop.NetworkManager.enable-disable-wifi"
    ];
    if (subject.user == "$USER" && allowed.indexOf(action.id) >= 0) {
        return polkit.Result.YES;
    }
});
EOF
}

dnsmasq_text() {
    echo "address=/#/10.42.0.1"
}

# Each file is written under a name with a leading dot and renamed in one step: polkit reads only
# *.rules and dnsmasq skips dot files, so a half-written file is never read.
write_file() {
    local dir="$1" name="$2" text="$3"
    sudo mkdir -p "$dir" &&
        "$text" | sudo tee "$dir/.$name.new" > /dev/null &&
        sudo chmod 0644 "$dir/.$name.new" &&
        sudo mv -f "$dir/.$name.new" "$dir/$name"
}
write_wifi_files() {
    write_file "$POLKIT_DIR" "$POLKIT_NAME" polkit_text &&
        write_file "$DNSMASQ_DIR" "$DNSMASQ_NAME" dnsmasq_text
}
if ! write_wifi_files; then
    sudo rm -f "$POLKIT_DIR/.$POLKIT_NAME.new" "$DNSMASQ_DIR/.$DNSMASQ_NAME.new" || true
    echo "The Wi-Fi setup files were not installed and the units were not changed."
    exit 1
fi
echo "Wrote $POLKIT_DIR/$POLKIT_NAME and $DNSMASQ_DIR/$DNSMASQ_NAME for user $USER"

# Information only: the Wi-Fi country decides which channels the hotspot may use. A missing
# iw or head, or a failure of either, never stops the install.
if command -v iw > /dev/null 2>&1; then
    echo "Wi-Fi country (should name yours, not 00):"
    iw reg get 2>&1 | head -3 || true
else
    echo "iw not found, so the Wi-Fi country was not checked"
fi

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
