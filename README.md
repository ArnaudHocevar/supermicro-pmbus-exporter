# Send PSU metrics to node exporter or Telegraf

    systemd timer (30 s, root) -> psu_metrics.py -> /var/lib/supermicro-psu-metrics/supermicro-psu.prom
                                                      |-> node exporter
                                                      '-> Telegraf

Only the timer job needs root, for `/dev/ipmi0`. The exporter just reads a file.
The PSU reads are the same read-only ones as in `read_psu.py`.

Needs FreeIPMI (`freeipmi-tools` on Debian/Ubuntu, `freeipmi` on Fedora/RHEL).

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

Put `read_psu.py` and `psu_metrics.py` in the same folder, then:

    sudo python3 psu_metrics.py

## 2. Install the timer (changes the server)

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

    sudo systemctl disable --now supermicro-psu-metrics.timer
    sudo rm -r /etc/systemd/system/supermicro-psu-metrics.* /opt/supermicro-psu-metrics /run/supermicro-psu-metrics
    sudo systemctl daemon-reload

Then remove the flag or the Telegraf block and restart that service.

## Acknowledgments
Portions of this codebase, including documentation, were developed with the assistance of [Claude](https://claude.ai) by Anthropic. All AI-generated code has been reviewed and tested by the maintainers.
