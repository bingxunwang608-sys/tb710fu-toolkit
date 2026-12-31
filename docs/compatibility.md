# 系统适配对比 · TB710FU

> 设备：Lenovo 小新 Pad Pro GT（TB710FU / topaz / SM8650，8+256，SN HA2BMCF6，BL locked）
> 数据截至 **2026-12-30**，均为本机实测或上游仓库硬件验证记录。
> 评分是主观的，欢迎 PR 修正。

评分说明：

- **适配度**：能在多大程度上当主力系统用（10 = 出厂体验，0 = 不可用）
- **操作复杂度**：从当前官方系统出发刷/构建出它的折腾程度（10 = 地狱）

## 一览

![系统适配对比](compatibility.svg)

| 排名 | 系统 | 版本 / 基座 | 适配度 | 操作复杂度 | 状态 | 一句话 |
|:---:|---|---|---|:---:|---:|---|---|
| 🥇 | **ZUXOS 国行原厂** | 2.5.10.114 · Android 17 (CN) | `██████████` 10 | `▁▁▁▁▁▁▁▁▁▁` 1 | ✅ 官方 | 出厂即完全体，其它系统的最终回退点 |
| 🥈 | **PixelOS** | 17.0-20261201 · topaz · Android 17 | `████████░░` 8 | `████████░░` 8 | ✅ 实测可用 | 最像“原生 Android 平板”，Google 全家桶正常 |
| 🥉 | **UniXNU（macOS 27）** | v18 · macOS 27 bring-up | `███████░░░` 7 | `██████████` 10 | 🟡 子系统已验证，路线已搁置 | 一块能跑 macOS 的骁龙平板，研究向 |
| ❌ | **LMSA ROW 官方包** | 18.5.10.114 · ROW | `░░░░░░░░░░` 0 | `████░░░░░░` 4 | ❌ 红字区域锁 | 国行（PRC）硬件不认 ROW 固件，**别试** |

```
适配度  ██████████  10  ZUXOS 国行原厂
        ████████░░   8  PixelOS 17
        ███████░░░   7  UniXNU (macOS 27)
        ░░░░░░░░░░   0  LMSA ROW  ← 区域锁，不可用

难度    █▁▁▁▁▁▁▁▁▁   1  ZUXOS 国行原厂
        ████████░░   8  PixelOS 17
        ██████████  10  UniXNU (macOS 27)
        ████░░░░░░   4  LMSA ROW（但结果不可用，别试）
```

## 详情

### 🥇 ZUXOS 2.5.10.114（国行原厂 · PRC）— 10 / 1

- 完全官方体验：显示、触控、笔、键盘、相机、音频、指纹、快充……一切正常，`BL locked` 即可用。
- 操作复杂度最低：系统内 OTA 即可；要重刷就走官方 OTA 全量包（`TB710FU_CN_18.5.10.114`，12.8 GB）+ payload 解包 + 拼 super + EDL 刷 34 项。
- 是刷机出问题后的**最终兜底**（本机就靠它从 LMSA ROW 的砖机状态救回来）。

### 🥈 PixelOS 17（topaz）— 8 / 8

- 包：`PixelOS_topaz-17.0-20261201-1229.7z`（3.56 GB，AOSP/Pixel 风格，testkey 签名）。
- 实测（2026-12-30）：开机、Wi-Fi、触控、Play 商店、Google 账号、Hermes Mobile 全部正常。
  - Google 服务需配合 VPN；Play 商店地区取决于 Google 账号。
- **不是一键刷**，主要门槛（缺一步都开不了机）：
  1. GPT 要打 `patchN.xml`（`NUM_DISK_SECTORS` 展开 + 两个 CRC32 重算）；
  2. `vbmeta_system` / `boot` 必须 **testkey 重签**，回滚索引要**钉在设备当前值**（1791158400 / 1736035200）——抬高就把 CN 114 的回退路断了；
  3. 5 段 `super_*.img` 之间有 4 段空隙（2018 / 691 / 675 / 1525 扇区），**必须写 0**（extents 跨过它们，否则 dm-verity 挂）；
  4. 刷完要 `setbootablestoragedrive 1`（UFS 启动盘 = LUN1 对应 `_a`），否则 ABL `ValidateSlotGuids()` 报 `Device Error`——这个错误发生在 AVB 之前，换多少个 abl 都没用；
  5. 擦 `userdata` + `metadata` 再首启。
- 局限：包是单槽 super（`_b` 无 extent），系统内建 A/B OTA 未验证；官方 `vbmeta` 被我们重签后，以后 OTA 可能被 AVB 拒。

### 🥉 UniXNU（macOS 27）— 7 / 10

仓库：[bingxunwang608-sys/UniXNU-tb710fu](https://github.com/bingxunwang608-sys/UniXNU-tb710fu)（STATUS 2026-12-22）

- 硬件验证相当多：Adreno 750 NativeMetal + 60/120/144Hz 面板、pogo 键盘/触控板、USB 3.0 OTG、Iris33 视频硬解、传感器/自动亮度、四扬声器 + 双麦、Wi-Fi 7 / BT、平台待机……
- 已实测到 v18 进桌面（WindowServer / loginwindow 正常，144Hz 面板 GOP 输出）。
- 但复杂度拉满：改 GPT 新建 `unixnu` 144.71 GB 分区；ADT / 内核补丁（CPU 节点名、`AAPL,phandle`、CTRR、内存窗口…）；boot / vendor_boot / vbmeta / abl 全走 testkey 重签；靠 GitHub Actions 自建镜像。踩坑清单一页写不完。
- 非日常系统（Dock/Chrome 等 macOS 使用体验未完整覆盖），属研究/极客向；本机后续改刷 PixelOS，路线暂时搁置。

### ❌ LMSA ROW 18.5.10.114 — 0 / 4

- 官方 Lenovo Software Fix 刷 ROW 包能「Rescue completed」，但开机**红字**：
  `the current system is not compatible with hardware. The device will power off automatically` → 关机循环。
- 根因：**联想硬件区域锁**（`vendor_boot` DTB 里的 `region_country=PRC`）；ROW 签名是联想自己的密钥，锁 BL 也改不了。
- 结论：**国行机别刷 ROW 包**。刷了也不会真砖（9008 能刷回 CN）。

### 未验证 / 其它

- 其它 Android ROM / GSI、HyperOS、LineageOS 等：未试。
- 已知通用性：BL 是锁的，所以**只能刷有对应签名（testkey 或联想）的包**，并用 EDL（9008）绕开 fastboot 锁。

## 操作路线图（一图流）

```
            ┌─ ZUXOS CN 114 ──(官方 OTA)───────────────────────────► 日常用
            │      ▲
 原厂 BL 锁 ─┤      │ 9008 + CN OTA payload + 拼 super + 34 项
            │      │
            └─ 9008 (EDL) ─┬─ PixelOS 17：GPT patch → 重签 vbmeta/boot → 刷 50 项 → 补零 → setboot LUN1 → 擦 data → 开机
                           ├─ UniXNU macOS：改 GPT → ADT/内核补丁 → testkey 重签 → Actions 构建 → 刷 5 项
                           └─ LMSA ROW：✗ 区域锁（红字关機）不要走
```
