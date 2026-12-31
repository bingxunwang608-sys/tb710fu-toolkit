"""Build and execute a flash plan from a rawprogram package."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from .edl import Edl
from .rawprogram import Program, zero_gaps

SECTOR = 4096


@dataclass
class PlanItem:
    lun: int
    start: int
    sectors: int
    filename: str
    src: Path
    label: str = ""
    needs_pad: bool = False


def resolve_sources(
    pkg: Path, programs: Dict[int, List[Program]], gpt_dir: Optional[Path] = None,
    overrides: Optional[Dict[str, str]] = None,
) -> Dict[str, Path]:
    """Map rawprogram filenames to local files (patched GPT, overrides…)."""
    overrides = overrides or {}
    out: Dict[str, Path] = {}
    for programs_lun in programs.values():
        for p in programs_lun:
            fn = p.filename
            if fn in out:
                continue
            if fn.startswith("gpt_main") or fn.startswith("gpt_backup"):
                if gpt_dir and (gpt_dir / fn).exists():
                    out[fn] = gpt_dir / fn
                else:
                    out[fn] = pkg / fn
            elif fn in overrides:
                out[fn] = Path(overrides[fn])
            else:
                out[fn] = pkg / fn
    return out


def build_plan(
    pkg: Path, programs: Dict[int, List[Program]], sources: Dict[str, Path]
) -> List[PlanItem]:
    plan: List[PlanItem] = []
    for lun in sorted(programs):
        for p in programs[lun]:
            src = sources.get(p.filename)
            if src is None:
                raise FileNotFoundError(f"no source for {p.filename}")
            size = src.stat().st_size if src.exists() else 0
            want = p.num_sectors * SECTOR
            if size > want:
                raise ValueError(f"{p.filename}: {size} > {want} ({p.num_sectors} sectors)")
            plan.append(PlanItem(lun, p.start_sector, p.num_sectors, p.filename, src,
                                 p.label, needs_pad=size < want))
    return plan


def zeros_file(tmpdir: Path, sectors: int) -> Path:
    path = tmpdir / f"zeros_{sectors}.bin"
    if not path.exists():
        with open(path, "wb") as f:
            f.write(b"\0" * (sectors * SECTOR))
    return path


def padded_file(tmpdir: Path, src: Path, want_bytes: int) -> Path:
    """Return a zero-padded copy if the image is shorter than the partition."""
    size = src.stat().st_size
    if size == want_bytes:
        return src
    out = tmpdir / ("pad_" + src.name)
    if not out.exists() or out.stat().st_size != want_bytes:
        with open(out, "wb") as w, open(src, "rb") as r:
            while True:
                b = r.read(16 << 20)
                if not b:
                    break
                w.write(b)
            w.write(b"\0" * (want_bytes - size))
    return out


def execute_plan(
    edl: Edl, plan: List[PlanItem], gaps: List[tuple], tmpdir: Path,
    erase_partitions: Optional[List[str]] = None, boot_lun: int = 1,
    do_reset: bool = True, log=print,
) -> None:
    """Write everything in ``plan``; zero super holes; optionally erase data."""
    tmpdir.mkdir(parents=True, exist_ok=True)
    for i, item in enumerate(plan, 1):
        src = item.src
        want = item.sectors * SECTOR
        if src.stat().st_size < want:
            src = padded_file(tmpdir, src, want)
        r = edl.write_file(item.lun, item.start, str(src))
        log(f"[{i}/{len(plan)}] LUN{item.lun} sector {item.start} "
            f"{item.label or item.filename} ({want // 1024} KiB) rc={r.returncode}")
        if r.returncode != 0:
            raise RuntimeError(f"write failed: {item.filename}: {r.stderr[-300:]}")
    for sec, count in gaps:
        z = zeros_file(tmpdir, count)
        r = edl.write_file(0, sec, str(z))
        log(f"zero gap at sector {sec} ({count} sectors) rc={r.returncode}")
        if r.returncode != 0:
            raise RuntimeError("gap zero fill failed")
    for part in erase_partitions or []:
        r = edl.erase(0, part)
        log(f"erase {part}: rc={r.returncode}")
    r = edl.set_boot_lun(boot_lun)
    log(f"setbootablestoragedrive {boot_lun}: rc={r.returncode}")
    if do_reset:
        edl.reset()
        log("reset sent")
