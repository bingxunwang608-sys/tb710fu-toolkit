# 救砖：半截 super（能进 recovery、开机循环）

> 这个流程就是本工具诞生的原因：super 只写进去前 ~5 GB，剩余全是 0——recovery 能挂 `/system`，
> 但正常开机黑屏循环（`slot-unbootable:a: yes`、`retry: 0`）。

## 症状

- 能进 recovery，`Mount /system` 成功 → 看起来系统分区没问题
- 正常开机：黑屏重启循环 / 进 fastbootd（`18d1:d00d`）
- `fastboot getvar`：`slot-unbootable:a: yes`、`slot-retry-count:a: 0`

**为什么 recovery 能挂却开不了机**：recovery 只读 ext4 超级块（位于分区头部）；
开机时 dm-verity 要校验**整个分区**的 Merkle 树 → 读到后面全 0 → 校验失败 → 重启，重试扣光后标记 unbootable。

## 诊断

1. 进 9008，`printgpt` 确认 super 的位置和大小（TB710FU：LUN0 起点扇区 9608，18.53 GB）
2. 直接整盘回读 super 和镜像逐字节比较（1 GiB 一块）：

```bash
# 例：从 LUN0 扇区 9608 读 1 GiB 到 tmp
edl.py rs 9608 262144 tmp.bin --lun=0 --memory=ufs --sectorsize=4096 --loader=...
```

没有镜像的话也可以用 `tb710fu verify-super --pkg <包>` 离线确认"包本身没问题、是设备没写全"。

## 修复

1. **分块 1 GiB 写**（`ws`），从上次成功的位置继续；**后台跑，别在超时里杀进程**（会卡 firehose）
2. 写完**整盘回读**逐块比对，`bad == 0` 才算过
3. 若刷的是 A 槽套件：`edl.py setbootablestoragedrive 1`（UFS 启动盘 = LUN1）
4. `edl.py reset` → 正常开机

> ⚠️ `setbootablestoragedrive` / `reset` **不要加 `--memory`**（docopt 会报 usage 退出）。

## super 的 4 个空隙（dm-verity 杀手）

PixelOS 包的 super 被拆成 5 个 `super_N.img`，**段与段之间有 4 个空洞**，而 `product / system / system_ext / vendor` 的 extent 跨过这些空洞：

| 空洞（LUN0 绝对扇区） | 扇区数 |
|---|---|
| 680255 | 2018 |
| 917945 | 691 |
| 1145793 | 675 |
| 1652834 | 1525 |

**必须把空洞写 0**，否则残留的旧系统数据会让 dm-verity 挂载失败。
`tb710fu flash` 会自动做（来自 `rawprogram0.xml` 相邻 chunk 的差值）；`tb710fu verify-super` 按"空洞=0"计算并给出 7 个分区的 PASS/FAIL。

离线验证方式（不需要设备）：`tb710fu verify-super --pkg <包>` → 7 个 `PASS` 说明包 + 布局都对，
剩下只是把 0 写进正确的地方。
