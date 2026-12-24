# 太乙 ER1 · ImmortalWrt 纯有线固件

适用机型为京东云太乙 ER1（JDCloud RE-CS-07，IPQ6010，eMMC）。[下载候选版](https://github.com/MechanE/er1-firmware/releases) · [构建记录](https://github.com/MechanE/er1-firmware/actions/workflows/firmware.yml) · [源码和本地构建](docs/SOURCES.md)

> 镜像通过离线检查后以预发布版提供，实机测试状态请查看对应的发布说明。固件不含 U-Boot 或个人配置。请勿用于 AX1800、其他型号或不同分区布局。

## 系统和网络

- 基于 ImmortalWrt 稳定版，目标为 qualcommax/ipq60xx。一个 WAN，LAN1、LAN2、LAN3 组成 LAN。设备树禁用无线节点，移除无线驱动、无线固件、wpad、iw 和 wifi-scripts。保留 LuCI 依赖的 iwinfo 查询组件。
- NSS 和 ECM、128 MiB ZRAM、Honk 和内核 BTF、WireGuard 及 LuCI 协议支持、Lucky、MaoFan 猫点饭主题、UPnP 和 KMS（vlmcsd）。全新启动时选中 MaoFan。Lucky、UPnP 和 KMS 默认关闭。无预设隧道、订阅和端口映射。
- 升级包文件名含 `jdcloud_re-cs-07-squashfs-sysupgrade.bin`。FIT 使用 LZMA 和 `config@cp03-c4`，内核上限 6 MiB。60 MiB 主 rootfs 中最多使用 48 MiB 存放 SquashFS，为 ext4 可写层至少预留 12 MiB。

## 固件更新

进入 **系统 → 固件更新检测** 查看本机版本、ER1 最新发布版和 ImmortalWrt 上游稳定版。开机约两分钟后检测，成功后每 24 小时一次，未获取项目版本时一小时后重试。检测结果保存在内存，发现新版时在 LuCI 状态概览提示。打开更新页面可立即检查。需要能访问官方站点和 GitHub。无自动下载或自动刷写。

GitHub Actions 每天计划于 UTC 03:29（北京时间 11:29）读取官方稳定版清单，备用来源为官方 Sysupgrade 服务。已有相同或更高的上游版本则跳过。发现新稳定版时从对应 Git 标签和官方 feeds 构建。补丁冲突、缺包、内核超限或镜像校验失败都会阻止发布。后续定时运行会重试。

手动运行 **Build 太乙 ER1 firmware** 可以勾选 `check_only` 单独测试版本检测。同一上游版本再次发布时递增 `revision`，例如 `er1-v25.12.2-r2`。路由器按数字比较版本和修订号，包含预发布版。构建任务只有读取权限，发布任务单独取得写权限。

## 写入前检查

1. 核对机型、分区表、启动槽、供电和恢复手段，离线保存原始分区、必要数据及配置。核对发布目录中的 `SHA256SUMS`。
2. 首装针对可识别 sysupgrade tar 的 ER1 uBootKit。其固件写入流程可能擦除独立的 `rootfs_data`（p22），并切换到主固件槽。切勿通过原厂升级页或引导程序更新入口写入本镜像。
3. 系统内的 sysupgrade 仅允许从主槽的 SquashFS 系统升级。检查板型、分区名称和边界、两份 BOOTCONFIG、活动根分区及镜像格式。写入目标仅为 p18 和 p16，依次读回校验。拒绝未知布局及副槽，勿强制绕过检查。写入期间断电仍可能导致无法启动。

实机验收应覆盖冷启动、LED、三个 LAN、WAN、DHCP、NSS、WireGuard、Honk、可写层持久化和更新检测。
