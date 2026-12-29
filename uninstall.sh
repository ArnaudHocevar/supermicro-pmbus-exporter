#!/bin/sh
# Remove everything install.sh created.
# Usage: sudo sh uninstall.sh
# It does not remove packages or change your node exporter or Telegraf settings.
set -eu

[ "$(id -u)" -eq 0 ] || { echo "ERROR: run this as root (sudo)" >&2; exit 1; }

# Skip this step if the timer is not installed, so the script can be run twice.
if [ -e /etc/systemd/system/supermicro-psu-metrics.timer ]; then
    systemctl disable --now supermicro-psu-metrics.timer
    systemctl stop supermicro-psu-metrics.service
fi

rm -f /etc/systemd/system/supermicro-psu-metrics.service /etc/systemd/system/supermicro-psu-metrics.timer
rm -rf /opt/supermicro-psu-metrics /run/supermicro-psu-metrics
systemctl daemon-reload

echo "Removed. Now take /run/supermicro-psu-metrics out of your node exporter or Telegraf settings."
