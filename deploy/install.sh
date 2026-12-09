#!/bin/sh
# Install or upgrade from a trusted checkout on a systemd host.
set -eu
[ "$(id -u)" -eq 0 ] || { echo "Run with sudo." >&2; exit 1; }
repo=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
service=saved-screenshots-bot.service
unit=/etc/systemd/system/$service
config=/etc/framelater/bot.env
base=/opt/framelater
install -d -m 755 "$base" "$base/releases"
install -d -m 700 /etc/framelater /var/backups/framelater
exec 9>/run/lock/framelater-install.lock
flock -n 9 || { echo "Another install is running." >&2; exit 1; }
if [ ! -f "$config" ]; then
    source_env=$repo/.env
    if [ "$#" -gt 0 ]; then source_env=$1; fi
    [ -s "$source_env" ] || { echo "Fill in .env first." >&2; exit 1; }
    install -m 600 "$source_env" "$config"
fi
release=$(mktemp -d "$base/releases/build.XXXXXXXX")
chmod 755 "$release"
install -m 644 "$repo/bot.py" "$repo/queue_store.py" "$repo/card_actions.py" "$release/"
systemd-run --quiet --wait --pipe --collect -p DynamicUser=yes -p "EnvironmentFile=$config" \
    /usr/bin/python3 -B "$release/bot.py" --check
backup=$(mktemp -d /var/backups/framelater/install.XXXXXXXX)
old_target=$(readlink "$base/current" || true)
if [ -e "$unit" ]; then cp -p "$unit" "$backup/$service"; fi
was_active=0
if systemctl is-active --quiet "$service"; then was_active=1; fi
switch_link() {
    ln -s "$1" "$release/link.tmp"
    mv -Tf "$release/link.tmp" "$base/current"
}
rollback() {
    systemctl stop "$service" || true
    if [ -n "$old_target" ]; then switch_link "$old_target"; else unlink "$base/current"; fi
    if [ -e "$backup/$service" ]; then
        install -m 644 "$backup/$service" "$unit"
    else
        unlink "$unit"
    fi
    systemctl daemon-reload
    if [ "$was_active" -eq 1 ]; then systemctl start "$service"; fi
}
switch_link "$release"
if install -m 644 "$repo/deploy/$service" "$unit" && systemctl daemon-reload &&
        systemctl restart "$service" && systemctl is-active --quiet "$service"; then
    systemctl enable "$service"
    echo "FrameLater is ready. Unit backup in $backup"
else
    rollback
    echo "Activation failed. Previous unit restored." >&2
    exit 1
fi
