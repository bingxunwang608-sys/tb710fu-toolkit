# tb710fu-toolkit

[English](README.en.md) · 简体中文

**Lenovo TB710FU（小新 Pad Pro GT / topaz / SM8650）的 Linux 命令行 EDL 救砖 & 刷机工具。**

纯 Python 标准库实现，不需要 Windows / QFIL / LTBox GUI：解析 Qualcomm 包的 `rawprogram*.xml` / `patch*.xml`，离线校验 dm-verity，配合 `edl` 直接通过 9008 读写设备。

```
pip install .
tb710fu gpt-patch   --pkg <固件包目录>
tb710fu verify-super --pkg <固件包目录>
tb710fu plan         --pkg <固件包目录>
tb710fu flash        --pkg <固件包目录> --loader xbl_s_devprg_ns.melf --yes
```

## 这台机器的系统适配对比

> 详细版：[`docs/compatibility.md`](docs/compatibility.md)（含每步门槛与证据）

| 排名 | 系统 | 版本 / 基座 | 适配度 | 操作复杂度 | 状态 |
|:---:|---|---|---|:---:|---:|---|
| 🥇 | **ZUXOS 国行原厂** | 2.5.10.114 · Android 17 (CN) | `██████████` 10 | `▁▁▁▁▁▁▁▁▁▁` 1 | ✅ 官方，一切正常 |
| 🥈 | **PixelOS** | 17.0-20261201 · topaz · Android 17 | `████████░░` 8 | `████████░░` 8 | ✅ 实测可用 |
| 🥉 | **UniXNU（macOS 27）** | v18 · macOS 27 bring-up | `███████░░░` 7 | `██████████` 10 | 🟡 子系统已验证，路线搁置 |
| ❌ | **LMSA ROW 官方包** | 18.5.10.114 · ROW | `░░░░░░░░░░` 0 | `████░░░░░░` 4 | ❌ 红字区域锁，别试 |

```
适配度  ██████████  10  ZUXOS 国行原厂     难度  █▁▁▁▁▁▁▁▁▁   1  ZUXOS 国行原厂
        ████████░░   8  PixelOS 17                 ████████░░   8  PixelOS 17
        ███████░░░   7  UniXNU (macOS 27)          ██████████  10  UniXNU (macOS 27)
        ░░░░░░░░░░   0  LMSA ROW ✗                 ████░░░░░░   4  LMSA ROW（结果不可用）
```

一句话：**日常用 ZUXOS；要原生 Android 刷 PixelOS（有门槛，见文档）；想折腾 macOS 看 UniXNU；ROW 包别碰。**

## 能做什么

| 子命令 | 作用 | 需要设备？ |
|---|---|---|
| `gpt-patch` | 把包内 `patch*.xml` 应用到 `gpt_mainN/gpt_backupN.bin`（`NUM_DISK_SECTORS` 展开、CRC32 按序重算）并校验 CRC | 否 |
| `verify-super` | 读 `super_1..5.img` + LP metadata，算 7 个分区的 dm-verity Merkle root 与 `vbmeta`/`vbmeta_system` 对比（空隙按 0 处理） | 否 |
| `plan` | 解析 `rawprogram*.xml`，列出全部写盘项、大小 / 补零 / super 空隙 | 否 |
| `flash` | 按 plan 写盘：零补齐、super 空隙补 0、擦 data、`setbootablestoragedrive`、reset | 是（9008） |
| `gpt-info` | 列出某个 GPT 文件的分区条目并校验 CRC | 否 |

### 已内置的 TB710FU 事实

- 6 个 UFS LUN 的 `NUM_DISK_SECTORS` 预设：`0=61390848,1=5120,2=5120,3=8192,4=1048576,5=8192`
- `super` 起点 LUN0 扇区 9608（`verify-super --super-start-sector` 可改）
- PixelOS 包的 super 5 段写入位置：9609 / 682273 / 918636 / 1146468 / 1654359；段间 4 个空洞必须写 0

## 安装

```bash
pip install .        # 需要 Python ≥ 3.10，无第三方依赖
```

刷写（`flash`）另外需要：

- [bkerler/edl](https://github.com/bkerler/edl) 的 `edl.py`（或任意同名 `edl` 命令）
- 你的固件包自带的 firehose loader（如 `xbl_s_devprg_ns.melf`）——**仓库不附带任何固件/loader**

```bash
tb710fu flash --pkg ./ltbox_PixelOS_topaz-... \
  --loader xbl_s_devprg_ns.melf \
  --edl "/path/to/venv/bin/python /path/to/edl.py" \
  --erase userdata,metadata --yes
```

## 进 9008（EDL）

拔线 → 长按电源 15–20 秒黑屏 → 按住**音量加**插线 5–10 秒（`lsusb` 出现 `05c6:9008`）。
进 `9008` 后直接跑上面的命令。

## ⚠️ 免责声明

- **刷机有风险**，用本工具造成的数据丢失 / 变砖 / 保修问题由使用者自负；先备份 GPT 与关键分区。
- 不要 `fh_loader --erase=N`（会把整个 LUN 擦掉）；不要动 `persist/modemst1/2/fsg/fsc/devinfo/frp/keystore/ssd/secdata/uefivarstore/cdt/ddr/proinfo/lenovolock`。
- 本仓库**不含**任何联想版权固件（OTA 包、loader、签名密钥等）；请自备合法来源的固件。
- 国行机（PRC）**不要**刷 LMSA 的 ROW 官方包 → 红字区域锁。
- 锁 BL 下只能刷 testkey 或联想签名的包；改过 `vbmeta` 回滚索引会永久抬升设备的防回滚值（见 `docs/compatibility.md`）。

## 文档

- [`docs/compatibility.md`](docs/compatibility.md) —— 各系统适配排名 / 难度 / 门槛
- [`docs/enter-edl.md`](docs/enter-edl.md) —— 9008 进入方法 & 注意事项
- [`docs/rescue-super.md`](docs/rescue-super.md) —— 半截 super 的救砖流程（本工具的起点）

## License

MIT
