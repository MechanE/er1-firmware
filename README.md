# 太乙 ER1 · ImmortalWrt 纯有线固件

适用机型为京东云太乙 ER1（JDCloud RE-CS-07，IPQ6010，eMMC）。[下载固件](https://github.com/MechanE/er1-firmware/releases) · [构建记录](https://github.com/MechanE/er1-firmware/actions/workflows/firmware.yml) · [源码和本地构建](docs/SOURCES.md)

> 自动构建的候选版与正式版均可在 Releases 中查看。固件不含 U-Boot 或个人配置。请勿用于 AX1800、其他型号或不同分区布局。

## 为什么做这个固件

我想把太乙 ER1（RE-CS-07）当作一台长期运行的有线路由器。我的需求很简单，让 Honk 按规则决定哪些流量直连、阻断或走代理，同时让符合条件的直连流量继续使用高通 NSS 硬件加速。

之所以自己编译，是因为两边都对内核有要求。Honk 用 eBPF 识别和分流流量，需要内核提供 eBPF 支持和 BTF 类型信息。NSS 则需要与内核匹配的驱动和 ECM 连接管理模块。我希望把这些适配做好，同时**尽量保留 ImmortalWrt 原有的使用体验**，照常用 LuCI 配置网络，从官方软件源安装和更新常用软件。

这套固件以 ImmortalWrt 正式版为基础，沿用我在 [AX1800 Pro 项目](https://github.com/MechanE/ax1800-pro-firmware/tree/1c6d04b585c2196f79fa2640fa77477e70a3d86f)中做的包配置、更新检测和镜像校验。针对 ER1，我从 LiBwrt 移植了 [RE-CS-07 设备树](https://github.com/LiBwrt/LibWrt/blob/54a6920bd4ac42310290de5c7fa39c590bdfdd48/target/linux/qualcommax/files/arch/arm64/boot/dts/qcom/ipq6010-re-cs-07.dts)和 [IPQ60xx 的 NSS/ECM 适配](https://github.com/LiBwrt/LibWrt/commit/54a6920bd4ac42310290de5c7fa39c590bdfdd48)，按实机 eMMC 分区表编写了[升级检查和写入逻辑](files/lib/upgrade/re-cs-07.sh)。固件只保留有线网络，升级时保留每台设备自己的 ART 校准分区。

```mermaid
flowchart LR
    base["ImmortalWrt 正式版"] --> er1["太乙 ER1 纯有线固件<br/>RE-CS-07"]
    board["ER1 设备树与<br/>eMMC 分区适配"] --> er1
    nss["LiBwrt 的 IPQ60xx<br/>NSS 与 ECM 适配"] --> er1
    er1 --> honk["Honk 规则分流<br/>内核 eBPF 与 BTF"]
    er1 --> accel["直连流量<br/>NSS 硬件加速"]
    er1 --> luci["LuCI 网络管理<br/>与固件更新检测"]
```

我在 R4 上保持 Honk 开启，分别测试了 IPv4 TCP 和 UDP 直连流量，两者都命中了 NSS 加速。通过 Honk 代理下载 GitHub 文件时，未观察到这条连接命中 NSS 加速。

## R4 系统扩容

25.12.2 R4 修复了 R3 在启动早期误判主槽设备路径的问题。R4 将系统可写层放在现有 eMMC 的 p27（storage）独立目录，安装软件、配置和 Honk Geo 数据共享约 4 GiB 空间，实际可用量取决于原有数据。无需重分区或格式化 p27。只读固件分区及镜像大小限制保持不变。

- 仅启用匹配的主槽、分区布局和可挂载的 ext4。初次创建要求至少 128 MiB 可用。引导优先尊重已有 extroot，扩容条件不满足时沿用内部可写层。已写入内部可写层后不会自动切换，避免覆盖配置。
- 执行系统升级前请备份重要数据。每次重建内部可写层会生成独立目录，保留配置时仍通过系统升级备份还原。旧目录会占用空间，重置不会安全擦除 p27 上的历史数据。启动后可用 `df -h /overlay` 确认容量。
- [构建说明](docs/SOURCES.md)中列出了扩容测试命令。

## 系统和网络

- 基于 ImmortalWrt 稳定版，目标为 qualcommax/ipq60xx。一个 WAN，LAN1、LAN2、LAN3 组成 LAN。设备树禁用无线节点，移除无线驱动、无线固件、wpad、iw 和 wifi-scripts。保留 LuCI 依赖的 iwinfo 查询组件。
- NSS 和 ECM、128 MiB ZRAM、Honk 和内核 BTF、WireGuard 及 LuCI 协议支持、Lucky、MaoFan 猫点饭主题、UPnP 和 KMS（vlmcsd）。全新启动时选中 MaoFan。Lucky、UPnP 和 KMS 默认关闭。无预设隧道、订阅和端口映射。
- 升级包文件名含 `jdcloud_re-cs-07-squashfs-sysupgrade.bin`。FIT 使用 LZMA 和 `config@cp03-c4`，内核上限 6 MiB。60 MiB 主 rootfs 中最多使用 48 MiB 存放 SquashFS，为 ext4 可写层至少预留 12 MiB。

## 软件包和内核模块

- R2 起，每次打包都读取本次 ImmortalWrt 正式版本的目标源和 base、luci、packages、routing、telephony 源。APK 验证官方签名、解析依赖并更新镜像内可升级的软件包。发布附件 `official-packages.json` 记录索引摘要和版本变化。使用同一批索引复查仍有升级项、出现降级或需要增删包时停止发布。
- 内核、NSS 和模块来自同一构建。Honk、Lucky 和作者原版 MaoFan 按[来源清单](docs/SOURCES.md)集成。保留原主题布局和样式，系统只设置默认主题。设备不会在后台批量升级软件包。
- [kmods 分支](https://github.com/MechanE/er1-firmware/tree/kmods) 按固件标签分目录，仅提供签名的内核模块。每次发布也附带同一份 `*-kmods.tar.gz`。R2 起固件内置对应源和公钥，首次启动会同步专属源地址。普通软件包使用 ImmortalWrt 官方源。
- R1 仅提供原构建的 84 个模块，R2 增加可选模块，包括 ipt-core、ipt-conntrack、ipt-nat、ipt-fullconenat 和 nft-compat。两版内核 ABI 不同，不能互换源。请勿跳过签名或依赖检查。模块范围由 `config/kmods.seed` 和固件配置决定。

## 固件更新

进入 **系统 → 固件更新检测** 查看本机版本、ER1 最新发布版和 ImmortalWrt 上游稳定版。开机约两分钟后检测，成功后每 24 小时一次，未获取项目版本时一小时后重试。检测结果保存在内存，发现新版时在 LuCI 状态概览提示。打开更新页面可立即检查。需要能访问官方站点和 GitHub。无自动下载或自动刷写。

GitHub Actions 每天计划于 UTC 03:29（北京时间 11:29）读取官方稳定版清单，备用来源为官方 Sysupgrade 服务。已有相同或更高的上游版本则跳过。发现新稳定版时从对应 Git 标签和官方 feeds 构建。补丁冲突、缺包、内核超限或镜像校验失败都会阻止发布。后续定时运行会重试。

手动运行 **Build 太乙 ER1 firmware** 可以勾选 `check_only` 单独测试版本检测。同一上游版本再次发布时递增 `revision`，例如 `er1-v25.12.2-r2`。路由器按数字比较版本和修订号，包含预发布版。构建任务只有读取权限，发布任务单独取得写权限。

## 写入前检查

1. 核对机型、分区表、启动槽、供电和恢复手段，离线保存原始分区、必要数据及配置。核对发布目录中的 `SHA256SUMS`。
2. 首装针对可识别 sysupgrade tar 的 ER1 uBootKit。其固件写入流程可能擦除独立的 `rootfs_data`（p22），并切换到主固件槽。切勿通过原厂升级页或引导程序更新入口写入本镜像。
3. 系统内的 sysupgrade 仅允许从主槽的 SquashFS 系统升级。检查板型、分区名称和边界、两份 BOOTCONFIG、活动根分区及镜像格式。写入目标仅为 p18 和 p16，依次读回校验。拒绝未知布局及副槽，勿强制绕过检查。写入期间断电仍可能导致无法启动。

实机验收应覆盖冷启动、LED、三个 LAN、WAN、DHCP、NSS、WireGuard、Honk、可写层持久化和更新检测。
