"""Verify a split ``super`` image against dm-verity hashtree descriptors.

The PixelOS/LTBox style package splits ``super`` into 5 ``super_N.img``
chunks with holes between some of them.  This module reads the logical
partition extents from the LP metadata inside ``super_1.img``, computes the
dm-verity Merkle root of every hashtree-backed partition (from ``vbmeta`` /
``vbmeta_system``) and reports PASS/FAIL.

Reading follows the rawprogram writes: chunk positions come from
``rawprogram0.xml``; bytes covered by no chunk are treated as zero (the
flasher must zero those holes for dm-verity to pass).
"""

from __future__ import annotations

import hashlib
import os
import struct
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

LP_GEOMETRY_OFFSET = 4096
LP_METADATA_OFFSET = 12288


class SuperReader:
    """Read a virtual super image built from (rel_offset, path, size) spans."""

    def __init__(self, spans: Sequence[Tuple[int, str, int]]):
        self.spans = sorted(spans)
        self._fds = [(off, size, os.open(path, os.O_RDONLY)) for off, path, size in self.spans]

    def close(self) -> None:
        for _, _, fd in self._fds:
            os.close(fd)

    def __enter__(self) -> "SuperReader":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def read(self, offset: int, n: int) -> bytes:
        out = bytearray()
        cur = offset
        end = offset + n
        while cur < end:
            hit = None
            for off, size, fd in self._fds:
                if off <= cur < off + size:
                    hit = (off, size, fd)
                    break
            if hit is None:
                nxt = [off for off, _, _ in self._fds if off > cur]
                stop = min(end, nxt[0]) if nxt else end
                out.extend(b"\0" * (stop - cur))
                cur = stop
            else:
                off, size, fd = hit
                take = min(end - cur, off + size - cur)
                out.extend(os.pread(fd, take, cur - off))
                cur += take
        return bytes(out)


def parse_lp_extents(reader: SuperReader) -> Dict[str, List[Tuple[int, int]]]:
    """Parse LP metadata (slot 0) -> {partition_name: [(byte_off, byte_len)]}."""
    geom = reader.read(LP_GEOMETRY_OFFSET, 52)
    magic, _size, _sha, md_max, _slots, _lbs = struct.unpack("<II32sIII", geom[:52])
    if magic != 0x616C4467:
        raise ValueError("LP geometry magic not found at super+4096")
    md = reader.read(LP_METADATA_OFFSET, md_max)
    if md[:4] != b"0PLA":
        raise ValueError("LP metadata magic not found at super+12288")
    hsize = struct.unpack_from("<H", md, 8)[0]
    po, pn, pe = struct.unpack_from("<III", md, 80)
    eo, en, ee = struct.unpack_from("<III", md, 92)
    tb = hsize
    out: Dict[str, List[Tuple[int, int]]] = {}
    for i in range(pn):
        b = md[tb + po + i * pe: tb + po + (i + 1) * pe]
        name = b[:36].split(b"\0")[0].decode()
        _attr, first_ext, num_ext, _grp = struct.unpack_from("<IIII", b, 36)
        exts = []
        for j in range(first_ext, first_ext + num_ext):
            nsec, _tt, fsec, _ts = struct.unpack(
                "<QIQI", md[tb + eo + j * ee: tb + eo + (j + 1) * ee]
            )
            if nsec:
                exts.append((fsec * 512, nsec * 512))
        if exts:
            out[name] = exts
    return out


@dataclass
class Descriptor:
    kind: str  # "hashtree" | "hash"
    name: str
    image_size: int
    salt: bytes
    digest: bytes
    hash_algorithm: str = "sha256"
    data_block_size: int = 4096
    hash_block_size: int = 4096
    tree_offset: int = 0
    tree_size: int = 0


def _round8(n: int) -> int:
    return (n + 7) & ~7


def parse_vbmeta_descriptors(buf: bytes) -> List[Descriptor]:
    """Parse the descriptors of a vbmeta image (AVB, big-endian)."""
    if buf[:4] != b"AVB0":
        raise ValueError("not an AVB vbmeta image (magic AVB0 missing)")
    auth_size = struct.unpack_from(">Q", buf, 12)[0]
    desc_off, desc_size = struct.unpack_from(">QQ", buf, 96)
    base = 256 + auth_size + desc_off
    area = buf[base: base + desc_size]
    out: List[Descriptor] = []
    off = 0
    while off + 16 <= len(area):
        tag, nbf = struct.unpack_from(">QQ", area, off)
        if tag == 0 and nbf == 0:  # zero padding after the last descriptor
            break
        total = 16 + _round8(nbf)
        if tag == 1:  # hashtree descriptor
            (
                _version, image_size, tree_offset, tree_size, data_bs, hash_bs,
                _fec_roots, _fec_off, _fec_size, alg, name_len, salt_len,
                digest_len, _flags, _reserved,
            ) = struct.unpack_from(">LQQQLLLQQ32sLLLL60s", area, off + 16)
            p = off + 180
            name = area[p:p + name_len].decode(); p += name_len
            salt = area[p:p + salt_len]; p += salt_len
            digest = area[p:p + digest_len]
            out.append(Descriptor(
                kind="hashtree", name=name, image_size=image_size,
                salt=salt, digest=digest,
                hash_algorithm=alg.split(b"\0")[0].decode(),
                data_block_size=data_bs, hash_block_size=hash_bs,
                tree_offset=tree_offset, tree_size=tree_size,
            ))
        elif tag == 2:  # hash descriptor
            image_size, alg, name_len, salt_len, digest_len, _flags, _res = \
                struct.unpack_from(">Q32sLLLL60s", area, off + 16)
            p = off + 132
            name = area[p:p + name_len].decode(); p += name_len
            salt = area[p:p + salt_len]; p += salt_len
            digest = area[p:p + digest_len]
            out.append(Descriptor(
                kind="hash", name=name, image_size=image_size,
                salt=salt, digest=digest,
                hash_algorithm=alg.split(b"\0")[0].decode(),
            ))
        off += total
    return out


def _logical_reader(reader: SuperReader, extents: List[Tuple[int, int]]) -> Callable[[int, int], bytes]:
    def read_logical(offset: int, n: int) -> bytes:
        out = bytearray()
        cur = offset
        rem = n
        for seg_off, seg_len in extents:
            if rem <= 0:
                break
            if cur >= seg_len:
                cur -= seg_len
                continue
            take = min(rem, seg_len - cur)
            out.extend(reader.read(seg_off + cur, take))
            cur = 0
            rem -= take
        if rem > 0:
            out.extend(b"\0" * rem)
        return bytes(out)
    return read_logical


def hashtree_root(
    read_logical: Callable[[int, int], bytes],
    image_size: int,
    salt: bytes,
    alg: str = "sha256",
    data_block_size: int = 4096,
    hash_block_size: int = 4096,
    batch_blocks: int = 256,
) -> bytes:
    """Compute the dm-verity Merkle root of an image."""
    h = hashlib.new(alg)
    digest_size = h.digest_size
    nblocks = (image_size + data_block_size - 1) // data_block_size
    level: List[bytes] = []
    for start in range(0, nblocks, batch_blocks):
        cnt = min(batch_blocks, nblocks - start)
        raw = read_logical(start * data_block_size, cnt * data_block_size)
        if len(raw) < cnt * data_block_size:
            raw += b"\0" * (cnt * data_block_size - len(raw))
        for k in range(cnt):
            level.append(hashlib.new(alg, salt + raw[k * data_block_size:(k + 1) * data_block_size]).digest())
    per_node = hash_block_size // digest_size
    while len(level) > 1:
        nxt: List[bytes] = []
        for i in range(0, len(level), per_node):
            chunk = b"".join(level[i: i + per_node])
            chunk += b"\0" * (hash_block_size - len(chunk))
            nxt.append(hashlib.new(alg, salt + chunk).digest())
        level = nxt
    return level[0] if level else b""


def verify_descriptor(
    reader: SuperReader, exts: Dict[str, List[Tuple[int, int]]], d: Descriptor
) -> Optional[bool]:
    """Verify one hashtree descriptor; None when the partition isn't in LP."""
    key = d.name + "_a" if d.name + "_a" in exts else d.name
    if key not in exts:
        return None
    root = hashtree_root(
        _logical_reader(reader, exts[key]), d.image_size, d.salt,
        d.hash_algorithm, d.data_block_size, d.hash_block_size,
    )
    return root == d.digest
