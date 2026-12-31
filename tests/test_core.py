"""Unit tests for the offline parts (no device, no firmware needed)."""

import hashlib
import os
import struct

from tb710fu_toolkit.gpt import apply_patches, eval_expr, parse_nds, verify_crc
from tb710fu_toolkit.rawprogram import Program, zero_gaps
from tb710fu_toolkit.super_verify import hashtree_root

SECTOR = 4096


def test_eval_expr():
    assert eval_expr("NUM_DISK_SECTORS-6.", 1000) == 994
    assert eval_expr("NUM_DISK_SECTORS-1.", 10) == 9
    assert eval_expr("NUM_DISK_SECTORS-5.", 100) == 95
    assert eval_expr("42", 0) == 42


def test_parse_nds():
    assert parse_nds("0=61390848,1=5120") == {0: 61390848, 1: 5120}
    assert parse_nds("4=0x100000") == {4: 1048576}


def _make_gpt() -> bytearray:
    """A minimal 24 KiB gpt_main file (header at sector 1, entries at sector 2)."""
    buf = bytearray(24576)
    ent = bytearray(2 * 128)
    for i, (name, first, last) in enumerate([("boot_a", 10, 60), ("userdata", 100, 200)]):
        e = ent[i * 128:(i + 1) * 128]
        e[0:16] = b"\x11" * 16
        e[16:32] = b"\x22" * 16
        struct.pack_into("<QQQ", e, 32, first, last, 0)
        nm = name.encode("utf-16le")
        e[56:56 + len(nm)] = nm
    buf[8192:8192 + 256] = ent
    h = SECTOR
    buf[h:h + 8] = b"EFI PART"
    struct.pack_into("<II", buf, h + 12, 92, 0)          # header size, crc (will be patched)
    struct.pack_into("<Q", buf, h + 24, 1)               # current lba
    struct.pack_into("<Q", buf, h + 32, 250)             # backup lba (will be patched)
    struct.pack_into("<Q", buf, h + 40, 100)             # first usable
    struct.pack_into("<Q", buf, h + 48, 200)             # last usable (will be patched)
    struct.pack_into("<QIII", buf, h + 72, 2, 2, 128, 0)  # entries lba/num/size/crc
    return buf


PATCH_XML = """
<patches>
  <patch start_sector="2" byte_offset="168" size_in_bytes="8" value="NUM_DISK_SECTORS-6." filename="gpt_main0.bin" what="last partition size"/>
  <patch start_sector="1" byte_offset="48" size_in_bytes="8" value="NUM_DISK_SECTORS-6." filename="gpt_main0.bin" what="last usable"/>
  <patch start_sector="1" byte_offset="32" size_in_bytes="8" value="NUM_DISK_SECTORS-1." filename="gpt_main0.bin" what="backup lba"/>
  <patch start_sector="1" byte_offset="88" size_in_bytes="4" value="CRC32(2,256)" filename="gpt_main0.bin" what="entries crc"/>
  <patch start_sector="1" byte_offset="16" size_in_bytes="4" value="0" filename="gpt_main0.bin" what="zero header crc"/>
  <patch start_sector="1" byte_offset="16" size_in_bytes="4" value="CRC32(1,92)" filename="gpt_main0.bin" what="header crc"/>
  <patch start_sector="2" byte_offset="168" size_in_bytes="8" value="0" filename="DISK" what="should be ignored"/>
</patches>
"""


def test_apply_patches_and_verify():
    bufs = {"gpt_main0.bin": _make_gpt()}
    applied = apply_patches(bufs, PATCH_XML, 1000)
    assert applied == 6  # DISK row is skipped
    hok, eok, hdr = verify_crc(bufs["gpt_main0.bin"])
    assert hok and eok
    assert hdr["last_usable"] == 994
    assert hdr["backup_lba"] == 999
    # userdata entry's last LBA was patched too
    assert struct.unpack_from("<Q", bufs["gpt_main0.bin"], 8192 + 128 + 40)[0] == 994


def test_zero_gaps():
    progs = [
        Program(0, 9609, 670646, "super_1.img"),
        Program(0, 682273, 235672, "super_2.img"),
        Program(0, 918636, 227157, "super_3.img"),
    ]
    gaps = zero_gaps(progs)
    assert gaps[0] == (680255, 2018)
    assert gaps[1] == (917945, 691)


def test_hashtree_root_single_block():
    data = os.urandom(SECTOR)
    root = hashtree_root(lambda off, n: data[off:off + n], SECTOR, b"salt")
    assert root == hashlib.sha256(b"salt" + data).digest()


def test_hashtree_root_two_levels():
    image = os.urandom(SECTOR * 3)
    salt = b"\x01\x02\x03"
    leaf = [hashlib.sha256(salt + image[i * SECTOR:(i + 1) * SECTOR]).digest() for i in range(3)]
    chunk = b"".join(leaf) + b"\0" * (SECTOR - 3 * 32)
    expect = hashlib.sha256(salt + chunk).digest()
    got = hashtree_root(lambda off, n: image[off:off + n], len(image), salt)
    assert got == expect
