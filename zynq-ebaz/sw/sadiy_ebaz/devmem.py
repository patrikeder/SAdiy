"""32-bit register access to the PL sweep core through /dev/mem (lane L, S7).

`DevMemRegs(base).read` / `.write` are the `reg_read(offset)` / `reg_write(offset, value)` callables that
`RegOffload` takes. No UIO driver and no interrupt: completion is polled (STATUS.done).

The kernel needs CONFIG_DEVMEM=y and CONFIG_STRICT_DEVMEM unset (both true in the ebaz4205_sadiy image).
Only touch the core after the bitstream is loaded: an AXI access to an unconfigured PL range stalls the CPU.
`path` may be a regular file for tests.
"""
from __future__ import annotations

import itertools
import mmap
import os
from pathlib import Path
from typing import Optional

import numpy as np

DEFAULT_BASE = 0x43C00000   # M_AXI_GP0, fixed in the Vivado address map (handover-F2)
DEFAULT_SIZE = 0x1000
FPGA_STATE = Path("/sys/class/fpga_manager/fpga0/state")   # "operating" once a bitstream is loaded


def pl_not_ready(state_path: Path = FPGA_STATE) -> Optional[str]:
    """Why the PL registers must not be touched yet ("PL is unconfigured"), or None when the PL is configured or
    the state cannot be read (not a board with an FPGA manager: DevMemRegs then fails or is the caller's choice)."""
    try:
        state = Path(state_path).read_text().strip()
    except OSError:
        return None
    return None if state == "operating" else f"PL is {state}"
PAGE = mmap.PAGESIZE


class DevMemRegs:
    def __init__(self, base: int = DEFAULT_BASE, size: int = DEFAULT_SIZE, path: str = "/dev/mem") -> None:
        if base % PAGE:
            raise ValueError(f"base 0x{base:X} is not page aligned")
        if size <= 0 or size % 4:
            raise ValueError("size must be a positive multiple of 4")
        self.base, self.size = base, size
        self._fd = os.open(path, os.O_RDWR | os.O_SYNC)
        try:
            self._mm = mmap.mmap(self._fd, size, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE,
                                 offset=base)
        except Exception:
            os.close(self._fd)
            raise
        self._w = memoryview(self._mm).cast("I")   # one aligned 32-bit access per item

    def _index(self, offset: int) -> int:
        if offset % 4 or not 0 <= offset < self.size:
            raise ValueError(f"bad register offset 0x{offset:X}")
        return offset >> 2

    def read(self, offset: int) -> int:
        return self._w[self._index(offset)]

    def read_repeated(self, offset: int, count: int) -> list:
        """`count` reads of the same register (a FIFO-like data port), one bus access each. The loop runs in C:
        on the board this is several times faster than calling `read` per word."""
        return list(map(self._w.__getitem__, itertools.repeat(self._index(offset), count)))

    def read_block(self, offset: int, count: int) -> np.ndarray:
        """`read_repeated` as a uint32 array, without a Python object per word: numpy picks element 0 of a one-element
        view of the register `count` times. That `take` does one 32-bit load per index is how numpy is built, not a
        promise of its API: the caller has to check it (`RegOffload._read_results` looks at RESULT_ADDR)."""
        i = self._index(offset)
        return np.frombuffer(self._w[i:i + 1], dtype=np.uint32).take(np.zeros(count, dtype=np.intp))

    def write(self, offset: int, value: int) -> None:
        self._w[self._index(offset)] = value & 0xFFFFFFFF

    def close(self) -> None:
        self._w.release()
        self._mm.close()
        os.close(self._fd)

    def __enter__(self) -> "DevMemRegs":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
