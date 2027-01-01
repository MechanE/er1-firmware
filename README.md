# 太乙 ER1 · ImmortalWrt 纯有线固件

适用机型为京东云太乙 ER1（JDCloud RE-CS-07，IPQ6010，eMMC）。[从原厂刷机](#从原厂系统刷入-immortalwrt) · [下载固件](https://github.com/MechanE/er1-firmware/releases) · [构建记录](https://github.com/MechanE/er1-firmware/actions/workflows/firmware.yml) · [源码和本地构建](docs/SOURCES.md)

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

## 25.12.3 R1 变化

- 基于 ImmortalWrt 25.12.3 和 Linux 6.12.122，适配 GRE、GRETAP 的新发包接口，保留 NSS 和 ECM 支持。
- 修复浅克隆导致多个 LuCI 软件包显示相同版本的问题。构建时按各软件包的提交记录计算版本，再与官方签名索引核对。
- 本版沿用 25.12.2 R5 的功能。修订号从 R1 重新计数，升级后请使用 25.12.3 R1 对应的 kmods 源。

## 25.12.2 R5 变化

- 为 Honk 的 UDP 接收跟踪启用内核动态函数跟踪和直接调用支持。
- 内置 MetaCubeX 完整版 GeoIP 和 GeoSite，包含 Telegram 网段。Honk 仍可单独更新数据，已更新的文件优先加载。
- Lucky 使用 LuCI 的 JavaScript 界面，移除旧版 Lua 控制器。
- 全新安装默认关闭 Lucky，保留配置升级时沿用原来的启用状态。
- CPU 调频页面初始化时读取内核的频率上下限，保留已有的手动设置。
- LuCI 只在已安装列表显示由固件锁定的 `base-files` 和 `kernel`，这两个包随整机固件升级。普通软件包和 kmods 的更新方式不变。
- 匿名自动挂载跳过原厂无线固件和备用系统分区（p19、p20、p21），保留已有的显式挂载设置和 p27 扩容逻辑。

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

## 从原厂系统刷入 ImmortalWrt

**首次安装**　原厂 JDCOS → r4002 过渡系统 → [太乙 ER1 三 LAN 口版 uBootKit](https://github.com/MechanE/uboot-qsdk12.5-build) → ImmortalWrt。已有兼容的 uBootKit 可直接从[第 4 步](#er1-recovery)开始。已运行本项目固件的设备请看[日常升级](#日常升级)。

> [!WARNING]
> 仅适用于京东云太乙 ER1（RE-CS-07）原厂 eMMC 布局。刷机会中断网络、停用原厂服务，可能清空配置和 p22 数据。引导写错或断电可能需要拆机恢复。请先备份个人数据和原厂配置，准备好独立恢复手段。下面的分区备份是在安装过渡系统之后做的，不能还原刷机前的全部状态。

### 第 1 步：准备文件

先在电脑上下载，核对文件名和 SHA-256，再断开 ER1 的 WAN。本文按第二台 ER1 的引导写法记录。两台分别经恢复页首装了 R1、R2，R4 经系统内升级验证。下表以 R4 为例。

| 文件 | 来源与用途 |
| --- | --- |
| `JDCloud-RE-CS-07-SSH.img` | [社区教程的下载区](https://ozero.top/article/JDcloud-ER1)，仅取 r4002 过渡镜像。第三方存档，请自行判断来源是否可信。 |
| `uboot-ipq60xx-jdcloud_re-cs-07-3011049-er1lan1.bin` | [本项目修改的三 LAN 口版](https://github.com/MechanE/uboot-qsdk12.5-build/releases/tag/3011049-er1lan1)，写入活动引导 p13。 |
| `uboot-ipq60xx-jdcloud_re-cs-07-260816_142236_3011049.bin` | [原作者的 3011049 版](https://github.com/chenxin527/uboot-qsdk12.5-build/releases/tag/26.08.16-14.22.36-3011049)，本例写入原本全空的 p14。 |
| `er1-v25.12.2-r4-jdcloud_re-cs-07-squashfs-sysupgrade.bin` | [R4 正式版](https://github.com/MechanE/er1-firmware/releases/tag/er1-v25.12.2-r4)，用于 uBootKit 的「固件更新」。`*-kmods.tar.gz` 只用于存档内核模块。 |

<details>
<summary>展开查看上述四个文件的 SHA-256 和校验命令</summary>

以下命令在电脑上的 Linux / WSL Bash 运行。把四个文件放在同一目录并进入该目录。Windows 也可用 PowerShell 的 `Get-FileHash -Algorithm SHA256 文件名` 逐个比对。

```bash
sha256sum -c - <<'SUMS'
d5ee127094e140bbfd32b6f310f5704178873c0da81349d7a6787e0da4e2c9c1  JDCloud-RE-CS-07-SSH.img
345d7e73d5a11db70ccdb7a90a6d5a54fb9dbf75519a8b664679976a6447468f  uboot-ipq60xx-jdcloud_re-cs-07-3011049-er1lan1.bin
5f734a6ac0dbdbb6c6d6d90954a920704f74f37504c5417ff42eaa8027e923ac  uboot-ipq60xx-jdcloud_re-cs-07-260816_142236_3011049.bin
cc62340853a6225fe272cacb3bec8a786509b53eb41732d8fbe1f05c0779ab3f  er1-v25.12.2-r4-jdcloud_re-cs-07-squashfs-sysupgrade.bin
SUMS
```

四项均应显示 `OK`。哈希只能确认与实测文件一致。换用其他版本系统时，以对应 [Release](https://github.com/MechanE/er1-firmware/releases) 的 `SHA256SUMS` 为准。

</details>

### 第 2 步：从原厂后台安装过渡系统

1. 确认机身型号为 **RE-CS-07**。只留电脑到 ER1 LAN1 的一根网线，先让有线网卡自动获取地址。若电脑还有其他网络连接，确保管理地址走这根网线。
2. 登录[原厂后台](http://192.168.68.1/)，进入「路由设置 → 系统 → 手动升级」，只上传 `JDCloud-RE-CS-07-SSH.img`。两台实测的 JDCOS 4.5.3.r4530 均直接通过，未先降到 r4347。**原厂拒绝就停，不要跳过校验。**
3. 等设备自动重启，重新获取地址。若没有拿到地址，给电脑有线网卡临时设置 `192.168.1.2/24`（子网掩码 `255.255.255.0`），网关和 DNS 留空。通过 `ssh root@192.168.1.1` 登录，确认 `cat /etc/openwrt_version` 返回 `4.0.0.r4002`，然后 `exit` 回电脑。过渡系统可能允许 root 空密码登录，全程保持隔离。

如果 SSH 只提示无法协商主机密钥算法，且设备仅提供 `ssh-rsa`，请在确认直连设备身份后，仅为本次连接加 `-o HostKeyAlgorithms=+ssh-rsa`。下方两段命令的 `er1()` 中也需在 `ssh -T` 后加同一选项。不要关闭主机密钥校验。

### 第 3 步：备份本机并安装 uBootKit

我们修改了引导阶段的网口初始化，解决部分 ER1 蓝灯常亮、网线已连接却打不开恢复页的问题。修改版会检查 LAN1、LAN2、LAN3，WAN 不参与恢复。详见[修复原理与逐口实测](https://github.com/MechanE/uboot-qsdk12.5-build/blob/3011049-er1lan1/docs/er1-lan.md)。

**先读后写。** 以下两段命令都在电脑的 Linux / WSL Bash 中执行，保持同一工作目录和同一次路由器启动。使用二进制安全的 SSH 重定向，不要直接粘贴到 Windows PowerShell 或路由器终端。遇到报错、设备身份不符或任何检查失败就停止。

<details>
<summary>3.1　只读检查与备份到电脑（约需 170 MiB）</summary>

本例在备份和写入前分阶段核对两台样机的主 GPT、原厂引导和空白 p14。不同批次即使型号相同也可能不匹配。备份包含主 GPT、两处尾部扇区和 p1～p23，覆盖引导环境、ART、两套系统和 p22。请另外备份 p24～p27 中需要的数据。备份含设备私有信息，请勿上传或跨设备恢复。

```bash
(
  set -eu
  umask 077
  mkdir er1-backup
  cd er1-backup
  er1() { ssh -T root@192.168.1.1 "$@"; }
  er1 'set -e
    test "$(cat /etc/openwrt_version)" = 4.0.0.r4002
    test "$(cat /tmp/sysinfo/board_name)" = ap-cp03-c4
    test "$(cat /sys/block/mmcblk0/size)" = 15269888
    test "$(cat /sys/block/mmcblk0/queue/logical_block_size)" = 512
    cat /proc/sys/kernel/random/boot_id' > boot-id
  test -s boot-id
  er1 'dd if=/dev/mmcblk0 bs=512 count=34' > gpt.bin
  echo '6dc674d2290b133c21fc08dca71ce2d2dd5f80bc2b70040cf88ac3ebd22433d7  gpt.bin' | sha256sum -c -
  er1 'dd if=/dev/mmcblk0 bs=512 skip=14941967 count=33' > gpt-tail.bin
  er1 'dd if=/dev/mmcblk0 bs=512 skip=15269855 count=33' > disk-tail.bin
  for f in gpt-tail.bin disk-tail.bin; do test "$(wc -c < "$f")" -eq 16896; done
  for i in {1..23}; do
    dev=/dev/mmcblk0p$i
    er1 "cat $dev" > "p$i.bin"
    size=$(er1 "blockdev --getsize64 $dev")
    test "$(wc -c < "p$i.bin")" -eq "$size"
    sum=$(er1 "sha256sum $dev")
    echo "${sum%% *}  p$i.bin" | sha256sum -c -
  done
  test "$(cat boot-id)" = "$(er1 'cat /proc/sys/kernel/random/boot_id')"
  sha256sum boot-id *.bin > SHA256SUMS
  sha256sum -c SHA256SUMS
  echo BACKUP_OK
)
```

只有最后出现 `BACKUP_OK` 才继续。若活动分区在备份期间发生变化导致校验失败，请停止并另行做离线备份。

</details>

<details>
<summary>3.2　核对分区、写入两份引导并回读（高风险）</summary>

只适用于 `0:APPSBL/primaryboot=0`、备用目标为 `0:APPSBL_1` 的原厂布局。p13 和 p14 均为 655,360 字节。**先写 p14 上游版，回读通过后再写 p13 三 LAN 口版。** 未验证备用引导能自动接管。若已有第三方引导、p14 存有数据或设备启用了安全启动，请停在这里。

以下命令会先复查备份和设备，并在写入前要求输入 `WRITE-ER1`。请确认供电和网线稳定。

```bash
(
  set -eu
  (cd er1-backup && sha256sum -c SHA256SUMS)
  test -s er1-backup/SHA256SUMS
  er1() { ssh -T root@192.168.1.1 "$@"; }
  boot=$(cat er1-backup/boot-id)
  test -n "$boot" && test "$boot" = "$(er1 'cat /proc/sys/kernel/random/boot_id')" || exit 1
  er1 'umask 077; mkdir /tmp/er1-boot'
  er1 'cat > /tmp/er1-boot/main.bin' < uboot-ipq60xx-jdcloud_re-cs-07-3011049-er1lan1.bin
  er1 'cat > /tmp/er1-boot/standby.bin' < uboot-ipq60xx-jdcloud_re-cs-07-260816_142236_3011049.bin
  er1 'cat > /tmp/er1-boot/boot-id' < er1-backup/boot-id
  er1 'cat > /tmp/er1-boot/install.sh' <<'ER1'
set -eu
cd /tmp/er1-boot
test "$(cat boot-id)" = "$(cat /proc/sys/kernel/random/boot_id)"
test "$(cat /etc/openwrt_version)" = 4.0.0.r4002
test "$(cat /tmp/sysinfo/board_name)" = ap-cp03-c4
test "$(tr -d '\000' < /sys/devices/system/qfprom/qfprom0/authenticate)" = 0
test "$(cat /proc/boot_info/0:APPSBL/primaryboot)" = 0
test "$(cat /proc/boot_info/0:APPSBL/upgradepartition)" = 0:APPSBL_1
part() {
  sys=/sys/block/mmcblk0/mmcblk0p$1
  grep -qx "PARTNAME=$2" "$sys/uevent"
  test "$(cat "$sys/start")" = "$3"
  test "$(cat "$sys/size")" = 1280
  test "$(blockdev --getsize64 /dev/mmcblk0p$1)" = 655360
  test "$(blockdev --getro /dev/mmcblk0p$1)" = 0
}
check() {
  digest=$(sha256sum "$1")
  test "${digest%% *}" = "$2"
}
part 13 0:APPSBL 13346
part 14 0:APPSBL_1 14626
dd if=/dev/mmcblk0 of=gpt.bin bs=512 count=34
check gpt.bin 6dc674d2290b133c21fc08dca71ce2d2dd5f80bc2b70040cf88ac3ebd22433d7
check /dev/mmcblk0p13 8fd1bfb6dc488ea823056a7680862450233a818d8b548ad4e15333fe7ffcb3f1
check /dev/mmcblk0p14 ff6335069b6e140eb47149d847aea80bf7e2b06bd80ae9708aa382efb3ae21ee
check main.bin 345d7e73d5a11db70ccdb7a90a6d5a54fb9dbf75519a8b664679976a6447468f
check standby.bin 5f734a6ac0dbdbb6c6d6d90954a920704f74f37504c5417ff42eaa8027e923ac
echo CHECK_OK
test "$1" = WRITE-ER1 || exit 0
write_verify() {
  dd if="$1" of="$2" bs=4096 count=160 conv=fsync
  sync
  blockdev --flushbufs "$2"
  blockdev --flushbufs /dev/mmcblk0
  cmp "$1" "$2"
  sha256sum "$2"
}
write_verify standby.bin /dev/mmcblk0p14
write_verify main.bin /dev/mmcblk0p13
cmp standby.bin /dev/mmcblk0p14
echo READBACK_OK
ER1
  er1 'sh -n /tmp/er1-boot/install.sh && sh /tmp/er1-boot/install.sh check'
  read -r -p '确认已离线备份并写入引导？输入 WRITE-ER1 继续：' answer
  test "$answer" = WRITE-ER1 || exit 1
  er1 'sh /tmp/er1-boot/install.sh WRITE-ER1'
)
```

看到 `CHECK_OK` 后才会提示确认。完成后必须看到 `READBACK_OK`，并核对两个分区的 SHA-256 分别对应上表的文件。**如果写入或回读异常，请保持供电和网线连接，不要重启、断电或盲目重试。**

</details>

<a id="er1-recovery"></a>

### 第 4 步：进入 uBootKit 刷入 ImmortalWrt

1. 确认引导回读成功后，电脑有线网卡设为 `192.168.1.2/24`，网关和 DNS 留空。只接 LAN1，拔掉 ER1 电源，按住 Reset 上电，等指示灯闪 3 次转常亮后松开。
2. 等网卡协商完成，访问 **[http://192.168.1.1/](http://192.168.1.1/)**。确认是 uBootKit 恢复页，核对机型 `ipq6018-jdcloud_re-cs-07` 和版本后缀 `3011049-er1lan1`。如果蓝灯常亮仍打不开，检查电脑 IP、网线和路由冲突，再单独试 LAN2 或 LAN3。恢复模式不用 WAN。
3. 选择 **「固件更新」**，上传第 1 步的 `*-jdcloud_re-cs-07-squashfs-sysupgrade.bin`。确认识别为 `Sysupgrade Firmware`，核对文件名、大小和页面给出的校验值。R4 文件大小为 45,855,000 字节。**不要选「引导程序更新」，不要刷分区表或扩容包。**
4. 确认写入后保持供电，不刷新或重复提交。此操作可能擦除 `rootfs_data`（p22）并切换到主系统槽。等页面明确提示完成，按提示重启，正常启动时不要按 Reset。

### 第 5 步：首次启动与验收

电脑有线网卡恢复原设置，通常为 DHCP。重新获取地址后登录 [LuCI](http://192.168.1.1/)，先设置 root 密码，再接 WAN。若 SSH 提示主机密钥变化，请先确认直连的设备身份。首次安装后建议检查以下项目。

- 「系统 → 固件更新检测」能看到本机版本，联网后可检测新版本。
- 执行 `df -h / /overlay`。R4 在两者上应显示约 4 GiB 总容量，`/overlay` 应来自 `/dev/mmcblk0p27`。重启后再检查一次。若只有约 18 MiB，说明使用了内部可写层，请查看 `logread | grep 'ER1:'`，不要格式化 p27。若安装的是有回退问题的 R3，请升级到 R4 或更新的修复版。
- 逐个检查三个 LAN 口、WAN 联网和 DHCP。此固件不提供 Wi-Fi，管理时请使用有线连接。

## 日常升级

已运行本项目主槽 SquashFS 系统时，在 LuCI「系统 → 备份与升级」上传新版本的 `sysupgrade.bin`，按需选择是否保留配置。升级前单独备份重要数据，尤其是未列入系统备份的应用数据。无需重刷 uBootKit。

系统升级会检查机型、eMMC 分区边界、两份 BOOTCONFIG、活动根分区和镜像格式，仅依次写入并回读校验 p18 和 p16。遇到未知布局、副槽或校验失败，请停止操作，不要强制升级。
