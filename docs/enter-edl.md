# 进入 9008（EDL）模式

TB710FU 是锁 BL 的机器，`fastboot` 只给受限的菜单（`18d1:d00d`），大多数操作要走 **9008 (EDL)**。

## 方法：按键组合

1. 拔掉 USB 线
2. 长按**电源键** 15–20 秒，直到屏幕黑掉
3. **按住音量加**（有的批次要电源+音量加一起按）
4. 插上 USB 线，等 5–10 秒
5. 电脑上 `lsusb` 看到 `05c6:9008`（或 Windows 设备管理器里的 `QUSB_BULK_CID`）即成功

```
$ lsusb | grep 05c6
Bus 002 Device 015: ID 05c6:9008 Qualcomm, Inc. Gobi Wireless Modem (QDL mode)
```

## Linux 侧准备

- `edl`（bkerler/edl）装在虚拟环境里：`pip install edlclient`，依赖含 `pycryptodomex`
- 若出现 `Permission denied` 访问 USB：检查 udev 规则（`/etc/udev/rules.d/51-android.rules`）或临时 `sudo`
- 刚进 9008 时内核可能把设备绑到 `qcserial`：若 edl 报无法占用设备，
  `echo -n "<bus>-<port>:1.0" > /sys/bus/usb/drivers/qcserial/unbind`（或用 udev rule 禁用 qcserial 绑定 05c6:9008）

## 注意

- **不要在 `edl.py` 运行途中杀掉它**（例如按 Ctrl-C 或超时 kill）：设备会卡在 firehose 状态，之后的 `reset` 发不进去 → 只能重新按键进 9008。
- 写入大分区（super 18 GB 级别）要分块 + 后台跑 + 写后回读比对（见 `docs/rescue-super.md`）。
- 出 9008：`edl.py reset`（或 `edl.py setbootablestoragedrive 1` 后 reset）；正常开机后 USB 会重新枚举。

## 附：`edl.py` 子命令参数坑

| 子命令 | 接受 `--memory=ufs --sectorsize=4096` 吗 |
|---|---|
| `printgpt` / `rs` / `ws` / `e` | ✅ 要带 |
| `setbootablestoragedrive` / `reset` | ❌ **不要带**（docopt 会直接 usage 退出） |
