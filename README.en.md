# tb710fu-toolkit

English · [简体中文](README.md)

**Linux CLI toolkit for EDL rescue & flashing of the Lenovo TB710FU (Xiaoxin Pad Pro GT, topaz, SM8650).**

Pure Python standard library — no Windows / QFIL / LTBox GUI needed. It reads Qualcomm
`rawprogram*.xml` / `patch*.xml`, verifies dm-verity roots offline, and drives a 9008 device
through `edl`.

```
pip install .
tb710fu gpt-patch    --pkg <firmware-dir>
tb710fu verify-super --pkg <firmware-dir>
tb710fu plan         --pkg <firmware-dir>
tb710fu flash        --pkg <firmware-dir> --loader xbl_s_devprg_ns.melf --yes
```

## System compatibility at a glance

> Full details: [`docs/compatibility.md`](docs/compatibility.md) (Chinese)

| # | System | Version / base | Compatibility | Difficulty | Status |
|:---:|---|---|---|:---:|---:|---|
| 🥇 | **ZUXOS (CN stock)** | 2.5.10.114 · Android 17 (CN) | `██████████` 10 | `▁▁▁▁▁▁▁▁▁▁` 1 | ✅ official |
| 🥈 | **PixelOS** | 17.0-20261201 · topaz · Android 17 | `████████░░` 8 | `████████░░` 8 | ✅ tested working |
| 🥉 | **UniXNU (macOS 27)** | v18 · macOS 27 bring-up | `███████░░░` 7 | `██████████` 10 | 🟡 subsystems verified, paused |
| ❌ | **LMSA ROW package** | 18.5.10.114 · ROW | `░░░░░░░░░░` 0 | `████░░░░░░` 4 | ❌ region-locked, do not try |

## Commands

| Command | What it does | Needs device? |
|---|---|---|
| `gpt-patch` | Apply `patch*.xml` to `gpt_mainN/gpt_backupN.bin` (`NUM_DISK_SECTORS`, ordered CRC32) and verify CRCs | no |
| `verify-super` | Read `super_1..5.img` + LP metadata, compute dm-verity Merkle roots, compare with `vbmeta` / `vbmeta_system` | no |
| `plan` | Parse `rawprogram*.xml` and list every write, padding and super hole | no |
| `flash` | Execute the plan via EDL: zero-pad, zero-fill super holes, erase data, `setbootablestoragedrive`, reset | yes (9008) |
| `gpt-info` | List partition entries of a GPT file and check CRCs | no |

## Install

```bash
pip install .
```

`flash` also needs `edl` (bkerler/edl) and your firmware's firehose loader
(e.g. `xbl_s_devprg_ns.melf`). **No firmware or loader is bundled in this repo.**

```bash
tb710fu flash --pkg ./ltbox_PixelOS_topaz-... \
  --loader xbl_s_devprg_ns.melf \
  --edl "/path/to/venv/bin/python /path/to/edl.py" \
  --erase userdata,metadata --yes
```

## Entering 9008 (EDL)

Unplug USB → hold **power** 15–20 s until the screen is black → hold **volume-up** while
plugging the cable back in → wait 5–10 s → `lsusb` shows `05c6:9008`.

## Disclaimer

- Flashing is risky — you are responsible for any bricked device or lost data.
- Never `fh_loader --erase=N` (erases a whole LUN); never touch `persist/modemst1/2/fsg/fsc/`
  `devinfo/frp/keystore/ssd/secdata/uefivarstore/cdt/ddr/proinfo/lenovolock`.
- This repo contains **no Lenovo firmware, OTA payload, loader or signing keys**.
- A CN/PRC unit must **not** be flashed with the LMSA ROW package — region lock → red screen.
- With a locked bootloader only testkey-signed or Lenovo-signed images boot. Changing a vbmeta
  rollback index raises the device's anti-rollback value permanently.

## Docs

- [`docs/compatibility.md`](docs/compatibility.md) — per-system rankings, difficulty, gates (zh)
- [`docs/enter-edl.md`](docs/enter-edl.md) — entering 9008 (zh)
- [`docs/rescue-super.md`](docs/rescue-super.md) — rescuing a half-written super (zh)

## License

MIT
