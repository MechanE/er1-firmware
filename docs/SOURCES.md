# 构建来源与许可证

| 组件 | 来源 |
| --- | --- |
| ImmortalWrt | 正式版本标签及该版本发布目录的 feeds.buildinfo。当前基线为 [v25.12.3](https://github.com/immortalwrt/immortalwrt/tree/cc895f1679a728eb0a7eb8d4bdfd936252ee95a5)，Linux 6.12.122。 |
| 项目基础 | [AX1800 Pro R4 构建项目](https://github.com/MechanE/ax1800-pro-firmware/tree/1c6d04b585c2196f79fa2640fa77477e70a3d86f) 的包配置、LuCI 检测及镜像检查。 |
| 设备支持 | [LiBwrt 的 RE-CS-07 设备树](https://github.com/LiBwrt/LibWrt/tree/54a6920bd4ac42310290de5c7fa39c590bdfdd48/target/linux/qualcommax/files/arch/arm64/boot/dts/qcom)，另加无线禁用和可写层选择。eMMC 边界来自 ER1 实机 GPT。 |
| 引导兼容性 | [uBootKit 的固件写入逻辑](https://github.com/chenxin527/uboot-qsdk12.5-build/blob/3011049917bfb2fdc9a141196b3a94b63e58b96a/u-boot-2016/board/qca/arm/common/failsafe.c)。 |
| NSS 和 ECM | [LiBwrt](https://github.com/LiBwrt/LibWrt/commit/54a6920bd4ac42310290de5c7fa39c590bdfdd48) 和 [NSS 软件包](https://github.com/laipeng668/nss-packages/tree/f9cb6823d1f182990a3bf508af0999ce3f241305) 的适配。 |
| Honk | [Dae Universe OpenWrt 软件包](https://github.com/daeuniverse/openwrt-packages/tree/2feceaca37f9f54754a95a574a86220f508854ac) 和对应 [官方 ARM64 musl stock-full 发布](https://github.com/daeuniverse/honk/releases/tag/v0.1.0-beta.7)。构建校验发布包与核心二进制，保留上游许可和嵌入面板的第三方声明。 |
| Honk 地理数据 | [MetaCubeX 完整版 GeoIP 和 GeoSite](https://github.com/MetaCubeX/meta-rules-dat/tree/0e965f09d1cf93ef249de5ac9e5ddc0668388409)。构建时按 `config/geodata.sha256` 校验，更新基线时需同步修改 `scripts/fetch-geodata.sh` 中的提交号。 |
| 猫点饭主题 | [猫点饭主题源码](https://github.com/huladabang/luci-theme-maofan/tree/9567391b59f43eb4e06151b61697de656cc37c48)，Apache-2.0。采用作者 v1.3.3 原版 packages 目录，保留原许可证和 NOTICE。 |
| Lucky | [OpenWrt 打包源码](https://github.com/gdy666/luci-app-lucky/tree/b07f65c28bb5fa3da1fea4b8af5ce24a1488e79a) 与 [Lucky 官方发布渠道](https://github.com/gdy666/lucky)。构建脚本使用校验值固定的 ARM64 官方发布包。 |
| 更新信息 | 读取原厂 LuCI 使用的 [ImmortalWrt 版本清单](https://downloads.immortalwrt.org/.versions.json)，以 [ImmortalWrt Sysupgrade 服务](https://sysupgrade.immortalwrt.org/)作为备用数据来源。本项目的候选版由 GitHub Releases 提供。 |

本仓库公开构建流程、配置和补丁。代码文件的 SPDX 标记和上游项目的许可证适用于各自的内容。随镜像构建取得的第三方二进制固件，例如 NSS 固件，沿用各自许可。发布目录的固件、构建配置、包清单、源提交及哈希用于定位该构建对应的源码版本。

## 在 Ubuntu 24.04 本地构建

安装工作流中的构建依赖，然后以普通用户执行以下命令。

```bash
ER1_REVISION=1 bash scripts/build.sh 25.12.3 /path/to/linux-build-dir
```

构建目录应位于 Linux 文件系统。WSL 下可用 Ubuntu 文件系统中的目录。配置 GitHub 发布检测时，将项目的 `OWNER/REPO` 作为第三个参数，缺省值为 MechanE/er1-firmware。GitHub Actions 自动填入所属仓库。

25.12.3 的 GRE 和 GRETAP 发包路径向 `__gre_xmit()` 传递独立的 `flags`。构建脚本按内核版本选择 NSS 补丁，重建 25.12.2 时仍使用 Linux 6.12.103 的调用方式。两个版本的内核模块需分别构建。

构建产物位于构建目录的 `release/`，包括适用机型的候选镜像、包清单、源版本和 SHA-256。自动构建发布的是候选版，实机验收结果可另外记录到发布说明。

## 大容量可写层

在上游 fstools 中应用 `patches/er1-overlay.patch`。镜像中的 `/lib/er1-overlay` 在标准 extroot 检查之后运行。p18 内部可写区保存当前安装的目录标识，p27 仅绑定该目录。不要手动将整个 storage 分区指定为 /overlay。

在可信 Linux 构建环境中使用以下命令测试。需要 root、挂载命名空间、loop、ext4、OverlayFS、gcc 和静态 QEMU。测试使用临时稀疏文件模拟存储区。

```bash
sudo bash tests/storage.sh /path/to/linux-build-dir/immortalwrt/build_dir/target-*/root-qualcommax /usr/bin/qemu-aarch64-static
```
