#!/bin/sh
# Check the server, then install the PSU metrics timer.
# Usage: sudo sh install.sh        (safe to run again, for example to update the files)
#
# Installs: /opt/supermicro-psu-metrics/                          the two Python scripts
#           /etc/systemd/system/supermicro-psu-metrics.service    one reading
#           /etc/systemd/system/supermicro-psu-metrics.timer      runs it every 30 seconds
# It does not install packages or change your node exporter or Telegraf settings.
set -eu
cd "$(dirname "$0")"

fail() {
    echo "ERROR: $1" >&2
    exit 1
}

echo "1. Checking requirements"
[ "$(id -u)" -eq 0 ] || fail "run this as root (sudo)"
command -v systemctl >/dev/null || fail "systemd is required"
command -v python3 >/dev/null || fail "python3 is required"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' || fail "Python 3.9 or newer is required"
command -v ipmi-raw >/dev/null ||
    fail "ipmi-raw is missing: install freeipmi-tools (Debian/Ubuntu) or freeipmi (Fedora/RHEL)"
[ -e /dev/ipmi0 ] ||
    fail "/dev/ipmi0 is missing: load the driver with 'modprobe ipmi_si' and 'modprobe ipmi_devintf'"

echo "2. Reading the PSUs (read-only)"
reading=$(python3 read_psu.py) || fail "the PSU reading failed, nothing was installed"
echo "$reading"
echo "$reading" | grep -q ': ok$' || fail "no working PSU found, nothing was installed"

echo "3. Installing"
install -d /opt/supermicro-psu-metrics
install -m 644 read_psu.py psu_metrics.py /opt/supermicro-psu-metrics/
install -m 644 supermicro-psu-metrics.service supermicro-psu-metrics.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable supermicro-psu-metrics.timer
systemctl restart supermicro-psu-metrics.timer    # also picks up a changed timer on an update
systemctl start supermicro-psu-metrics.service    # first reading now

[ -s /run/supermicro-psu-metrics/supermicro-psu.prom ] || fail "no metrics written, see: journalctl -u supermicro-psu-metrics"
echo "Done. Metrics are in /run/supermicro-psu-metrics/supermicro-psu.prom"
echo "Next: point node exporter or Telegraf at it, see README.md"
