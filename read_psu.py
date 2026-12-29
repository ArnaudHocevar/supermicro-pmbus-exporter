#!/usr/bin/env python3
"""
Read Supermicro PSU values through the server's BMC.

Tested boards: ASRock Rack X570D4U and Supermicro X10SDV-TP8F (see BUS_BY_VENDOR)
Path:          Linux -> ipmi-raw (FreeIPMI) -> BMC -> I2C bus -> PDB -> PSUs
Usage:         sudo python3 read_psu.py

Read-only: each request sends one register number and reads the answer back.
No data is ever written to a register, and no address is scanned.
All requests go through a single ipmi-raw process. See README.md for details.
"""
from __future__ import annotations

import subprocess
import sys
from typing import Literal, NamedTuple


class Register(NamedTuple):
    code: int    # PMBus register number
    length: int  # bytes to read
    unit: str


class Psu(NamedTuple):
    state: Literal["ok", "unplugged", "missing"]
    values: dict[str, float]  # register name -> value; empty when missing


# "Master Write-Read" IPMI command (network function 0x06, command 0x52).
IPMI_COMMAND = "00 06 52"
SUCCESS = 0x00
NO_ANSWER = 0x83  # BMC code for "nothing answered at this address"

# BMC I2C bus with the PSUs, by board vendor. Only add a bus that is documented:
# other buses carry other devices.
VENDOR_FILE = "/sys/class/dmi/id/board_vendor"
BUS_BY_VENDOR = {"asrock": 2, "supermicro": 3}

PSUS = {"PSU1": 0x78, "PSU2": 0x7A}  # 8-bit I2C addresses

REGISTERS = {
    "input_volts": Register(0x88, 2, "V"),
    "input_amps": Register(0x89, 2, "A"),
    "input_watts": Register(0x97, 2, "W"),
    "output_volts": Register(0x8B, 2, "V"),
    "output_amps": Register(0x8C, 2, "A"),
    "output_watts": Register(0x96, 2, "W"),
    "temperature_celsius": Register(0x8D, 2, "C"),
    "fan_rpm": Register(0x90, 2, "RPM"),
    "vout_mode": Register(0x20, 1, ""),  # scale of output_volts, not a reading
}

MIN_INPUT_VOLTS = 50  # below this, the PSU is fitted but has no mains power


def bus_byte() -> int:
    """Return the bus byte of the IPMI command: (bus number x 2) + 1."""
    with open(VENDOR_FILE) as file:
        vendor = file.read().strip()
    for vendor_name, bus in BUS_BY_VENDOR.items():
        if vendor.lower().startswith(vendor_name):
            return bus * 2 + 1
    sys.exit(f"Unknown board vendor {vendor!r}: add its PSU bus to BUS_BY_VENDOR")


def query() -> list[bytes]:
    """Ask for every register of every PSU. Return one reply per request, in order."""
    bus = bus_byte()
    requests = [
        f"{IPMI_COMMAND} {bus:02x} {address:02x} {register.length:02x} {register.code:02x}"
        for address in PSUS.values()
        for register in REGISTERS.values()
    ]
    # -D OPENIPMI: use the kernel driver (/dev/ipmi0), never probe the hardware directly.
    try:
        result = subprocess.run(
            ["ipmi-raw", "-D", "OPENIPMI"],
            input="\n".join(requests) + "\n", capture_output=True, text=True, timeout=20,
        )
    except FileNotFoundError:
        sys.exit("ipmi-raw not found: install FreeIPMI")
    except subprocess.TimeoutExpired:
        sys.exit("ipmi-raw did not finish within 20 seconds")

    # A reply looks like "rcvd: 52 00 D2 F9": command, result code, data.
    replies = [
        bytes.fromhex(line.removeprefix("rcvd:"))
        for line in result.stdout.splitlines() if line.startswith("rcvd:")
    ]
    if result.returncode != 0 or len(replies) != len(requests):
        sys.exit(f"ipmi-raw failed: {result.stderr.strip()}")
    return replies


def signed(int_value: int, bits: int) -> int:
    """Interpret an unsigned value as two's complement."""
    return int_value - (1 << bits) if int_value >= 1 << (bits - 1) else int_value


def linear11(data: bytes) -> float:
    """Decode PMBus LINEAR11: 5-bit exponent, 11-bit mantissa, low byte first."""
    word = int.from_bytes(data, "little")
    return signed(word & 0x7FF, 11) * 2.0 ** signed(word >> 11, 5)


def decode(raw: dict[str, bytes]) -> dict[str, float]:
    """Turn {register name: data bytes} into {register name: value}."""
    sensor_values = {sensor_name: linear11(data) for sensor_name, data in raw.items()
                     if sensor_name not in ("output_volts", "vout_mode")}
    # Output voltage uses its own scale; only the linear mode (top 3 bits = 0) is handled.
    if "output_volts" in raw and "vout_mode" in raw and raw["vout_mode"][0] >> 5 == 0:
        exponent = signed(raw["vout_mode"][0] & 0x1F, 5)
        sensor_values["output_volts"] = int.from_bytes(raw["output_volts"], "little") * 2.0**exponent
    return sensor_values


def to_psu(raw: dict[str, bytes]) -> Psu:
    """Work out the state of one PSU from the registers that answered."""
    if not raw:
        return Psu("missing", {})
    register_values = decode(raw)
    if register_values.get("input_volts", MIN_INPUT_VOLTS) < MIN_INPUT_VOLTS:
        return Psu("unplugged", register_values)
    return Psu("ok", register_values)


def read_psus() -> dict[str, Psu]:
    """Read every PSU. Exits with an error on any fault other than a missing PSU."""
    replies = iter(query())
    psus: dict[str, Psu] = {}
    for psu_item in PSUS:
        raw: dict[str, bytes] = {}
        for i2c_register, register in REGISTERS.items():
            reply = next(replies)
            code, data = reply[1], reply[2:]
            if code == SUCCESS and len(data) == register.length:
                raw[i2c_register] = data
            elif code != NO_ANSWER:  # a real fault: do not report it as a missing PSU
                sys.exit(f"{psu_item} {i2c_register}: unexpected BMC reply {reply.hex(' ')}")
        psus[psu_item] = to_psu(raw)
    return psus


def main() -> None:
    for psu, (state, values) in read_psus().items():
        print(f"{psu}: {state}")
        for name, value in values.items():
            print(f"  {name:<20} {value:8.2f} {REGISTERS[name].unit}")


if __name__ == "__main__":
    main()
