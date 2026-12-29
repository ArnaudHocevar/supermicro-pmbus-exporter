# Send PSU metrics to node exporter or Telegraf

    systemd timer (30 s, root) -> psu_metrics.py -> /run/supermicro-psu-metrics/supermicro-psu.prom
                                                      |-> node exporter
                                                      '-> Telegraf

Only the timer job needs root, for `/dev/ipmi0`. The exporter just reads a file.
The PSU reads are the same read-only ones as in `read_psu.py`.

Needs systemd, Python 3.9+, `/dev/ipmi0` and FreeIPMI (`freeipmi-tools` on Debian/Ubuntu,
`freeipmi` on Fedora/RHEL).

## Tested hardware

Chassis
* CSE-216
* CSE-825

Motherboard
* Asrock X570D4U
* Supermicro X10SDV

Powersupplies
* PWS-920-SQ

## 1. Try it by hand (changes nothing)

Download the archive from the repository's Releases page and unpack it, or clone the
repository. To check the download, run `sha256sum -c` on its `.sha256` file.
Keep all files in one folder, then:

    sudo python3 read_psu.py       # readable values
    sudo python3 psu_metrics.py    # the same values as metrics

## 2. Install the timer (changes the server)

### With the script

    sudo sh install.sh

It checks the requirements and reads the PSUs once. It stops before installing anything
if a requirement is missing or no PSU is working. It never installs packages or edits
your exporter settings. Run it again to update the files.

### By hand

The same steps as the script, without its checks:

    sudo install -d /opt/supermicro-psu-metrics
    sudo install -m 644 read_psu.py psu_metrics.py /opt/supermicro-psu-metrics/
    sudo install -m 644 supermicro-psu-metrics.service supermicro-psu-metrics.timer /etc/systemd/system/
    sudo systemctl daemon-reload
    sudo systemctl enable --now supermicro-psu-metrics.timer
    sudo systemctl start supermicro-psu-metrics.service    # first run now, not in 30 s
    cat /run/supermicro-psu-metrics/supermicro-psu.prom

## 3a. node exporter

Add this flag to the options it already starts with, then restart it:

    --collector.textfile.directory=/run/supermicro-psu-metrics

If you already use a textfile directory, keep it and change the path in
`supermicro-psu-metrics.service` to that directory instead.

## 3b. Telegraf

Add this to its configuration, then restart it:

```toml
[[inputs.file]]
  files = ["/run/supermicro-psu-metrics/supermicro-psu.prom"]
  data_format = "prometheus"
```

## Alerts worth having

- `supermicro_psu_present == 0`: a PSU is missing. While a server has only one PSU,
  limit this to the fitted bay, such as `supermicro_psu_present{psu="PSU1"} == 0`.
- `supermicro_psu_plugged_in == 0`: a PSU is fitted but has no mains power.
- `time() - supermicro_psu_last_read_timestamp_seconds > 120`: the timer stopped,
  so the other values are old. Neither exporter drops old values by itself.

## Undo

    sudo sh uninstall.sh

Or by hand:

    sudo systemctl disable --now supermicro-psu-metrics.timer
    sudo rm -r /etc/systemd/system/supermicro-psu-metrics.* /opt/supermicro-psu-metrics /run/supermicro-psu-metrics
    sudo systemctl daemon-reload

Then remove the flag or the Telegraf block and restart that service.

## How it works

    Linux -> ipmi-raw (FreeIPMI) -> BMC -> I2C bus -> chassis PDB -> PSU modules

The script picks the BMC's I2C bus from the board vendor, so the same files work on
each server:

| Board | Bus |
| --- | --- |
| ASRock Rack X570D4U (`PSU_SMB1` header) | 2 |
| Supermicro X10SDV | 3 (`0x07` in Supermicro's raw commands: 3 x 2 + 1) |

The PDB passes the bus through to the PSU modules. Expect values per PSU, not per PDB
output rail.

## PSU states

| State | Meaning |
| --- | --- |
| `ok` | Fitted, with mains power |
| `unplugged` | Fitted and answering, but input is below 50 V |
| `missing` | Nothing answers at that address |

If every PSU is `missing` while the server runs, suspect the PMBus cable.
Any other BMC or driver fault stops the script with an error, so that a fault
is never reported as a missing PSU.

## Troubleshooting

### 1. Check the cable (power off, AC unplugged)

The X570D4U manual lists `PSU_SMB1` as +3V, GND, ALERT, SMBCLK, SMBDATA, with
pin 1 marked. Match each wire by signal, not by colour or plug shape.
One project labels the PDB's red wire as 5V, while this header is 3V. Check that
wire before relying on it.

### 2. Look at what the BMC already shows (read-only)

BMC web page: System Information > Power Source. It has fields for AC input
voltage, 12V output, temperature and fan for two PSU slots. If they are filled
in, the link works and you may not need the script.

### 3. Read one value (read-only)

Install `ipmitool` from your distribution. `/dev/ipmi0` must exist; if not, load
the driver with `sudo modprobe ipmi_si && sudo modprobe ipmi_devintf`.

On the X570D4U:

    sudo ipmitool i2c bus=2 0x78 2 0x88     # PSU1 input voltage, PMBus
    sudo ipmitool i2c bus=2 0x70 1 0x09     # PSU1 temperature, older layout

Hex bytes back (two for the first, one for the second) mean that layout works. An error
means nothing answered there. PSU2 is two addresses higher (`0x7a`, `0x72`).
Only use the bus from the table above: other buses carry other devices.

On the X10SDV, these are the addresses documented for Supermicro boards:

    sudo ipmitool i2c bus=3 0x78 2 0x88     # PSU1 input voltage, PMBus
    sudo ipmitool i2c bus=3 0xb0 2 0x88     # same, address used by some boards
    sudo ipmitool i2c bus=3 0x70 1 0x0c     # PSU1 status, PSUs without PMBus (01 = good)

### 4. Read everything (read-only)

    sudo python3 read_psu.py

Compare input voltage with your mains voltage. If it is far off, the decoding
does not match your PSU; do not trust the other values.

## Do not run

- `i2cdetect` or any address scan: probing can confuse devices on the bus.
- `i2cdump`, or a loop over all registers: some PMBus command numbers are
  actions (clear faults, store or restore settings), not readings.
- `ipmitool i2c` with more than one byte after the read length: the extra bytes
  are **written** to the PSU.

## Sources

- Bus 2: https://github.com/torvalds/linux/blob/master/arch/arm/boot/dts/aspeed/aspeed-bmc-asrock-x570d4u.dts
- Board I2C map: https://nicolaielectronics.nl/docs/openbmc/asrock-rack/x570d4u/i2c/
- BMC manual: https://download.asrock.com/Manual/BMC/X570D4U.pdf
- PMBus addresses: https://github.com/jannoke/zabbix-supermicro-psu and
  https://sourceforge.net/p/ipmitool/mailman/message/36473445/
- Supermicro bus 3 and addresses: https://www.supermicro.com/en/support/faqs/faq.php?faq=9659
  and https://github.com/arcress0/ipmiutil/blob/master/util/oem_supermicro.c (names X10 boards)
- Older layout: https://github.com/NasiadkaMaciej/Supermicro-PSU-monitor
  (it writes the addresses in 7-bit form, 0x38 / 0x39)

## Publish a release (maintainers)

Pushing a version tag builds the archive and attaches it to a new GitHub release:

    git tag v1.0.0
    git push origin v1.0.0

## Acknowledgments
Portions of this codebase, including documentation, were developed with the assistance of [Claude](https://claude.ai) by Anthropic. All AI-generated code has been reviewed and tested by the maintainers.
