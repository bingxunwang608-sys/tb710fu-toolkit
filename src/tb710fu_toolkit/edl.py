"""Thin subprocess wrapper around the ``edl`` client (bkerler/edl, a.k.a. edl.py).

The toolkit does not bundle EDL or any proprietary loader (firehose .melf).
Provide them yourself::

    tb710fu flash --pkg DIR --loader xbl_s_devprg_ns.melf \
        --edl "/path/to/venv/bin/python /path/to/edl.py"

Notes learned on TB710FU:

* ``ws``/``rs``/``e``/``printgpt`` accept ``--memory=ufs --sectorsize=4096``
* ``setbootablestoragedrive`` and ``reset`` do **not** accept ``--memory``
  (docopt rejects the whole command line)
* a killed ``edl.py`` leaves the device stuck in firehose: re-enter 9008
"""

from __future__ import annotations

import shlex
import subprocess
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Edl:
    cmd: List[str]
    loader: str
    memory: str = "ufs"
    sectorsize: int = 4096
    quiet: bool = True

    @classmethod
    def from_string(cls, cmd: str, loader: str, **kw) -> "Edl":
        return cls(cmd=shlex.split(cmd), loader=loader, **kw)

    def _mem(self, lun: Optional[int]) -> List[str]:
        a: List[str] = []
        if lun is not None:
            a.append(f"--lun={lun}")
        a += [f"--memory={self.memory}", f"--sectorsize={self.sectorsize}",
              f"--loader={self.loader}"]
        return a

    def run(self, args: List[str], timeout: int = 900) -> subprocess.CompletedProcess:
        return subprocess.run(self.cmd + args, capture_output=True, text=True,
                              timeout=timeout)

    def printgpt(self, lun: int) -> subprocess.CompletedProcess:
        return self.run(["printgpt"] + self._mem(lun), timeout=120)

    def read_sectors(self, lun: int, sector: int, count: int, out: str) -> subprocess.CompletedProcess:
        return self.run(["rs", str(sector), str(count), out] + self._mem(lun))

    def write_file(self, lun: int, sector: int, path: str, timeout: int = 1800) -> subprocess.CompletedProcess:
        return self.run(["ws", str(sector), path] + self._mem(lun), timeout=timeout)

    def erase(self, lun: int, partition: str, timeout: int = 1800) -> subprocess.CompletedProcess:
        return self.run(["e", partition] + self._mem(lun), timeout=timeout)

    def set_boot_lun(self, lun: int) -> subprocess.CompletedProcess:
        return self.run(["setbootablestoragedrive", str(lun), f"--loader={self.loader}"], timeout=120)

    def reset(self) -> subprocess.CompletedProcess:
        return self.run(["reset", f"--loader={self.loader}"], timeout=120)
