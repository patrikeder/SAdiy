"""Linux backends for the BeagleBone Black and Raspberry Pi.

SPI uses spidev (stable API on both boards). GPIO uses sysfs for now because the
python libgpiod API differs between v1 (BBB Debian images) and v2 (newer images).
Replace SysfsGpio with a libgpiod backend once the target image is fixed.
"""
from __future__ import annotations

import fcntl
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Dict, Optional

from .base import AnalogInput, BenchBackend, GpioLine, I2cBus, SpiBus


class SpidevBus(SpiBus):
    def __init__(self, bus: int, device: int, speed_hz: int = 1_000_000, mode: int = 0) -> None:
        import spidev  # imported late so PCs without spidev can still run the sim

        self._spi = spidev.SpiDev()
        self._spi.open(bus, device)
        self._spi.max_speed_hz = speed_hz
        self._spi.mode = mode

    def xfer(self, data: bytes) -> bytes:
        return bytes(self._spi.xfer2(list(data)))

    def close(self) -> None:
        self._spi.close()


# AM335x GPIO banks by register address. Neither the chip order nor the labels can be trusted: on kernel
# 6.18 the chip labelled gpio-0-31 (base 512) is really bank 1, and bank 0 is last (base 608).
AM335X_GPIO_BANKS = {"44e07000": 0, "4804c000": 1, "481ac000": 2, "481ae000": 3}


class SysfsGpio(GpioLine):
    """GPIO via /sys/class/gpio. `number` is the number sysfs uses, see `sysfs_number`.

    `output=None` only exports the line and leaves its direction and level alone: for looking at a line that
    an earlier run may still be driving (opening it as an input would release it)."""

    ROOT = Path("/sys/class/gpio")

    def __init__(self, number: int, output: Optional[bool] = True, initial: int = 0) -> None:
        self._dir = self.ROOT / f"gpio{number}"
        if not self._dir.exists():
            (self.ROOT / "export").write_text(str(number))
        if output is None:
            return
        # "high" / "low" set the direction and the level in one step, so an output never glitches to 0
        direction = ("high" if initial else "low") if output else "in"
        (self._dir / "direction").write_text(direction)

    def direction(self) -> Optional[str]:
        try:
            return (self._dir / "direction").read_text().strip()
        except OSError:
            return None

    def write(self, value: int) -> None:
        (self._dir / "value").write_text("1" if value else "0")

    def read(self) -> int:
        return int((self._dir / "value").read_text().strip())

    def set_direction(self, output: bool, initial: int = 0) -> None:
        (self._dir / "direction").write_text(("high" if initial else "low") if output else "in")


def gpio_bank_bases(root: Path = None) -> Dict[int, int]:
    """The sysfs base number of each GPIO bank, found from each chip's hardware address.
    OSError when a bank can not be identified: a wrong guess would drive the wrong pin."""
    root = SysfsGpio.ROOT if root is None else root
    bases: Dict[int, int] = {}
    for chip in root.glob("gpiochip*"):
        addresses = re.findall(r"([0-9a-f]{8})\.gpio", str((chip / "device").resolve()))
        if addresses and addresses[-1] in AM335X_GPIO_BANKS:
            bases[AM335X_GPIO_BANKS[addresses[-1]]] = int((chip / "base").read_text())
    missing = sorted(set(AM335X_GPIO_BANKS.values()) - set(bases))
    if missing:
        raise OSError(f"could not identify GPIO banks {missing} in {root}: see tools/bringup.py gpio-map")
    return bases


ZYNQ_PS_GPIO_LINES = 118          # 54 MIO + 64 EMIO: the one PS GPIO chip of the Zynq-7000
ZYNQ_EMIO_FIRST = 54              # EMIO line n is offset 54 + n on that chip (and the pin map number on the EBAZ4205)


def zynq_gpio_base(root: Path = None) -> Optional[int]:
    """The sysfs base of the Zynq PS GPIO chip (the one with 118 lines), or None when there is none."""
    root = SysfsGpio.ROOT if root is None else root
    for chip in sorted(root.glob("gpiochip*")):
        try:
            if int((chip / "ngpio").read_text()) >= ZYNQ_PS_GPIO_LINES:
                return int((chip / "base").read_text())
        except (OSError, ValueError):
            continue
    return None


def sysfs_number(number: int, bases: Dict[int, int] = None) -> int:
    """Pin map number (bank * 32 + bit) to the number sysfs uses on this kernel."""
    bases = gpio_bank_bases() if bases is None else bases
    return bases[number // 32] + number % 32


class LinuxI2c(I2cBus):
    """One device on /dev/i2c-<bus>, through plain read / write (needs no extra package)."""

    I2C_SLAVE = 0x0703      # from linux/i2c-dev.h

    def __init__(self, bus: int, address: int) -> None:
        self._fd = os.open(f"/dev/i2c-{bus}", os.O_RDWR)
        try:
            fcntl.ioctl(self._fd, self.I2C_SLAVE, address)
        except OSError:
            os.close(self._fd)
            raise

    def write(self, data: bytes) -> None:
        os.write(self._fd, data)

    def read(self, count: int) -> bytes:
        return os.read(self._fd, count)

    def close(self) -> None:
        os.close(self._fd)


class IioChannel(AnalogInput):
    """On-chip ADC channel through IIO sysfs."""

    def __init__(self, channel: int, device: str = "iio:device0") -> None:
        self._path = Path(f"/sys/bus/iio/devices/{device}/in_voltage{channel}_raw")

    def read_raw(self) -> int:
        return int(self._path.read_text().strip())


class LinuxBackend(BenchBackend):
    """The real board. Bus and device numbers come from the [bench] config section."""

    name = "BBB (sysfs GPIO, spidev, i2c-dev, IIO)"
    DEV = Path("/dev")

    def __init__(self, spi_bus: int = 1, spi_device: int = 0, spi_hz: int = 1_000_000, i2c_bus: int = 2,
                 i2c_address: int = 0x25, iio_device: str = "iio:device0") -> None:
        self._spi_args = (spi_bus, spi_device, spi_hz)
        self._i2c_args = (i2c_bus, i2c_address)
        self._iio_device = iio_device
        self._bases: Dict[int, int] = {}

    @property
    def can_mux(self) -> bool:
        return shutil.which("config-pin") is not None

    def gpio(self, number: int, output: bool = False, initial: int = 0) -> SysfsGpio:
        if not self._bases:
            self._bases = gpio_bank_bases()
        return SysfsGpio(sysfs_number(number, self._bases), output, initial)

    def spi(self) -> SpidevBus:
        bus, device, _hz = self._spi_args
        try:
            return SpidevBus(*self._spi_args)
        except OSError as exc:
            found = ", ".join(sorted(p.name for p in self.DEV.glob("spidev*"))) or "none"
            raise OSError(f"could not open /dev/spidev{bus}.{device} ({exc}). Present: {found}. "
                          "Set spi_bus and spi_device under [bench] in local.toml, then restart sweepd") from exc

    def i2c(self, address: Optional[int] = None) -> LinuxI2c:
        bus, default = self._i2c_args
        return LinuxI2c(bus, default if address is None else address)

    def ain(self, channel: int) -> IioChannel:
        return IioChannel(channel, self._iio_device)

    def set_mux(self, config_pin_name: str, mode: str) -> None:
        try:
            subprocess.run(["config-pin", config_pin_name, mode], check=True, capture_output=True, text=True, timeout=5)
        except subprocess.CalledProcessError as exc:
            raise OSError(f"config-pin {config_pin_name} {mode}: {exc.stderr.strip() or exc}") from exc
        except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
            raise OSError(f"config-pin {config_pin_name} {mode}: {exc}") from exc
