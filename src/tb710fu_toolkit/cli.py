"""Command line interface for tb710fu-toolkit."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .edl import Edl
from .flash import build_plan, execute_plan, resolve_sources
from .gpt import TB710FU_NDS, list_entries, parse_nds, patch_package, verify_crc
from .rawprogram import load_package, load_rawprogram, super_spans, zero_gaps
from .super_verify import (
    SuperReader, parse_lp_extents, parse_vbmeta_descriptors, verify_descriptor,
)

DEFAULT_NDS = ",".join(f"{k}={v}" for k, v in TB710FU_NDS.items())


def cmd_gpt_info(args: argparse.Namespace) -> int:
    buf = Path(args.file).read_bytes()
    is_backup = args.backup
    hok, eok, hdr = verify_crc(buf, is_backup)
    print(f"header CRC ok: {hok}   entries CRC ok: {eok}")
    print(f"last_usable_lba: {hdr['last_usable']}  entries: {hdr['num_entries']} × {hdr['entry_size']}")
    for e in list_entries(buf, is_backup):
        print(f"  [{e['index']:>3}] {e['name']:<24} {e['first_lba']:>10}–{e['last_lba']:<10} "
              f"flags=0x{e['flags']:016x} type={e['type']}")
    return 0


def cmd_gpt_patch(args: argparse.Namespace) -> int:
    pkg = Path(args.pkg)
    nds = parse_nds(args.nds)
    out = Path(args.out) if args.out else pkg / "gpt_patched"
    results = patch_package(pkg, nds, out)
    bad = 0
    for lun, res in results.items():
        for name, r in res.items():
            ok = r["header_crc_ok"] and r["entries_crc_ok"]
            bad += 0 if ok else 1
            print(f"LUN{lun} {name:<18} patches={r['patches']:<3} "
                  f"hdrCRC={'ok' if r['header_crc_ok'] else 'BAD'} "
                  f"entCRC={'ok' if r['entries_crc_ok'] else 'BAD'} "
                  f"last_usable={r['last_usable']}")
    print(f"written to {out}")
    return 1 if bad else 0


def cmd_verify_super(args: argparse.Namespace) -> int:
    pkg = Path(args.pkg)
    nds = parse_nds(args.nds)
    programs = load_rawprogram(pkg / "rawprogram0.xml", 0, nds[0])
    spans = [(rel, str(pkg / fn), size)
             for rel, fn, size in super_spans(programs, args.super_start_sector)]
    if not spans:
        print("no super_*.img chunks found in rawprogram0.xml", file=sys.stderr)
        return 2
    with SuperReader(spans) as reader:
        exts = parse_lp_extents(reader)
        descs = []
        for name in args.vbmeta.split(","):
            descs += parse_vbmeta_descriptors((pkg / name.strip()).read_bytes())
        fails = 0
        for d in descs:
            if d.kind != "hashtree":
                continue
            res = verify_descriptor(reader, exts, d)
            if res is None:
                print(f"{d.name:<16} SKIP (not in LP metadata)")
                continue
            print(f"{d.name:<16} {'PASS' if res else 'FAIL'}  "
                  f"image_size={d.image_size} alg={d.hash_algorithm}")
            fails += 0 if res else 1
    return 1 if fails else 0


def _load_plan(args: argparse.Namespace):
    pkg = Path(args.pkg)
    nds = parse_nds(args.nds)
    programs = load_package(pkg, nds)
    gpt_dir = Path(args.gpt_dir) if getattr(args, "gpt_dir", None) else None
    if gpt_dir is None and (pkg / "gpt_patched").is_dir():
        gpt_dir = pkg / "gpt_patched"
    overrides = {}
    for item in getattr(args, "override", []) or []:
        k, v = item.split("=", 1)
        overrides[k] = v
    sources = resolve_sources(pkg, programs, gpt_dir, overrides)
    plan = build_plan(pkg, programs, sources)
    gaps = zero_gaps(programs.get(0, []))
    return pkg, nds, programs, plan, gaps


def cmd_plan(args: argparse.Namespace) -> int:
    pkg, nds, programs, plan, gaps = _load_plan(args)
    total = sum(i.sectors for i in plan) * 4096
    for i in plan:
        src = i.src
        note = ""
        if not src.exists():
            note = "MISSING"
        elif i.needs_pad:
            note = f"pad to {i.sectors * 4096}"
        print(f"LUN{i.lun} {i.start:>9} +{i.sectors:<8} {i.filename:<22} "
              f"{i.label:<16} {'' if src.exists() else note}")
    print(f"\n{len(plan)} writes, {total / 1e9:.2f} GB")
    for sec, cnt in gaps:
        print(f"gap: LUN0 sector {sec} +{cnt} (must be zero-filled for dm-verity)")
    return 0


def cmd_flash(args: argparse.Namespace) -> int:
    pkg, nds, programs, plan, gaps = _load_plan(args)
    missing = [i.filename for i in plan if not i.src.exists()]
    if missing:
        print("missing files:", ", ".join(missing[:10]), file=sys.stderr)
        return 2
    print(f"flash plan: {len(plan)} writes, {sum(i.sectors for i in plan) * 4096 / 1e9:.2f} GB, "
          f"{len(gaps)} gap(s)")
    if args.dry_run:
        return cmd_plan(args)
    if not args.yes:
        print("refusing to flash without --yes (use --dry-run to preview)", file=sys.stderr)
        return 2
    edl = Edl.from_string(args.edl, args.loader)
    erase = [p for p in (args.erase or "").split(",") if p]
    execute_plan(edl, plan, gaps, Path(args.tmpdir or (pkg / ".tb710fu-tmp")),
                 erase_partitions=erase, boot_lun=args.boot_lun,
                 do_reset=not args.no_reset)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tb710fu",
        description="EDL rescue & flash toolkit for Lenovo TB710FU (Xiaoxin Pad Pro GT, SM8650)",
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    def add_pkg(sp):
        sp.add_argument("--pkg", required=True, help="directory with rawprogram*.xml / gpt / images")
        sp.add_argument("--nds", default=DEFAULT_NDS,
                        help="NUM_DISK_SECTORS per LUN, e.g. 0=61390848,1=5120,… (default: TB710FU)")

    sp = sub.add_parser("gpt-info", help="list partitions of a GPT file and check its CRCs")
    sp.add_argument("file")
    sp.add_argument("--backup", action="store_true", help="file is a backup GPT copy")
    sp.set_defaults(func=cmd_gpt_info)

    sp = sub.add_parser("gpt-patch", help="apply patchN.xml to gpt_mainN/gpt_backupN")
    add_pkg(sp)
    sp.add_argument("--out", help="output directory (default: PKG/gpt_patched)")
    sp.set_defaults(func=cmd_gpt_patch)

    sp = sub.add_parser("verify-super", help="verify split super chunks against dm-verity roots")
    add_pkg(sp)
    sp.add_argument("--super-start-sector", type=int, default=9608,
                    help="LUN0 sector where super starts (default 9608, TB710FU)")
    sp.add_argument("--vbmeta", default="vbmeta.img,vbmeta_system.img",
                    help="comma separated vbmeta images holding the hashtree descriptors")
    sp.set_defaults(func=cmd_verify_super)

    sp = sub.add_parser("plan", help="show what a flash would write (no device access)")
    add_pkg(sp)
    sp.add_argument("--gpt-dir", help="directory with patched GPT files (default: PKG/gpt_patched if present)")
    sp.add_argument("--override", action="append", metavar="NAME=PATH",
                    help="override a rawprogram filename with another file")
    sp.set_defaults(func=cmd_plan)

    sp = sub.add_parser("flash", help="write a rawprogram package through EDL (requires device in 9008)")
    add_pkg(sp)
    sp.add_argument("--loader", required=True, help="firehose loader (.melf/.mbn)")
    sp.add_argument("--edl", default="edl", help="edl command, e.g. 'edl' or 'python edl.py'")
    sp.add_argument("--gpt-dir")
    sp.add_argument("--override", action="append", metavar="NAME=PATH")
    sp.add_argument("--erase", help="comma separated partitions to erase after writing (e.g. userdata,metadata)")
    sp.add_argument("--boot-lun", type=int, default=1, help="UFS boot LUN to set (default 1)")
    sp.add_argument("--no-reset", action="store_true")
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--yes", action="store_true", help="confirm writing to the device")
    sp.add_argument("--tmpdir")
    sp.set_defaults(func=cmd_flash)
    return p


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
