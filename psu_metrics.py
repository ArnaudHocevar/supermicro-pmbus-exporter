#!/usr/bin/env python3
"""
Print PSU readings in Prometheus text format, for node exporter or Telegraf.
Needs read_psu.py in the same folder. It does the bus reads (read-only).
"""
from __future__ import annotations

import time

from read_psu import REGISTERS, read_psus


def print_metric(metric_name: str, metric_values: dict[str, float]) -> None:
    """Print one metric; `metric_values` is {psu: number}."""
    print(f"# TYPE supermicro_psu_{metric_name} gauge")
    for psu, value in metric_values.items():
        print(f'supermicro_psu_{metric_name}{{psu="{psu}"}} {value}')


def main() -> None:
    psus = read_psus()

    # present:    1 = fitted and answering, 0 = missing
    # plugged_in: 1 = has mains power, 0 = fitted but unplugged (left out when missing)
    print_metric("present", {psu: int(state != "missing") for psu, (state, _) in psus.items()})
    print_metric("plugged_in", {psu: int(state == "ok") for psu, (state, _) in psus.items()
                                if state != "missing"})

    for name in REGISTERS:
        if name != "vout_mode":
            print_metric(name, {psu: values[name] for psu, (_, values) in psus.items()
                                if name in values})

    # Lets you notice if this script stops running and the values go stale.
    print("# TYPE supermicro_psu_last_read_timestamp_seconds gauge")
    print(f"supermicro_psu_last_read_timestamp_seconds {int(time.time())}")


if __name__ == "__main__":
    main()
