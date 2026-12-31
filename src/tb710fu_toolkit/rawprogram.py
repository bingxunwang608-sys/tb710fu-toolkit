"""Parse Qualcomm rawprogramN.xml files."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List

from .gpt import eval_expr


@dataclass
class Program:
    lun: int
    start_sector: int
    num_sectors: int
    filename: str
    label: str = ""
    raw_start: str = ""


def load_rawprogram(xml_path: Path, lun: int, nds: int) -> List[Program]:
    """Parse one rawprogramN.xml into Program entries (order preserved)."""
    root = ET.parse(xml_path).getroot()
    out: List[Program] = []
    for el in root:
        if el.tag != "program":
            continue
        a = el.attrib
        fn = a.get("filename", "")
        if not fn:
            continue
        out.append(
            Program(
                lun=lun,
                start_sector=eval_expr(a["start_sector"], nds),
                num_sectors=int(a["num_partition_sectors"]),
                filename=fn,
                label=a.get("label", ""),
                raw_start=a["start_sector"],
            )
        )
    return out


def load_package(pkg: Path, nds_map: Dict[int, int]) -> Dict[int, List[Program]]:
    """Load rawprogram0..N.xml for the LUNs in ``nds_map``."""
    out: Dict[int, List[Program]] = {}
    for lun, nds in nds_map.items():
        p = pkg / f"rawprogram{lun}.xml"
        if p.exists():
            out[lun] = load_rawprogram(p, lun, nds)
    return out


def super_spans(programs: List[Program], super_start_sector: int) -> List[tuple]:
    """Return [(relative_byte_offset, file_path_name, size)] for super_*.img."""
    out = []
    for p in programs:
        if p.filename.startswith("super_") and p.filename.endswith(".img"):
            rel = (p.start_sector - super_start_sector) * 4096
            out.append((rel, p.filename, p.num_sectors * 4096))
    out.sort()
    return out


def zero_gaps(programs: List[Program]) -> List[tuple]:
    """Sector ranges between consecutive super_*.img writes (need zero fill)."""
    chunks = [p for p in programs if p.filename.startswith("super_")]
    chunks.sort(key=lambda p: p.start_sector)
    gaps = []
    for a, b in zip(chunks, chunks[1:]):
        end = a.start_sector + a.num_sectors
        if b.start_sector > end:
            gaps.append((end, b.start_sector - end))
    return gaps
