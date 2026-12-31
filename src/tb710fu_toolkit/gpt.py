"""GPT helpers for Qualcomm EDL flash packages.

Three jobs:

* list partition-table entries from a GPT file (main or backup copy)
* apply the QFIL ``patchN.xml`` patches to ``gpt_mainN.bin`` / ``gpt_backupN.bin``
* verify the two CRCs (header and partition-entry array) after patching

QFIL patch semantics (as used by Lenovo / LTBox packages, reverse engineered
from fields that must match after patching):

* a patch addresses the file on the *4096-byte sector grid*:
  ``file_offset = start_sector * 4096 + byte_offset``
* values may be a number, a ``NUM_DISK_SECTORS +/- n`` expression, or
  ``CRC32(sector, length)`` (first argument is a sector number, not a byte
  offset)
* patches must be applied in document order: entry fields first, then the
  entry-array CRC, then zero the header CRC and compute the header CRC.
"""

from __future__ import annotations

import re
import struct
import uuid
import zlib
from pathlib import Path
from typing import Dict, List, Optional, Tuple

SECTOR = 4096
GPT_SIG = b"EFI PART"

NUM_DISK_SECTORS = "NUM_DISK_SECTORS"

# The 6 UFS LUNs of TB710FU as reported by the device (printgpt), in 4096-byte
# sectors.  Keep this preset for convenience; other boards pass --nds.
TB710FU_NDS = {0: 61390848, 1: 5120, 2: 5120, 3: 8192, 4: 1048576, 5: 8192}


def parse_nds(spec: str) -> Dict[int, int]:
    """Parse ``0=61390848,1=5120,...`` into {lun: sectors}."""
    out: Dict[int, int] = {}
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        lun, val = part.split("=", 1)
        out[int(lun)] = int(val, 0)
    return out


def eval_expr(expr: str, nds: int) -> int:
    """Evaluate a patch expression: plain number or NUM_DISK_SECTORS +/- n."""
    e = expr.strip()
    if e.endswith("."):  # QFIL writes "NUM_DISK_SECTORS-6."
        e = e[:-1]
    e = e.replace(NUM_DISK_SECTORS, str(nds)).replace(" ", "")
    if not re.fullmatch(r"[0-9+\-]+", e):
        raise ValueError(f"unsupported patch expression: {expr!r}")
    return int(eval(e))  # noqa: S307 - restricted by the regex above


def _patch_value(value: str, nds: int, buf: bytearray) -> int:
    v = value.strip()
    m = re.fullmatch(r"CRC32\((.+),(.+)\)", v)
    if m:
        start = eval_expr(m.group(1), nds) * SECTOR
        length = eval_expr(m.group(2), nds)
        return zlib.crc32(buf[start:start + length]) & 0xFFFFFFFF
    return eval_expr(v, nds)


_PATCH_RE = re.compile(r"<patch\b[^>]*>")


def _attr(tag: str, name: str) -> str:
    m = re.search(name + r'="([^"]*)"', tag)
    if not m:
        raise ValueError(f"patch tag missing {name}: {tag[:120]}")
    return m.group(1)


def apply_patches(
    buffers: Dict[str, bytearray], patch_xml: str, nds: int
) -> int:
    """Apply file-targeted patches (gpt_mainN.bin / gpt_backupN.bin) in order.

    ``buffers`` maps file name -> mutable bytearray.  Returns patches applied.
    Entries with another ``filename`` (e.g. ``DISK``) are skipped: they are
    the same operation expressed for on-disk memory.
    """
    applied = 0
    for m in _PATCH_RE.finditer(patch_xml):
        tag = m.group(0)
        fn = _attr(tag, "filename")
        if fn not in buffers:
            continue
        buf = buffers[fn]
        start_sector = eval_expr(_attr(tag, "start_sector"), nds)
        byte_offset = int(_attr(tag, "byte_offset"), 0)
        size = int(_attr(tag, "size_in_bytes"), 0)
        value = _patch_value(_attr(tag, "value"), nds, buf)
        off = start_sector * SECTOR + byte_offset
        buf[off:off + size] = value.to_bytes(size, "little")
        applied += 1
    return applied


def find_header(buf: bytes) -> int:
    i = buf.find(GPT_SIG)
    if i < 0:
        raise ValueError("GPT header signature not found")
    return i


def parse_header(buf: bytes) -> dict:
    """Parse the GPT header fields we care about."""
    i = find_header(buf)
    hdr = buf[i:i + 92]
    if len(hdr) < 92:
        raise ValueError("truncated GPT header")
    hsize, hcrc = struct.unpack_from("<II", hdr, 12)
    cur = struct.unpack_from("<Q", hdr, 24)[0]
    bak = struct.unpack_from("<Q", hdr, 32)[0]
    first_usable = struct.unpack_from("<Q", hdr, 40)[0]
    last_usable = struct.unpack_from("<Q", hdr, 48)[0]
    entries_lba, num, esz, ecrc = struct.unpack_from("<QIII", hdr, 72)
    return {
        "header_offset": i,
        "hsize": hsize,
        "hcrc": hcrc,
        "current_lba": cur,
        "backup_lba": bak,
        "first_usable": first_usable,
        "last_usable": last_usable,
        "entries_lba": entries_lba,
        "num_entries": num,
        "entry_size": esz,
        "entries_crc": ecrc,
    }


def _entries_offset(buf: bytes, is_backup: bool, hdr: dict) -> int:
    # In the package files the primary GPT has its entries at sector 2 and the
    # backup copy stores them at offset 0 (its header sits at sector 4).
    return 0 if is_backup else hdr["entries_lba"] * SECTOR


def list_entries(buf: bytes, is_backup: bool = False) -> List[Dict]:
    """Return non-empty entries: name, type GUID, first/last LBA, flags."""
    hdr = parse_header(buf)
    base = _entries_offset(buf, is_backup, hdr)
    out = []
    for k in range(hdr["num_entries"]):
        e = buf[base + k * hdr["entry_size"]: base + (k + 1) * hdr["entry_size"]]
        if len(e) < 128 or e[:16] == b"\0" * 16:
            continue
        name = e[56:128].decode("utf-16le", "ignore").split("\0")[0]
        first, last = struct.unpack_from("<QQ", e, 32)
        flags = struct.unpack_from("<Q", e, 48)[0]
        out.append(
            {
                "index": k,
                "name": name,
                "type": str(uuid.UUID(bytes_le=bytes(e[:16]))),
                "first_lba": first,
                "last_lba": last,
                "flags": flags,
            }
        )
    return out


def verify_crc(buf: bytes, is_backup: bool = False) -> Tuple[bool, bool, dict]:
    """Check header CRC and partition-entry-array CRC.

    Returns (header_ok, entries_ok, header-and-entry info).
    """
    hdr = parse_header(buf)
    i = hdr["header_offset"]
    tmp = bytearray(buf[i:i + hdr["hsize"]])
    tmp[16:20] = b"\0\0\0\0"
    header_ok = (zlib.crc32(tmp) & 0xFFFFFFFF) == hdr["hcrc"]
    base = _entries_offset(buf, is_backup, hdr)
    arr = buf[base: base + hdr["num_entries"] * hdr["entry_size"]]
    entries_ok = (zlib.crc32(arr) & 0xFFFFFFFF) == hdr["entries_crc"]
    return header_ok, entries_ok, hdr


def patch_lun(pkg: Path, lun: int, nds: int, out_dir: Path) -> Dict:
    """Read gpt_mainN/gpt_backupN + patchN.xml, patch, write to out_dir."""
    main_name = f"gpt_main{lun}.bin"
    back_name = f"gpt_backup{lun}.bin"
    bufs: Dict[str, bytearray] = {
        main_name: bytearray((pkg / main_name).read_bytes()),
        back_name: bytearray((pkg / back_name).read_bytes()),
    }
    xml = (pkg / f"patch{lun}.xml").read_text(errors="replace")
    applied = apply_patches(bufs, xml, nds)
    out_dir.mkdir(parents=True, exist_ok=True)
    results = {}
    for name, buf in bufs.items():
        is_backup = name == back_name
        (out_dir / name).write_bytes(buf)
        hok, eok, hdr = verify_crc(buf, is_backup)
        results[name] = {
            "patches": applied,
            "header_crc_ok": hok,
            "entries_crc_ok": eok,
            "last_usable": hdr["last_usable"],
        }
    return results


def patch_package(
    pkg: Path, nds_map: Dict[int, int], out_dir: Optional[Path] = None
) -> Dict[int, Dict]:
    """Patch every LUN present in ``nds_map``; returns per-LUN results."""
    out_dir = out_dir or (pkg / "gpt_patched")
    results = {}
    for lun, nds in sorted(nds_map.items()):
        if not (pkg / f"gpt_main{lun}.bin").exists():
            continue
        results[lun] = patch_lun(pkg, lun, nds, out_dir)
    return results
